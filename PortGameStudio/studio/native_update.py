"""Keep an independent, reviewable copy of seedds/nxnative main."""
import ast
import json
import time
import uuid
from pathlib import Path
if __package__:
    from .nx2apple_update import advance_to, git, remote_head, run, write, NATIVE
else:
    from nx2apple_update import advance_to, git, remote_head, run, write, NATIVE


def validate(source):
    files = ('scripts/build_ipa_from_nsp.py', 'dm/games/game.py', 'dm/tools/patch_nso.py')
    for relative in files:
        file = source / relative
        if not file.is_file():
            raise RuntimeError('nxnative source missing: ' + relative)
        ast.parse(file.read_text(encoding='utf-8'), filename=relative)
    return dict(source_syntax_checked=list(files), build_tested=False)


def inspect(root):
    source = Path(root) / 'Tools/NxNative/source'
    installed = git(source, 'rev-parse', 'HEAD') if (source / '.git').is_dir() else None
    newest = remote_head(NATIVE)
    return dict(installed=installed, latest=newest, update_available=installed != newest,
                source=str(source), scope='independent_source', checked_at=time.strftime('%Y-%m-%dT%H:%M:%S'))


def apply(root):
    base = Path(root) / 'Tools/NxNative'
    source = base / 'source'
    token = time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6]
    receipt = base / 'state' / ('update-' + token + '.json')
    base.mkdir(parents=True, exist_ok=True)
    before = None
    if source.exists():
        origin = git(source, 'remote', 'get-url', 'origin').rstrip('/').removesuffix('.git')
        if origin != NATIVE.removesuffix('.git'):
            raise RuntimeError('nxnative origin is not seedds/nxnative')
        if git(source, 'status', '--porcelain', '--untracked-files=normal'):
            raise RuntimeError('มีโค้ด nxnative ที่แก้ไขค้างอยู่ ให้เก็บงานก่อนอัปเดต')
        before = git(source, 'rev-parse', 'HEAD')
        git(source, 'branch', 'studio-before-' + token, before)
    write(receipt, dict(status='started', source=str(source), before=before, scope='independent_source'))
    try:
        if before is None:
            staged = base / ('source-staging-' + token)
            run(['git', '-c', 'gc.auto=0', '-c', 'maintenance.auto=false',
                 'clone', '--depth=1', NATIVE, staged])
            checked = validate(staged)
            staged.rename(source)
        else:
            git(source, 'fetch', '--no-tags', '--depth=200', 'origin', 'main')
            target = git(source, 'rev-parse', 'FETCH_HEAD')
            advance_to(source, target)
            checked = validate(source)
        after = git(source, 'rev-parse', 'HEAD')
        result = dict(status='complete', update_ok=True, changed=before != after,
                      before=before, after=after, source=str(source), receipt=str(receipt),
                      scope='independent_source', **checked)
        write(receipt, result)
        write(base / 'versions.json', result)
        return result
    except Exception as error:
        rollback = 'source_not_installed'
        if before is not None:
            try:
                if git(source, 'status', '--porcelain', '--untracked-files=normal'):
                    raise RuntimeError('source contains changes, leaving it for review')
                git(source, 'switch', '--detach', before)
                rollback = 'restored'
            except Exception as restore_error:
                rollback = 'needs_review: ' + str(restore_error)
        write(receipt, dict(status='failed', before=before, source=str(source),
                            error=str(error), rollback=rollback, scope='independent_source'))
        raise RuntimeError(str(error) + '\nRollback: ' + rollback + '\nReceipt: ' + str(receipt)) from error
