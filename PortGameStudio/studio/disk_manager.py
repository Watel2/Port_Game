"""Safe workspace storage audit and bounded cleanup for Port Game Studio."""
import json
import os
import re
import shutil
from pathlib import Path

from . import core

PROTECTED_TOP = {'game', '.git', 'source', 'local_assets', 'prodkeys.-v22.5.0'}
SECTION_NAMES = ('Workspace', 'Game', 'Output_IPA', 'Output_APK', 'Tools', 'Releases')


def _is_link(path):
    p = Path(path)
    return p.is_symlink() or (hasattr(p, 'is_junction') and p.is_junction())


def _dir_size(path, ctx=None):
    total = 0
    root = core.io_path(path)
    for parent, dirs, files in os.walk(root, followlinks=False):
        if ctx:
            ctx.check()
        dirs[:] = [d for d in dirs if not _is_link(Path(parent) / d)]
        for name in files:
            p = Path(parent) / name
            if not _is_link(p):
                try:
                    total += p.stat().st_size
                except OSError:
                    pass
    return total


def _entry_size(path, ctx=None):
    p = Path(path)
    if _is_link(p):
        return 0
    if p.is_dir():
        return _dir_size(p, ctx)
    try:
        return core.io_path(p).stat().st_size
    except OSError:
        return 0


def _version_key(name):
    nums = [int(n) for n in re.findall(r'\d+', name)]
    return (1 if nums else 0, nums, name.lower())


def _collect_old_dist(app_dir, zip_prefix, candidates, ctx=None):
    if not app_dir.is_dir():
        return
    dists = sorted(
        [p for p in app_dir.iterdir() if p.is_dir() and not _is_link(p) and (p.name == 'dist' or p.name.startswith('dist-'))],
        key=lambda p: _version_key(p.name),
    )
    for old_dir in dists[:-1]:
        candidates.append(dict(
            category='old_dist',
            path=str(old_dir.resolve()),
            name=f'{app_dir.name}/{old_dir.name}',
            bytes=_entry_size(old_dir, ctx),
            reclaimable=True,
            reason='โฟลเดอร์ build เก่าของแอป Desktop (เก็บเวอร์ชันล่าสุดไว้แล้ว)',
        ))

    zips = sorted(
        [p for p in app_dir.iterdir() if p.is_file() and not _is_link(p) and p.name.startswith(zip_prefix) and p.name.endswith('.zip')],
        key=lambda p: _version_key(p.name),
    )
    for old_zip in zips[:-1]:
        candidates.append(dict(
            category='old_dist',
            path=str(old_zip.resolve()),
            name=f'{app_dir.name}/{old_zip.name}',
            bytes=_entry_size(old_zip, ctx),
            reclaimable=True,
            reason='ไฟล์แพ็กเกจ ZIP เก่าของแอป Desktop (เก็บเวอร์ชันล่าสุดไว้แล้ว)',
        ))
        sha = app_dir / (old_zip.name + '.sha256')
        if sha.is_file() and not _is_link(sha):
            candidates.append(dict(
                category='old_dist',
                path=str(sha.resolve()),
                name=f'{app_dir.name}/{sha.name}',
                bytes=_entry_size(sha, ctx),
                reclaimable=True,
                reason='ไฟล์ SHA-256 ของ ZIP เวอร์ชันเก่า',
            ))


def _is_android_debug_file(name):
    lower = name.lower()
    if lower.endswith('.jsonl') or lower.endswith('-check.json') or lower.endswith('-stderr.txt'):
        return True
    if lower.startswith('preview') and lower.endswith('.png'):
        return True
    if lower.startswith('frozen-') and lower.endswith('.png'):
        return True
    if lower in {'prepared-preview.png', 'final-preview.png', 'peanuts-ui-preview.png',
                 'build-log.txt', 'gundam-result.json', 'tool-download-plan.json'}:
        return True
    if re.fullmatch(r'(?:tests|verification)-.+\.txt', lower):
        return True
    return False


def _collect_android_debug(app_dir, candidates, ctx=None):
    if not app_dir.is_dir():
        return
    for item in sorted(app_dir.iterdir()):
        if item.is_file() and not _is_link(item) and _is_android_debug_file(item.name):
            candidates.append(dict(
                category='debug_artifacts',
                path=str(item.resolve()),
                name=f'{app_dir.name}/{item.name}',
                bytes=_entry_size(item, ctx),
                reclaimable=True,
                reason='ไฟล์ log / preview / ผลตรวจชั่วคราวจากการทดสอบ AndroidPortStudio',
            ))


def _collect_workspace_smoke(workspace_dir, candidates, ctx=None):
    if not workspace_dir.is_dir():
        return
    for item in sorted(workspace_dir.iterdir()):
        if _is_link(item):
            continue
        name = item.name
        is_smoke_dir = item.is_dir() and (
            name.lower().endswith('-smoke') or name in {'PortGameStudio-Build', 'AndroidPortStudio-Build'}
        )
        is_audit_file = item.is_file() and re.fullmatch(r'ssd-audit-[A-Za-z0-9]+\.json', name)
        if is_smoke_dir or is_audit_file:
            candidates.append(dict(
                category='workspace_smoke',
                path=str(item.resolve()),
                name=f'Workspace/{name}',
                bytes=_entry_size(item, ctx),
                reclaimable=True,
                reason='ไฟล์ชั่วคราวจากการทดสอบ smoke / PyInstaller build / audit',
            ))


