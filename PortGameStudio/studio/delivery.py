"""Deliver a verified IPA together with its exact RomFS and selected DLC."""
import hashlib
import json
import re
import shutil
import uuid
from pathlib import Path

from . import core
from .profiles import download_filename


def destination(parent, profile, run_id):
    folder = Path(parent) / download_filename(profile).removesuffix('-unsigned.ipa')
    manifest = folder / 'package-manifest.json'
    if manifest.is_file():
        old = json.loads(manifest.read_text(encoding='utf-8'))
        if old.get('title_id') != profile.id:
            folder = folder.with_name(folder.name + '-' + profile.id)
            alias = folder/'package-manifest.json'
            old = json.loads(alias.read_text(encoding='utf-8')) if alias.is_file() else {}
        if old and old.get('run_id') != run_id:
            folder = folder / ('Build-' + str(run_id))
    return folder


def candidates(profile, project_folder, *saved):
    found = [r for r in saved if isinstance(r, dict)]
    if project_folder:
        work = core.io_path(project_folder)
        for file in sorted(work.glob(f'**/{profile.id}-work/studio/*/report.json'), reverse=True):
            try:
                found.append(json.loads(file.read_text(encoding='utf-8')))
            except (OSError, ValueError):
                continue
    return [r for r in found if r.get('complete') and r.get('title_id') == profile.id
            and r.get('version') == profile.version and r.get('package') == profile.package
            and (not profile.build_id or r.get('build_id') == profile.build_id)]


def copy_checked(source, target, expected, ctx):
    if not re.fullmatch('[0-9a-fA-F]{64}', expected or ''):
        raise ValueError('ข้อมูลไม่มี SHA-256 ที่ตรวจสอบได้: ' + str(source))
    source, target = core.io_path(source), core.io_path(target)
    total, done, last = source.stat().st_size, 0, -1
    digest = hashlib.sha256()
    with source.open('rb') as src, target.open('xb') as dst:
        while block := src.read(8 << 20):
            ctx.check()
            digest.update(block); dst.write(block); done += len(block)
            percent = int(done / max(total, 1) * 100)
            if percent != last:
                last = percent
                ctx.progress(percent, 'จัดชุดเกม • ' + target.name + ' • ' + core.size_text(done))
    if digest.hexdigest() != expected.lower():
        raise ValueError('ข้อมูลเปลี่ยนหรือคัดลอกไม่ครบ: ' + str(source))


