"""Export a completed device pack without copying private console files or saves."""
import hashlib
import json
import re
import shlex
from datetime import datetime
from pathlib import Path

GUIDE = '''วิธีติดตั้งบนโทรศัพท์ Android เครื่องอื่น — Peanuts

APK เป็น Peanuts Launcher ใช้ร่วมกันหลายเกม ไม่ใช่ APK standalone ของ nx2arm
Data/Dump คือข้อมูลเกม ส่วน Data/android-pack คือโค้ดและ Shader ที่ Build แล้ว
1. ติดตั้งไฟล์ APK ในโฟลเดอร์ APK และเปิด Peanuts
2. ตั้งค่า Keys และ Firmware ของคุณเองใน Peanuts
3. คัดลอก Data ทั้งชุดไปโฟลเดอร์ในโทรศัพท์ เช่น Games/ชื่อเกม/
4. ใน Peanuts > Settings > Library > Add folder เพิ่มโฟลเดอร์ที่มี Dump แล้ว Rescan
5. เปิดหน้าเกม > Storage > Import pack… เลือก Data/android-pack
6. ทำ Prepare หากแอปขอ และรอจน Ready to play ก่อนเปิดเกม
7. ตรวจ Readiness check และเลือก GPU driver ที่รองรับ Vulkan 1.3
   เครื่องที่ใช้ไดรเวอร์ระบบไม่ได้อาจต้องติดตั้ง Turnip ที่เหมาะกับ GPU ผ่าน Settings > GPU driver

เครื่องอื่นอาจต้องสร้าง Shader ใหม่ อย่าเปลี่ยนชื่อไฟล์ภายใน Dump หรือ android-pack
ไม่รับประกันความเข้ากันได้ทุก GPU / รุ่น Android
ชุดส่งออกไม่รวม Keys, Firmware, เซฟ หรือไดรเวอร์ของเครื่องเดิม
SHA256SUMS.txt ใช้ตรวจความครบถ้วนของไฟล์สำรอง
'''


def selection(status, plan):
    title = plan['title_id']
    job = status.get('job') or {}
    if job.get('title_id') != title or job.get('state') != 'done':
        raise ValueError('ต้อง Prepare เกมที่เลือกให้เสร็จ 100% บนโทรศัพท์ก่อนดึง APK + Data')
    game = next((g for g in status.get('library', []) if g.get('title_id') == title and g.get('listed')), None)
    if not game: raise ValueError('ไม่พบเกมที่เลือกในคลัง Peanuts')
    for key in ('game', 'pack'):
        path = game.get(key, '')
        if not path.startswith(('/sdcard/', '/storage/emulated/0/')) or '..' in path.split('/') or '\n' in path:
            raise ValueError('ส่งออกได้เฉพาะ Dump และ pack ในพื้นที่เก็บข้อมูลร่วมของโทรศัพท์')
    return game


def pull_verified(device, remote, target, emit):
    quoted = shlex.quote(remote.rstrip('/'))
    listing = device.run(['shell', 'find ' + quoted + ' -type f -exec sha256sum {} \\;'], timeout=1800)
    expected = {}
    for line in listing.splitlines():
        match = re.fullmatch(r'([0-9a-fA-F]{64})\s+(.+)', line)
        if not match: raise ValueError('อ่านรายการ SHA-256 จากโทรศัพท์ไม่สำเร็จ')
        relative = match[2][len(remote.rstrip('/')) + 1:]
        if not match[2].startswith(remote.rstrip('/') + '/') or '..' in relative.split('/'):
            raise ValueError('พาธไฟล์ส่งออกไม่ถูกต้อง')
        expected[relative] = match[1].lower()
    if not expected: raise ValueError('ไม่พบไฟล์ใน ' + remote)
    emit('กำลังดึง ' + target.name + ' (' + str(len(expected)) + ' ไฟล์)')
    device.run(['pull', remote, str(target)], timeout=7200)
    actual = {p.relative_to(target).as_posix(): p for p in target.rglob('*') if p.is_file()}
    if actual.keys() != expected.keys(): raise ValueError('จำนวนไฟล์ที่ดึงมาไม่ครบ')
    for name, file in actual.items():
        with file.open('rb') as stream: digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        if digest != expected[name]: raise ValueError('SHA-256 ไม่ตรง: ' + name)


def export_game(device, plan, output, emit):
    status = device.ctl('status')
    game = selection(status, plan)
    version = plan.get('compatibility', {}).get('profile', {}).get('builds', {}).get(plan['version'], plan['version'])
    name = re.sub(r'[^\w.-]+', '', plan.get('name', 'Game'))[:70] or 'Game'
    base = Path(output).resolve()
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    dest = base / (name + '-' + str(version) + '-Peanuts-' + stamp)
    partial = dest.with_name(dest.name + '.partial')
    (partial / 'APK').mkdir(parents=True)
    (partial / 'Data').mkdir()
    from peanuts_bridge import PACKAGE
    apks = device.run(['shell', 'pm', 'path', PACKAGE]).splitlines()
    if len(apks) != 1 or not apks[0].startswith('package:/data/app/'):
        raise ValueError('Launcher ต้องเป็น APK เดี่ยว จึงจะส่งออกด้วยปุ่มนี้ได้')
    pull = apks[0].removeprefix('package:')
    device.run(['pull', pull, str(partial / 'APK' / 'PeanutsNative.apk')], timeout=300)
    pull_verified(device, game['game'], partial / 'Data' / 'Dump', emit)
    pull_verified(device, game['pack'], partial / 'Data' / 'android-pack', emit)
    fields = dict(line.split('\t', 1) for line in (partial / 'Data/android-pack/pack.tsv').read_text().splitlines() if '\t' in line)
    if fields.get('title_id', '').upper() != plan['title_id'].upper() or fields.get('version') != plan['version'].lstrip('v'):
        raise ValueError('แพ็กบนโทรศัพท์ไม่ตรงกับ Title ID / เวอร์ชันที่เลือก')
    shader = fields.get('shaders', '')
    if not shader or '..' in shader.split('/') or shader.startswith('/') or not (partial / 'Data/android-pack' / shader).is_file():
        raise ValueError('แพ็กยังไม่มี Shader library ครบ')
    (partial / 'README-TH.txt').write_text(GUIDE, encoding='utf-8-sig')
    (partial / 'export.json').write_text(json.dumps({'title_id':plan['title_id'], 'name':plan['name'], 'version':version,
        'engine':'peanuts', 'launcher_version':status.get('app', {}).get('version'), 'hash_verified':True,
        'shader_portability':'May require Prepare on another GPU'}, ensure_ascii=False, indent=2), encoding='utf-8')
    entries = []
    for file in sorted(partial.rglob('*')):
        if file.is_file():
            with file.open('rb') as stream: digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            entries.append(digest + '  ' + file.relative_to(partial).as_posix())
    (partial / 'SHA256SUMS.txt').write_text('\n'.join(entries) + '\n', encoding='utf-8')
    partial.rename(dest)
    return {'status':'export_complete', 'output':str(dest), 'files':len(entries), 'hash_verified':True,
            'message':'ดึง APK + Data ครบแล้ว พร้อม README-TH.txt และ SHA256SUMS.txt'}
