"""Fetch validated private extracted inputs; run the standard nxnative bring-up."""
import argparse
import hashlib
import importlib
import json
import os
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import time
from pathlib import Path
from zipfile import ZipFile

COMMIT = '1dae211a99e0089a096396001ecb1a65d6c11beb'


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def validate_manifest(m):
    assert m['schema'] == 1 and m['nxnative_commit'] == COMMIT
    assert re.fullmatch('01[0-9A-F]{14}', m['title_id'])
    assert re.fullmatch('[A-Za-z0-9._-]{1,39}', m['version'])
    assert isinstance(m['package'], int) and m['package'] >= 0
    assert re.fullmatch('[0-9a-f]{32}', m['build_id'])
    assert re.fullmatch('[0-9a-f]{16}', m['romfs']['index']) and m['romfs']['size'] > 0
    prefix = f'extract/v{m["package"]}/'
    names = set()
    for row in m['files']:
        assert row['name'].startswith(prefix)
        assert re.fullmatch(r'(RomFS\.img|control\.nacp|icon\.jpg|ExeFS/(main|rtld|sdk|subsdk\d+|main\.npdm))', row['name'][len(prefix):])
        assert row['name'] not in names
        names.add(row['name'])
        assert row['bytes'] >= 0 and re.fullmatch('[0-9a-f]{64}', row['sha256'])
    assert {prefix+n for n in ('RomFS.img','control.nacp','icon.jpg','ExeFS/main','ExeFS/main.npdm')} <= names
    assert 0 < len(m['parts']) < 1000
    for i, row in enumerate(m['parts']):
        assert row['name'] == f'input.part.{i:03d}' and 0 < row['bytes'] <= 1_500_000_000
        assert re.fullmatch('[0-9a-f]{64}', row['sha256'])


def fetch(a):
    assert re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', a.storage)
    assert re.fullmatch(r'studio-inputs-01[0-9a-f]{14}-v\d+-[0-9a-f]{16}', a.tag)
    assert re.fullmatch('[0-9a-f]{64}', a.sha)
    metadata = json.loads(subprocess.check_output(['gh', 'api', 'repos/' + a.storage]))
    assert metadata['private'], 'Build inputs must be private'
    downloads = a.work / 'download'
    downloads.mkdir(parents=True, exist_ok=True)
    subprocess.run(['gh','release','download',a.tag,'-R',a.storage,'-p','build-manifest.json','-D',str(downloads)], check=True)
    manifest = downloads / 'build-manifest.json'
    assert digest(manifest) == a.sha, 'Manifest checksum mismatch'
    m = json.loads(manifest.read_text())
    validate_manifest(m)
    assert a.tag == f'studio-inputs-{m["title_id"].lower()}-v{m["package"]}-{a.sha[:16]}'
    required = sum(r['bytes'] for r in m['parts']) * 2 + (16 << 30)
    assert shutil.disk_usage(a.work).free >= required, f'Runner needs at least {required / 2**30:.1f} GiB free for inputs and build'
    subprocess.run(['gh','release','download',a.tag,'-R',a.storage,'-p','input.part.*','-D',str(downloads)], check=True)
    for row in m['parts']:
        path = downloads / row['name']
        assert path.stat().st_size == row['bytes'] and digest(path) == row['sha256'], 'Input part checksum mismatch'
    expected = {r['name']:r for r in m['files']}

    class Parts:
        def __init__(self):
            self.paths = iter(downloads / r['name'] for r in m['parts'])
            self.stream = None

        def read(self, size):
            chunks, left = [], size
            while left:
                if self.stream is None:
                    path = next(self.paths, None)
                    if path is None:
                        break
                    self.stream = path.open('rb')
                block = self.stream.read(left)
                if not block:
                    self.stream.close(); self.stream = None
                    continue
                chunks.append(block); left -= len(block)
            return b''.join(chunks)

    reader, seen = Parts(), set()
    try:
        with tarfile.open(fileobj=reader, mode='r|') as archive:
            for item in archive:
                assert item.name in expected and item.name not in seen and item.isfile(), 'Unexpected archive entry'
                assert item.size == expected[item.name]['bytes']
                dest = a.work / item.name
                assert dest.resolve().is_relative_to(a.work.resolve())
                dest.parent.mkdir(parents=True, exist_ok=True)
                with archive.extractfile(item) as src, dest.open('wb') as dst:
                    shutil.copyfileobj(src, dst, 8 << 20)
                assert digest(dest) == expected[item.name]['sha256'], 'Extracted file checksum mismatch'
                seen.add(item.name)
        assert seen == set(expected), 'Missing extracted input files'
    finally:
        if reader.stream:
            reader.stream.close()
    for row in m['parts']:
        (downloads / row['name']).unlink()
    game = a.work / f'extract/v{m["package"]}'
    with (game/'ExeFS/main').open('rb') as stream:
        head = stream.read(96)
    assert head[:4] == b'NSO0' and head[0x40:0x50].hex() == m['build_id'], 'Module Build ID mismatch'
    with (game/'control.nacp').open('rb') as stream:
        stream.seek(0x3060)
        version = stream.read(16).split(b'\0')[0].decode('utf-8')
    assert version == m['version'], 'Control display version mismatch'
    shutil.copyfile(manifest, a.work / 'build-manifest.json')
    print(f'Inputs verified: {m["title_id"]} {m["version"]}, {len(seen)} files', flush=True)


