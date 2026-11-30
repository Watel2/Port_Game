"""Package extracted MHR executable/shaders and identity; excludes full RomFS/DLC."""
import hashlib,json,shutil,sys
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
repo=Path(__file__).resolve().parents[2]
tools=repo/'Workspace/nxnative';work=repo/'Game/MONSTER HUNTER RISE/0100B04011742000-work'
sys.path.insert(0,str(tools/'dm/tools'));import romfs_image
profile=tools/'dm/games/0100B04011742000'
identity=romfs_image.identity(work/'extract/RomFS.img','0100B04011742000','16.0.2','v2228224')
(work/'romfs.id').write_text(identity+'\n',encoding='ascii')
files={}
for f in (work/'extract/ExeFS').iterdir():
 if f.is_file():files['exefs/'+f.name]=f
files['icon.jpg']=work/'extract/icon.jpg';files['romfs.id']=work/'romfs.id'
for f in profile.iterdir():
 if f.is_file() and f.suffix in ('.tsv','.py'):files['profile/'+f.name]=f
for f in (work/'tables').glob('*.tsv'):files['profile/'+f.name]=f
for f in (work/'shader-package').glob('*.bin'):files['shader-package/'+f.name]=f
manifest=dict(title_id='0100B04011742000',version='16.0.2',package='v2228224',nxnative_commit='2f959ede5f1e08f10fe214e2e61933a051bdd515',shader_count=63111)
output=work/'MonsterHunterRise-16.0.2-build-inputs.zip'
with ZipFile(output,'w',ZIP_DEFLATED,compresslevel=3) as z:
 for name,f in sorted(files.items()):z.write(f,name)
 z.writestr('build-inputs.json',json.dumps(manifest))
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
report=dict(input_sha256=sha(output),control_sha256=sha(work/'extract/control.nacp'),romfs_identity=identity,archive_bytes=output.stat().st_size)
(work/'package-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report,indent=2))
