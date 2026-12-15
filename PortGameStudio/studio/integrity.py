"""Read-only NSP/PFS0 container bounds and NCA content-address checks (no keys)."""
import hashlib
import re
import struct
from pathlib import Path


def check_nsp(path, ctx, path_adapter=lambda value: Path(value)):
    source = path_adapter(path)
    total = source.stat().st_size
    with source.open('rb') as stream:
        head = stream.read(16)
        if len(head) != 16 or head[:4] != b'PFS0':
            raise ValueError('ต้องเป็นไฟล์ NSP/PFS0 แบบไม่บีบอัด')
        count, names_size, _ = struct.unpack_from('<III', head, 4)
        if not 0 < count <= 100000 or names_size > 64 * 1024**2:
            raise ValueError('PFS0 header ไม่ถูกต้อง')
        table = stream.read(count * 24)
        names = stream.read(names_size)
        if len(table) != count * 24 or len(names) != names_size:
            raise ValueError('NSP ขาดส่วน directory หรือชื่อไฟล์')
        start = 16 + count * 24 + names_size
        entries = []
        for index in range(count):
            offset, size, name_offset, _ = struct.unpack_from('<QQII', table, index * 24)
            if name_offset >= len(names) or start + offset + size > total:
                raise ValueError('NSP มี entry เลยขอบไฟล์ (อาจคัดลอกไม่ครบ)')
            tail = names[name_offset:]
            if b'\0' not in tail:
                raise ValueError('PFS0 filename ไม่สมบูรณ์')
            name = tail.split(b'\0', 1)[0].decode('utf-8', errors='strict')
            if re.fullmatch(r'[0-9a-fA-F]{32}(?:\.cnmt)?\.nca', name):
                entries.append((name, start + offset, size))
        if not entries:
            raise ValueError('ไม่พบ NCA content-addressed ใน NSP')
        records = []
        content_size = sum(size for _, _, size in entries)
        read = 0
        for name, offset, size in entries:
            ctx.check()
            stream.seek(offset)
            remaining = size
            digest = hashlib.sha256()
            while remaining:
                ctx.check()
                block = stream.read(min(8 * 1024**2, remaining))
                if not block:
                    raise ValueError('อ่าน NCA ได้ไม่ครบ')
                digest.update(block)
                remaining -= len(block)
                read += len(block)
                ctx.progress(read / max(content_size, 1) * 100, 'ตรวจ NCA SHA-256 • ' + source.name)
            sha = digest.hexdigest()
            expected = name[:32].lower()
            records.append(dict(name=name, bytes=size, sha256=sha, expected_content_id=expected,
                                matches_content_id=sha[:32] == expected))
        return dict(source=str(path), bytes=total, container_bounds_valid=True, nca=records,
                    all_content_ids_match=all(r['matches_content_id'] for r in records),
                    note='Checks the raw NCA content ID; a mismatch can also result from intentional repacking/header edits. This does not repair game data.')
