"""Build-gated Sparking ZERO iOS cheats on the standard upstream pipeline."""
import argparse
import json
from pathlib import Path
import shutil
import sys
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
    replace(repo/'dm/host/dm.h', 'OBS_MAX = 27', 'OBS_MAX = 35')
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
    print('Sparking ZERO: exact Build ID and all eight original instructions verified', flush=True)

def verify_gates(work):
    matches = list(work.rglob('main.obs.tsv'))
    for file in matches:
        lines = file.read_text().splitlines()
        if all(any(line.startswith(f'{off:#x}\t{oid}\t{word}\t') for line in lines)
               for off,oid,word,_ in GATES):
            return str(file)
    raise ValueError('Missing or incomplete rewritten Sparking ZERO observation table')

def build(repo, work, output):
    m = json.loads((work/'build-manifest.json').read_text())
    assert (m['title_id'],m['version'],m['package'],m['build_id']) == (TITLE,VERSION,327680,BUILD)
    install(repo, work/'extract/v327680/ExeFS/main')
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
                          'Mastery is experimental and restricted to records whose configured cap is four.'])
        return report
    common.verify_ipa = verify
    common.build(argparse.Namespace(repo=repo,work=work,output=output))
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
    a=parser.parse_args(); build(a.repo.resolve(),a.work.resolve(),a.output.resolve())
