"""Read container CNMT versions, without extracting the game's data."""
import json
import re
import subprocess
from pathlib import Path


def read_versions(folder, keys, dotnet, reader):
    folder = Path(folder)
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() in {'.nsp', '.xci', '.nsz', '.xcz'})
    versions = {}
    for start in range(0, len(files), 10):
        batch = files[start:start + 10]
        run = subprocess.run([str(dotnet), str(reader), str(keys), '--contents', *map(str, batch)],
                             capture_output=True, encoding='utf-8', errors='replace', creationflags=0x08000000)
        if run.returncode:
            raise RuntimeError('CNMT reader failed: ' + run.stderr[-2000:])
        contents = {}; index = None
        for line in run.stdout.splitlines():
            package = re.match(r'package (\d+) ', line)
            content = re.match(r'content (\w+) ([0-9a-fA-F]{16}) (\d+)', line)
            if package: index = int(package[1])
            elif content and index is not None:
                contents.setdefault(index, []).append({'type': content[1], 'title_id': content[2].upper(), 'version': int(content[3])})
        for n, file in enumerate(batch):
            rows = contents.get(n, [])
            if not rows: raise RuntimeError('Cannot read CNMT: ' + file.name)
            patches = [r['version'] for r in rows if r['type'] == 'Patch']
            versions[file.name] = {'version': max(patches or [r['version'] for r in rows]), 'contents': rows}
    dest = folder / 'studio-cnmt.json'
    tmp = dest.with_suffix('.tmp'); tmp.write_text(json.dumps(versions, indent=2), encoding='utf-8'); tmp.replace(dest)
    return versions
