"""Filesystem safety and the real nx2arm subprocess contract."""
import hashlib
import json
import os
import re
import sys
import zipfile
from pathlib import Path

REVISION = '18a440dc1f28038309ed2ac76df87ae1e3d73ade'
ROOT = Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).parent
EXTENSIONS = {'.nsp', '.xci', '.nsz', '.xcz'}


def longpath(path):
    p = str(Path(path).resolve())
    if os.name == 'nt' and not p.startswith('\\\\?\\'):
        return '\\\\?\\UNC\\' + p[2:] if p.startswith('\\\\') else '\\\\?\\' + p
    return p


def scan(folder):
    root = Path(folder).resolve()
    if not root.is_dir():
        raise ValueError('ไม่พบโฟลเดอร์เกม')
    rows = []
    for parent, dirs, files in os.walk(longpath(root)):
        dirs[:] = [d for d in dirs if not (d.lower() in {'romfs', 'aoc', 'mods', 'output', 'logs', '.git', '.gamedump'} or d.lower().endswith(('-work', '_build')))]
        for name in sorted(files):
            if Path(name).suffix.lower() in EXTENSIONS:
                p = Path(parent) / name
                st = p.stat()
                rows.append({'path': str(p), 'name': name, 'size': st.st_size, 'mtime': st.st_mtime_ns})
                if len(rows) > 512:
                    raise ValueError('พบเกิน 512 ไฟล์ กรุณาเลือกโฟลเดอร์เกมให้แคบลง')
    return rows


def signature(rows):
    return hashlib.sha256(('staging-v2:' + json.dumps(rows, sort_keys=True)).encode()).hexdigest()[:16]


def stage(engine, project, rows):
    if not rows:
        raise ValueError('เลือกไฟล์ Base / Update / DLC ก่อน')
    for row in rows:
        st = os.stat(longpath(row['path']))
        if (st.st_size, st.st_mtime_ns) != (row['size'], row['mtime']):
            raise ValueError('ไฟล์ต้นฉบับเปลี่ยนแล้ว กรุณาสแกนและตรวจใหม่')
    dest = Path(engine) / '.gamedump' / project / ('input-' + signature(rows))
    dest.mkdir(parents=True, exist_ok=True)
    for n, row in enumerate(rows):
        # Upstream uses [vN] to select the update profile. Keep metadata tags
        # while shortening the descriptive name; never silently lose versions.
        tags = ''.join(re.findall(r'\[(?:v\d+|[0-9a-fA-F]{16})\]', row['name'], re.IGNORECASE))
        target = dest / f'part{n:04d}{tags}{Path(row["path"]).suffix.lower()}'
        if target.exists():
            if not os.path.samefile(longpath(target), longpath(row['path'])):
                raise ValueError('ไฟล์ staging ไม่ตรงกับต้นฉบับ กรุณาใช้โฟลเดอร์งานใหม่')
        else:
            try:
                os.link(longpath(row['path']), longpath(target))
            except OSError as e:
                raise ValueError('สร้าง hardlink ไม่สำเร็จ: วาง Engine และเกมบนไดรฟ์ NTFS เดียวกัน ไม่คัดลอกเกมขนาดใหญ่โดยอัตโนมัติ') from e
    (dest / 'sources.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')
    return dest


def command(settings, args):
    runtime = ROOT / 'runtime' / 'python.exe'
    if not runtime.is_file():
        raise ValueError('ไม่พบ Python runtime กรุณาใช้โฟลเดอร์โปรแกรมครบชุด')
    if args and args[0] == 'peanuts':
        return [str(runtime), str(ROOT / 'peanuts_bridge.py'), *map(str, args[1:]), '--engine', settings['engine']]
    engine = Path(settings['engine'])
    if not (engine / 'porter' / 'cli.py').is_file():
        raise ValueError('ยังไม่ได้ติดตั้ง Engine กดติดตั้ง Engine ก่อน')
    return [str(runtime), str(ROOT / 'engine_entry.py'), str(engine), *map(str, args)]


def environment(settings):
    env = os.environ.copy()
    env['NX2A_HOME'] = str(Path(settings['engine']).parent / 'android-studio-state')
    env['PYTHONUTF8'] = '1'
    env['PYTHONUNBUFFERED'] = '1'
    return env


