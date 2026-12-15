"""Peanuts Launcher adapter. Original dumps stay separate from nx2arm outputs."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import uuid
import zipfile
from pathlib import Path
import backend as b

PACKAGE = 'dev.nxnative.android.peanuts'
APK_SHA = '48ca2bc9b3f3faa42f789f774a9604ad0f58bfa07232942197d9fb36547acda8'
VERSION = '0.1.11'
SOURCE = '663e598b3c9381410eae6ba66be1afe7dbf587ce'
ROOT = b.ROOT


def emit(message):
    print(json.dumps({'ev': 'say', 'msg': message}, ensure_ascii=False), flush=True)


def catalogue():
    return json.loads((ROOT / 'assets/peanuts/catalogue.json').read_text(encoding='utf-8'))


def check_version(title, version):
    profile = catalogue()['games'].get(title.upper())
    if not profile:
        return {'supported': False, 'reason': 'ไม่มีโปรไฟล์เกมนี้ใน Peanuts release ที่แนบมา', 'tested': []}
    tested = list(profile['builds'])
    return {'supported': version in tested, 'reason': '' if version in tested else 'เวอร์ชันเกมไม่ตรงโปรไฟล์ Peanuts: เป็นการทดลอง', 'tested': tested, 'profile': profile}


def make_plan(engine, staged, name):
    staged = Path(staged).resolve()
    rows = json.loads((staged / 'sources.json').read_text(encoding='utf-8'))
    cnmt = json.loads((staged / 'studio-cnmt.json').read_text(encoding='utf-8'))
    apps = {r['title_id'] for v in cnmt.values() for r in v['contents'] if r['type'] == 'Application'}
    if len(apps) != 1: raise ValueError('ต้องมี Base ของเกมเดียว ตรวจข้อมูลเกมใหม่ก่อน')
    title = apps.pop()
    patches = [r['version'] for v in cnmt.values() for r in v['contents'] if r['type'] == 'Patch']
    version = 'v' + str(max(patches or [0]))
    check = check_version(title, version)
    if not check.get('profile'): raise ValueError(check['reason'])
    for row in rows:
        stat = os.stat(b.longpath(row['path']))
        if (stat.st_size, stat.st_mtime_ns) != (row['size'], row['mtime']):
            raise ValueError('ไฟล์ต้นฉบับเปลี่ยน กรุณาสแกนใหม่')
    project = Path(engine).resolve().parent / 'PeanutsStudio' / title / b.signature(rows)
    project.mkdir(parents=True, exist_ok=True)
    plan = {'engine': 'peanuts', 'release': VERSION, 'source': SOURCE, 'title_id': title,
            'name': name, 'version': version, 'compatibility': check, 'sources': rows,
            'bytes': sum(r['size'] for r in rows), 'remote': '/sdcard/AndroidPortStudio/Peanuts/' + title + '/' + b.signature(rows),
            'plan': str(project / 'peanuts-plan.json'), 'status': 'inputs_prepared', 'pack_ready': False, 'cnmt': cnmt}
    inputs = project / 'Input'; inputs.mkdir(exist_ok=True)
    for n, row in enumerate(rows):
        tags = ''.join(re.findall(r'\[(?:v\d+|[0-9a-fA-F]{16})\]', row['name'], re.IGNORECASE))
        dest = inputs / f'part{n:04d}{tags}{Path(row["name"]).suffix.lower()}'
        if dest.exists():
            if not os.path.samefile(b.longpath(dest), b.longpath(row['path'])):
                raise ValueError('Hardlink เดิมไม่ตรงต้นฉบับ')
        else:
            try: os.link(b.longpath(row['path']), b.longpath(dest))
            except OSError as exc: raise ValueError('Peanuts workspace ต้องอยู่ไดรฟ์เดียวกับเกมเพื่อสร้าง hardlink') from exc
        row['input'] = str(dest)
    Path(plan['plan']).write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding='utf-8')
    return plan


def verify_apk():
    apk = ROOT / f'assets/peanuts/PeanutsNative-{VERSION}.apk'
    if hashlib.sha256(apk.read_bytes()).hexdigest() != APK_SHA:
        raise ValueError('Peanuts APK checksum ไม่ตรง release ที่ตรวจแล้ว')
    with zipfile.ZipFile(apk) as archive:
        if archive.testzip(): raise ValueError('Peanuts APK CRC failed')
        if 'lib/arm64-v8a/libnxhost.so' not in archive.namelist(): raise ValueError('ไม่พบ ARM64 Host')
    return apk


class Device:
    def __init__(self, engine, serial):
        if not serial or not re.fullmatch(r'[A-Za-z0-9_.:\-]+', serial): raise ValueError('เลือกอุปกรณ์ Android ก่อน')
        sys.path.insert(0, str(Path(engine).resolve()))
        from porter import toolchain
        self.adb = toolchain.find_adb()
        if not self.adb: raise ValueError('ไม่พบ ADB กดติดตั้งเครื่องมือก่อน')
        self.serial = serial
        if self.run(['get-state']).strip() != 'device': raise ValueError('อุปกรณ์ยังไม่อนุญาต USB debugging')

    def run(self, args, timeout=90):
        run = subprocess.run([str(self.adb), '-s', self.serial, *map(str, args)],
                             capture_output=True, encoding='utf-8', errors='replace', timeout=timeout, creationflags=0x08000000)
        if run.returncode: raise ValueError((run.stderr or run.stdout)[-1800:])
        return run.stdout

    def installed(self):
        return 'package:' in self.run(['shell', 'pm', 'path', PACKAGE])

    def ctl(self, command, **params):
        token = uuid.uuid4().hex
        args = ['shell', 'am', 'start', '-n', PACKAGE + '/dev.peanuts.ctl.Command', '--es', 'cmd', command, '--es', 'id', token]
        for key, value in params.items(): args += ['--es', key, str(value)]
        self.run(args)
        for _ in range(40):
            try:
                status = json.loads(self.run(['shell', 'cat', '/sdcard/Android/data/' + PACKAGE + '/files/ctl/status.json']))
                results = [status.get('last_result', {}), *status.get('results', [])]
                result = next((r for r in results if r.get('id') == token and not r.get('pending')), None)
                if result:
                    status['studio_result'] = result
                    return status
            except (ValueError, json.JSONDecodeError): pass
            time.sleep(.25)
        raise ValueError('Peanuts ยังไม่ตอบคำสั่ง กรุณาปลดล็อกเครื่องและเปิด Launcher ก่อน')


def load_plan(path):
    p = Path(path).resolve()
    plan = json.loads(p.read_text(encoding='utf-8'))
    if plan.get('engine') != 'peanuts' or not re.fullmatch(r'[0-9A-F]{16}', plan.get('title_id', '')):
        raise ValueError('ไม่ใช่ Peanuts plan ที่ถูกต้อง')
    expected = '/sdcard/AndroidPortStudio/Peanuts/' + plan['title_id'] + '/'
    if not re.fullmatch(re.escape(expected) + r'[0-9a-f]{16}', plan.get('remote', '')):
        raise ValueError('ปลายทางส่งไฟล์ไม่ถูกต้อง')
    for row in plan.get('sources', []):
        item = Path(row.get('input', '')).resolve()
        if not item.is_relative_to(p.parent / 'Input') or item.suffix.lower() not in b.EXTENSIONS:
            raise ValueError('ไฟล์อินพุตไม่อยู่ใน Peanuts project ที่เลือก')
    return plan


def send_inputs(device, plan, allow_untested):
    if not plan['compatibility']['supported'] and not allow_untested:
        raise ValueError('เวอร์ชันไม่ตรงโปรไฟล์ ต้องยอมรับโหมดทดลองก่อนส่ง')
    for row in plan['sources']:
        st = os.stat(b.longpath(row['input']))
        if (st.st_size, st.st_mtime_ns) != (row['size'], row['mtime']): raise ValueError('ไฟล์เกมเปลี่ยน กรุณาเตรียมอินพุตใหม่')
    disk = device.run(['shell', 'df', '-k', '/sdcard']).splitlines()[-1].split()
    if len(disk) < 4 or not disk[3].isdigit(): raise ValueError('อ่านพื้นที่ว่าง Android ไม่ได้')
    if int(disk[3]) * 1024 < plan['bytes'] * 2 + 4 * 2**30:
        raise ValueError('Android ต้องมีพื้นที่สำหรับอินพุตและการเตรียมเกมอย่างน้อยสองเท่าของเกม + 4 GB')
    device.run(['shell', 'mkdir', '-p', plan['remote']])
    done = 0
    for row in plan['sources']:
        target = plan['remote'] + '/' + Path(row['input']).name
        emit('กำลังส่ง ' + row['name'])
        # adb --sync resumes at whole-file granularity; no game or save folder is removed.
        device.run(['push', '--sync', '-a', b.longpath(row['input']), target], timeout=7200)
        size = device.run(['shell', 'stat', '-c', '%s', target]).strip()
        if size != str(row['size']): raise ValueError('ขนาดไฟล์บน Android ไม่ตรง: ' + row['name'])
        done += row['size']
        print(json.dumps({'ev': 'progress', 'frac': done / plan['bytes'], 'name': row['name']}), flush=True)
    plan.update(status='inputs_on_device', serial=device.serial, pack_ready=False)
    Path(plan['plan']).write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding='utf-8')
    return {'status': plan['status'], 'remote': plan['remote'], 'bytes': done, 'pack_ready': False,
            'next': 'เปิด Peanuts เลือกโฟลเดอร์นี้เป็น Game folder ตั้งค่า Keys/Firmware ของตนเอง แล้วตรวจ Build'}


def send_setup(device, keys, firmware):
    keys = Path(keys)
    firmware = Path(firmware)
    if not keys.is_file() or keys.name.lower() != 'prod.keys': raise ValueError('เลือก prod.keys ที่มีอยู่จริง')
    if firmware.is_dir():
        ncas = sorted(firmware.glob('*.nca'))
        if not ncas: raise ValueError('โฟลเดอร์ Firmware ต้องมีไฟล์ NCA อยู่ด้านในโดยตรง')
        fingerprint = hashlib.sha256(''.join(f'{p.name}:{p.stat().st_size}' for p in ncas).encode()).hexdigest()[:12]
    elif firmware.is_file() and firmware.suffix.lower() == '.zip':
        with zipfile.ZipFile(firmware) as z:
            if not any(n.lower().endswith('.nca') for n in z.namelist()): raise ValueError('ZIP ไม่มีไฟล์ Firmware NCA')
        fingerprint = hashlib.sha256(firmware.read_bytes()).hexdigest()[:12]
    else: raise ValueError('เลือกโฟลเดอร์หรือ ZIP ของ Firmware')
    base = '/sdcard/AndroidPortStudio/Setup'
    remote = base + '/Firmware-' + fingerprint + ('.zip' if firmware.is_file() else '')
    device.run(['shell', 'mkdir', '-p', base])
    emit('ส่งไฟล์ตั้งค่าเฉพาะอุปกรณ์ที่เลือก ไม่แสดงเนื้อหาคีย์')
    device.run(['push', '-a', b.longpath(keys), base + '/prod.keys'], timeout=120)
    device.run(['push', '-a', b.longpath(firmware), remote], timeout=1800)
    return {'status': 'setup_files_sent', 'keys_path': base + '/prod.keys', 'firmware_path': remote,
            'next': 'เลือกไฟล์เหล่านี้ใน Peanuts Settings > Console; คีย์ไม่รวมอยู่ในชุดโปรแกรมหรือรายงาน'}


def request_build(device, plan, allow_untested):
    if not plan['compatibility']['supported'] and not allow_untested:
        raise ValueError('ต้องยอมรับโหมดทดลองเวอร์ชันไม่ตรงก่อน')
    result = device.ctl('build', title_id=plan['title_id'])
    if result['studio_result'].get('error') == 'wrong_version' and allow_untested:
        # Official interface's explicit answer to "Build anyway?"; never relabel a dump.
        result = device.ctl('job', do='try_anyway', title_id=plan['title_id'])
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['plan', 'pc-build', 'hybrid-send', 'hybrid-prepare', 'export', 'pause', 'resume', 'install', 'send', 'setup-files', 'open', 'status', 'build', 'logs'])
    parser.add_argument('--engine', required=True); parser.add_argument('--device', default='')
    parser.add_argument('--staged'); parser.add_argument('--name', default='Game'); parser.add_argument('--plan'); parser.add_argument('--allow-untested', action='store_true')
    parser.add_argument('--keys', default=''); parser.add_argument('--firmware', default='')
    parser.add_argument('--jobs', type=int, default=2)
    parser.add_argument('--output', default='C:/Port_Game/Output_APK')
    args = parser.parse_args()
    try:
        if args.action == 'plan': result = make_plan(args.engine, args.staged, args.name)
        elif args.action == 'pc-build':
            from peanuts_pc import prepare_pc
            result = prepare_pc(ROOT, args.engine, load_plan(args.plan), args.keys, max(1, args.jobs), args.allow_untested)
        else:
            device = Device(args.engine, args.device)
            if args.action == 'install':
                apk = verify_apk(); emit('ติดตั้ง Peanuts ' + VERSION + ' • ' + PACKAGE)
                device.run(['install', '-r', str(apk)], timeout=240)
                if not device.installed(): raise ValueError('ไม่พบ Launcher หลังติดตั้ง')
                result = {'status': 'launcher_installed', 'package': PACKAGE, 'version': VERSION, 'bytes': apk.stat().st_size}
            elif args.action == 'send': result = send_inputs(device, load_plan(args.plan), args.allow_untested)
            elif args.action == 'hybrid-send':
                from peanuts_pc import send_hybrid
                plan = load_plan(args.plan)
                if not plan['compatibility']['supported'] and not args.allow_untested: raise ValueError('ต้องยอมรับเวอร์ชันทดลองก่อนส่ง')
                result = send_hybrid(device, plan)
            elif args.action == 'export':
                from peanuts_export import export_game
                result = export_game(device, load_plan(args.plan), args.output, emit)
            elif args.action == 'hybrid-prepare':
                from peanuts_handoff import prepare_hybrid
                plan = load_plan(args.plan)
                result = prepare_hybrid(device, plan, args.allow_untested)
            elif args.action in ('pause', 'resume'):
                params = {'do': args.action}
                if args.plan: params['title_id'] = load_plan(args.plan)['title_id']
                result = device.ctl('job', **params)
                if not result['studio_result'].get('ok'): raise ValueError(json.dumps(result['studio_result'], ensure_ascii=False))
            elif args.action == 'setup-files': result = send_setup(device, args.keys, args.firmware)
            elif args.action == 'open':
                device.run(['shell', 'am', 'start', '-n', PACKAGE + '/dev.nxnative.android.MainActivity'])
                result = {'status': 'launcher_opened'}
            elif args.action == 'build':
                plan = load_plan(args.plan)
                result = request_build(device, plan, args.allow_untested)
                if not result['studio_result'].get('ok'):
                    error = result['studio_result'].get('error')
                    reasons = {'no_firmware': 'Peanuts ยังอ่าน Firmware ไม่สำเร็จ ตรวจ Settings > Console และใช้ Firmware ที่ตรงกับคีย์ของคุณ',
                               'no_keys': 'Peanuts ยังไม่ได้ตั้งค่าคีย์ที่อ่านได้ ตรวจ Settings > Console',
                               'wrong_version': 'เวอร์ชันเกมไม่ตรงโปรไฟล์ Peanuts โปรดดูคำเตือนบนหน้าเกมในมือถือก่อนทดลอง',
                               'unknown_title': 'Peanuts ยังไม่พบเกมในคลัง เลือก Game folder บนมือถือแล้ว Rescan ก่อน'}
                    raise ValueError(reasons.get(error, '') + '\n' + json.dumps(result['studio_result'], ensure_ascii=False))
            else:
                result = device.ctl('status')
                if args.plan:
                    path = Path(args.plan).parent / 'peanuts-device-status.json'
                    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'ev': 'peanuts_result', 'result': result}, ensure_ascii=False), flush=True)
    except Exception as exc:
        emit('[RED] ' + str(exc)); return 1
    return 0


if __name__ == '__main__': sys.exit(main())
