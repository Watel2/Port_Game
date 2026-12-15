"""PC code preparation with an explicit hand-off to Peanuts' Android shader path."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
import backend as b

SOURCE_SHA = '9f8fb438d99d2688b6aa160d42cfb8327c96c826d8343e5df0263e29bef15dbc'


def say(message):
    print(json.dumps({'ev': 'say', 'msg': message}, ensure_ascii=False), flush=True)


def run(args, log, env=None):
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open('w', encoding='utf-8') as output:
        process = subprocess.Popen(list(map(str, args)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   env=env, encoding='utf-8', errors='replace', creationflags=0x08000000)
        for line in process.stdout:
            output.write(line); output.flush()
            say(line.rstrip()[:600])
        code = process.wait()
    if code: raise ValueError(f'ขั้นตอนบนคอมไม่สำเร็จ (exit {code}) ดู {log}')


def engine_source(root, destination):
    archive = root / 'assets/peanuts/peanuts-source.zip'
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SOURCE_SHA:
        raise ValueError('Peanuts source archive checksum ไม่ถูกต้อง')
    marker = destination / 'STUDIO-SOURCE-SHA256'
    if marker.is_file() and marker.read_text().strip() == SOURCE_SHA:
        return destination
    if destination.exists() and any(destination.iterdir()):
        raise ValueError('โฟลเดอร์ Peanuts engine มีไฟล์ที่ยังไม่ได้ยืนยัน เลือก workspace ใหม่')
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as source:
        for entry in source.infolist():
            if not (destination / entry.filename).resolve().is_relative_to(destination.resolve()):
                raise ValueError('Unsafe source archive path')
        source.extractall(destination)
    marker.write_text(SOURCE_SHA)
    return destination


def link_tree(source, destination):
    destination.mkdir(parents=True, exist_ok=True)
    for parent, _, files in os.walk(source):
        for name in files:
            src = Path(parent) / name
            dst = destination / src.relative_to(source)
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists():
                if not os.path.samefile(src, dst): raise ValueError('ไฟล์ dump cache ไม่ตรงกับ extraction')
            else: os.link(b.longpath(src), b.longpath(dst))


def read_pack(path):
    rows = [line.split('\t') for line in Path(path).read_text(encoding='utf-8').splitlines() if line and not line.startswith('#')]
    return rows


def validate_code_pack(pack, plan):
    rows = read_pack(pack / 'pack.tsv')
    get = lambda name: next((r[1] for r in rows if r[0] == name and len(r) > 1), '')
    if get('title_id').upper() != plan['title_id'] or get('version') != plan['version'].removeprefix('v') or get('target') != 'android':
        raise ValueError('Peanuts pack identity ไม่ตรงกับอินพุต')
    mods = get('modules').split()
    if not mods or any(not (pack / (m + suffix)).is_file() for m in mods for suffix in ('.patched.bin', '.android.key', '.fixups.tsv')):
        raise ValueError('Peanuts converted-code pack ยังไม่ครบ')
    shader = get('shaders')
    return {'modules': mods, 'shaders_ready': bool(shader and (pack / shader).is_file())}


def prepare_pc(root, engine, plan, keys, jobs, allow_untested):
    if not plan['compatibility']['supported'] and not allow_untested:
        raise ValueError('เวอร์ชันไม่ตรงโปรไฟล์ Peanuts ต้องยอมรับการทดลองก่อน')
    keys = Path(keys)
    if not keys.is_file(): raise ValueError('ไม่พบ prod.keys ที่เลือก')
    project = Path(plan['plan']).parent
    pc = project / 'PC'; pc.mkdir(exist_ok=True)
    for row in plan['sources']:
        stat = os.stat(b.longpath(row['input']))
        if (stat.st_size, stat.st_mtime_ns) != (row['size'], row['mtime']): raise ValueError('อินพุตเกมเปลี่ยน กรุณาตรวจและเตรียมใหม่')
    # CNMT verified during inspection: do not infer versions from a shortened name.
    cnmt = plan.get('cnmt')
    if not cnmt: raise ValueError('Plan รุ่นเก่า: กดตรวจและเตรียมอินพุต Peanuts ใหม่ก่อน')
    entries = []
    for n, row in enumerate(plan['sources']):
        matches = [v for k, v in cnmt.items() if k.startswith(f'part{n:04d}')]
        if len(matches) != 1: raise ValueError('CNMT mapping ไม่ตรงกับรายการไฟล์')
        entries.append((Path(row['input']), matches[0]['contents']))
    bases = [p for p, cs in entries if any(c['type'] == 'Application' and c['title_id'] == plan['title_id'] for c in cs)]
    if len(bases) != 1: raise ValueError('ต้องเลือก Base เกมเดียว ห้าม Base ซ้ำ')
    version = int(plan['version'][1:]); base = bases[0]
    updates = [p for p, cs in entries if any(c['type'] == 'Patch' and c['version'] == version for c in cs)]
    update = updates[0] if updates else None
    fingerprint = hashlib.sha256(json.dumps(plan['sources'], sort_keys=True).encode()).hexdigest()
    extracted = pc / 'extracted'; stamp = pc / 'extraction.json'
    reusable = stamp.is_file() and stamp.read_text() == fingerprint and (extracted / 'ExeFS/main.npdm').is_file() and (extracted / 'RomFS').is_dir()
    if not reusable and shutil.disk_usage(pc).free < max(8 * 2**30, plan['bytes'] * 1.3):
        raise ValueError('พื้นที่ไม่พอสำหรับ Peanuts PC extraction: ต้องมีอย่างน้อยประมาณ 1.3 เท่าของอินพุต หรือ 8 GB')
    source = engine_source(root, Path(engine).resolve().parent / 'peanuts-engine-663e598b3c93')
    sys.path.insert(0, str(Path(engine).resolve()))
    from porter import toolchain
    dotnet = toolchain.find_dotnet()
    if not dotnet: raise ValueError('ต้องติดตั้ง .NET SDK 10 ก่อนเตรียม dump บนคอม')
    extractor = pc / 'tools/nx_extract.dll'
    if not extractor.is_file():
        say('PC • เตรียมเครื่องมืออ่านเกม')
        run([dotnet, 'build', Path(engine) / 'nxnative/dm/tools/nx_extract/nx_extract.csproj', '-c', 'Release', '-o', extractor.parent, '--nologo'], pc / 'logs/extractor.log')
    if not reusable:
        say('PC • แตก Base + Update เป็น merged dump เวอร์ชันจริง ' + plan['version'])
        if update == base:
            args = [dotnet, extractor, keys, '--merged', base, extracted, '--version', str(version)]
        else: args = [dotnet, extractor, keys, base, update or '-', extracted]
        run(args, pc / 'logs/extract.log')
        stamp.write_text(fingerprint)
    else: say('PC • ใช้ extraction cache เดิม')
    dump = pc / 'Dump'
    package = dump / 'updates' / str(version) if version else dump / 'base'
    link_tree(extracted / 'ExeFS', package / 'exefs')
    link_tree(extracted / 'RomFS', package / 'romfs')
    for path, contents in entries:
        for content in contents:
            if content['type'] != 'AddOnContent': continue
            tid = content['title_id']
            if not __import__('re').fullmatch(r'[0-9A-F]{16}', tid): raise ValueError('Invalid DLC ID')
            target = dump / 'dlc' / tid / str(content['version']) / 'romfs'
            done = target.parent / 'extracted.ok'
            if not done.is_file():
                say('PC • เตรียม DLC ' + tid)
                run([dotnet, extractor, keys, '--aoc', path, target, tid], pc / f'logs/aoc-{tid}.log')
                done.write_text(fingerprint)
    out = pc / (plan['title_id'] + '-work') / 'android-pack'
    say('PC • Peanuts rewrite / pack code; Shader จะเตรียมบน Android')
    env = os.environ.copy(); env['PYTHONUTF8'] = '1'; env['GIT_CEILING_DIRECTORIES'] = str(source.parent)
    run([sys.executable, source / 'scripts/pack_android.py', dump, '--version', str(version), '--out', out,
         '-j', str(jobs), '--no-shaders'], pc / 'logs/pack-code.log', env)
    result = validate_code_pack(out, plan)
    plan.update(mode='hybrid', pc_dump=str(dump), pc_pack=str(out), pc_code_ready=True,
                shaders_ready=result['shaders_ready'], pack_ready=False, status='pc_code_ready',
                hybrid_remote='/sdcard/AndroidPortStudio/PeanutsHybrid/' + plan['title_id'] + '/' + project.name)
    Path(plan['plan']).write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding='utf-8')
    return plan


def send_hybrid(device, plan):
    if not plan.get('pc_code_ready'): raise ValueError('Build Peanuts บนคอมก่อนส่งแพ็ก')
    dump = Path(plan['pc_dump']); pack = Path(plan['pc_pack'])
    validate_code_pack(pack, plan)
    root = plan['hybrid_remote']
    import re
    if not re.fullmatch(r'/sdcard/AndroidPortStudio/PeanutsHybrid/[0-9A-F]{16}/[0-9a-f]{16}', root): raise ValueError('Invalid hybrid destination')
    size = sum(p.stat().st_size for parent in (dump, pack) for p in parent.rglob('*') if p.is_file())
    disk = device.run(['shell', 'df', '-k', '/sdcard']).splitlines()[-1].split()
    if int(disk[3]) * 1024 < size + 4 * 2**30: raise ValueError('พื้นที่ Android ไม่พอสำหรับ dump / code pack และ Shader')
    device.run(['shell', 'mkdir', '-p', root])
    say('ADB • ส่ง dump แยกของ Peanuts Hybrid')
    device.run(['push', '--sync', '-a', b.longpath(dump), root + '/'], timeout=7200)
    work = root + '/' + plan['title_id'] + '-work'
    device.run(['shell', 'mkdir', '-p', work])
    say('ADB • ส่ง converted-code pack จากคอม')
    device.run(['push', '--sync', '-a', b.longpath(pack), work + '/'], timeout=1800)
    plan.update(status='hybrid_on_device', hybrid_serial=device.serial, pack_ready=False)
    Path(plan['plan']).write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding='utf-8')
    return {'status': plan['status'], 'dump': root + '/Dump', 'pack': work + '/android-pack',
            'next': 'เลือก Game folder นี้ใน Peanuts แล้วนำเข้าแพ็กและ Prepare; เครื่องจะตรวจ reuse code ก่อนแปล Shader', 'pack_ready': False}
