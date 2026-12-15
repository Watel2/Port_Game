"""Handle Peanuts' first-import versus already-listed pack distinction."""
import hashlib
import posixpath
import re
from pathlib import Path
from peanuts_pc import validate_code_pack


def normalized(path):
    path = path.replace('/storage/emulated/0/', '/sdcard/', 1)
    return posixpath.normpath(path)


def manual_result(path, reason):
    return {'status': 'manual_pack_import_required', 'pack_ready': False,
            'message': reason + '\nเปิดหน้าเกมใน Peanuts > Storage > Import pack… แล้วเลือกแพ็กนี้\n' + path + '\nหลังนำเข้าเสร็จ ให้กด Android Prepare / Shader อีกครั้ง', 'path': path}


def prepare_hybrid(device, plan, allow_untested):
    if not plan.get('hybrid_remote'): raise ValueError('ส่ง dump/code pack ของ Hybrid ก่อน')
    if not plan['compatibility']['supported'] and not allow_untested: raise ValueError('ต้องยอมรับเวอร์ชันทดลองก่อน')
    root = plan['hybrid_remote']
    if not re.fullmatch(r'/sdcard/AndroidPortStudio/PeanutsHybrid/[0-9A-F]{16}/[0-9a-f]{16}', root): raise ValueError('ปลายทาง Hybrid ไม่ถูกต้อง')
    path = root + '/' + plan['title_id'] + '-work/android-pack'
    imported = device.ctl('import_pack', title_id=plan['title_id'], path=path)
    answer = imported['studio_result']
    reuse = False
    if answer.get('error') == 'built':
        status = device.ctl('status')
        game = next((g for g in status.get('library', []) if g.get('title_id') == plan['title_id'] and g.get('listed')), None)
        if not game or not game.get('pack') or normalized(game['pack']) != normalized(path):
            return manual_result(path, 'เกมนี้มีแพ็กอยู่แล้วคนละโฟลเดอร์ โปรแกรมเก็บแพ็กเดิมไว้และไม่เขียนทับอัตโนมัติ')
        local = Path(plan.get('pc_pack', ''))
        checked = validate_code_pack(local, plan)
        suffixes = ('.patched.bin', '.android.key', '.fixups.tsv', '.gates.tsv', '.sites.tsv', '.cuts.tsv', '.obs.tsv', '.changed.tsv')
        for module in checked['modules']:
            if not re.fullmatch(r'[A-Za-z0-9_.-]+', module): raise ValueError('Invalid module name')
            for suffix in suffixes:
                file = local / (module + suffix)
                if not file.is_file(): continue
                expected = hashlib.sha256(file.read_bytes()).hexdigest()
                found = device.run(['shell', 'sha256sum', path + '/' + file.name]).split()
                if not found or found[0].lower() != expected:
                    return manual_result(path, 'แพ็กโค้ดบนโทรศัพท์ต่างจากแพ็กบนคอม กรุณานำเข้าผ่าน Storage เพื่อให้ Peanuts ตรวจและยืนยันการเปลี่ยนแพ็ก')
        reuse = True
    elif not answer.get('ok'):
        raise ValueError('Peanuts ปฏิเสธการนำเข้าแพ็ก: ' + str(answer.get('message') or answer.get('error')))
    result = device.ctl('prepare', title_id=plan['title_id'])
    if result['studio_result'].get('error') in ('unknown_title', 'not_listed'):
        from peanuts_bridge import request_build
        result = request_build(device, plan, allow_untested)
    elif result['studio_result'].get('error') == 'wrong_version' and allow_untested:
        result = device.ctl('job', do='try_anyway', title_id=plan['title_id'])
    if not result['studio_result'].get('ok'):
        raise ValueError('Peanuts ยังเริ่ม Prepare ไม่ได้: ' + str(result['studio_result'].get('message')))
    job = result.get('job') or {}
    if job.get('title_id') == plan['title_id'] and job.get('state') == 'pending':
        result = device.ctl('job', do='resume', title_id=plan['title_id'])
        if not result['studio_result'].get('ok'):
            raise ValueError('Peanuts เตรียมงานแล้วแต่ยัง Start ไม่ได้: ' + str(result['studio_result'].get('message')))
    return {'status': 'android_prepare_requested', 'code_hashes_matched': reuse, 'pack_ready': False,
            'message': 'แพ็กโค้ดตรงกับคอม ใช้แพ็กเดิมและสั่ง Prepare แล้ว' if reuse else 'นำเข้าแพ็กและสั่ง Prepare แล้ว', 'device_status': result}
