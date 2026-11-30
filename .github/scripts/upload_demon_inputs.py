"""Upload only the explicit verified build-input parts to private storage."""
import concurrent.futures
import json
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[2]
folder = root / 'Game/Demon Slayer 2/0100AD80208A8000-work/private-build-inputs'
repo, tag = 'Watel2/Port_Game-build-private', 'ds2-full-inputs-v983040-xci'
meta = json.loads(subprocess.check_output(['gh', 'api', 'repos/' + repo]))
assert meta['private']
parts = json.loads((folder / 'parts.json').read_text())
probe = subprocess.run(['gh', 'release', 'view', tag, '-R', repo], capture_output=True)
if probe.returncode:
    subprocess.run(['gh', 'release', 'create', tag, '-R', repo, '--title', 'Demon Slayer 2 1.81 XCI-derived inputs',
                    '--notes', 'Verified extracted data for the private preparation job. No keys or original game packages.', '--draft'], check=True)

def upload(path):
    subprocess.run(['gh', 'release', 'upload', tag, str(path), '-R', repo, '--clobber'], check=True)
    print('Uploaded', path.name, path.stat().st_size, flush=True)

for name in ('build-inputs.json', 'SHA256SUMS.txt'):
    upload(folder / name)
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    list(pool.map(upload, [folder / record['name'] for record in parts]))
subprocess.run(['gh', 'release', 'edit', tag, '-R', repo, '--draft=false'], check=True)
print('Private inputs ready:', tag, flush=True)
