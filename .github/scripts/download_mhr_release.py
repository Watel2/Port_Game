"""Download/reassemble a private MHR IPA, then validate it against local data."""
import argparse,concurrent.futures,hashlib,json,os,plistlib,struct,subprocess,time
from pathlib import Path
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError
from urllib.parse import urlsplit
from zipfile import ZipFile

class StopRedirect(HTTPRedirectHandler):
 def redirect_request(self,req,fp,code,msg,headers,newurl):return None

def main():
 p=argparse.ArgumentParser();p.add_argument('tag');a=p.parse_args()
 repo=Path(__file__).resolve().parents[2];dest=repo/'Output_IPA/MonsterHunterRise-16.0.2/IPA';dest.mkdir(parents=True,exist_ok=True)
 api='repos/Watel2/Port_Game-build-private'
 release=json.loads(subprocess.check_output(['gh','api',f'{api}/releases/tags/{a.tag}']))
 name='MonsterHunterRise-16.0.2-money-menu-unsigned.ipa';output=dest/name
 sums=next(x for x in release['assets'] if x['name']=='SHA256SUMS.txt')
 token=subprocess.check_output(['gh','auth','token'],text=True).strip()
 def location(asset):
  req=Request(f"https://api.github.com/{api}/releases/assets/{asset['id']}?download_nonce={time.time_ns()}")
  req.add_unredirected_header('Authorization','Bearer '+token);req.add_header('Accept','application/octet-stream')
  try:build_opener(StopRedirect).open(req,timeout=30).close()
  except HTTPError as e:
   url=e.headers.get('Location')
   if e.code==302 and url and urlsplit(url).scheme=='https':return url
   raise RuntimeError(f'Private release download returned HTTP {e.code}') from None
  raise RuntimeError('GitHub did not return an asset download URL')
 def chunk(url,start,end):
  result=subprocess.run(['curl.exe','--silent','--fail','--retry','3','--max-time','90','--range',f'{start}-{end}','--write-out','%{http_code}',url],capture_output=True)
  if result.returncode or result.stdout[-3:]!=b'206' or len(result.stdout)-3!=end-start+1:raise RuntimeError(f'Download range failed: {start}-{end}')
  return result.stdout[:-3]
 # The small checksum asset does not need ranged transfer.
 result=subprocess.run(['curl.exe','--silent','--fail','--retry','3',location(sums)],capture_output=True,check=True)
 expected=next(ln.split()[0] for ln in result.stdout.decode().splitlines() if ln.split()[-1].lstrip('*')==name)
 if len(expected)!=64:raise ValueError('Invalid release checksum')
 assets=sorted([x for x in release['assets'] if x['name']==name or x['name'].startswith(name+'.part.')],key=lambda x:x['name'])
 if not assets:raise ValueError('Release has no IPA assets')
 if len(assets)>1:
  for i,x in enumerate(assets):
   assert x['name']==name+'.part.'+chr(97+i//26)+chr(97+i%26),'Missing or mixed IPA parts'
 total=sum(x['size'] for x in assets);partial=output.with_suffix('.ipa.download')
 if not output.exists():
  done=partial.stat().st_size if partial.exists() else 0
  if done>total:raise ValueError('Partial download is larger than the release')
  with partial.open('ab') as stream,concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
   base=0
   for asset in assets:
    size=asset['size'];offset=max(0,done-base)
    while offset<size:
     url=location(asset);ranges=[(i,min(i+8*2**20,size)-1) for i in range(offset,min(offset+96*2**20,size),8*2**20)]
     futures=[pool.submit(chunk,url,x,y) for x,y in ranges]
     for future in futures:stream.write(future.result())
     stream.flush();offset=ranges[-1][1]+1;done=base+offset
     print(f'Downloaded {done/2**20:.0f}/{total/2**20:.0f} MiB',flush=True)
    base+=size
  candidate=partial
 else:candidate=output
 with candidate.open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
 if actual!=expected:raise ValueError('IPA checksum does not match the release')
 sys_path=repo/'Workspace/nxnative/dm/tools'
 import sys;sys.path.insert(0,str(sys_path));import romfs_image
 app='Payload/DmIOS.app/'
 with ZipFile(candidate) as z:
  names=z.namelist();info=plistlib.loads(z.read(app+'Info.plist'))
  assert info['CFBundleShortVersionString']=='16.0.2' and info.get('DTPlatformName')=='iphoneos'
  assert info.get('UIFileSharingEnabled') and app+'Assets.car' in names and info['CFBundleIcons']['CFBundlePrimaryIcon']
  with z.open(app+info['CFBundleExecutable']) as f:
   header=struct.unpack('<IiiIIIII',f.read(32));assert header[0]==0xfeedfacf and header[1]==0x100000c
  assert romfs_image.same_identity(z.read(app+'romfs.id').decode(),romfs_image.identity(dest.parent/'Documents/RomFS.img'))
  assert app+'romfs.img' not in names and not any(n.startswith(app+'romfs/') or n.startswith(app+'aoc/') for n in names)
  count=sum(n.startswith(app+'msl/') and n.endswith('_b.metallib') for n in names);assert count==63111,count
  obs=z.read(app+'dm/main.obs.tsv');assert b'0x5d34df4\t27\t' in obs and b'0x28681d8\t28\t' in obs
  assert b'[mhr-money]' in z.read(app+'DmIOS')
  assert z.testzip() is None
 if candidate!=output:candidate.rename(output)
 report=dict(file=name,bytes=output.stat().st_size,sha256=actual,bundle_id=info['CFBundleIdentifier'],minimum_os=info.get('MinimumOSVersion'),shader_count=count,release=release['html_url'],device_tested=False)
 (dest/'verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
 print(json.dumps(report,indent=2))

if __name__=='__main__':main()
