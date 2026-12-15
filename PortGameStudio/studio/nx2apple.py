"""Windows-local NX2Apple backend with bounded staging and verified delivery."""
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from . import core
from .profiles import Profile, download_filename

GIB = 1024 ** 3
APPLE_DOWNLOAD = 'https://developer.apple.com/download/all/?q=metal%20developer%20tools'


def paths(root):
    root = Path(root).resolve()
    base = root / 'Tools/NX2Apple'
    worker = Path(__file__).with_name('nx2apple_worker.py')
    if not worker.is_file():
        worker = Path(sys.executable).parent / 'Source/studio/nx2apple_worker.py'
    return dict(root=root, source=base / 'source', engine=base / 'source/engine',
                python=base / 'environment/Scripts/python.exe', worker=worker,
                jobs=root / 'Workspace/NX2Apple', state=base / 'state')


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(path)


def invoke(root, action, ctx, request=None):
    p = paths(root)
    for key in ('python', 'worker'):
        if not p[key].is_file():
            raise RuntimeError('ยังไม่ได้ติดตั้ง NX2Apple: ' + str(p[key]))
    if not action.startswith('native-') and not (p['engine'] / 'scripts/build_ipa_from_nsp.py').is_file():
        raise RuntimeError('ยังไม่ได้เตรียม NX2Apple engine ให้เรียบร้อย')
    token = uuid.uuid4().hex[:12]
    result = p['state'] / (token + '-result.json')
    args = [str(p['python']), '-u', str(p['worker']), action, '--root', str(p['root']), '--result', str(result)]
    if request is not None:
        req = p['state'] / (token + '-request.json')
        save(req, request)
        args += ['--request', str(req)]
    ctx.check()
    env = dict(os.environ, PYTHONUNBUFFERED='1', PYTHONIOENCODING='utf-8')
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, env=env, creationflags=core.CREATE_FLAGS,
                            cwd=p['source'] / 'frontend-qt')
    messages = queue.Queue()
    def read():
        for line in iter(proc.stdout.readline, b''):
            messages.put(line.decode('utf-8', errors='replace').rstrip())
        messages.put(None)
    thread = threading.Thread(target=read, daemon=True)
    thread.start()
    tail = []
    started, next_disk_check = time.monotonic(), time.monotonic()
    try:
        while True:
            ctx.check()
            if time.monotonic() - started > (12 * 3600 if action == 'build' else 1800):
                raise TimeoutError('NX2Apple ใช้เวลาเกินกำหนด ดู log ก่อนเริ่มซ้ำ')
            if time.monotonic() >= next_disk_check:
                if shutil.disk_usage(p['root']).free < 4 * GIB:
                    raise RuntimeError('หยุด NX2Apple เพราะพื้นที่ว่างเหลือน้อยกว่า 4 GB เก็บงานไว้แล้ว')
                next_disk_check = time.monotonic() + 10
            try:
                line = messages.get(timeout=.2)
            except queue.Empty:
                continue
            if line is None:
                break
            clean = core.redact(re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', line))
            tail.append(clean)
            tail = tail[-25:]
            ctx.log(clean)
            # The upstream emits JSON progress as well as plain stage messages.
            try:
                event = json.loads(clean)
                if event.get('ev') == 'progress':
                    fraction = event.get('frac')
                    ctx.progress(float(fraction) * 100 if fraction is not None else -1,
                                 'NX2Apple: ' + str(event.get('name', 'Build')))
            except (ValueError, TypeError, AttributeError):
                pass
        code = proc.wait(timeout=20)
        data = json.loads(result.read_text(encoding='utf-8')) if result.is_file() else {}
        if code or data.get('error'):
            raise RuntimeError(data.get('error') or '\n'.join(tail) or 'NX2Apple process failed')
        return data
    finally:
        if proc.poll() is None:
            # Stop the job's compiler descendants as well, without touching other builds.
            if os.name == 'nt':
                subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               creationflags=core.CREATE_FLAGS)
            else:
                proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
        proc.stdout.close()


