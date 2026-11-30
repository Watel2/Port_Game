"""Prepare local-only MHR data/DLC; no keys or game bytes enter the repository."""
import argparse, concurrent.futures, hashlib, json, re, shutil, struct, subprocess, sys
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

def main():
 p=argparse.ArgumentParser();p.add_argument('game',type=Path);p.add_argument('tools',type=Path);p.add_argument('keys',type=Path);p.add_argument('--unpack-image',action='store_true');a=p.parse_args()
 work=a.game/'0100B04011742000-work';work.mkdir(exist_ok=True)
 if a.unpack_image:
  sys.path.insert(0,str(a.tools/'dm/tools'));import romfs
  img=romfs.Image(str(work/'extract/RomFS.img'));root=work/'extract/RomFS';root.mkdir(exist_ok=True)
  with (work/'extract/RomFS.img').open('rb') as stream:
   def visit(k,dst):
    for name,j in img.children(k):
     path=dst/name
     if not path.resolve().is_relative_to(root.resolve()):raise ValueError('Image path escapes output')
     off,size,_,_,kind,_=img.entry(j)
     if not kind:path.mkdir(exist_ok=True);visit(j,path);continue
     if path.exists() and path.stat().st_size==size:continue
     stream.seek(off);remaining=size
     with path.open('wb') as out:
      while remaining:
       block=stream.read(min(16*1024*1024,remaining))
       if not block:raise ValueError('Truncated RomFS')
       out.write(block);remaining-=len(block)
     print('Extracted',path.name,size,flush=True)
   visit(0,root)
  return
 sources=list((a.game/'MONSTER HUNTER RISE (NSP)(US)(251 DLCs)').glob('*.nsp'))
 sources += [x for x in a.game.glob('*.nsp') if 'DLC' in x.name]
 ids={}
 for path in sources:
  match=re.search(r'0100B04011743[0-9A-Fa-f]{3}',path.name,re.I)
  if not match:raise ValueError(f'Unknown DLC title: {path.name}')
  title=int(match[0],16)
  if title in ids:raise ValueError(f'Duplicate DLC title: {match[0]}')
  ids[title]=path
 out=work/'aoc';out.mkdir(exist_ok=True);exe=a.tools.parent/'nxnative-win/nx_extract.exe'
 def extract(item):
  title,path=item;idx=title-0x0100B04011742000-0x1000;target=out/f'{idx}.img'
  if not 1<=idx<=2000:raise ValueError('DLC index out of range')
  result=subprocess.run([str(exe),str(a.keys),'--aoc',str(path),str(target),f'{title:016x}','--romfs-image'],capture_output=True,text=True)
  if result.returncode:raise RuntimeError(f'{path.name}: {result.stderr[-1000:]}')
  sys.path.insert(0,str(a.tools/'dm/tools'));import romfs
  image=romfs.Image(str(target))
  return dict(title_id=f'{title:016X}',index=idx,file=target.name,size=target.stat().st_size,sha256=hashlib.sha256(target.read_bytes()).hexdigest(),entries=image.count,source=path.name)
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
  records=list(pool.map(extract,sorted(ids.items())))
 (work/'dlc-manifest.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
 dest=a.tools.parents[1]/'Output_IPA/MonsterHunterRise-16.0.2-DLC-252.zip'
 with ZipFile(dest,'w',ZIP_DEFLATED) as z:
  for record in records:z.write(out/record['file'],'aoc/'+record['file'])
  z.write(work/'dlc-manifest.json','dlc-manifest.json')
 print(f'Prepared {len(records)} unique DLC images: {dest}',flush=True)

if __name__=='__main__':main()
