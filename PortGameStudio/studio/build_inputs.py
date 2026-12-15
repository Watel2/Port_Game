"""Automatic local input packaging and private upload for the generic workflow."""
import hashlib
import json
import re
import shutil
import tarfile
from dataclasses import asdict
from pathlib import Path

from . import core
from .profiles import Profile
from .versions import nxnative_studio_commit

WORKFLOW = 'build-studio-game.yml'
UPSTREAM = nxnative_studio_commit()
PART_SIZE = 1_500_000_000


def reusable_report(base, update, dlcs, title, ctx):
    parent = core.io_path(base['path']).parent / (title + '-work') / 'studio'
    wanted = {(r['path'], r['title_id'], r.get('package')) for r in [base] + ([update] if update else []) + dlcs}
    for file in sorted(parent.glob('*/report.json'), reverse=True):
        try:
            report = json.loads(file.read_text(encoding='utf-8'))
            if not report.get('complete') or report['title_id'] != title:
                continue
            rows = report['sources']
            if {(r['path'], r['title_id'], r.get('package')) for r in rows} != wanted:
                continue
            if any((s := core.io_path(r['path']).stat()).st_size != r['size'] or s.st_mtime_ns != r['mtime_ns'] for r in rows):
                continue
            image = core.io_path(report['output']) / 'Documents/RomFS.img'
            if core.image_identity(image) != report['romfs']['identity']:
                continue
            ctx.log('ใช้ชุด Data ที่เตรียมสำเร็จแล้ว: ' + report['output'])
            return report
        except (OSError, ValueError, KeyError):
            continue
    return None


def package_inputs(report, ctx, part_size=PART_SIZE, archive=True):
    if not report.get('complete'):
        raise ValueError('ต้องเตรียม Data ให้สมบูรณ์ก่อนสร้างอินพุต Build')
    title, version, package = report['title_id'], report['version'], report['package']
    if not re.fullmatch(r'01[0-9A-F]{14}', title) or not re.fullmatch(r'[A-Za-z0-9._-]{1,39}', version) or not isinstance(package, int) or package < 0:
        raise ValueError('Title ID / เวอร์ชัน / package ไม่ถูกต้อง')
    out = core.io_path(report['output'])
    image = out / 'Documents/RomFS.img'
    if core.image_identity(image) != report['romfs']['identity'] or core.sha_file(image, ctx) != report['romfs']['sha256']:
        raise ValueError('RomFS เปลี่ยนหลังเตรียมข้อมูล กรุณาเตรียมใหม่')
    prefix = f'extract/v{package}/'
    sources = {prefix + 'RomFS.img': image}
    for name in ('control.nacp', 'icon.jpg'):
        sources[prefix + name] = out / 'extract' / name
    exefs = out / 'extract/ExeFS'
    for item in exefs.iterdir():
        if re.fullmatch(r'(main|rtld|sdk|subsdk\d+|main\.npdm)', item.name) and item.is_file() and not item.is_symlink():
            sources[prefix + 'ExeFS/' + item.name] = item
    if prefix + 'ExeFS/main' not in sources or prefix + 'ExeFS/main.npdm' not in sources:
        raise ValueError('ไม่มี main / main.npdm สำหรับสร้างตัวรัน')
    files = []
    for name, source in sorted(sources.items()):
        ctx.check()
        if source.is_symlink() or not source.is_file():
            raise ValueError('อินพุตไม่ครบหรือเป็น symbolic link: ' + source.name)
        digest = report['romfs']['sha256'] if source == image else core.sha_file(source, ctx)
        files.append(dict(name=name, bytes=source.stat().st_size, sha256=digest))
    manifest = dict(schema=1, title_id=title, version=version, package=package,
                    build_id=report['build_id'], nxnative_commit=UPSTREAM,
                    romfs=report['romfs']['identity'], files=files)
    seed = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()[:20]
    folder = out / ('build-inputs-' + seed)
    folder.mkdir(exist_ok=True)
    saved = folder / ('build-manifest.json' if archive else 'wsm-build-manifest.json')
    if not archive:
        saved.write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        return folder, manifest
    if saved.is_file():
        try:
            previous = json.loads(saved.read_text())
            parts = previous['parts']
            valid = (all(previous.get(k) == v for k, v in manifest.items()) and bool(parts)
                     and all(r['name'] == f'input.part.{i:03d}' and 0 < r['bytes'] <= PART_SIZE
                             and re.fullmatch('[0-9a-f]{64}', r['sha256']) for i, r in enumerate(parts)))
            if valid and all((folder/r['name']).is_file() and (folder/r['name']).stat().st_size == r['bytes']
                             and core.sha_file(folder/r['name'],ctx) == r['sha256'] for r in parts):
                return folder, previous
        except (OSError, ValueError, KeyError, TypeError):
            ctx.log('ชุดอินพุตเดิมไม่สมบูรณ์ กำลังจัดชุดใหม่จาก Data ที่ตรวจแล้ว')
    total = sum(r['bytes'] for r in files)
    if shutil.disk_usage(folder).free < total + (512 << 20):
        raise ValueError('พื้นที่สำหรับชุดอัปโหลดไม่พอ ต้องการอย่างน้อย ' + core.size_text(total + (512 << 20)))
    ctx.log('จัดชุดอินพุต ' + core.size_text(total) + ' • ไม่รวม keys, NSP/XCI ต้นฉบับ, เซฟ, Mods หรือ DLC')

    class Parts:
        def __init__(self):
            self.file = None
            self.rows = []
            self.size = self.done = 0
            self.last = -1

        def finish(self):
            if self.file:
                self.file.close()
                self.rows.append(dict(name=self.name, bytes=self.size, sha256=self.hash.hexdigest()))
                self.file = None

        def write(self, data):
            ctx.check()
            length = len(data)
            view = memoryview(data)
            while view:
                if self.file is None:
                    self.name = f'input.part.{len(self.rows):03d}'
                    self.file = (folder / self.name).open('wb')
                    self.hash, self.size = hashlib.sha256(), 0
                n = min(len(view), part_size - self.size)
                self.file.write(view[:n]); self.hash.update(view[:n])
                self.size += n; self.done += n; view = view[n:]
                if self.size == part_size:
                    self.finish()
            percent = min(99, int(self.done / max(total, 1) * 100))
            if percent != self.last:
                self.last = percent
                ctx.progress(percent, 'จัดชุดอินพุต Build • ' + core.size_text(self.done))
            return length

    writer = Parts()
    try:
        with tarfile.open(fileobj=writer, mode='w|', format=tarfile.PAX_FORMAT) as archive:
            for name, source in sorted(sources.items()):
                ctx.check()
                info = tarfile.TarInfo(name)
                info.size = source.stat().st_size
                info.mode = 0o644
                with source.open('rb') as stream:
                    archive.addfile(info, stream)
        writer.finish()
    finally:
        if writer.file:
            writer.file.close()
    manifest['parts'] = writer.rows
    saved.write_bytes((json.dumps(manifest, sort_keys=True, indent=2) + '\n').encode('ascii'))
    return folder, manifest