def storage_plan(root, report=None):
    """Budget additional bytes, because prepared RomFS is linked, not extracted twice.

    This is a conservative admission estimate, not a measured peak guarantee.
    Large shader output can still exceed it and is checked again before delivery.
    """
    p = paths(root)
    p['jobs'].mkdir(parents=True, exist_ok=True)
    p['root'].joinpath('Output_IPA').mkdir(exist_ok=True)
    size = int((report or {}).get('romfs', {}).get('bytes', 0))
    source = core.io_path(report['output']) / 'Documents/RomFS.img' if report else None
    same_volume = source is not None and source.drive.lower() == core.io_path(p['jobs']).drive.lower()
    data_copy = 0 if same_volume else size
    # 12 GiB reserve plus shader/compiler scratch at least 12 GiB.
    working = max(12 * GIB, int(size * .4)) + data_copy
    free = shutil.disk_usage(p['jobs']).free
    need = working + 12 * GIB
    return dict(free_bytes=free, required_bytes=need, reserve_bytes=12 * GIB,
                prepared_data_bytes=size, reuse='hardlink' if same_volume else 'copy',
                ready=free >= need, work_root=str(p['jobs']), estimate=True)


def describe(check):
    disk = check['disk']
    missing = [r['name'] for r in check.get('probes', []) if r['required'] and r['state'] != 'ok']
    reasons = missing + ([check['error']] if check.get('error') else [])
    if not disk.get('ready', True):
        reasons.append('พื้นที่ไม่พอ')
    text = ('NX2Apple: พร้อมเริ่ม Build ทดลอง' if check['ready'] else
            'NX2Apple: ยังไม่พร้อม — ' + (', '.join(reasons) or 'ตรวจเครื่องมือก่อน'))
    return (text + '\nพื้นที่ว่าง ' + core.size_text(disk['free_bytes']) +
            ' • ต้องเผื่อประมาณ ' + core.size_text(disk['required_bytes']) +
            ' รวมพื้นที่สำรอง • Data: ' + disk['reuse'] +
            '\nผลตรวจเครื่องมือไม่ยืนยันว่าเกมเล่นได้บน iPhone')


def check(root, report, ctx, action='check', request=None):
    disk = storage_plan(root, report)
    try:
        result = invoke(root, action, ctx, request)
    except core.Cancelled:
        raise
    except Exception as error:
        result = dict(ready=False, error=str(error), probes=[])
    result.update(disk=disk, backend='nx2apple', checked_at=time.strftime('%Y-%m-%dT%H:%M:%S'))
    result['ready'] = bool(result.get('ready') and disk['ready'])
    journals = sorted(paths(root)['state'].glob('update-*/receipt.json'), key=lambda p: p.stat().st_mtime, reverse=True)
    for receipt in journals[:1]:
        journal = json.loads(receipt.read_text(encoding='utf-8'))
        if journal.get('status') == 'started' or (journal.get('status') == 'failed' and journal.get('rollback') != 'restored'):
            result['ready'] = False
            result['error'] = 'มีการอัปเดตที่ยังไม่สมบูรณ์ ต้องตรวจ ' + str(receipt)
    if report:
        source = core.io_path(report['output'])
        required = [source / 'Documents/RomFS.img', source / 'extract/ExeFS/main', source / 'extract/ExeFS/main.npdm']
        required += [source / 'Documents/aoc' / row['file'] for row in report.get('dlc', [])]
        missing = [core.display_path(p) for p in required if not p.is_file()]
        result['input_missing'] = missing
        if missing:
            result['ready'] = False
            result['error'] = 'ไม่พบอินพุตที่เตรียมไว้: ' + ', '.join(missing)
        else:
            try:
                if core.image_identity(source / 'Documents/RomFS.img') != report['romfs']['identity']:
                    raise ValueError('RomFS ไม่ตรงกับรายงานที่เตรียมไว้')
            except (OSError, ValueError) as error:
                result['ready'] = False
                result['error'] = str(error)
    save(paths(root)['state'] / 'preflight-latest.json', result)
    return result


def prepare(root, keys, title, base, update, dlcs, ctx):
    from .build_inputs import reusable_report
    report = reusable_report(base, update, dlcs, title, ctx) or core.prepare_data(root, keys, title, base, update, dlcs, ctx)
    return dict(report, backend='nx2apple')


def update(root, ctx, apply=False):
    if apply:
        with build_lock(root):
            result = invoke(root, 'update', ctx)
    else:
        result = invoke(root, 'updates', ctx)
    save(paths(root)['state'] / 'updates-latest.json', result)
    return result


