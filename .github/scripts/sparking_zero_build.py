"""Build-gated Sparking ZERO iOS cheats on the standard upstream pipeline."""
import argparse
import json
import os
import plistlib
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
from zipfile import ZipFile
import studio_game_build as common

TITLE = '010035F022078000'
BUILD = '68edafd68c7bc1a1af50b82aac838018'
VERSION = '2.0.76'
GATES = (
    (0xfee6d0, 27, 'bd69e689', 'Battle attributes on the supplied cheat target actor'),
    (0x1b157d0, 28, 'b9005c08', 'Zeni balance after spending'),
    (0x1983f08, 29 | (24 << 8), 'b9000509', 'Order progress, event path 1'),
    (0x1986b40, 30 | (20 << 8), 'b9000509', 'Order progress, accumulated path'),
    (0x1985d70, 31 | (24 << 8), 'b9000509', 'Order progress, event path 2'),
    (0x1984aa4, 32 | (24 << 8), 'b9000509', 'Order progress, summed path'),
    (0x1985f78, 33 | (24 << 8), 'b9000509', 'Order progress, event path 3'),
    (0x1986d50, 34, 'b9000509', 'Four-step records in the supplied mastery dispatch path'),
    (0x1b1416c, 35, 'b9428809', 'CharacterDataList count entry: consume queued unlock action'),
    (0x1b14744, 36, 'f941400d', 'Filtered CharacterDataList count: consume queued unlock action'),
)

def replace(path, old, new):
    text = path.read_text(encoding='utf-8')
    assert text.count(old) == 1, f'Pinned source changed: {path}'
    path.write_text(text.replace(old, new), encoding='utf-8')

def install(repo, main):
    sys.path.insert(0, str(repo/'dm/tools'))
    import nso
    module = nso.cli_read(str(main))
    assert module.build_id.hex()[:32] == BUILD, 'Unsupported Sparking ZERO build'
    for offset, _, word, _ in GATES:
        assert int.from_bytes(module.image[offset:offset+4], 'little') == int(word,16), f'Opcode mismatch at {offset:#x}'
    source = Path(__file__).resolve().parents[2]/'Source'
    ios = repo/'dm/ios/Sources'
    for name in ('SparkingZeroCheatCore.h','SparkingZeroCheatMenu.h','SparkingZeroCheatMenu.m'):
        shutil.copyfile(source/name, ios/name)
    replace(repo/'dm/host/dm.h', 'OBS_MAX = 27', 'OBS_MAX = 37')
    replace(ios/'DmIOS-Bridging-Header.h', '#include "save_sync.h"',
            '#include "save_sync.h"\n#import "SparkingZeroCheatMenu.h"')
    replace(ios/'GameMenu.swift', '    return items\n',
            '    items.append(UIAction(title: "Sparking ZERO Cheats") { _ in SparkingZeroShowCheatMenu() })\n    return items\n')
    profile = repo/'dm/games'/TITLE/'patches.py'
    assert not profile.exists(), 'Review existing profile patches before merging'
    profile.write_text(f'OBS = {{{BUILD!r}: {GATES!r}}}\n', encoding='utf-8')
    # The engine scales simulation with this setting; 30 is its original
    # Switch cadence. The in-app frame-rate picker remains available.
    replace(profile.parent/'game.tsv', 'fps_target\t60\n', 'fps_target\t30\n')
    print(f'Sparking ZERO: exact Build ID and all {len(GATES)} original instructions verified', flush=True)

def verify_gates(work):
    matches = list(work.rglob('main.obs.tsv'))
    for file in matches:
        lines = file.read_text().splitlines()
        if all(any(line.startswith(f'{off:#x}\t{oid}\t{word}\t') for line in lines)
               for off,oid,word,_ in GATES):
            return str(file)
    raise ValueError('Missing or incomplete rewritten Sparking ZERO observation table')

class PrivateProgress:
    """Publish stage counters privately while GitHub's live log API is closed."""
    def __init__(self,work):
        self.work=work;self.stop=threading.Event();self.thread=None
    def start(self):
        if not all(os.environ.get(k) for k in ('GH_TOKEN','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','BUILD_STORAGE')):return
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def run(self):
        tag=f'sz-progress-{os.environ["GITHUB_RUN_ID"]}-{os.environ["GITHUB_RUN_ATTEMPT"]}'
        repo=os.environ['BUILD_STORAGE'];last='';created=False
        def gh(*args):
            return subprocess.run(['gh','release',*args,'-R',repo],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=25).returncode
        while not self.stop.wait(30):
            try:
                source=self.work/'status.json'
                if not source.is_file():continue
                text=source.read_text();json.loads(text)
                if text==last:continue
                snapshot=self.work/'live-status.json';snapshot.write_text(text)
                if not created:
                    created=(gh('view',tag)==0 or gh('create',tag,'--title',tag,'--notes','Private build-stage counters. Not an IPA.','--draft')==0)
                if created and gh('upload',tag,str(snapshot),'--clobber')==0:last=text
            except (OSError,ValueError,subprocess.SubprocessError):pass
    def close(self):
        self.stop.set()
        if self.thread:self.thread.join(timeout=2)

