"""Local WSM adapter. Reuses verified delivery and bounded cleanup, never GitHub."""
import importlib.util
import json
import re
import shlex
import shutil
import time
import uuid
from pathlib import Path
from . import core
from .build_inputs import package_inputs, reusable_report


def prepare(root, keys, title, base, update, dlcs, ctx):
    report = reusable_report(base, update, dlcs, title, ctx) or core.prepare_data(root, keys, title, base, update, dlcs, ctx)
    package_inputs(report, ctx, archive=False)
    from .wsm_check import analyze
    return dict(report, backend='wsm', wsm_preflight=analyze(root, report, ctx))


def load_backend(root):
    path = Path(root) / 'Tools/WSMBuild/wsm_build.py'
    if not path.is_file():
        raise ValueError('WSM build tools missing: ' + str(path))
    spec = importlib.util.spec_from_file_location('studio_wsm_delivery', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def local_input(report, name):
    prefix = f"extract/v{report['package']}/"
    if not name.startswith(prefix):
        raise ValueError('Unexpected input prefix')
    relative = name[len(prefix):]
    if '..' in Path(relative).parts or '\\' in relative or Path(relative).is_absolute():
        raise ValueError('Unsafe input')
    out = core.io_path(report['output'])
    return out / ('Documents/RomFS.img' if relative == 'RomFS.img' else 'extract/' + relative)



def scp_source(path, cwd=None):
    # OpenSSH treats the colon in Win32 extended paths as a remote host separator.
    # A relative path also keeps core.command's extraction-only long-path handling
    # from reintroducing that prefix when on the same drive.
    import os
    clean = core.display_path(path)
    base = core.display_path(cwd) if cwd is not None else os.getcwd()
    try:
        return os.path.relpath(clean, base).replace('\\', '/')
    except ValueError:
        # Different Windows drive/mount: fall back to clean non-extended path.
        return clean.replace('\\', '/')


def scp_transfer(path, cwd=None):
    """Return (scp_arg, workdir) safe for OpenSSH even across Windows drives or long paths."""
    import os
    clean = core.display_path(path)
    base = core.display_path(cwd) if cwd is not None else os.getcwd()
    try:
        return os.path.relpath(clean, base).replace('\\', '/'), None
    except ValueError:
        p = Path(clean)
        return p.name, str(p.parent)



def unsupported_reason(report):
    result=report.get('wsm_preflight',{})
    if result.get('status') in {'requires_apple_silicon','unknown'}:
        from .wsm_check import describe
        return describe(result)
    # Observed in a real WSM run: the upstream Oodle host executes the
    # game's ARM64 decoder natively. Do not bypass its Apple Silicon guard.
    if (report.get('title_id') == '0100309016E7A000' and
            report.get('build_id', '').lower() == '14c878ecca9d7cb5b57e9b492b1bdb92'):
        return ('Demon Slayer 1.53 ชุดนี้ต้องใช้ Apple Silicon เพื่อถอด Oodle/Shader '
                'แต่ WSM เครื่องนี้เป็น Intel x86_64 จึง Build ไม่ครบ '
                'ให้เลือก GitHub Actions ที่ใช้ Apple Silicon แล้วกด 3. เตรียม RomFS / DLC อีกครั้ง '
                'Data ที่เตรียมไว้ยังใช้ต่อได้')
    return ''


def build(root, report, name, ctx, credit=None, credit_logo=None):
    reason = unsupported_reason(report)
    if reason:
        raise RuntimeError(reason)
    from .wsm_check import analyze, describe
    from .ios_credit import default_logo_path, normalize_credit
    credit_text = normalize_credit(credit)
    resolved_logo = Path(credit_logo) if credit_logo else (default_logo_path() if credit_logo is None else None)
    checked=analyze(root, report, ctx)
    if checked['status'] != 'no_known_blocker':
        raise RuntimeError(describe(checked))
    helper = load_backend(root)
    helper.print = lambda *args, **kw: ctx.log(' '.join(map(str, args)))
    folder, manifest = package_inputs(report, ctx, archive=False)
    token = uuid.uuid4().hex[:12]
    slug = re.sub(r'[^A-Za-z0-9._-]', '', name)[:50] or manifest['title_id']
    job = manifest['title_id'] + '-' + token
    remote = '/Users/Shared/PortGameStudio/' + job
    output = Path(root) / 'Output_IPA' / (slug + '-' + manifest['version'] + '-WSM-' + time.strftime('%Y%m%d-%H%M%S') + '-' + token)
    config = dict(job_name=job, title_id=manifest['title_id'], remote_root=remote,
                  remote_output='output-wsm-experimental', pc_output=str(output))
    config['prepared_report'] = report
    helper.save(helper.STATE / (job + '-config.json'), config)
    ctx.log('Recovery config: ' + str(helper.STATE / (job + '-config.json')))
    # Config is preserved even on failure so delivery can be retried without rebuilding.
    with helper.operation():
        ctx.progress(-1, 'WSM: connecting / sending verified inputs')
        ctx.check()
        helper.ensure_running()
        helper.install_helper()
        if helper.guest(dict(action='busy'))['busy']:
            raise RuntimeError('WSM has an active compiler; wait for it to finish before another build')
        helper.guest(dict(action='prepare', root=remote, manifest=manifest))
        for index, row in enumerate(manifest['files']):
            ctx.check()
            source = local_input(report, row['name'])
            if source.stat().st_size != row['bytes'] or core.sha_file(source, ctx) != row['sha256']:
                raise ValueError('Local input changed: ' + str(source))
            ctx.progress(index / len(manifest['files']) * 20, 'WSM upload: ' + row['name'])
            src_arg, src_cwd = scp_transfer(source)
            core.command(helper.SCP + [src_arg, 'wsm@127.0.0.1:' + shlex.quote(remote + '/' + row['name'])], ctx, cwd=src_cwd, timeout=7200)
        helper.guest(dict(action='verify_inputs', root=remote, manifest=manifest), 1800)
        pipeline = Path(root) / '.github/scripts/studio_game_build.py'
        if not pipeline.is_file():
            raise ValueError('Studio build pipeline missing: ' + str(pipeline))
        pipe_arg, pipe_cwd = scp_transfer(pipeline)
        core.command(helper.SCP + [pipe_arg, 'wsm@127.0.0.1:/Users/wsm/PortGameBuild/studio_game_build.py'], ctx, cwd=pipe_cwd)
        credit_helper = Path(root) / '.github/scripts/ios_credit_badge.py'
        if credit_helper.is_file():
            cr_arg, cr_cwd = scp_transfer(credit_helper)
            core.command(helper.SCP + [cr_arg, 'wsm@127.0.0.1:/Users/wsm/PortGameBuild/ios_credit_badge.py'], ctx, cwd=cr_cwd)
        logo_export = ''
        if resolved_logo and resolved_logo.is_file():
            lg_arg, lg_cwd = scp_transfer(resolved_logo)
            core.command(helper.SCP + [lg_arg, 'wsm@127.0.0.1:/Users/wsm/PortGameBuild/credit_logo.png'], ctx, cwd=lg_cwd)
            logo_export = 'export PORTGAME_CREDIT_LOGO=/Users/wsm/PortGameBuild/credit_logo.png; '
        script = Path(__file__).with_name('wsm_guest_build.py')
        if not script.is_file():
            import sys
            script = Path(sys.executable).parent / 'Source/studio/wsm_guest_build.py'
        script_arg, script_cwd = scp_transfer(script)
        core.command(helper.SCP + [script_arg, 'wsm@127.0.0.1:/Users/wsm/PortGameBuild/studio-wsm-build.py'], ctx, cwd=script_cwd)
        # Existing prepared Xcode/Metal/source environment is checked in the guest driver.
        command = ('export PATH=/Users/wsm/PortGameBuild/venv/bin:/Users/wsm/PortGameBuild/tools/xcodegen/bin:/Users/wsm/PortGameBuild/tools/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin; '
                   f'export PORTGAME_CREDIT={shlex.quote(credit_text)}; ' + logo_export +
                   'export J=4 DMSH_PROCS=4; export SSL_CERT_FILE=$(python -m certifi); ' +
                   shlex.join(['python', '-u', '/Users/wsm/PortGameBuild/studio-wsm-build.py', remote, slug]))
        ctx.progress(-1, 'WSM: building IPA (experimental Xcode 26.6)')
        core.command(helper.SSH + [command], ctx, timeout=12*3600)
        ctx.check()
        ctx.progress(-1, 'WSM: download, verify IPA/Data, then clean guest workspace')
        # Verify and preserve selected DLC before any guest deletion.
        preserve_dlc(report, output, ctx)
        delivered = helper.finalize(config)
        (delivered / 'README-TH.txt').write_text(
            'WSM Experimental / Unsigned IPA\nSign และติดตั้ง IPA ก่อน เปิดแอปหนึ่งครั้งแล้วปิด\n'
            'คัดลอกเนื้อหา Documents (RomFS.img และ aoc ถ้ามี) ไปที่ Documents ของแอปเกม\n'
            'ไฟล์ผ่านการตรวจโครงสร้างและ SHA256 ไม่ยืนยันผลเล่นจริงบนอุปกรณ์\n'
            'ล้างเฉพาะ workspace ของงานใน macOS หลังตรวจสำเนาบน PC แล้ว\n', encoding='utf-8')
        ctx.log('Verified delivery: ' + str(delivered))
        ctx.log('Disk reclaim queued; runs only while WSM is idle (existing scheduled task).')
        return dict(output=str(delivered), backend='wsm', bundle_ready=True, device_tested=False)


def preserve_dlc(report, output, ctx):
    from .delivery import copy_checked
    for row in report.get('dlc', []):
        if not re.fullmatch(r'[1-9]\d*\.img', row['file']):
            raise ValueError('Invalid DLC filename')
        source = core.io_path(report['output']) / 'Documents/aoc' / row['file']
        target = Path(output) / 'Documents/aoc' / row['file']
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if core.sha_file(target, ctx) != row['sha256']:
                raise ValueError('Existing DLC checksum mismatch')
        else:
            copy_checked(source, target, row['sha256'], ctx)


def finish_latest(root, title, ctx):
    helper = load_backend(root)
    helper.print = lambda *args, **kw: ctx.log(' '.join(map(str, args)))
    candidates = sorted(helper.STATE.glob(title + '-*-config.json'), key=lambda p: p.stat().st_mtime, reverse=True)
    if not candidates:
        raise ValueError('No Studio WSM delivery for this game')
    config = json.loads(candidates[0].read_text())
    with helper.operation():
        helper.ensure_running()
        helper.install_helper()
        preserve_dlc(config['prepared_report'], Path(config['pc_output']), ctx)
        output = helper.finalize(config)
    return dict(output=str(output), backend='wsm', bundle_ready=True)