def describe_update(result):
    if result.get('update_ok'):
        return ('อัปเดต NX2Apple แล้ว' if result['changed'] else 'NX2Apple ตรงกับ GitHub main แล้ว') + \
            ' • ' + result['after']['nx2apple'][:12] + ' • nxnative คู่กัน ' + result['after']['upstream'][:12]
    return ('มี NX2Apple รุ่นใหม่' if result['update_available'] else 'NX2Apple ตรงกับ GitHub main แล้ว') + \
        ' • ' + result['latest_nx2apple'][:12] + '\nใช้ nxnative ที่ NX2Apple กำหนด: ' + result['latest_official_pin'][:12] + \
        (' • nxnative main มีรุ่นต่างออกไป รอการจับคู่จาก NX2Apple' if result['upstream_differs_from_pin'] else '')


def update_native(root, ctx, apply=False):
    if apply:
        with build_lock(root):
            result = invoke(root, 'native-update', ctx)
    else:
        result = invoke(root, 'native-updates', ctx)
    save(Path(root) / 'Tools/NxNative/state/latest.json', result)
    return result


def describe_native_update(result):
    if result.get('update_ok'):
        return 'ซอร์ส nxnative พร้อม • ' + result['after'][:12]
    return ('มีซอร์ส nxnative รุ่นใหม่' if result['update_available'] else 'ซอร์ส nxnative ตรง main แล้ว') + ' • ' + result['latest'][:12]


def stage(root, report, ctx):
    p = paths(root)
    disk = storage_plan(root, report)
    if not disk['ready']:
        raise RuntimeError('พื้นที่สำหรับ NX2Apple ไม่พอ: ต้องเผื่อ ' + core.size_text(disk['required_bytes']))
    source = core.io_path(report['output'])
    image = source / 'Documents/RomFS.img'
    if core.image_identity(image) != report['romfs']['identity']:
        raise ValueError('RomFS ไม่ตรงกับรายงานที่เตรียมไว้')
    if core.sha_file(image, ctx) != report['romfs']['sha256']:
        raise ValueError('RomFS checksum ไม่ตรงกับรายงาน')
    work = p['jobs'] / (report['title_id'] + '-' + time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:8])
    work.mkdir(parents=True)
    save(work / 'studio-job.json', dict(schema=1, backend='nx2apple', status='staging',
                                       work=str(work.resolve()), prepared=report, disk=disk))
    version = work / 'extract' / ('v' + str(report['package']))
    version.mkdir(parents=True)
    shutil.copytree(source / 'extract/ExeFS', version / 'ExeFS')
    for name in ('control.nacp', 'icon.jpg'):
        if (source / 'extract' / name).is_file():
            shutil.copyfile(source / 'extract' / name, version / name)
    target = version / 'RomFS.img'
    if disk['reuse'] == 'hardlink':
        os.link(image, target)
    else:
        from .delivery import copy_checked
        copy_checked(image, target, report['romfs']['sha256'], ctx)
    for row in report.get('dlc', []):
        name = row['file']
        if not re.fullmatch(r'[1-9]\d*\.img', name):
            raise ValueError('Unsafe DLC filename')
        original = source / 'Documents/aoc' / name
        if core.sha_file(original, ctx) != row['sha256']:
            raise ValueError('DLC checksum mismatch: ' + name)
        dest = work / 'aoc' / name
        dest.parent.mkdir(exist_ok=True)
        shutil.copyfile(original, dest)
    save(work / 'studio-job.json', dict(schema=1, backend='nx2apple', status='staged',
                                       work=str(work.resolve()), prepared=report, disk=disk))
    ctx.log('NX2Apple existing-build input: ' + str(work))
    ctx.log('RomFS reuse: ' + disk['reuse'] + ', DLC: ' + str(len(report.get('dlc', []))))
    return work


def make_profile(report, name):
    return Profile(report['title_id'], name, name, report['version'], int(report['package']),
                   '', '', '', '#537fc1', 'NX', build_id=report['build_id'])


@contextmanager
def build_lock(root):
    folder = paths(root)['state']
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / 'build.lock').open('a+b') as handle:
        if not handle.tell():
            handle.write(b'0')
            handle.flush()
        handle.seek(0)
        if os.name == 'nt':
            import msvcrt
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as error:
                raise RuntimeError('มีงาน NX2Apple ใช้เครื่องมือชุดนี้อยู่แล้ว') from error
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == 'nt':
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


