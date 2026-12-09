"""Exact-build FFRS Hybrid cheats. Static NSO patch before rewriting; RAM-only toggles."""
import argparse,hashlib,json,os,re,shutil,struct,subprocess,sys
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile,ZIP_DEFLATED
import studio_game_build as pipeline
TITLE='0100606026F12000'
BUILD='84e182f72ee1da4f477804bd05b54c15'
BID='84E182F72EE1DA4F'


def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def ips_records(data,text_end):
 assert data.startswith(b'IPS32') and data.endswith(b'EEOF'),'Not IPS32'
 pos=5;rows=[];end=0
 while data[pos:pos+4]!=b'EEOF':
  offset,size=struct.unpack_from('>IH',data,pos);pos+=6
  if size:raw=data[pos:pos+size];pos+=size
  else:
   count=struct.unpack_from('>H',data,pos)[0];raw=data[pos+2:pos+3]*count;pos+=3
  address=offset-0x100
  assert raw and address>=end and address%4==0 and len(raw)%4==0 and address+len(raw)<=text_end,'Patch outside aligned text or overlap'
  rows.append((address,raw));end=address+len(raw)
 assert pos+4==len(data),'Trailing IPS data'
 return rows


def patch_main(main,patch):
 import nso
 original=main.read_bytes();module=nso.load(original,str(main))
 assert module.build_id.hex()[:32]==BUILD,'Wrong FFRS build'
 assert module.segments[0][1]==0x05e6b970
 assert module.segments[2][0]+module.segments[2][1]+module.bss==0x09b54000
 rows=ips_records(patch.read_bytes(),0x05e69240)
 changes=[]
 for address,raw in rows:
  before=bytes(module.image[address:address+len(raw)])
  changes.append(dict(address=hex(address),bytes=len(raw),original_sha256=hashlib.sha256(before).hexdigest(),patch_sha256=hashlib.sha256(raw).hexdigest()))
  module.image[address:address+len(raw)]=raw
 header=bytearray(original[:0x100]);flags=struct.unpack_from('<I',header,0xc)[0]
 struct.pack_into('<I',header,0xc,(flags&~0x87)|0x38)
 result=bytearray(header)
 for i,(offset,size) in enumerate(module.segments):
  section=bytes(module.image[offset:offset+size]);file_offset=len(result)
  struct.pack_into('<I',result,0x10+i*0x10,file_offset)
  struct.pack_into('<I',result,0x60+i*4,size)
  result[0xa0+i*32:0xc0+i*32]=hashlib.sha256(section).digest()
  result.extend(section)
 restored=nso.load(result,'Hybrid patched main')
 assert restored.build_id==module.build_id and restored.image==module.image
 temporary=main.with_name('main.hybrid-tmp');temporary.write_bytes(result);temporary.replace(main)
 return dict(original_nso_sha256=hashlib.sha256(original).hexdigest(),patched_nso_sha256=sha(main),ips_sha256=sha(patch),patch_records=changes,patch_bytes=sum(len(b) for _,b in rows))


def install_menu(repo,source):
 ios=repo/'dm/ios/Sources'
 for name in ('FFRSCheats.h','FFRSCheats.swift','FFRSCheatDefaults.m'):shutil.copyfile(source/name,ios/name)
 bridge=ios/'DmIOS-Bridging-Header.h';bridge.write_text(bridge.read_text()+'\n#include "FFRSCheats.h"\n')
 menu=ios/'GameMenu.swift';text=menu.read_text();assert text.count('    return items\n')==1
 menu.write_text(text.replace('    return items\n','    items.append(ffrsCheatsMenu())\n    return items\n'))


def bundle_defaults(ipa,cheats):
 temporary=ipa.with_suffix('.hybrid-tmp')
 with ZipFile(ipa) as src,ZipFile(temporary,'w',ZIP_DEFLATED,compresslevel=6) as dst:
  for info in src.infolist():
   with src.open(info) as f,dst.open(info,'w') as out:shutil.copyfileobj(f,out,8<<20)
  for name in (BID+'.txt',BID+'.enabled'):dst.write(cheats/name,'Payload/DmIOS.app/DefaultCheats/'+name)
 temporary.replace(ipa)


def reuse_verified_shaders(repo,source_ipa,source_report,manifest):
 sys.path[:0]=[str(repo/'scripts'),str(repo/'dm/tools'),str(repo/'dm/games')]
 import build_ipa_from_nsp as up
 from verify_shader_inventory import shader_keys,verify_shader_inventory
 report=json.loads(source_report.read_text())
 assert report['title_id']==TITLE and report['version']=='1.0.1' and report['sha256']==sha(source_ipa)
 assert report.get('build_mode')=='normal'
 expected_identity=f'DMROMFSID1 title={TITLE} version=1.0.1 build=v65536 size={manifest["romfs"]["size"]} index={manifest["romfs"]["index"]}'
 original=up.build_shaders
 def reuse(py,repo,sh,xlate,env,logs,g,*args,**kwargs):
  destination=sh/'ios';destination.mkdir(parents=True,exist_ok=True)
  expected=shader_keys(g.table('shader_map.tsv').read_text())
  with ZipFile(source_ipa) as z:
   info=pipeline.plistlib.loads(z.read('Payload/DmIOS.app/Info.plist'))
   assert info['CFBundleIdentifier']=='org.nxnative.'+TITLE.lower()
   assert z.read('Payload/DmIOS.app/romfs.id').decode('ascii').strip()==expected_identity
   assert shader_keys(z.read('Payload/DmIOS.app/dm/shader_map.tsv').decode())==expected
   coverage=verify_shader_inventory(z,expected)
   for member in z.infolist():
    if not member.filename.startswith('Payload/DmIOS.app/msl/') or member.is_dir():continue
    relative=Path(member.filename.removeprefix('Payload/DmIOS.app/msl/'))
    assert not relative.is_absolute() and '..' not in relative.parts
    target=destination/relative;target.parent.mkdir(parents=True,exist_ok=True)
    with z.open(member) as src,target.open('wb') as dst:shutil.copyfileobj(src,dst,8<<20)
   for name in ('c1_full.tsv','cb_extent.tsv'):g.table(name).write_bytes(z.read('Payload/DmIOS.app/dm/'+name))
  if os.environ.get('GITHUB_ACTIONS')=='true' and source_ipa.parent==(Path(os.environ['RUNNER_TEMP'])/'ffrs-normal'):
   source_ipa.unlink()  # disposable runner copy only; original private release stays intact
  print('Reused complete same-build iOS shaders: '+json.dumps(coverage),flush=True)
  return destination
 up.build_shaders=reuse
 return report


