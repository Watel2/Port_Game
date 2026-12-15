"""Restore ordinary script-directory imports for the isolated embedded runtime.

Upstream runs helper scripts with sys.executable. CPython's embeddable _pth
mode omits the script's own directory, unlike a regular Python installation.
Only the existing entry script directory is added; no global PYTHONPATH.
"""
import sys
from pathlib import Path

if sys.argv and sys.argv[0] and not sys.argv[0].startswith('-'):
    entry = Path(sys.argv[0]).resolve()
    if entry.is_file():
        directory = str(entry.parent)
        if directory not in sys.path:
            sys.path.insert(0, directory)
