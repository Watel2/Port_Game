"""Local-only: stream verified XCI-derived inputs into private-release-sized tar parts."""
import hashlib
import json
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GAME = ROOT / 'Game/Demon Slayer 2'
WORK = GAME / '0100AD80208A8000-work'
COMMIT = '1dae211a99e0089a096396001ecb1a65d6c11beb'
prepared = json.loads((WORK / 'xci-prepared.json').read_text(encoding='utf-8'))
assert prepared['complete'] and prepared['build_id'] == '68e3a0ea176a79f403b859d4addad8c3'
source = Path(prepared['output']) / 'extract'
dest = WORK / 'private-build-inputs'
dest.mkdir(exist_ok=True)
manifest = dict(title_id='0100AD80208A8000', version='1.81', package='v983040', nxnative_commit=COMMIT,
                romfs=prepared['romfs'], modules={})
files = {}
for item in (source / 'ExeFS').iterdir():
    if item.is_file():
        files['extract/v983040/ExeFS/' + item.name] = item
        if item.name != 'main.npdm':
            with item.open('rb') as f:
                header = f.read(96)
            assert header[:4] == b'NSO0'
            manifest['modules'][item.name] = header[0x40:0x50].hex()
for name in ('icon.jpg', 'control.nacp'):
    files['extract/v983040/' + name] = source / name
files['extract/v983040/RomFS.img'] = ROOT / 'Output_IPA/DemonSlayer2-1.81/Documents/RomFS.img'
assert files['extract/v983040/RomFS.img'].stat().st_size == prepared['romfs']['bytes']
manifest['control_sha256'] = hashlib.sha256((source / 'control.nacp').read_bytes()).hexdigest()
(dest / 'build-inputs.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')


class Parts:
    def __init__(self):
        self.stream = None
        self.records = []
        self.used = 0
        self.hash = None

    def next(self):
        self.finish()
        name = f'demon-input.part.{len(self.records):03d}'
        self.name = name
        self.stream = (dest / name).open('wb')
        self.used = 0
        self.hash = hashlib.sha256()

    def finish(self):
        if self.stream:
            self.stream.close()
            self.records.append(dict(name=self.name, size=self.used, sha256=self.hash.hexdigest()))
            print('Packed', self.name, self.used, flush=True)
            self.stream = None

    def write(self, data):
        n = len(data)
        view = memoryview(data)
        while view:
            if self.stream is None:
                self.next()
            take = min(len(view), 1500000000 - self.used)
            self.stream.write(view[:take])
            self.hash.update(view[:take])
            self.used += take
            view = view[take:]
            if self.used == 1500000000:
                self.finish()
        return n


writer = Parts()
with tarfile.open(fileobj=writer, mode='w|') as archive:
    for name, path in sorted(files.items()):
        assert path.name.lower() not in {'prod.keys', 'title.keys'}
        archive.add(path, arcname=name, recursive=False)
writer.finish()
(dest / 'SHA256SUMS.txt').write_text(''.join(r['sha256'] + '  ' + r['name'] + '\n' for r in writer.records), encoding='ascii', newline='\n')
(dest / 'parts.json').write_text(json.dumps(writer.records, indent=2), encoding='utf-8')
print(json.dumps(manifest, indent=2), flush=True)
