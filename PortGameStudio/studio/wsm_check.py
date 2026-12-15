"""Windows-only capability assessment before any WSM connection or game upload."""
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from . import core
from .build_inputs import UPSTREAM

VERSION=2


def locate_engine(root):
    for name in ('nxnative-demon','nxnative-sparking','nxnative'):
        repo=Path(root)/'Workspace'/name
        if not (repo/'dm/games/profile_guess.py').is_file():continue
        args=['git','-C',str(repo)]
        info=subprocess.run(args+['rev-parse','HEAD'],capture_output=True,text=True,creationflags=core.CREATE_FLAGS)
        if info.returncode or info.stdout.strip()!=UPSTREAM:continue
        clean=subprocess.run(args+['diff','--quiet','HEAD','--','dm/games/profile_guess.py','dm/tools','dm/gfx/tools'],creationflags=core.CREATE_FLAGS)
        if clean.returncode==0:return repo
    raise ValueError('No matching clean engine readers found; install the pinned engine source before checking WSM')


def stamp(report):
    out=core.io_path(report['output'])
    files=[out/'Documents/RomFS.img']+[p for p in sorted((out/'extract/ExeFS').iterdir()) if p.is_file()]
    files += [out/'Documents/aoc'/r['file'] for r in report.get('dlc',[])]
    return [dict(path=core.display_path(p),size=p.stat().st_size,mtime_ns=p.stat().st_mtime_ns) for p in files]


def analyze(root,report,ctx,force=False):
    ctx.check()
    result_path=core.io_path(report['output'])/'wsm-preflight.json'
    try:
        engine=locate_engine(root)
        identity=dict(version=VERSION,engine_commit=UPSTREAM,title_id=report['title_id'],build_id=report['build_id'],
                      romfs_sha256=report['romfs']['sha256'],dlc_sha256=[r['sha256'] for r in report.get('dlc',[])],files=stamp(report))
        if not force and result_path.is_file():
            cached=json.loads(result_path.read_text(encoding='utf-8'))
            if cached.get('identity')==identity:
                ctx.log('WSM local preflight cache: '+cached['status'])
                return cached
        request=Path(root)/'Workspace/WSM-Checks'/('probe-'+uuid.uuid4().hex+'.json')
        request.parent.mkdir(parents=True,exist_ok=True)
        request.write_text(json.dumps(report,ensure_ascii=True),encoding='utf-8')
        if getattr(sys,'frozen',False):
            args=[sys.executable,'--wsm-probe-engine',str(engine),'--wsm-probe-report',str(request)]
        else:
            args=[sys.executable,str(Path(__file__).with_name('wsm_probe.py')),str(engine),str(request)]
        ctx.progress(-1,'Checking shader/decoder requirements locally; no WSM upload')
        try:text=core.command(args,ctx,timeout=300)
        finally:request.unlink(missing_ok=True)
        result=json.loads(text.splitlines()[-1])
        result['identity']=identity
    except core.Cancelled:raise
    except Exception as error:
        result=dict(schema=1,status='unknown',guarantee=False,error=str(error))
    result_path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    ctx.log('WSM preflight: '+result['status'])
    return result


def describe(result):
    status=result.get('status')
    if status=='requires_apple_silicon':
        return 'พบขั้นตอน Decoder/Shader ที่ต้องใช้ Apple Silicon — WSM Intel นี้ทำไม่ครบ ให้เลือก GitHub Actions แบบ Apple Silicon'
    if status=='unknown':
        return 'ตรวจความเข้ากันได้ WSM ไม่ครบ — ยังไม่ส่งไฟล์: '+result.get('review_reason',result.get('error','ต้องตรวจเพิ่มเติม'))
    return 'ไม่พบข้อจำกัด Apple Silicon ที่ตัวตรวจรู้จัก — ไม่ใช่การรับประกันว่า Build หรือเล่นเกมสำเร็จ'