def assemble(profile, run_id, report, prepared, folder, ctx):
    folder = Path(folder)
    identity = report.get('romfs_identity')
    valid = [r for r in prepared if r.get('complete') and r.get('title_id') == profile.id
             and r.get('version') == profile.version and r.get('package') == profile.package
             and (not profile.build_id or r.get('build_id') == profile.build_id)
             and r.get('romfs', {}).get('identity') == identity
             and (core.io_path(r['output'])/'Documents/RomFS.img').is_file()]
    old_manifest = folder/'package-manifest.json'
    if old_manifest.is_file():
        old = json.loads(old_manifest.read_text(encoding='utf-8'))
        if (old.get('status') == 'complete' and old.get('title_id') == profile.id
                and old.get('version') == profile.version and old.get('package') == profile.package
                and old.get('romfs_identity') == identity):
            old_rows = old.get('data_files',[])
            romfs = next((r for r in old_rows if r['file']=='Documents/RomFS.img'),None)
            if romfs:
                valid.append(dict(output=str(folder),romfs=dict(identity=identity,sha256=romfs['sha256']),
                                  build_id=old.get('build_id'),dlc=[dict(file=Path(r['file']).name,sha256=r['sha256'])
                                  for r in old_rows if re.fullmatch(r'Documents/aoc/[1-9]\d*\.img',r['file'])]))
    if not identity or not valid:
        # The IPA remains usable, but never label a missing/mismatched pair complete.
        marker = dict(status='data_missing', title_id=profile.id, version=profile.version,
                      run_id=run_id, ipa=report['file'], reason='ไม่พบ Data ที่ยืนยันว่าตรงกับ IPA นี้ กรุณาเตรียม Data ให้ตรงรุ่นก่อน')
        (folder/'package-manifest.json').write_text(json.dumps(marker,ensure_ascii=False,indent=2),encoding='utf-8')
        result = dict(report,bundle_ready=False,bundle_status=marker['reason'])
        (folder/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        return result
    data = valid[0]
    source = core.io_path(data['output'])/'Documents'
    image = source/'RomFS.img'
    if core.image_identity(image) != identity:
        raise ValueError('RomFS ต้นทางเปลี่ยนหลังเตรียม ไม่สามารถจับคู่กับ IPA นี้ได้')
    rows = [dict(file='Documents/RomFS.img',source=image,sha256=data['romfs']['sha256'])]
    seen = set()
    for dlc in data.get('dlc', []):
        name = dlc['file']
        if not re.fullmatch(r'[1-9]\d*\.img', name) or name in seen:
            raise ValueError('ชื่อหรือรายการ DLC ไม่ถูกต้อง')
        seen.add(name)
        rows.append(dict(file='Documents/aoc/'+name,source=source/'aoc'/name,sha256=dlc['sha256']))
    docs = folder/'Documents'
    if docs.exists():
        existing = {p.name for p in (docs/'aoc').iterdir()} if (docs/'aoc').is_dir() else set()
        if existing != seen:
            raise ValueError('DLC ในโฟลเดอร์ปลายทางเป็นคนละชุด กรุณาเลือกโฟลเดอร์ส่งออกใหม่')
        for row in rows:
            target = folder/row['file']
            if not target.is_file() or core.sha_file(target,ctx) != row['sha256']:
                raise ValueError('Data ปลายทางไม่ตรงกับชุดนี้ กรุณาเลือกโฟลเดอร์ส่งออกใหม่')
    else:
        required = sum(core.io_path(r['source']).stat().st_size for r in rows)
        if shutil.disk_usage(folder).free < required + (16 << 20):
            raise ValueError('ดาวน์โหลด IPA แล้ว แต่พื้นที่สำหรับรวม RomFS/DLC ไม่พอ: ' + core.size_text(required))
        stage = folder/('.Documents-stage-'+uuid.uuid4().hex[:12])
        stage.mkdir(); (stage/'aoc').mkdir()
        try:
            for row in rows:
                copy_checked(row['source'],stage/Path(row['file']).relative_to('Documents'),row['sha256'],ctx)
            ctx.check()
            stage.rename(docs)
        finally:
            if stage.exists():
                assert stage.resolve().parent == folder.resolve() and stage.name.startswith('.Documents-stage-')
                shutil.rmtree(stage)
    records = [dict(file=r['file'],sha256=r['sha256'],bytes=(folder/r['file']).stat().st_size) for r in rows]
    manifest = dict(status='complete', game=profile.name,title_id=profile.id,version=profile.version,
                    package=profile.package,build_id=data.get('build_id'),run_id=run_id,
                    ipa=dict(file=report['file'],sha256=report['sha256'],bytes=report['bytes']),
                    romfs_identity=identity,dlc_count=len(seen),data_files=records)
    (folder/'SHA256SUMS.txt').write_bytes((''.join(r['sha256']+'  '+r['file']+'\n' for r in [manifest['ipa']]+records)).encode('utf-8'))
    (folder/'README-TH.txt').write_text(
        profile.name+' '+profile.version+'\n\nIPA, RomFS และ DLC ชุดเดียวกัน ตรวจ SHA-256 และ RomFS identity แล้ว\n'
        +'Title ID: '+profile.id+'\nBuild Run: '+str(run_id)+'\nDLC: '+str(len(seen))+' รายการ\n\n'
        +'เซ็นและติดตั้ง IPA จากโฟลเดอร์นี้ แล้ววาง RomFS.img และ aoc จาก Documents ที่ราก Documents ของแอป\n'
        +'อย่าวาง Documents ซ้อนอีกชั้น สำรองเซฟก่อนเปลี่ยนชุด\n'
        +'ผลนี้ยืนยันการจับคู่ไฟล์ ยังไม่ยืนยันการเล่นบนอุปกรณ์จริง\n',encoding='utf-8')
    (folder/'package-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    result = dict(report,bundle_ready=True,bundle_status='IPA + RomFS + DLC ตรวจตรงกันแล้ว',prepared_data_matched=True)
    (folder/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return result


def deliver(repo, storage, profile, run_id, folder, prepared, previous, ctx):
    folder = Path(folder); folder.mkdir(parents=True,exist_ok=True)
    local = []
    for parent in [folder]+[Path(p) for p in previous if p]:
        for name in (download_filename(profile),profile.filename):
            path = parent/name
            if path.is_file() and (parent/'verification.json').is_file():
                saved = json.loads((parent/'verification.json').read_text(encoding='utf-8-sig'))
                release = saved.get('release','').rstrip('/')
                run_url = saved.get('run_url','').rstrip('/')
                bound = bool(profile.release_prefix and re.search(
                    r'/tag/'+re.escape(profile.release_prefix)+'-'+str(int(run_id))+r'-\d+$',release))
                if bound or run_url.endswith('/actions/runs/'+str(int(run_id))):
                    local.append(path)
    if local:
        old = local[0]
        report = core.rename_existing_download(old,profile,ctx)
        old = Path(report['ipa'])
        target = folder/download_filename(profile)
        if old.resolve() != target.resolve():
            if target.exists():
                raise ValueError('มี IPA ในชุดปลายทางแล้ว กรุณาเลือกโฟลเดอร์อื่น')
            temp = folder/(target.name+'.copying')
            try:
                copy_checked(old,temp,report['sha256'],ctx)
                temp.rename(target)
            finally:
                if temp.exists():
                    temp.unlink()
            report = core.finish_download(target,profile,folder,report,ctx)
    else:
        report = core.download_run(repo,storage,profile,run_id,folder,ctx)
    return assemble(profile,run_id,report,prepared,folder,ctx)
