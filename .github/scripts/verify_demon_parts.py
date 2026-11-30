"""Verify all input parts; accept Windows or Unix checksum text line endings."""
import hashlib
import re
import sys
from pathlib import Path

folder = Path(sys.argv[1]).resolve()
records = []
for line in (folder / 'SHA256SUMS.txt').read_text(encoding='utf-8-sig').splitlines():
    if not line.strip():
        continue
    fields = line.split()
    assert len(fields) == 2 and re.fullmatch('[0-9a-f]{64}', fields[0])
    assert re.fullmatch(r'demon-input\.part\.\d{3}', fields[1])
    records.append(fields)
assert records and [name for _, name in records] == [f'demon-input.part.{n:03d}' for n in range(len(records))]
assert {name for _, name in records} == {p.name for p in folder.glob('demon-input.part.*')}
for expected, name in records:
    with (folder / name).open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    assert actual == expected, name + ': checksum mismatch'
    print(name + ': OK', flush=True)