def resume_input(root, report, work, ctx):
    work = Path(work).resolve()
    if work.parent != paths(root)['jobs'].resolve() or work.is_symlink() or work.is_junction():
        raise ValueError('Resume workspace is outside managed NX2Apple jobs')
    marker = json.loads((work / 'studio-job.json').read_text(encoding='utf-8'))
    old = marker.get('prepared', {})
    if marker.get('backend') != 'nx2apple' or marker.get('work') != str(work) or any(
            old.get(k) != report.get(k) for k in ('title_id', 'version', 'package', 'build_id', 'romfs', 'dlc')):
        raise ValueError('Resume workspace does not match this prepared game')
    image = work / 'extract' / ('v' + str(report['package'])) / 'RomFS.img'
    if core.sha_file(image, ctx) != report['romfs']['sha256']:
        raise ValueError('Resume RomFS changed')
    ctx.log('NX2Apple: resuming verified existing inputs and shader cache: ' + str(work))
    return work


def build(root, report, name, ctx, resume_work=None, credit=None, credit_logo=None):
    with build_lock(root):
        return _build(root, report, name, ctx, resume_work, credit=credit, credit_logo=credit_logo)


def _build(root, report, name, ctx, resume_work=None, credit=None, credit_logo=None):
    checked = check(root, report, ctx)
    if not checked['ready']:
        raise RuntimeError(describe(checked))
    work = resume_input(root, report, resume_work, ctx) if resume_work else stage(root, report, ctx)
    profile = make_profile(report, name)
    slug = download_filename(profile).removesuffix('-unsigned.ipa')
    output = Path(root) / 'Output_IPA' / (slug + '-NX2Apple-' + work.name.rsplit('-', 1)[-1])
    output.mkdir(parents=True, exist_ok=True)
    if (output / 'delivery-receipt.json').is_file():
        raise RuntimeError('งานนี้มีผลลัพธ์ที่ส่งออกแล้ว ตรวจโฟลเดอร์ก่อน Build ซ้ำ: ' + str(output))
    ipa = output / (slug + '-NX2Apple-unsigned.ipa')
    bundle = 'org.nxnative.' + profile.id.lower() + '.nx2apple'
    args = [str(work), '--title-id', profile.id, '--expect-title-id', profile.id,
            '--package', 'v' + str(profile.package), '--platform', 'ios', '--romfs', 'separate',
            '--keep-extracted', '--app-name', name + ' NX2Apple', '--bundle-id', bundle,
            '--no-fetch-cheats', '--progress', 'json', '-o', str(ipa)]
    from .ios_credit import default_logo_path, normalize_credit
    credit_text = normalize_credit(credit)
    resolved_logo = Path(credit_logo) if credit_logo else (default_logo_path() if credit_logo is None else None)
    logo_str = str(resolved_logo) if resolved_logo and resolved_logo.is_file() else ''
    ctx.log('NX2Apple test has a separate Bundle ID: ' + bundle)
    ctx.progress(-1, 'NX2Apple: Build IPA บน Windows')
    invoke(root, 'build', ctx, dict(arguments=args, ipa=str(ipa), credit=credit_text, credit_logo=logo_str))
    verification = core.validate_ipa(ipa, profile, ctx, expected_romfs=report['romfs']['identity'],
                                   expected_bundle=bundle, allow_loose_icons=True)
    verification.update(backend='nx2apple', source_prepared=report['output'])
    # Keep the small diagnostic files before successful delivery reclaims the job.
    for folder in ('logs', 'profile'):
        source_diagnostics = work / folder
        if source_diagnostics.is_dir():
            for item in source_diagnostics.rglob('*'):
                if item.is_file() and not item.is_symlink() and item.suffix in {'.log', '.tsv', '.json'}:
                    ctx.check()
                    dest = output / 'BuildLogs' / folder / item.relative_to(source_diagnostics)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(item, dest)
    # Keep a second path to the verified Data without spending another 31 GB.
    docs = output / 'Documents'
    docs.mkdir(exist_ok=True)
    source = core.io_path(report['output']) / 'Documents'
    data_rows = [('RomFS.img', report['romfs']['sha256'])] + [
        ('aoc/' + row['file'], row['sha256']) for row in report.get('dlc', [])]
    for relative, digest in data_rows:
        src, dest = source / relative, docs / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            if core.sha_file(dest, ctx) != digest:
                raise ValueError('Existing export Data differs: ' + relative)
        elif core.io_path(src).drive.lower() == core.io_path(dest).drive.lower():
            os.link(src, dest)
        else:
            from .delivery import copy_checked
            if shutil.disk_usage(output).free < src.stat().st_size + 12 * GIB:
                raise RuntimeError('พื้นที่ส่งออก Data ไม่พอ เก็บ IPA และงานไว้แล้ว')
            copy_checked(src, dest, digest, ctx)
        if core.sha_file(dest, ctx) != digest:
            raise ValueError('Exported Data checksum mismatch')
    save(output / 'verification.json', verification)
    save(output / 'build-report.json', dict(preflight=checked, prepared=report,
                                           work=str(work), output=str(output), device_tested=False))
    (output / 'SHA256SUMS.txt').write_text(verification['sha256'] + '  ' + ipa.name + '\n' +
        ''.join(digest + '  Documents/' + relative + '\n' for relative, digest in data_rows), encoding='utf-8')
    (output / 'README-ติดตั้ง.txt').write_text(
        'NX2Apple Windows experimental build\nSign และติดตั้ง IPA แล้วเปิดแอปหนึ่งครั้งและปิด\n'
        'วาง RomFS.img และ aoc ใน Documents/games/' + profile.id + '/ ของแอป NX2Apple\n'
        'หาก Launcher ขอ Data ให้เลือกโฟลเดอร์ข้อมูลของเกมจาก Files\n'
        'Bundle ID แยกจากแอปเดิม เซฟจะไม่ย้ายตามโดยอัตโนมัติ\n'
        'ยังไม่ได้ยืนยันผลเล่นจริงบน iPhone ไม่ได้เพิ่ม Mod ไทยหรือสูตร\n'
        'Data บน PC อาจเป็น hardlink ห้ามแก้ทับไฟล์ต้นฉบับเพื่อทำม็อด ให้ทำสำเนาก่อน\n', encoding='utf-8')
    # Only a successful verified delivery grants permission to reclaim this job.
    receipt = dict(schema=1, backend='nx2apple', status='delivered', work=str(work.resolve()),
                   output=str(output.resolve()), ipa=str(ipa), sha256=verification['sha256'])
    save(output / 'delivery-receipt.json', receipt)
    cleanup_pending = False
    try:
        cleanup_job(root, work, output, ctx)
    except core.Cancelled:
        raise
    except Exception as error:
        cleanup_pending = True
        ctx.log('IPA/Data ตรวจครบแล้ว แต่ยังล้างงานไม่ได้ เก็บงานไว้: ' + str(error))
    return dict(output=str(output), ipa=str(ipa), backend='nx2apple', bundle_ready=True,
                device_tested=False, verification=verification, cleanup_pending=cleanup_pending)


