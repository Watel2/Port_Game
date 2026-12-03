"""Demon Slayer 2 1.81: exact-build cheats, reusing the verified normal shaders."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZipFile
import build_thin_ipa as thin

TITLE='0100AD80208A8000'
BUILD='68e3a0ea176a79f403b859d4addad8c3'
COMMIT='1dae211a99e0089a096396001ecb1a65d6c11beb'
INPUT_SHA='c67cf3db250e5270b016c50b163a4c23524b785a823f67fcd02c8c5b309091ae'
SHADER_SHA='9dca049e9cc38cafc847d54156e0d7d4e6409fbe43f1794c7e0d06d29eb008f1'
GATES=(
 (0x5b79588,27,'bd405b00','Identify the original player-side health object'),
 (0x5b795c4,28,'bd405b00','Refill player health on its existing reader'),
 (0x5d1b10c,29,'bd005a61','Health preservation and enemy instant defeat before the HP store'),
 (0x5d5cb34,30,'bd00ba68','Player skill gauge before original store'),
 (0x5dcf59c,31,'bd02e668','Ultimate gauge store, increasing branch'),
 (0x5dcf5b0,32,'bd02e668','Ultimate gauge store, other branch'),
 (0x5dcc7bc,33,'bd42fa60','Partner gauge and queued ultimate refill on the gauge update'),
 (0x62cbae4,34,'a9454ff4','Existing item-manager return: Kimetsu key zero only'),
 (0x62cc604,35,'b940010b','Scale received points before BOTH limit subtraction and addition'),
 (0x62cc618,36,'b9000109','Set post-reward Kimetsu balance only'),
 (0x5b6dc98,37,'1e203821','Battle timer, preserve delta for the elapsed clock'),
 (0x5d18810,38,'f940000a','Shared native quantity reader: substitute a read-only view for collected character unlock keys only'),
 (0x61eab04,39,'b9400808','Capture exact-typed character unlock rows during game initialization'),
 (0x6850ebc,40,'b9400808','Capture exact-typed character unlock rows in the generic selector'),
 (0x68d02c4,41,'b9400808','Capture exact-typed character unlock rows in selection detail refresh'),
 (0x696d114,42,'b9400808','Capture exact-typed character unlock rows in the current selection builder'),
)

def change(path,old,new):
 text=path.read_text(encoding='utf-8');assert text.count(old)==1,f'Pinned source changed: {path}'
 path.write_text(text.replace(old,new),encoding='utf-8')

def install(repo,profile,main):
 sys.path.insert(0,str(repo/'dm/tools'));import nso
 n=nso.cli_read(str(main));assert n.build_id.hex()[:32]==BUILD
 for off,_,word,_ in GATES:
  assert int.from_bytes(n.image[off:off+4],'little')==int(word,16),f'Opcode mismatch {off:#x}'
 entry=' '.join((repo/'dm/host/entry.S').read_text().split())
 assert 'stp q0, q1, [x30, #256]' in entry and 'ldp q0, q1, [sp, #256]' in entry
 assert 'mov x1, sp' in entry and 'sub x30, x30, #800' in entry
 source=Path(__file__).resolve().parents[2]/'Source';ios=repo/'dm/ios/Sources'
 for name in ('DemonSlayerCheatCore.h','DemonSlayerCheatMenu.h','DemonSlayerCheatMenu.m'):shutil.copyfile(source/name,ios/name)
 change(repo/'dm/host/dm.h','OBS_MAX = 27','OBS_MAX = 43')
 change(ios/'DmIOS-Bridging-Header.h','#include "save_sync.h"','#include "save_sync.h"\n#import "DemonSlayerCheatMenu.h"')
 change(ios/'GameMenu.swift','    return items\n','    items.append(UIAction(title: "Demon Slayer 2 Cheats") { _ in DemonSlayerShowCheatMenu() })\n    return items\n')
 patch=profile/'patches.py';assert not patch.exists()
 patch.write_text(f'OBS = {{{BUILD!r}: {GATES!r}}}\n',encoding='utf-8')
 print('Verified exact 1.81 Build ID, sixteen original opcodes and the saved-FP-register ABI',flush=True)

def join_shader_parts(folder):
 folder=Path(folder);target=folder/'DemonSlayer2-1.81-unsigned.ipa'
 if not target.exists():
  parts=sorted(folder.glob(target.name+'.part.*'));assert parts
  with target.open('xb') as dst:
   for i,part in enumerate(parts):
    assert part.name==target.name+'.part.'+chr(97+i//26)+chr(97+i%26)
    with part.open('rb') as src:shutil.copyfileobj(src,dst,8<<20)
 with target.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==SHADER_SHA
 if os.environ.get('GITHUB_ACTIONS')=='true' and folder.resolve()==(Path(os.environ['RUNNER_TEMP'])/'ds2-shader-source').resolve():
  for part in folder.glob(target.name+'.part.*'):part.unlink()
 print('Normal 1.81 shader-source IPA SHA-256 verified',flush=True)

def build(a):
 thin.GAME,thin.VERSION,thin.PACKAGE=TITLE,'1.81','v983040'
 thin.COMMIT,thin.INPUT_SHA256=COMMIT,INPUT_SHA
 thin.CONTROL_SHA256='15b9214ec22b28bc9718580e0b8770d1ecbfeb873677c9915b52845adef72fee'
 thin.SHADER_IPA_SHA256=SHADER_SHA
 with ZipFile(a.archive) as z:thin.SHADER_COUNT=json.loads(z.read('build-inputs.json'))['shader_count']
 assert thin.SHADER_COUNT==128462
 a.demon_slayer=True
 a.one_piece=a.monster_hunter=a.cheat_menu=a.money_menu=a.mhr_money_menu=a.prepare_only=False
 original_prepare=thin.prepare;original_verify=thin.verify_ipa;original_reuse=thin.reuse_ios_shaders
 def prepare(args):
  result=original_prepare(args);_,profile,game,_,_=result
  install(args.repo,profile.dir,game/'ExeFS/main')
  return result
 def reuse(ipa,destination,profile_dir):
  result=original_reuse(ipa,destination,profile_dir)
  if os.environ.get('GITHUB_ACTIONS')=='true' and ipa.resolve().parent==(Path(os.environ['RUNNER_TEMP'])/'ds2-shader-source').resolve():
   ipa.unlink() # only the disposable runner copy; a supplied local normal IPA is preserved
  return result
 def verify(*args,**kwargs):
  original_verify(*args,**kwargs)
  with ZipFile(a.output) as z:
   prefix='Payload/DmIOS.app/'
   lines=z.read(prefix+'dm/main.obs.tsv').decode().splitlines()
   assert all(any(line.startswith(f'{off:#x}\t{gate}\t{word}\t') for line in lines) for off,gate,word,_ in GATES)
   assert b'DemonSlayerShowCheatMenu' in z.read(prefix+'DmIOS') or b'Demon Slayer 2 Cheats' in z.read(prefix+'DmIOS')
   assert z.testzip() is None
  with a.output.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
  report=dict(file=a.output.name,bytes=a.output.stat().st_size,sha256=digest,title_id=TITLE,version='1.81',
   build_id=BUILD,build_mode='cheats',cheats_default='off',gates_verified=len(GATES),device_tested=False,
   shader_source_sha256=SHADER_SHA,shader_keys=thin.SHADER_COUNT,observation_hooks=GATES,
   romfs_identity=(a.work/'input/romfs.id').read_text().strip())
  (a.output.parent/'verification.json').write_text(json.dumps(report,indent=2))
 thin.prepare=prepare;thin.verify_ipa=verify;thin.reuse_ios_shaders=reuse
 thin.build(a)

if __name__=='__main__':
 p=argparse.ArgumentParser();sub=p.add_subparsers(dest='action',required=True)
 j=sub.add_parser('join-shaders');j.add_argument('folder',type=Path)
 b=sub.add_parser('build')
 for name in ('repo','archive','control','work','output','shader_ipa'):b.add_argument(name,type=lambda s:Path(s).resolve())
 a=p.parse_args()
 if a.action=='join-shaders':join_shader_parts(a.folder)
 else:build(a)