def build(a):
 assert subprocess.check_output(['uname','-m'],text=True).strip()=='arm64','FFRS Oodle requires Apple Silicon'
 manifest=json.loads((a.work/'build-manifest.json').read_text())
 assert (manifest['title_id'],manifest['version'],manifest['package'],manifest['build_id'])==(TITLE,'1.0.1',65536,BUILD)
 expected=json.loads((a.payload/'payload-manifest.json').read_text())
 for name,digest in expected['files'].items():assert sha(a.payload/name)==digest,'Payload checksum mismatch: '+name
 assert not (a.payload/'cheats'/ (BID+'.enabled')).read_bytes(),'Default cheats must be OFF'
 sys.path[:0]=[str(a.repo/'dm/tools')]
 main=a.work/'extract/v65536/ExeFS/main'
 assert sha(main)==next(r['sha256'] for r in manifest['files'] if r['name'].endswith('/ExeFS/main'))
 patch_report=patch_main(main,a.payload/'patch.ips')
 install_menu(a.repo,Path(__file__).resolve().parents[2]/'Source')
 # Ordinary manifest/IPA checks still use the authenticated original build identity.
 shader_source=None
 if os.environ.get('FFRS_NORMAL_IPA'):
  shader_source=reuse_verified_shaders(a.repo,Path(os.environ['FFRS_NORMAL_IPA']),Path(os.environ['FFRS_NORMAL_REPORT']),manifest)
 pipeline.build(SimpleNamespace(repo=a.repo,work=a.work,output=a.output,json_progress=True))
 original=a.output/f'Studio-{TITLE}-1.0.1-unsigned.ipa'
 ipa=a.output/'FinalFantasyResonance-1.0.1-hybrid-cheats-unsigned.ipa'
 original.rename(ipa);bundle_defaults(ipa,a.payload/'cheats')
 identity=(a.output/'verification.json')
 report=json.loads(identity.read_text())
 with ZipFile(ipa) as z:
  app='Payload/DmIOS.app/'
  assert z.read(app+'DefaultCheats/'+BID+'.txt')==(a.payload/'cheats'/(BID+'.txt')).read_bytes()
  assert not z.read(app+'DefaultCheats/'+BID+'.enabled')
  assert b'FFRS Cheats' in z.read(app+'DmIOS')
 report.update(pipeline.verify_ipa(ipa,manifest,report['romfs_identity']))
 report.update(build_mode='hybrid-cheats',cheats_default='off',build_id=BUILD,hybrid=patch_report,shader_source_sha256=shader_source['sha256'] if shader_source else None,device_tested=False)
 identity.write_text(json.dumps(report,indent=2))
 shutil.copytree(a.payload/'cheats',a.output/'Documents/cheats')
 (a.output/'Documents/env.txt').write_text('DM_CHEATS=cheats\n')
 (a.output/'Documents/README-TH.txt').write_text('ติดตั้ง IPA รุ่นสูตรแล้วใช้ RomFS.img เดิมของ FFRS 1.0.1\nเมนูสูตร: รูปเฟือง > FFRS Cheats > เปิด / ปิดสูตร\nแอปเตรียม cheats ใน Documents ให้เมื่อยังไม่มีไฟล์เดิม ทุกสูตรเริ่มปิด\nหากติดตั้งไฟล์เอง ให้วาง cheats และเพิ่ม DM_CHEATS=cheats ใน env.txt เดิม เก็บ DM_ROMFS_OVERLAY และค่าอื่นไว้ ไม่แทนที่ env.txt เดิมทั้งไฟล์\nสูตรปลดล็อก/เพิ่มของ/ค่าสถานะบางข้อแก้เซฟถาวร ปิดสูตรแล้วไม่ย้อนข้อมูลที่แก้ไป\nยังไม่ได้ยืนยันผลสูตรบนอุปกรณ์จริง\n',encoding='utf-8')
 with ZipFile(a.output/'FFRS-1.0.1-Hybrid-Cheats-Documents.zip','w',ZIP_DEFLATED) as z:
  for file in (a.output/'Documents').rglob('*'):
   if file.is_file():z.write(file,file.relative_to(a.output/'Documents'))
 print('VERIFIED HYBRID CHEAT IPA: '+str(ipa),flush=True)


if __name__=='__main__':
 p=argparse.ArgumentParser()
 for name in ('repo','work','output','payload'):p.add_argument(name,type=lambda value:Path(value).resolve())
 build(p.parse_args())
