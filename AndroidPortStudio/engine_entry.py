"""Run the upstream CLI in a separate, unfrozen Python interpreter."""
import os
import runpy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

repo = Path(sys.argv.pop(1)).resolve()
sys.path.insert(0, str(repo))
os.chdir(repo)
sys.argv[0] = 'porter'
# Compatibility fix for this pinned revision: a missing Android NDK is
# accidentally marked OK upstream. Keep doctor, downloader and port consistent.
from porter import toolchain
_original_checks = toolchain.checks
def checked_tools(*args, **kwargs):
    rows = _original_checks(*args, **kwargs)
    for row in rows:
        if row.name == 'Android NDK' and row.required and not row.path:
            row.ok = False
    return rows
toolchain.checks = checked_tools
from porter import datapack
from engine_compat import fix_datapack
fix_datapack(datapack)
from porter.upstream import nsp
_original_version = nsp.version_of
def cnmt_version(path):
    p = Path(path)
    try:
        rows = __import__('json').loads((p.parent / 'studio-cnmt.json').read_text(encoding='utf-8'))
        if p.name in rows: return rows[p.name]['version']
    except (OSError, ValueError, KeyError): pass
    return _original_version(path)
nsp.version_of = cnmt_version
if len(sys.argv) > 1 and sys.argv[1] == 'studio-inspect':
    from metadata_inspect import read_versions
    folder = sys.argv[2]
    keys = sys.argv[sys.argv.index('-k') + 1]
    dotnet = toolchain.find_dotnet()
    if not dotnet: raise RuntimeError('Install .NET SDK 10 from Engine settings before inspecting CNMT')
    try:
        read_versions(folder, keys, dotnet, Path(__file__).parent / 'tools/nx_extract/nx_extract.dll')
    except Exception as exc:
        print(__import__('json').dumps({'error': str(exc)}, ensure_ascii=False))
        sys.exit(2)
    sys.argv[1] = 'inspect'
runpy.run_module('porter', run_name='__main__')