def upload_inputs(repo, storage, folder, manifest, name, ctx):
    core.github_status(repo, storage, ctx)
    workflow = core.gh_json(f'repos/{repo}/actions/workflows/{WORKFLOW}', ctx)
    if workflow.get('state') != 'active':
        raise ValueError('Workflow กลางยังไม่พร้อมบน Repository ที่ตั้งค่าไว้')
    file = folder / 'build-manifest.json'
    digest = core.sha_file(file, ctx)
    tag = f'studio-inputs-{manifest["title_id"].lower()}-v{manifest["package"]}-{digest[:16]}'
    try:
        remote = json.loads(core.command([core.gh_path(), 'release', 'view', tag, '-R', storage, '--json', 'assets,isDraft'], core.Context(cancel=ctx.cancel)))
    except RuntimeError:
        core.command([core.gh_path(), 'release', 'create', tag, '-R', storage, '--title', name[:120],
                      '--notes', 'Private extracted build inputs. No keys, original packages or saves.', '--draft'], ctx)
        remote = {'assets': []}
    assets = {a['name']: a for a in remote['assets']}
    records = manifest['parts'] + [dict(name=file.name, bytes=file.stat().st_size, sha256=digest)]
    for index, row in enumerate(records):
        ctx.check()
        asset = assets.get(row['name'])
        label = 'sha256=' + row['sha256']
        if not asset or asset.get('size') != row['bytes'] or asset.get('label') != label:
            ctx.progress(index / len(records) * 100, f'อัปโหลดอินพุตส่วนตัว {index+1}/{len(records)} • {row["name"]}')
            core.command([core.gh_path(), 'release', 'upload', tag, str(folder / row['name']) + '#' + label,
                          '-R', storage, '--clobber'], ctx, timeout=6 * 3600)
    core.command([core.gh_path(), 'release', 'edit', tag, '-R', storage, '--draft=false'], ctx)
    profile = Profile(manifest['title_id'], name, name, manifest['version'], manifest['package'], WORKFLOW,
                      f'Studio-{manifest["title_id"]}-{manifest["version"]}-unsigned.ipa', name, '#537fc1', 'PG',
                      inputs=dict(input_tag=tag, manifest_sha=digest, input_repo=storage), release_prefix='studio',
                      input_tag=tag, input_asset='build-manifest.json', build_id=manifest['build_id'],
                      note='อินพุตจาก Data ของโครงการนี้ • วิเคราะห์โปรไฟล์และคอมไพล์บน macOS เมื่อกด Build')
    (folder / 'profile.json').write_text(json.dumps(asdict(profile), ensure_ascii=False, indent=2), encoding='utf-8')
    return asdict(profile)


def prepare_automatic(root, keys, title, base, update, dlcs, repo, storage, name, ctx):
    report = reusable_report(base, update, dlcs, title, ctx) or core.prepare_data(root, keys, title, base, update, dlcs, ctx)
    ctx.log('Data พร้อมแล้ว; กำลังสร้างและส่งอินพุต Build อัตโนมัติ')
    folder, manifest = package_inputs(report, ctx)
    profile = upload_inputs(repo, storage, folder, manifest, name, ctx)
    result = dict(report, dynamic_profile=profile)
    (core.io_path(report['output']) / 'automatic-build.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    ctx.progress(100, 'Data และอินพุตพร้อมแล้ว • กด Build IPA ได้')
    return result