def cleanup_job(root, work, output, ctx):
    """Delete one generated job only after rechecking its verified PC delivery."""
    work, output = Path(work).resolve(), Path(output).resolve()
    managed = paths(root)['jobs'].resolve()
    if work.parent != managed or work.is_symlink() or work.is_junction():
        raise ValueError('Refusing cleanup outside direct managed job directory')
    marker = json.loads((work / 'studio-job.json').read_text(encoding='utf-8'))
    receipt = json.loads((output / 'delivery-receipt.json').read_text(encoding='utf-8'))
    if (marker.get('backend') != 'nx2apple' or marker.get('work') != str(work) or
            receipt.get('status') != 'delivered' or receipt.get('work') != str(work) or
            receipt.get('output') != str(output)):
        raise ValueError('No matching verified delivery receipt')
    ipa = Path(receipt['ipa']).resolve()
    if ipa.parent != output or core.sha_file(ipa, ctx) != receipt['sha256']:
        raise ValueError('Delivered IPA missing or changed')
    prepared = marker['prepared']
    rows = [('RomFS.img', prepared['romfs']['sha256'])] + [
        ('aoc/' + r['file'], r['sha256']) for r in prepared.get('dlc', [])]
    for rel, digest in rows:
        if core.sha_file(output / 'Documents' / rel, ctx) != digest:
            raise ValueError('Delivered Data missing or changed: ' + rel)
    # rmtree does not traverse junctions on current Windows Python. Reject any anyway.
    if any(p.is_symlink() or p.is_junction() for p in work.rglob('*') if p.is_dir()):
        raise ValueError('Unexpected linked directory in job')
    ctx.check()
    shutil.rmtree(work)
    ctx.log('NX2Apple: verified delivery complete, reclaimed only ' + str(work))