def reuse_shaders(repo, work, release, storage, manifest):
    assert re.fullmatch(r'studio-\d+-\d+', release), 'Invalid shader source release'
    assert json.loads(subprocess.check_output(['gh','api','repos/'+storage]))['private']
    folder=work/'shader-reuse-download';folder.mkdir()
    filename=f'DragonBallSparkingZero-{VERSION}-cheats-unsigned.ipa'
    subprocess.run(['gh','release','download',release,'-R',storage,'-p',filename+'*',
                    '-p','SHA256SUMS.txt','-p','verification.json','-D',str(folder)],check=True)
    sums=(folder/'SHA256SUMS.txt').read_text().splitlines()
    expected=[line.split()[0] for line in sums if line.split()[1]==filename]
    assert len(expected)==1 and re.fullmatch('[0-9a-f]{64}',expected[0])
    source=folder/filename
    if not source.exists():
        parts=sorted(folder.glob(filename+'.part.*'));assert parts
        for i,part in enumerate(parts):
            assert part.name==filename+'.part.'+chr(97+i//26)+chr(97+i%26)
        with source.open('xb') as dst:
            for part in parts:
                with part.open('rb') as src: shutil.copyfileobj(src,dst,8<<20)
                part.unlink()
    assert common.digest(source)==expected[0], 'Shader-source IPA checksum mismatch'
    verified=json.loads((folder/'verification.json').read_text())
    assert verified['sha256']==expected[0] and verified['build_id']==BUILD
    assert verified['build_mode']=='cheats' and verified['version']==VERSION
    destination=work/'reused-ios-shaders';destination.mkdir()
    sys.path[:0]=[str(repo/r) for r in ('scripts','dm/tools','dm/games')]
    import build_ipa_from_nsp as up
    def use_previous(*args,**kwargs):
        profile=args[6]
        prefix='Payload/DmIOS.app/'
        with ZipFile(source) as z:
            info=plistlib.loads(z.read(prefix+'Info.plist'))
            assert info['CFBundleIdentifier']=='org.nxnative.'+TITLE.lower()
            assert info['CFBundleShortVersionString']==VERSION
            text=z.read(prefix+'dm/main.obs.tsv').decode()
            assert BUILD in text
            image=work/f'extract/v{manifest["package"]}/RomFS.img'
            identity=up.romfs_image.identity(image,TITLE,VERSION,f'v{manifest["package"]}')
            assert z.read(prefix+'romfs.id').strip()==identity.encode('ascii')
            count=0
            for item in z.infolist():
                if item.is_dir() or not item.filename.startswith(prefix+'msl/'):continue
                path=destination/item.filename.removeprefix(prefix+'msl/')
                assert path.resolve().is_relative_to(destination.resolve())
                path.parent.mkdir(parents=True,exist_ok=True)
                with z.open(item) as src,path.open('wb') as dst:shutil.copyfileobj(src,dst,8<<20)
                count+=item.filename.endswith('_b.metallib')
            assert count>1000, 'Incomplete source shader libraries'
            for name in ('c1_full.tsv','cb_extent.tsv'):
                (profile.dir/name).write_bytes(z.read(prefix+'dm/'+name))
        source.unlink()
        print(f'Reused {count} verified iOS Metal libraries from {release}',flush=True)
        return destination
    up.build_shaders=use_previous

def build(repo, work, output, shader_release=''):
    m = json.loads((work/'build-manifest.json').read_text())
    assert (m['title_id'],m['version'],m['package'],m['build_id']) == (TITLE,VERSION,327680,BUILD)
    install(repo, work/'extract/v327680/ExeFS/main')
    if shader_release:
        reuse_shaders(repo,work,shader_release,os.environ['BUILD_STORAGE'],m)
    original = common.verify_ipa
    def verify(path, manifest, identity):
        gates = verify_gates(work)
        report = original(path,manifest,identity)
        with ZipFile(path) as z:
            raw = z.read('Payload/DmIOS.app/DmIOS')
            assert (b'SparkingZeroShowCheatMenu' in raw or b'Sparking ZERO Cheats' in raw), 'Cheat UI missing from Mach-O'
            lines=z.read('Payload/DmIOS.app/dm/main.obs.tsv').decode().splitlines()
            assert all(any(line.startswith(f'{off:#x}\t{oid}\t{word}\t') for line in lines)
                       for off,oid,word,_ in GATES), 'Packaged observation gates are incomplete'
        report.update(build_mode='cheats',build_id=BUILD,cheats_default='off',
            gates_verified=len(GATES),observation_hooks=GATES,fps_target=30,device_tested=False,
            limitations=['Battle actor selection follows the supplied original cheat; player-only behavior is unverified.',
                          'Orders uses the live task cap; the unsafe original record+0xa store is omitted.',
                          'Mastery modifies only CharaProficiencyRank mission progress with cap four; actual character rank unlock is unverified.',
                          'Character unlock is a queued one-time save-state change; device gameplay remains untested.'])
        return report
    common.verify_ipa = verify
    progress=PrivateProgress(work);progress.start()
    try:
        common.build(argparse.Namespace(repo=repo,work=work,output=output,json_progress=True))
    finally:
        progress.close()
    old = output/f'Studio-{TITLE}-{VERSION}-unsigned.ipa'
    destination = output/f'DragonBallSparkingZero-{VERSION}-cheats-unsigned.ipa'
    old.replace(destination)
    verification = output/'verification.json'
    report=json.loads(verification.read_text()); report['file']=destination.name
    verification.write_text(json.dumps(report,indent=2))
    print('Verified unsigned cheat IPA: '+str(destination),flush=True)

if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('repo',type=Path); parser.add_argument('work',type=Path); parser.add_argument('output',type=Path)
    parser.add_argument('--reuse-shader-release',default='')
    a=parser.parse_args(); build(a.repo.resolve(),a.work.resolve(),a.output.resolve(),a.reuse_shader_release)
