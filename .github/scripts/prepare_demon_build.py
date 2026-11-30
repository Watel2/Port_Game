"""Run the standard upstream bring-up through split, then hand off thin inputs.

The original full RomFS is needed for Unreal/Oodle preparation and address-region
checks. The next CI job compiles from prepared shader banks and an external image
identity, so it does not need another 14 GB copy alongside the Metal libraries.
"""
import argparse
import hashlib
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

TITLE = '0100AD80208A8000'
COMMIT = '1dae211a99e0089a096396001ecb1a65d6c11beb'


class Prepared(Exception):
    pass


def main():
    p = argparse.ArgumentParser()
    for name in ('repo', 'work', 'manifest', 'output', 'status'):
        p.add_argument(name, type=lambda v: Path(v).resolve())
    a = p.parse_args()
    manifest = json.loads(a.manifest.read_text())
    assert manifest['title_id'] == TITLE and manifest['version'] == '1.81' and manifest['package'] == 'v983040'
    assert manifest['nxnative_commit'] == COMMIT
    assert subprocess.check_output(['git', '-C', str(a.repo), 'rev-parse', 'HEAD'], text=True).strip() == COMMIT
    game = a.work / 'extract/v983040'
    for module, bid in manifest['modules'].items():
        with (game / 'ExeFS' / module).open('rb') as stream:
            head = stream.read(96)
        assert head[:4] == b'NSO0' and head[0x40:0x50].hex() == bid
    assert hashlib.sha256((game / 'control.nacp').read_bytes()).hexdigest() == manifest['control_sha256']
    sys.path[:0] = [str(a.repo / rel) for rel in ('scripts', 'dm/tools', 'dm/games')]
    up = importlib.import_module('build_ipa_from_nsp')
    current = dict(state='preparing', name='Starting standard preparation', t=time.time())

    def status(fields):
        current.update(fields, updated=time.time())
        temp = a.status.with_suffix('.tmp')
        temp.write_text(json.dumps(current))
        temp.replace(a.status)

    original = up.PROG._json

    def event(obj):
        original(obj)
        if obj.get('ev') in ('stage', 'step', 'progress'):
            status(obj)

    up.PROG._json = event

    def capture(py, repo, sh, xlate, env, logs, g, *args, **kwargs):
        table = g.table('shader_map.tsv')
        keys = {cells[3] for line in table.read_text().splitlines()
                if len(cells := line.split('\t')) == 5 and cells[0].endswith('.bin') and re.fullmatch('[0-9a-f]{16}', cells[3])}
        assert keys, 'No prepared shaders'
        identity = up.romfs_image.identity(game / 'RomFS.img', TITLE, '1.81', 'v983040')
        got = up.romfs_image.parse_identity(identity)
        assert (got['size'], got['index']) == (manifest['romfs']['identity']['size'], manifest['romfs']['identity']['index'])
        files = {}
        for file in (game / 'ExeFS').iterdir():
            if file.is_file():
                files['exefs/' + file.name] = file
        for file in g.dir.iterdir():
            if file.is_file() and file.suffix in ('.tsv', '.py', '.gz'):
                files['profile/' + file.name] = file
        for file in (sh / 'pkg').rglob('*'):
            if file.is_file() and not file.is_symlink():
                files['shader-package/' + file.relative_to(sh / 'pkg').as_posix()] = file
        files['icon.jpg'] = game / 'icon.jpg'
        small = dict(title_id=TITLE, version='1.81', package='v983040', nxnative_commit=COMMIT, shader_count=len(keys))
        a.output.mkdir(parents=True, exist_ok=True)
        archive = a.output / 'DemonSlayer2-1.81-build-inputs.zip'
        status(dict(name='Packing prepared shader banks', state='packing_inputs', shader_count=len(keys), done=None, total=None, step=''))
        with ZipFile(archive, 'w', ZIP_DEFLATED, compresslevel=3) as z:
            for name, source in sorted(files.items()):
                assert source.name not in ('prod.keys', 'title.keys')
                z.write(source, name)
            z.writestr('romfs.id', identity + '\n')
            z.writestr('build-inputs.json', json.dumps(small))
        shutil.copyfile(game / 'control.nacp', a.output / 'control.nacp')
        with archive.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        report = dict(small, input_sha256=digest, bytes=archive.stat().st_size, control_sha256=manifest['control_sha256'], romfs_identity=identity)
        (a.output / 'preparation-report.json').write_text(json.dumps(report, indent=2))
        if os.environ.get('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
                output.write(f'input_sha={digest}\nshader_count={len(keys)}\n')
        status(dict(state='inputs_ready', name='Prepared inputs verified', shader_count=len(keys)))
        print(json.dumps(report, indent=2), flush=True)
        raise Prepared()

    up.build_shaders = capture
    status({})
    args = up.parse_args([str(a.work), '--platform', 'ios', '--title-id', TITLE,
                          '--package', 'v983040', '--romfs', 'separate', '--shader-files',
                          '--app-name', 'Demon Slayer 2', '--progress', 'json', '-o', str(a.output / 'unused.ipa')])
    try:
        up.main(args)
    except Prepared:
        up.PROG.close(ok=True)
        return
    except BaseException as error:
        status(dict(state='failed', error=str(error)))
        up.PROG.close(ok=False)
        raise
    raise RuntimeError('The shader handoff was not reached')


if __name__ == '__main__':
    main()
