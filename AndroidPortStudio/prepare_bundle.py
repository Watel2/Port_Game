"""Reproducible source/runtime preparation. Run with the build Python."""
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

root = Path(__file__).parent.resolve()
repo = root.parent / 'Workspace' / 'nx2arm'
assets = root / 'assets'
assets.mkdir(exist_ok=True)
subprocess.run(['git', '-C', str(repo), 'archive', '--format=zip', '-o', str(assets / 'nx2arm-engine.zip'), 'HEAD'], check=True)
revision = subprocess.check_output(['git', '-C', str(repo), 'rev-parse', 'HEAD'], text=True).strip()
archive = assets / 'nx2arm-engine.zip'
(assets / 'engine.json').write_text(json.dumps({'revision': revision, 'sha256': hashlib.sha256(archive.read_bytes()).hexdigest()}, indent=2))
runtime = root / 'runtime'
runtime.mkdir(exist_ok=True)
with zipfile.ZipFile(root.parent / 'Workspace' / 'android-python-3.14.0-embed-amd64.zip') as z:
    z.extractall(runtime)
(runtime / 'python314._pth').write_text('python314.zip\n.\nsite-packages\nimport site\n')
(runtime / 'site-packages').mkdir(exist_ok=True)
__import__('shutil').copy2(root / 'runtime_sitecustomize.py', runtime / 'site-packages/sitecustomize.py')
subprocess.run([sys.executable, '-m', 'pip', 'install', '--target', str(runtime / 'site-packages'), 'lz4==4.4.5', 'capstone==5.0.7', 'pillow==12.2.0', 'fonttools==4.69.1', 'pyyaml==6.0.4', 'pycryptodome==4.7.0'], check=True)
print('Prepared engine', revision)
