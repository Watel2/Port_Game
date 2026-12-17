"""Update the external checkout and its official engine pin as one recoverable operation."""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

ORIGIN = 'https://github.com/LNPANDY/NX2Apple.git'
NATIVE = 'https://github.com/seedds/nxnative.git'


def run(args, cwd=None):
    p = subprocess.run([str(a) for a in args], cwd=cwd, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=900,
                       creationflags=0x08000000 if os.name == 'nt' else 0)
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout or 'Command failed')[-6000:])
    return p.stdout.strip()


def git(folder, *args):
    return run(['git', '-c', 'gc.auto=0', '-c', 'maintenance.auto=false', '-C', folder, *args])


def advance_to(source, target):
    try:
        git(source, 'merge', '--ff-only', target)
    except RuntimeError as error:
        text = str(error).lower()
        if any(phrase in text for phrase in ('unrelated histories', 'not possible to fast-forward', 'detached head')):
            git(source, 'switch', '-C', 'main', target)
        else:
            raise


def write(path, result):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)


def snapshot(source):
    return dict(nx2apple=git(source, 'rev-parse', 'HEAD'),
                patched_engine=git(source / 'engine', 'rev-parse', 'HEAD'),
                upstream=(source / '.upstream-ref').read_text().strip())


def clean(source):
    # Ignored caches may stay. Tracked edits and unexpected source files are user work.
    for folder in (source, source / 'engine'):
        if git(folder, 'status', '--porcelain', '--untracked-files=normal'):
            raise RuntimeError('มีโค้ดแก้ไขใน ' + str(folder) + ' ให้เก็บงานก่อนอัปเดต')


def remote_head(url):
    answer = run(['git', '-c', 'gc.auto=0', 'ls-remote', url, 'refs/heads/main'])
    head = answer.split()[0] if answer else ''
    if not re.fullmatch(r'[0-9a-f]{40}', head):
        raise RuntimeError('GitHub did not return a valid main revision')
    return head


def inspect(source):
    current = snapshot(source)
    newest = remote_head(ORIGIN)
    url = 'https://raw.githubusercontent.com/LNPANDY/NX2Apple/' + newest + '/.upstream-ref'
    with urllib.request.urlopen(url, timeout=30) as response:
        pin = response.read(128).decode('ascii').strip()
    if not re.fullmatch(r'[0-9a-f]{40}', pin):
        raise RuntimeError('Invalid official NX2Apple engine pin')
    native = remote_head(NATIVE)
    return dict(installed=current, latest_nx2apple=newest, latest_official_pin=pin,
                latest_nxnative_main=native, update_available=current['nx2apple'] != newest,
                upstream_differs_from_pin=native != pin,
                checked_at=time.strftime('%Y-%m-%dT%H:%M:%S'))


def sync(source):
    return run([sys.executable, source / 'tools/engine.py', 'sync'], cwd=source)


def verify(source, worker, root, state):
    env_repo = os.environ.get('NSPB_REPO')
    os.environ['NSPB_REPO'] = str(source / 'engine')
    try:
        help_text = run([sys.executable, '-m', 'nspb_qt.win.driver', '--help'], source / 'frontend-qt')
        for flag in ('--romfs', '--expect-title-id', '--no-fetch-cheats', '--bundle-id', '--progress'):
            if flag not in help_text:
                raise RuntimeError('Updated NX2Apple no longer exposes ' + flag)
        result = state / 'updated-toolchain.json'
        # A fresh interpreter reads the new modules, never imports the previous generation.
        run([sys.executable, worker, 'check', '--root', root, '--result', result])
        checked = json.loads(result.read_text(encoding='utf-8'))
        if checked.get('error') or not checked.get('probes'):
            raise RuntimeError(checked.get('error') or 'Updated toolchain probe failed')
        return checked
    finally:
        if env_repo is None:
            os.environ.pop('NSPB_REPO', None)
        else:
            os.environ['NSPB_REPO'] = env_repo


def apply(root, worker):
    root = Path(root)
    source = root / 'Tools/NX2Apple/source'
    if git(source, 'remote', 'get-url', 'origin').rstrip('/').removesuffix('.git') != ORIGIN.removesuffix('.git'):
        raise RuntimeError('Source origin must be the official LNPANDY/NX2Apple repository')
    clean(source)
    before = snapshot(source)
    token = time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6]
    state = root / 'Tools/NX2Apple/state' / ('update-' + token)
    state.mkdir(parents=True)
    backup = 'studio-before-' + token
    git(source, 'branch', backup, before['nx2apple'])
    git(source / 'engine', 'branch', backup, before['patched_engine'])
    write(state / 'receipt.json', dict(status='started', before=before, backup_branch=backup))
    try:
        git(source, 'fetch', '--no-tags', '--depth=200', 'origin', 'main')
        target = git(source, 'rev-parse', 'FETCH_HEAD')
        advance_to(source, target)
        print(sync(source), flush=True)
        checked = verify(source, worker, root, state)
        after = snapshot(source)
        receipt = dict(status='complete', before=before, after=after, backup_branch=backup,
                       changed=before != after, toolchain_ready=checked['ready'],
                       missing=[p['name'] for p in checked['probes'] if p['required'] and p['state'] != 'ok'])
        write(state / 'receipt.json', receipt)
        versions = root / 'Tools/NX2Apple/versions.json'
        previous = json.loads(versions.read_text(encoding='utf-8')) if versions.is_file() else {}
        write(versions, dict(previous, **after, update_receipt=str(state / 'receipt.json')))
        return dict(update_ok=True, receipt=str(state / 'receipt.json'), **receipt)
    except Exception as error:
        # Only restore if the updater left no user modifications. Never force a checkout.
        rollback = 'not_attempted'
        try:
            clean(source)
            if git(source, 'rev-parse', 'HEAD') != before['nx2apple']:
                git(source, 'switch', '--detach', before['nx2apple'])
            sync(source)
            restored = snapshot(source)
            rollback = 'restored' if restored['nx2apple'] == before['nx2apple'] and restored['upstream'] == before['upstream'] else 'needs_review'
        except Exception as restore_error:
            rollback = 'needs_review: ' + str(restore_error)
        write(state / 'receipt.json', dict(status='failed', before=before, error=str(error),
                                          backup_branch=backup, rollback=rollback))
        raise RuntimeError(str(error) + '\nRollback: ' + rollback + '\nReceipt: ' + str(state / 'receipt.json')) from error