def install_engine(destination):
    dest = Path(destination)
    if (dest / 'porter' / 'cli.py').is_file():
        return 'ใช้ Engine ที่มีอยู่: ' + str(dest)
    if dest.exists() and any(dest.iterdir()):
        raise ValueError('ปลายทางมีไฟล์อยู่แล้ว กรุณาเลือกโฟลเดอร์ Engine ว่าง')
    archive = ROOT / 'assets' / 'nx2arm-engine.zip'
    meta = json.loads((ROOT / 'assets' / 'engine.json').read_text())
    if hashlib.sha256(archive.read_bytes()).hexdigest() != meta['sha256']:
        raise ValueError('Engine archive checksum ไม่ถูกต้อง')
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        for entry in z.infolist():
            resolved = (dest / entry.filename).resolve()
            if not resolved.is_relative_to(dest.resolve()):
                raise ValueError('Unsafe archive path')
        z.extractall(dest)
    (dest / 'ANDROID-STUDIO-REVISION').write_text(meta['revision'])
    return 'ติดตั้ง Engine แล้ว: ' + str(dest)


def parse_json(text):
    return json.loads(text.strip())


def verify_result(result):
    apk = Path(result.get('apk', ''))
    data = Path(result.get('data', ''))
    if not apk.is_file() or apk.suffix.lower() != '.apk':
        raise ValueError('Build ไม่ได้ส่งคืน APK ที่มีอยู่จริง')
    with zipfile.ZipFile(apk) as z:
        names = z.namelist()
        if 'AndroidManifest.xml' not in names or not any(x.startswith('lib/arm64-v8a/') for x in names):
            raise ValueError('APK ไม่มี Manifest หรือ native ARM64 library')
        bad = z.testzip()
        if bad:
            raise ValueError('APK CRC failed: ' + bad)
    manifest = data / 'nx2a-data.json'
    if not manifest.is_file():
        raise ValueError('ไม่พบ nx2a-data.json ใน Data pack')
    metadata = json.loads(manifest.read_text(encoding='utf-8'))
    for key in ('title_id', 'package', 'version'):
        if result.get(key) and str(metadata.get(key, '')).lower() != str(result[key]).lower():
            raise ValueError('APK และ Data pack ไม่ตรงกัน: ' + key)
    return {'apk': str(apk), 'data': str(data), 'bytes': apk.stat().st_size, **result}


def install_args(result, serial):
    if not serial:
        raise ValueError('เลือกอุปกรณ์ Android ที่อนุญาต USB debugging ก่อน')
    return ['install', result['data'], '--apk', result['apk'], '--device', serial, '--progress', 'json']


def safe_name(name):
    return re.sub(r'[^\w-]+', '-', name, flags=re.UNICODE).strip('-')[:64] or 'Game'


def failure_message(text, code, logfile):
    messages = []
    for line in text.splitlines():
        try:
            event = json.loads(line)
            if isinstance(event, dict) and event.get('ev') == 'say':
                messages.append(str(event.get('msg', '')))
        except ValueError:
            pass
    reason = next((m for m in reversed(messages) if '[RED]' in m), '')
    if 'shaders need preparation' in reason and ('connect' in reason or 'needs adb' in reason):
        return ('รออุปกรณ์ Android เพื่อเตรียม Shader\n\n'
                'Engine ต้องรันตัวถอด Shader ของเกมบน Android ผ่าน ADB ในขั้น Build นี้\n'
                '1. ต่ออุปกรณ์ Android ARM64 ผ่าน USB\n'
                '2. เปิด USB debugging และอนุญาตคอมพิวเตอร์บนอุปกรณ์\n'
                '3. หน้าอุปกรณ์ Android กดค้นหา แล้วเลือกอุปกรณ์สถานะ device\n'
                '4. กลับมากด Build อีกครั้ง โดยเก็บโฟลเดอร์งานเดิมไว้เพื่อใช้ cache\n\n'
                'iPhone ใช้แทน Android ในขั้นตอนนี้ไม่ได้ และเกมยังอยู่ในโหมดทดลอง\n'
                'บันทึก: ' + logfile)
    return f'งานไม่สำเร็จ (exit {code})\n' + (reason.replace('[RED]', '').strip() or text[-1500:]) + '\nบันทึก: ' + logfile
