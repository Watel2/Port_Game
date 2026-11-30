"""Publish verified files privately, streaming large files through bounded parts."""
import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path


def main():
    p = argparse.ArgumentParser()
    p.add_argument('repo')
    p.add_argument('tag')
    p.add_argument('folder', type=Path)
    p.add_argument('files', nargs='+')
    a = p.parse_args()
    assert json.loads(subprocess.check_output(['gh', 'api', 'repos/' + a.repo]))['private']
    sources = [a.folder / name for name in a.files]
    assert all(f.is_file() and f.name == name for f, name in zip(sources, a.files))
    lines = []
    for source in sources:
        with source.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        lines.append(digest + '  ' + source.name + '\n')
    (a.folder / 'SHA256SUMS.txt').write_text(''.join(lines))
    subprocess.run(['gh', 'release', 'create', a.tag, '-R', a.repo, '--title', a.tag,
                    '--notes', 'Private verified build files. Concatenate .part files in name order when present; verify SHA256SUMS.txt.', '--draft'], check=True)

    def upload(path):
        subprocess.run(['gh', 'release', 'upload', a.tag, str(path), '-R', a.repo], check=True)
        print('Uploaded', path.name, path.stat().st_size, flush=True)

    upload(a.folder / 'SHA256SUMS.txt')
    for source in sources:
        if source.stat().st_size < 2 * 1024**3:
            upload(source)
            continue
        with tempfile.TemporaryDirectory(prefix='ds2-upload-', dir=a.folder) as temporary, source.open('rb') as stream:
            number = 0
            while True:
                name = source.name + '.part.' + chr(97 + number // 26) + chr(97 + number % 26)
                part = Path(temporary) / name
                left, written = 1500000000, 0
                with part.open('wb') as out:
                    while left:
                        block = stream.read(min(left, 8 * 1024**2))
                        if not block:
                            break
                        out.write(block)
                        left -= len(block)
                        written += len(block)
                if not written:
                    part.unlink()
                    break
                upload(part)
                part.unlink()
                number += 1
    subprocess.run(['gh', 'release', 'edit', a.tag, '-R', a.repo, '--draft=false'], check=True)


if __name__ == '__main__':
    main()