def verify_ipa(path, m, image_identity):
    with ZipFile(path) as z:
        names = z.namelist()
        assert len(names) == len(set(names)), 'Duplicate IPA entries'
        app = 'Payload/DmIOS.app/'
        info = plistlib.loads(z.read(app+'Info.plist'))
        assert info['CFBundleIdentifier'] == 'org.nxnative.' + m['title_id'].lower()
        assert info['CFBundleShortVersionString'] == m['version'] and info['DTPlatformName'] == 'iphoneos'
        assert info.get('UIFileSharingEnabled') and app+'Assets.car' in names
        identity = z.read(app+'romfs.id')
        assert b'\r' not in identity and identity.strip() == image_identity.encode('ascii')
        assert not any(n.lower() == (app+'romfs.img').lower() or n.startswith((app+'romfs/',app+'aoc/',app+'Mods/')) for n in names)
        raw = z.read(app+info['CFBundleExecutable'])
        assert struct.unpack_from('<II',raw) == (0xfeedfacf,0x100000c)
        count = struct.unpack_from('<I',raw,16)[0]
        cursor, ios = 32, False
        for _ in range(count):
            cmd, size = struct.unpack_from('<II',raw,cursor)
            assert size >= 8 and cursor+size <= len(raw)
            if cmd == 0x32 and size >= 24:
                ios = struct.unpack_from('<I',raw,cursor+8)[0] == 2
            cursor += size
        assert ios, 'Executable is not for physical iOS'
        assert z.testzip() is None, 'IPA CRC check failed'
    return dict(file=path.name,sha256=digest(path),bytes=path.stat().st_size,
                title_id=m['title_id'],version=m['version'],device_tested=False,
                build_mode='normal',romfs_identity=image_identity)


def build(a):
    assert subprocess.check_output(['git','-C',str(a.repo),'rev-parse','HEAD'],text=True).strip() == COMMIT
    m = json.loads((a.work/'build-manifest.json').read_text())
    validate_manifest(m)
    sys.path[:0] = [str(a.repo/r) for r in ('scripts','dm/tools','dm/games')]
    up = importlib.import_module('build_ipa_from_nsp')
    image = a.work / f'extract/v{m["package"]}/RomFS.img'
    identity = up.romfs_image.identity(image,m['title_id'],m['version'],f'v{m["package"]}')
    got = up.romfs_image.parse_identity(identity)
    assert {k:got[k] for k in ('size','index')} == m['romfs']
    original = up.PROG._json

    def event(obj):
        original(obj)
        if obj.get('ev') in ('stage','step','progress'):
            value = dict(obj, updated=time.time())
            tmp = a.work/'status.tmp'
            tmp.write_text(json.dumps(value)); tmp.replace(a.work/'status.json')
    up.PROG._json = event
    filename = f'Studio-{m["title_id"]}-{m["version"]}-unsigned.ipa'
    a.output.mkdir(parents=True,exist_ok=True)
    ipa = a.output / filename
    progress_args = ['--progress','json'] if getattr(a,'json_progress',False) else []
    try:
        up.main(up.parse_args([str(a.work),'--platform','ios','--title-id',m['title_id'],
            '--package',f'v{m["package"]}','--romfs','separate','--shader-files','--keep-extracted',
            '--work-dir',str(a.work),'-o',str(ipa)] + progress_args))
        report = verify_ipa(ipa,m,identity)
        (a.output/'verification.json').write_text(json.dumps(report,indent=2))
        print('IPA fully verified: ' + filename,flush=True)
    finally:
        up.PROG.close()


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest='action',required=True)
    f = sub.add_parser('fetch')
    f.add_argument('storage'); f.add_argument('tag'); f.add_argument('sha'); f.add_argument('work',type=Path)
    b = sub.add_parser('build')
    b.add_argument('repo',type=Path); b.add_argument('work',type=Path); b.add_argument('output',type=Path)
    a=p.parse_args()
    a.work=a.work.resolve()
    if a.action=='build':
        a.repo=a.repo.resolve(); a.output=a.output.resolve()
    (fetch if a.action=='fetch' else build)(a)


if __name__=='__main__':
    main()
