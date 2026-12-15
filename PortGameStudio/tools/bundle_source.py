"""Include only application source/notices; never copy workspace, keys or game data."""
import importlib.metadata
import shutil
import sys
from pathlib import Path

source = Path(__file__).resolve().parents[1]
dest = Path(sys.argv[1]).resolve()
target = dest / "Source"
target.mkdir(exist_ok=True)
for script_name in ('studio_game_build.py', 'ios_credit_badge.py'):
    workflow_source = source.parent / '.github/scripts' / script_name
    if workflow_source.is_file():
        workflow_dest = target / 'WorkflowScripts'
        workflow_dest.mkdir(exist_ok=True)
        shutil.copyfile(workflow_source, workflow_dest / workflow_source.name)
for name in ("main.py", "requirements.txt", "setup.ps1", "build.ps1", "run.cmd", "windows.manifest", "README-TH.txt", "THIRD-PARTY-NOTICES.txt"):
    shutil.copyfile(source / name, target / name)
versions_manifest = source.parent / "versions.json"
if versions_manifest.is_file():
    shutil.copyfile(versions_manifest, target / "versions.json")
credit_logo = source / "assets/credit_logo.png"
if credit_logo.is_file():
    (target / "assets").mkdir(exist_ok=True)
    shutil.copyfile(credit_logo, target / "assets/credit_logo.png")
for folder in ("studio", "tools", "tests"):
    for item in (source / folder).rglob("*.py"):
        rel = item.relative_to(source)
        output = target / rel
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(item, output)
source_licenses = target / "LICENSES"
source_licenses.mkdir(exist_ok=True)
for name in ("LGPL-3.0.txt", "GPL-3.0.txt"):
    if not (source / "LICENSES" / name).is_file():
        raise SystemExit("Missing bundled license: " + name)
for original in (source / "LICENSES").glob("*.txt"):
    shutil.copyfile(original, source_licenses / original.name)
licenses = dest / "LICENSES"
licenses.mkdir(exist_ok=True)
for original in (source / "LICENSES").glob("*.txt"):
    shutil.copyfile(original, licenses / original.name)
python_license = Path(sys.base_prefix) / "LICENSE.txt"
if python_license.is_file():
    shutil.copyfile(python_license, licenses / "Python-LICENSE.txt")
for package in ("PySide6-Essentials", "shiboken6", "pyinstaller", "lz4"):
    dist = importlib.metadata.distribution(package)
    for file in dist.files or []:
        if "license" in str(file).lower() and str(file).lower().endswith((".txt", "copying", "license")):
            original = Path(dist.locate_file(file))
            if original.is_file():
                shutil.copyfile(original, licenses / (package + "-" + original.name))
print("Application-only source and third-party license files bundled.")

# Build helpers only: never bundle state, keys, VM disks or game data.
wsm_tools = target / 'WSMBuild'
wsm_tools.mkdir(exist_ok=True)
for name in ('wsm_build.py', 'guest_delivery.py', 'test_cleanup.py', 'README-TH.txt'):
    original = source.parent / 'Tools/WSMBuild' / name
    if original.is_file():
        shutil.copyfile(original, wsm_tools / name)