def _delivered_nx2apple_works(output_ipa_dir):
    delivered = set()
    if not output_ipa_dir.is_dir():
        return delivered
    for receipt in output_ipa_dir.glob('*/delivery-receipt.json'):
        try:
            data = json.loads(receipt.read_text(encoding='utf-8'))
            if data.get('backend') == 'nx2apple' and data.get('status') == 'delivered' and data.get('work'):
                delivered.add(str(Path(data['work']).resolve()))
        except (OSError, ValueError, TypeError):
            continue
    return delivered


def _collect_nx2apple_jobs(root, candidates, ctx=None):
    jobs_dir = root / 'Workspace/NX2Apple'
    if not jobs_dir.is_dir():
        return
    delivered = _delivered_nx2apple_works(root / 'Output_IPA')
    for job in sorted(jobs_dir.iterdir()):
        if not job.is_dir() or _is_link(job):
            continue
        if not (job / 'studio-job.json').is_file():
            continue
        resolved = str(job.resolve())
        size = _entry_size(job, ctx)
        if resolved in delivered:
            candidates.append(dict(
                category='nx2apple_delivered',
                path=resolved,
                name=f'Workspace/NX2Apple/{job.name}',
                bytes=size,
                reclaimable=True,
                reason='งาน NX2Apple ที่ส่งออกและตรวจรับแล้ว',
            ))
        else:
            candidates.append(dict(
                category='nx2apple_unverified',
                path=resolved,
                name=f'Workspace/NX2Apple/{job.name}',
                bytes=size,
                reclaimable=False,
                reason='งาน NX2Apple ที่ยังไม่พบใบรับรองการส่งมอบ (เก็บไว้เพื่อความปลอดภัย)',
            ))


def scan_workspace(root, ctx=None):
    """Audit disk usage and list reclaimable build/debug artifacts without modifying disk."""
    root = Path(root).resolve()
    usage = shutil.disk_usage(root)
    drive = dict(total_bytes=usage.total, used_bytes=usage.used, free_bytes=usage.free)
    sections = []
    for name in SECTION_NAMES:
        folder = root / name
        if folder.is_dir() and not _is_link(folder):
            sections.append(dict(name=name, bytes=_dir_size(folder, ctx)))
    candidates = []
    _collect_old_dist(root / 'PortGameStudio', 'PortGameStudio-', candidates, ctx)
    _collect_old_dist(root / 'AndroidPortStudio', 'AndroidPortStudio-', candidates, ctx)
    _collect_android_debug(root / 'AndroidPortStudio', candidates, ctx)
    _collect_workspace_smoke(root / 'Workspace', candidates, ctx)
    _collect_nx2apple_jobs(root, candidates, ctx)
    reclaimable_bytes = sum(c['bytes'] for c in candidates if c['reclaimable'])
    return dict(
        root=str(root),
        drive=drive,
        sections=sections,
        candidates=candidates,
        reclaimable_bytes=reclaimable_bytes,
    )


def reclaim_candidates(root, paths, ctx=None, dry_run=False):
    """Delete only explicitly whitelisted reclaimable paths inside root."""
    root = Path(root).resolve()
    report = scan_workspace(root, ctx)
    whitelist = {str(Path(c['path']).resolve()): c for c in report['candidates'] if c['reclaimable']}
    matched = []
    seen = set()
    for raw in paths:
        target = Path(raw).resolve()
        key = str(target)
        if key in seen:
            continue
        seen.add(key)
        if not target.is_relative_to(root) or target == root or _is_link(target):
            raise ValueError('Refusing to remove non-reclaimable or protected path: ' + str(raw))
        rel = target.relative_to(root)
        if rel.parts and rel.parts[0].lower() in PROTECTED_TOP:
            raise ValueError('Refusing to remove protected directory: ' + str(raw))
        if target.name.lower().endswith('.keys') or target.name.lower() == 'prod.keys':
            raise ValueError('Refusing to remove key file: ' + str(raw))
        if key not in whitelist:
            raise ValueError('Refusing to remove non-reclaimable or protected path: ' + str(raw))
        matched.append(whitelist[key])

    total = sum(item['bytes'] for item in matched)
    if dry_run:
        return dict(dry_run=True, freed_bytes=total, items=matched)

    removed = []
    freed = 0
    for item in matched:
        if ctx:
            ctx.check()
        target = Path(item['path'])
        if target.is_dir():
            if any(_is_link(p) for p in target.rglob('*') if p.is_dir()):
                raise ValueError('Unexpected linked directory inside cleanup target: ' + str(target))
            shutil.rmtree(target)
        elif target.is_file():
            target.unlink()
        removed.append(item['path'])
        freed += item['bytes']
        if ctx:
            ctx.log(f"ล้างแล้ว: {item['name']} ({core.size_text(item['bytes'])})")
    return dict(dry_run=False, freed_bytes=freed, removed=removed)
