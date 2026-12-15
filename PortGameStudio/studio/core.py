"""Local preparation, pinned normal-build dispatch and verified delivery. No shell commands."""
import concurrent.futures
import hashlib
import json
import os
import plistlib
import queue
import re
import shutil
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.request
import uuid
import zipfile
from pathlib import Path, PurePosixPath

from .profiles import BY_ID, normal_inputs, download_filename

CREATE_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
PACKAGE_EXT = {".nsp", ".nsz", ".xci", ".xcz"}


def io_path(path):
    """Use Win32 extended-length paths without changing machine registry settings."""
    value = os.fspath(path)
    if os.name != "nt":
        return Path(value)
    if value.startswith("\\\\?\\"):
        return Path(value)
    absolute = os.path.abspath(value)
    if absolute.startswith("\\\\"):
        return Path("\\\\?\\UNC\\" + absolute[2:])
    return Path("\\\\?\\" + absolute)


def display_path(path):
    value = os.fspath(path)
    if value.startswith("\\\\?\\UNC\\"):
        return "\\\\" + value[8:]
    return value[4:] if value.startswith("\\\\?\\") else value


def command_arg(value):
    text = str(value)
    # Native extraction also needs the extended form, not just Python's stat/open.
    if os.name == "nt" and len(text) >= 248 and (re.match(r"^[A-Za-z]:[\\/]", text) or text.startswith("\\\\")):
        return str(io_path(text))
    return text


class Cancelled(RuntimeError):
    pass


def redact(text):
    return re.sub(r"(?:github_pat_|gh[pousr]_)[A-Za-z0-9_]+", "[REDACTED]", str(text))


def size_text(value):
    value = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:,.1f} {unit}" if unit != "B" else f"{int(value):,} B"
        value /= 1024


class Context:
    def __init__(self, log=lambda text: None, progress=lambda value, text: None, cancel=None):
        self.log = log
        self.progress = progress
        self.cancel = cancel or threading.Event()

    def check(self):
        if self.cancel.is_set():
            raise Cancelled("ยกเลิกงานในเครื่องแล้ว; ไฟล์ต้นฉบับยังอยู่ครบ")


def command(args, ctx=None, cwd=None, timeout=3600):
    ctx = ctx or Context()
    ctx.check()
    proc = subprocess.Popen([command_arg(a) for a in args], cwd=cwd, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                            creationflags=CREATE_FLAGS)
    lines = queue.Queue()

    def read():
        for raw in iter(proc.stdout.readline, b""):
            lines.put(raw.decode("utf-8", errors="replace").rstrip())
        lines.put(None)

    threading.Thread(target=read, daemon=True).start()
    result, start, ended = [], time.monotonic(), False
    try:
        while not ended:
            ctx.check()
            if time.monotonic() - start > timeout:
                raise TimeoutError("คำสั่งใช้เวลาเกินกำหนด")
            try:
                line = lines.get(timeout=.15)
            except queue.Empty:
                continue
            if line is None:
                ended = True
            else:
                clean = redact(line)
                result.append(clean)
                ctx.log(clean)
        code = proc.wait(timeout=10)
        if code:
            raise RuntimeError(f"{Path(str(args[0])).name} ออกจากงานด้วยรหัส {code}\n" + "\n".join(result[-15:]))
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        proc.stdout.close()
    return "\n".join(result)


def gh_path():
    value = shutil.which("gh")
    if value:
        return value
    path = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "GitHub CLI/gh.exe"
    if path.is_file():
        return str(path)
    raise RuntimeError("ไม่พบ GitHub CLI (gh) กรุณาติดตั้ง GitHub CLI แล้วเปิดโปรแกรมใหม่")


def validate_repo(repo):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo or ""):
        raise ValueError("Repository ต้องเป็น owner/repository")
    return repo


def gh_json(endpoint, ctx=None):
    # gh responses can be large JSON; never render them into the user log.
    local = Context(cancel=ctx.cancel if ctx else None)
    return json.loads(command([gh_path(), "api", endpoint], local, timeout=120))


def scan_packages(folder, title_id="", ctx=None):
    ctx = ctx or Context()
    root = io_path(folder)
    if not root.is_dir():
        raise ValueError("ไม่พบโฟลเดอร์เกม")
    found = []
    def walk_error(error):
        raise RuntimeError("อ่านโฟลเดอร์ไม่สำเร็จ: " + display_path(error.filename or root)) from error

    for parent, dirs, files in os.walk(root, followlinks=False, onerror=walk_error):
        ctx.check()
        dirs[:] = [d for d in dirs if not d.startswith(".") and not d.lower().endswith(("-work", "_work", "_build", "_survey"))
                   and d.lower() not in {"workspace", "output_ipa", "node_modules", "extracted"}]
        for name in files:
            p = Path(parent) / name
            if p.suffix.lower() not in PACKAGE_EXT or p.is_symlink():
                continue
            match = re.search(r"(?<![0-9a-f])(01[0-9a-f]{14})(?![0-9a-f])", name, re.I)
            ver = re.search(r"\[v(\d+)\]", name, re.I)
            ident = match[1].upper() if match else ""
            stat = p.stat()
            found.append(dict(path=display_path(p), name=name, title_id=ident, package=int(ver[1]) if ver else None, mtime_ns=stat.st_mtime_ns,
                              size=stat.st_size, kind=classify_id(ident, title_id), verified=False))
            if len(found) > 10000:
                raise ValueError("พบแพ็กเกจเกิน 10,000 ไฟล์ กรุณาเลือกโฟลเดอร์เกมเดียว")
    if not title_id:
        candidates = {r["title_id"] for r in found if r["title_id"] and int(r["title_id"], 16) % 0x1000 == 0}
        if len(candidates) == 1:
            title_id = candidates.pop()
            for row in found:
                row["kind"] = classify_id(row["title_id"], title_id)
            ctx.log("Title ID เบื้องต้นจากชื่อไฟล์: " + title_id + " • ต้องตรวจ metadata เพื่อยืนยัน")
    ctx.log(f"พบแพ็กเกจ {len(found)} ไฟล์ • ข้อมูลเบื้องต้นอ่านจากชื่อไฟล์")
    return sorted(found, key=lambda x: (x["kind"], x["name"].casefold()))


def classify_id(ident, base):
    if not ident or not base:
        return "Unknown"
    if int(ident, 16) == int(base, 16):
        return "Base"
    if int(ident, 16) == int(base, 16) + 0x800:
        return "Update"
    delta = int(ident, 16) - int(base, 16)
    return "DLC" if 0x1000 < delta <= 0x1fff else "Other"


def extractor(root):
    p = io_path(root) / "Workspace/nxnative-win/nx_extract.exe"
    if not p.is_file():
        raise ValueError("ไม่พบ nx_extract.exe ใน Workspace/nxnative-win")
    return p


def inspect_packages(root, keys, records, title_id, ctx, expand=True):
    """Inspect containers, exposing each CNMT content even inside a combined XCI.

    Preparation rechecks only the selected content (expand=False), so a Base,
    Patch and several DLC in the same physical file retain their chosen roles.
    """
    keys = io_path(keys)
    if not keys.is_file() or keys.name.lower() != "prod.keys":
        raise ValueError("กรุณาเลือกไฟล์ prod.keys ที่มีอยู่ในเครื่อง")
    if not records:
        raise ValueError("ยังไม่มีแพ็กเกจให้ตรวจ")
    unique = list({r["path"]: r for r in records}.values())
    metadata = {}
    for offset in range(0, len(unique), 10):
        batch = unique[offset:offset + 10]
        text = command([extractor(root), keys, "--contents", *[r["path"] for r in batch]], ctx)
        contents, index = {}, None
        for line in text.splitlines():
            p = re.match(r"package (\d+) ", line)
            c = re.match(r"content (\w+) ([0-9a-fA-F]{16}) (\d+)", line)
            if p:
                index = int(p[1])
            elif c and index is not None:
                contents.setdefault(index, []).append((c[1], c[2].upper(), int(c[3])))
        for i, row in enumerate(batch):
            values = list(dict.fromkeys(contents.get(i, [])))
            if not values:
                raise ValueError(f"อ่าน metadata ไม่ได้: {row['name']}")
            metadata[row["path"]] = values
        ctx.progress(min(100, (offset + len(batch)) / len(unique) * 100), "กำลังตรวจ metadata ของ NSP / XCI")
    if not title_id:
        candidates = {v[1] for values in metadata.values() for v in values if v[0] == "Application"}
        if len(candidates) == 1:
            title_id = candidates.pop()
            ctx.log("Title ID จาก metadata ภายในแพ็กเกจ: " + title_id)
    output = []
    for row in unique if expand else records:
        values = metadata[row["path"]]
        if expand:
            chosen = values
        else:
            chosen = [v for v in values if v[1] == row["title_id"]
                      and (row.get("package") is None or v[2] == row["package"])]
            if len(chosen) != 1:
                raise ValueError("รายการที่เลือกไม่ตรงกับ metadata ปัจจุบัน กรุณาตรวจ metadata ใหม่: " + row["name"])
        current = io_path(row["path"]).stat()
        for value in chosen:
            kind = {"Application": "Base", "Patch": "Update", "AddOnContent": "DLC"}.get(value[0], "Other")
            if title_id and classify_id(value[1], title_id) not in {"Base", "Update", "DLC"}:
                kind = "Other"
            output.append(dict(row, kind=kind, title_id=value[1], package=value[2], size=current.st_size,
                               mtime_ns=current.st_mtime_ns, verified=True, contents=values,
                               container=Path(row["path"]).suffix[1:].upper()))
    ctx.log("ตรวจ CNMT metadata แล้ว; ยังไม่ใช่การยืนยันว่าพอร์ตเล่นบน iOS ได้")
    return output


def sha_file(path, ctx=None):
    ctx = ctx or Context()
    path = io_path(path)
    h, done = hashlib.sha256(), 0
    size = Path(path).stat().st_size
    with Path(path).open("rb") as f:
        while block := f.read(8 * 1024 * 1024):
            ctx.check()
            h.update(block)
            done += len(block)
            ctx.progress(done / max(size, 1) * 100, "ตรวจ SHA-256 • " + size_text(done))
    return h.hexdigest()


def check_romfs(path):
    """Validate image bounds without claiming a full-content hash check."""
    path = io_path(path)
    with path.open("rb") as f:
        header = f.read(32)
        if len(header) != 32:
            raise ValueError("RomFS image มี header ไม่ครบ")
        magic, offset, length, count = struct.unpack("<8sQQQ", header)
        if magic != b"DMROMFS1" or not count or count > 10000000 or offset < 32 or length < count * 24 or offset + length != path.stat().st_size:
            raise ValueError("RomFS image มีโครงสร้างไม่สมบูรณ์")
        f.seek(offset)
        root = f.read(24)
        _, _, _, _, kind, flags = struct.unpack("<QQIHBB", root)
        if kind != 0 or flags:
            raise ValueError("RomFS root entry ไม่ถูกต้อง")
    return {"bytes": path.stat().st_size, "entries": count}


def image_identity(path):
    """nxnative identity: FNV word-mix of the header/index, not a content SHA."""
    path = io_path(path)
    details = check_romfs(path)
    value = 0xcbf29ce484222325
    with Path(path).open("rb") as stream:
        head = stream.read(32)
        _, offset, length, _ = struct.unpack("<8sQQQ", head)
        stream.seek(offset)
        blocks = [head]
        remaining = length
        while blocks or remaining:
            if blocks:
                block = blocks.pop()
            else:
                block = stream.read(min(8 * 1024**2, remaining))
                if not block:
                    raise ValueError("RomFS index ขาดหาย")
                remaining -= len(block)
            if len(block) % 8:
                block += b"\0" * (8 - len(block) % 8)
            for word, in struct.iter_unpack("<Q", block):
                value = ((value ^ word) * 0x100000001b3) & ((1 << 64) - 1)
    return {"size": details["bytes"], "index": f"{value:016x}"}


def parse_romfs_identity(text, profile):
    words = text.split()
    if not words or words[0] != "DMROMFSID1":
        raise ValueError("ตัวระบุ RomFS ใน IPA ไม่ถูกต้อง")
    fields = dict(w.split("=", 1) for w in words[1:] if "=" in w)
    if (fields.get("title", "").upper() != profile.id or fields.get("version") != profile.version
            or fields.get("build") != f"v{profile.package}" or not re.fullmatch(r"[0-9a-f]{16}", fields.get("index", ""))
            or not fields.get("size", "").isdigit() or int(fields["size"]) <= 0):
        raise ValueError("ตัวระบุ RomFS เป็นคนละเกม/เวอร์ชันหรือมีข้อมูลไม่ครบ")
    return {"size": int(fields["size"]), "index": fields["index"]}


def prepare_data(root, keys, title, base, update, dlcs, ctx):
    if not re.fullmatch(r"01[0-9A-Fa-f]{14}", title):
        raise ValueError("Title ID ไม่ถูกต้อง")
    title = title.upper()
    profile = BY_ID.get(title)
    if profile and profile.multi_program:
        raise ValueError("Lunar มีหลายโปรแกรม รุ่นนี้ยังไม่เตรียมข้อมูลใหม่อัตโนมัติ ใช้ชุดแยก Data ที่มีอยู่และ Workflow ของ Lunar ได้")
    if not base or base["kind"] != "Base" or base["title_id"] != title:
        raise ValueError("เลือก Base ที่ตรงกับ Title ID")
    selected = [base] + ([update] if update else []) + dlcs
    inspected = inspect_packages(root, keys, selected, title, ctx, expand=False)
    if any(r["kind"] not in {"Base", "Update", "DLC"} for r in inspected):
        raise ValueError("มีแพ็กเกจต่างเกมปะปนอยู่ กรุณาตรวจรายการใหม่")
    if inspected[0]["kind"] != "Base" or (update and inspected[1]["kind"] != "Update"):
        raise ValueError("ประเภท Base/Update ไม่ตรงกับ metadata")
    if len([v for v in inspected[0].get("contents", []) if v[0] == "Application"]) > 1:
        raise ValueError("แพ็กเกจมีหลาย Application ต้องเตรียมโปรไฟล์หลายโปรแกรมก่อน")
    dlc_records = inspected[2 if update else 1:]
    ids = [r["title_id"] for r in dlc_records]
    if len(set(ids)) != len(ids):
        raise ValueError("มี DLC Title ID ซ้ำ กรุณาเลือกเพียงไฟล์เดียวต่อรายการ")
    for r in dlc_records:
        if r["kind"] != "DLC":
            raise ValueError("รายการ DLC มีไฟล์ที่ไม่ใช่ AddOnContent")
    required = int(sum({r["path"]: r["size"] for r in selected}.values()) * 1.4)
    parent = io_path(base["path"]).parent / (title + "-work") / "studio"
    parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(parent).free < required:
        raise ValueError("พื้นที่ว่างน้อยกว่าที่ประเมินไว้ " + size_text(required))
    out = parent / (time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6])
    out.mkdir()
    (out / "status.json").write_text(json.dumps({"complete": False}), encoding="utf-8")
    ctx.log("พื้นที่เตรียมข้อมูล: " + str(out))
    ctx.progress(-1, "รวม Base + Update เป็น RomFS")
    command([extractor(root), keys, base["path"], update["path"] if update else "-", out / "extract",
             "--romfs-image", "--app", title], ctx, timeout=6 * 3600)
    image = out / "extract/RomFS.img"
    romfs = check_romfs(image)
    docs = out / "Documents"
    docs.mkdir()
    image.rename(docs / "RomFS.img")
    aoc = docs / "aoc"
    aoc.mkdir()
    records = []
    for i, row in enumerate(dlc_records):
        ctx.check()
        index = int(row["title_id"], 16) - int(title, 16) - 0x1000
        if not 1 <= index <= 0xfff:
            raise ValueError("DLC index อยู่นอกขอบเขตที่รองรับ")
        target = aoc / f"{index}.img"
        command([extractor(root), keys, "--aoc", row["path"], target, row["title_id"], "--romfs-image"], ctx)
        details = check_romfs(target)
        records.append(dict(title_id=row["title_id"], index=index, file=target.name, bytes=details["bytes"], sha256=sha_file(target)))
        ctx.progress((i + 1) / len(dlc_records) * 100, f"เตรียม DLC {i + 1}/{len(dlc_records)}")
    main = out / "extract/ExeFS/main"
    build_id = ""
    if main.is_file():
        with main.open("rb") as f:
            head = f.read(96)
        if head[:4] == b"NSO0":
            build_id = head[0x40:0x50].hex()
    version = ""
    nacp = out / "extract/control.nacp"
    if nacp.is_file():
        with nacp.open("rb") as f:
            f.seek(0x3060)
            version = f.read(16).split(b"\0")[0].decode("utf-8", errors="replace")
    digest = sha_file(docs / "RomFS.img", ctx)
    identity = image_identity(docs / "RomFS.img")
    report = dict(title_id=title, version=version, package=inspected[1 if update else 0]["package"],
                  build_id=build_id, romfs=dict(romfs, sha256=digest, identity=identity), dlc=records, sources=inspected,
                  complete=True, device_tested=False, output=display_path(out))
    for name, data in (("report.json", report), ("dlc-manifest.json", records), ("status.json", {"complete": True})):
        (out / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "SHA256SUMS.txt").write_text(digest + "  Documents/RomFS.img\n", encoding="ascii")
    (out / "README-TH.txt").write_text("ชุดข้อมูลแยกสำหรับ iOS\nวาง RomFS.img และ aoc ที่ราก Documents ของแอป\n"
                                      "ผลตรวจนี้ยืนยันไฟล์ข้อมูล ไม่ยืนยันการเล่นบนอุปกรณ์จริง\n"
                                      "การ Build ใน Studio ใช้ชุดอินพุตที่เตรียมไว้บน GitHub แยกจากงานเตรียม Data นี้\n", encoding="utf-8")
    ctx.progress(100, "เตรียม RomFS และ DLC สำเร็จ")
    return report


def github_status(repo, storage, ctx):
    validate_repo(repo)
    validate_repo(storage)
    account = gh_json("user", ctx)
    source = gh_json("repos/" + repo, ctx)
    private = gh_json("repos/" + storage, ctx)
    if not private.get("private"):
        raise ValueError("Repository เก็บอินพุต/IPA ต้องเป็น Private")
    return {"login": account["login"], "repo": source["full_name"], "branch": source["default_branch"],
            "storage": private["full_name"], "private": True}


def preflight(repo, storage, profile, ctx):
    status = github_status(repo, storage, ctx)
    workflow = gh_json(f"repos/{repo}/actions/workflows/{profile.workflow}", ctx)
    if workflow.get("state") != "active":
        raise ValueError("Workflow ยังไม่ active")
    release = gh_json(f"repos/{storage}/releases/tags/{profile.input_tag}", ctx)
    names = {a["name"] for a in release.get("assets", [])}
    if profile.input_asset not in names:
        raise ValueError("ไม่พบชุดอินพุต Build ที่ Workflow ต้องการ")
    ctx.log(f"GitHub: {status['login']} • {repo} • {profile.workflow}")
    ctx.log(f"อินพุตที่เตรียมไว้: {profile.version} / v{profile.package}; ไม่มีสูตรและไม่มี Mod")
    return status


def dispatch(repo, storage, profile, ctx, inspected=None):
    status = preflight(repo, storage, profile, ctx)
    if inspected:
        for row in inspected:
            stat = io_path(row["path"]).stat()
            if stat.st_size != row["size"] or stat.st_mtime_ns != row.get("mtime_ns"):
                raise ValueError("ไฟล์เกมเปลี่ยนหลังการตรวจ กรุณาสแกนและตรวจ metadata ใหม่")
        updates = [r for r in inspected if r["kind"] == "Update"]
        if updates and not any(r["verified"] and r["package"] == profile.package and r["title_id"] == f"{int(profile.id,16)+0x800:016X}" for r in updates):
            raise ValueError("Update ในโครงการไม่ตรงกับชุด Build ที่เตรียมไว้ กรุณาตรวจ metadata หรือเปลี่ยนโครงการ")
    # Snapshot first. Never guess an ID from the newest run belonging to another user/job.
    before = gh_json(f"repos/{repo}/actions/workflows/{profile.workflow}/runs?event=workflow_dispatch&per_page=30", ctx)
    known = {r["id"] for r in before["workflow_runs"]}
    args = [gh_path(), "workflow", "run", profile.workflow, "-R", repo, "--ref", status["branch"]]
    for name, value in normal_inputs(profile).items():
        args.extend(["-f", f"{name}={value}"])
    command(args, ctx, timeout=120)
    # Dispatch is already sent; do not re-dispatch if discovery fails or the window is closed.
    quiet = Context()
    for _ in range(12):
        time.sleep(2)
        current = gh_json(f"repos/{repo}/actions/workflows/{profile.workflow}/runs?event=workflow_dispatch&per_page=30", quiet)
        matches = [r for r in current["workflow_runs"] if r["id"] not in known
                   and r.get("actor", {}).get("login") == status["login"] and r["head_branch"] == status["branch"]]
        if len(matches) == 1:
            run = matches[0]
            return {"run_id": run["id"], "url": run["html_url"], "status": run["status"], "conclusion": run.get("conclusion"),
                    "repo": repo, "storage": storage, "profile": profile.id, "attempt": run.get("run_attempt", 1)}
        if len(matches) > 1:
            break
    return {"run_id": None, "status": "needs_run_id", "repo": repo, "storage": storage, "profile": profile.id,
            "url": f"https://github.com/{repo}/actions/workflows/{profile.workflow}"}


def run_status(repo, run_id, ctx):
    validate_repo(repo)
    run_id = int(run_id)
    info = gh_json(f"repos/{repo}/actions/runs/{run_id}", ctx)
    jobs = gh_json(f"repos/{repo}/actions/runs/{run_id}/jobs?per_page=100", ctx)
    active = [s["name"] for j in jobs["jobs"] for s in j.get("steps", []) if s["status"] == "in_progress"]
    reason = ''
    if info['status'] == 'completed' and info.get('conclusion') == 'failure':
        failed = [j for j in jobs['jobs'] if j.get('conclusion') == 'failure']
        for job in failed:
            check = re.search(r'/check-runs/(\d+)$', job.get('check_run_url', ''))
            if check:
                try:
                    notes = gh_json(f'repos/{repo}/check-runs/{check[1]}/annotations?per_page=100', ctx)
                    useful = [n for n in notes if n.get('annotation_level') == 'failure'
                              and not n.get('message', '').startswith('Process completed with exit code')]
                    useful.sort(key=lambda n: n.get('title') != 'Studio build failed')
                    if useful:
                        reason = '\n'.join(n['message'] for n in useful[:3])[:3000]
                        break
                except (OSError, ValueError, RuntimeError):
                    pass  # Status still works when annotation access is unavailable.
        if not reason:
            steps = [s['name'] for j in failed for s in j.get('steps', []) if s.get('conclusion') == 'failure']
            reason = 'ไม่ผ่านขั้นตอน: ' + ' / '.join(steps) if steps else 'GitHub Build ไม่สำเร็จ โปรดเปิด Log ของงาน'
    return dict(run_id=run_id, url=info["html_url"], status=info["status"], conclusion=info.get("conclusion"),
                attempt=info.get("run_attempt", 1), step=" / ".join(active), workflow_path=info.get("path", ""), failure_reason=reason)


def validate_ipa(path, profile, ctx, expected_sha=None, expected_romfs=None,
                 expected_bundle=None, allow_loose_icons=False):
    path = io_path(path)
    actual = sha_file(path, ctx)
    if expected_sha and actual.lower() != expected_sha.lower():
        raise ValueError("SHA-256 ของ IPA ไม่ตรงกับไฟล์บน GitHub")
    ctx.progress(-1, "ตรวจโครงสร้างและ CRC ของ IPA")
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        plists = [n for n in names if re.fullmatch(r"Payload/[^/]+\.app/Info.plist", n)]
        if len(plists) != 1:
            raise ValueError("IPA ต้องมีแอปหลักหนึ่งแอป")
        app = plists[0].rsplit("/", 1)[0] + "/"
        info = plistlib.loads(z.read(plists[0]))
        executable = str(info.get("CFBundleExecutable", ""))
        if not executable or PurePosixPath(executable).name != executable or "\\" in executable:
            raise ValueError("ชื่อ executable ไม่ปลอดภัย")
        expected_bundle = expected_bundle or "org.nxnative." + profile.id.lower() + (".separatedata" if profile.multi_program else "")
        if info.get("CFBundleIdentifier") != expected_bundle or info.get("CFBundleShortVersionString") != profile.version:
            raise ValueError("IPA คนละเกม/เวอร์ชันกับโปรไฟล์ที่เลือก")
        if info.get("DTPlatformName") != "iphoneos":
            raise ValueError("IPA ไม่ใช่บิลด์สำหรับอุปกรณ์ iOS")
        with z.open(app + executable) as stream:
            head = stream.read(32)
            if len(head) != 32 or struct.unpack_from("<II", head) != (0xfeedfacf, 0x100000c):
                raise ValueError("Executable ไม่ใช่ Mach-O arm64")
            fields = struct.unpack("<IiiIIIII", head)
            commands, command_bytes = fields[4:6]
            if commands > 10000 or command_bytes > 16 * 1024**2:
                raise ValueError("Mach-O load commands ไม่ถูกต้อง")
            raw = stream.read(command_bytes)
            if len(raw) != command_bytes:
                raise ValueError("Mach-O load commands ขาดหาย")
            cursor, ios = 0, False
            for _ in range(commands):
                if cursor + 8 > len(raw):
                    raise ValueError("Mach-O load command ไม่ครบ")
                cmd, length = struct.unpack_from("<II", raw, cursor)
                if length < 8 or cursor + length > len(raw):
                    raise ValueError("ขนาด Mach-O load command ไม่ถูกต้อง")
                if cmd == 0x32 and length >= 24:
                    ios = struct.unpack_from("<I", raw, cursor + 8)[0] == 2
                cursor += length
            if not ios:
                raise ValueError("Mach-O ไม่ได้ระบุแพลตฟอร์ม iOS สำหรับอุปกรณ์จริง")
        if any(n.lower() == (app + "romfs.img").lower() or n.startswith(app + "romfs/") or n.startswith(app + "aoc/")
               or re.fullmatch(re.escape(app) + r"p\d+/romfs\.img", n, re.I) for n in names):
            raise ValueError("ชุดที่เลือกไม่ใช่ IPA แบบแยก Data/DLC")
        if profile.multi_program and app + "dm/programs.txt" not in names:
            raise ValueError("IPA Lunar ไม่มีรายการโปรแกรม")
        icons = info.get('CFBundleIcons', {}).get('CFBundlePrimaryIcon', {}).get('CFBundleIconFiles', [])
        loose_icon = allow_loose_icons and bool(icons) and any(
            n.startswith(app) and n.lower().endswith('.png') and any(
                PurePosixPath(n).stem.startswith(PurePosixPath(str(icon)).stem) for icon in icons)
            for n in names)
        if not info.get("UIFileSharingEnabled") or not (app + "Assets.car" in names or loose_icon):
            raise ValueError("IPA ไม่มี File Sharing หรือไอคอนที่แพ็กไว้")
        if not profile.multi_program and app + "romfs.id" not in names:
            raise ValueError("IPA ไม่มีตัวระบุ RomFS สำหรับชุดข้อมูลแยก")
        identity = parse_romfs_identity(z.read(app + "romfs.id").decode("ascii"), profile) if not profile.multi_program else None
        if expected_romfs and identity != expected_romfs:
            raise ValueError("IPA ผ่านการอ่าน แต่ตัวระบุ RomFS ไม่ตรงกับ Data ที่เตรียมไว้สำหรับโครงการนี้")
        if any(n.lower().startswith((app + "mods/").lower()) for n in names):
            raise ValueError("พบ Mod ที่ฝังไว้ใน IPA; ต้องใช้บิลด์ปกติ")
        # Read through ZipExtFile so CRC is checked, with cancellation between chunks.
        for index, entry in enumerate(z.infolist()):
            ctx.check()
            if not entry.is_dir():
                with z.open(entry) as stream:
                    tail = b""
                    while block := stream.read(4 * 1024**2):
                        ctx.check()
                        if entry.filename == app + executable:
                            sample = tail + block
                            if any(marker in sample for marker in (b"[mhr-money]", b"[pw4-cheats]", b"[cheat-menu]")):
                                raise ValueError("พบเมนูสูตรจากชุดเดิมใน executable; รุ่นแรกนี้รับเฉพาะบิลด์ปกติ")
                            tail = sample[-32:]
            if index % 512 == 0:
                ctx.progress(index / max(len(names), 1) * 100, f"ตรวจ CRC • {index:,}/{len(names):,} ไฟล์")
    ctx.check()
    return dict(file=Path(path).name, bytes=Path(path).stat().st_size, sha256=actual,
                remote_sha256_matched=bool(expected_sha), version=profile.version,
                title_id=profile.id, bundle_id=info["CFBundleIdentifier"], minimum_os=info.get("MinimumOSVersion"),
                romfs_identity=identity, prepared_data_matched=True if expected_romfs else None,
                credit=str(info.get("DMBuildCredit", "")),
                device_tested=False, build_mode="normal", verified_at=time.strftime("%Y-%m-%dT%H:%M:%S"))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def private_location(storage, asset_id, token):
    req = urllib.request.Request(f"https://api.github.com/repos/{validate_repo(storage)}/releases/assets/{int(asset_id)}?nonce={time.time_ns()}",
                                 headers={"Authorization": "Bearer " + token, "Accept": "application/octet-stream", "User-Agent": "PortGameStudio"})
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=40) as response:
            # GitHub permits a direct 200 as well as a redirect. Small assets are handled separately.
            body = response.read(64 * 1024**2 + 1)
            if len(body) > 64 * 1024**2:
                raise ValueError("GitHub ส่งไฟล์ใหญ่โดยไม่ redirect; หยุดเพื่อไม่ใช้หน่วยความจำเกิน")
            return None, body
    except urllib.error.HTTPError as e:
        location = e.headers.get("Location", "")
        if e.code == 302 and location.startswith("https://"):
            return location, None
        raise RuntimeError(f"ดาวน์โหลด Private Release ไม่สำเร็จ (HTTP {e.code})") from None


def read_small_asset(storage, asset, token):
    if asset["size"] > 1024 * 1024:
        raise ValueError("ไฟล์ checksum ใหญ่ผิดปกติ")
    url, body = private_location(storage, asset["id"], token)
    if body is not None:
        return body
    with urllib.request.urlopen(url, timeout=40) as response:
        return response.read(1024 * 1024 + 1)


def read_range(url, start, end, ctx):
    for attempt in range(3):
        ctx.check()
        try:
            req = urllib.request.Request(url, headers={"Range": f"bytes={start}-{end}", "User-Agent": "PortGameStudio"})
            with urllib.request.urlopen(req, timeout=45) as r:
                expected = end - start + 1
                if r.status != 206 or r.headers.get("Content-Range", "").split("/")[0] != f"bytes {start}-{end}":
                    raise ValueError("เซิร์ฟเวอร์ไม่ส่งช่วงไบต์ที่ร้องขอ")
                data = r.read(expected + 1)
                if len(data) != expected:
                    raise ValueError("ดาวน์โหลดได้ไม่ครบช่วงไบต์")
                return data
        except (OSError, ValueError):
            if attempt == 2:
                raise RuntimeError(f"ดาวน์โหลดช่วง {start}-{end} ไม่สำเร็จ; เปิดงานเดิมเพื่อดาวน์โหลดต่อได้") from None
            time.sleep(attempt + 1)


def finish_download(source, profile, dest, report, ctx):
    """Rename verified bytes and keep local metadata/checksum names consistent."""
    source, dest = Path(source), Path(dest)
    target = dest / download_filename(profile)
    if str(source) != str(target):
        if target.exists() and not source.samefile(target):
            raise ValueError("มี IPA ชื่อเกมนี้แล้ว กรุณาเลือกโฟลเดอร์ส่งออกใหม่")
        source.rename(target)
        ctx.log(f"ตั้งชื่อ IPA: {profile.filename} → {target.name}")
    report = dict(report, file=target.name, source_filename=profile.filename, output=str(dest), ipa=str(target))
    (dest / "verification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (dest / "SHA256SUMS.txt").write_bytes((report['sha256'] + "  " + target.name + "\n").encode('utf-8'))
    return report


def rename_existing_download(source, profile, ctx, expected_romfs=None):
    source = Path(source)
    saved = json.loads((source.parent / 'verification.json').read_text(encoding='utf-8-sig'))
    expected = saved.get('sha256', '')
    if not re.fullmatch('[0-9a-fA-F]{64}', expected):
        raise ValueError('รายงานเดิมไม่มี checksum ที่ถูกต้อง ต้องตรวจไฟล์ก่อนเปลี่ยนชื่อ')
    report = validate_ipa(source, profile, ctx, expected_sha=expected, expected_romfs=expected_romfs)
    # This is a local checksum, not a newly queried remote checksum.
    report['remote_sha256_matched'] = saved.get('remote_sha256_matched', False)
    for key in ('release', 'run_url'):
        if key in saved:
            report[key] = saved[key]
    return finish_download(source, profile, source.parent, report, ctx)


def download_release(storage, tag, profile, dest, ctx, expected_romfs=None):
    meta = gh_json(f"repos/{validate_repo(storage)}", ctx)
    if not meta.get("private"):
        raise ValueError("พื้นที่เก็บ IPA ต้องเป็น Private")
    release = gh_json(f"repos/{storage}/releases/tags/{tag}", ctx)
    all_assets = release.get("assets", [])
    filename = profile.filename
    whole = [a for a in all_assets if a["name"] == filename]
    parts = sorted((a for a in all_assets if a["name"].startswith(filename + ".part.")), key=lambda a: a["name"])
    assets = whole or parts
    if not assets:
        raise ValueError("ไม่พบ IPA รุ่นปกติใน Release นี้")
    if not whole:
        for i, part in enumerate(parts):
            if part["name"] != filename + ".part." + chr(97 + i // 26) + chr(97 + i % 26):
                raise ValueError("ลำดับไฟล์แบ่งส่วนไม่ครบ")
    checksum = next((a for a in all_assets if a["name"] == "SHA256SUMS.txt"), None)
    if not checksum:
        raise ValueError("Release ไม่มี SHA256SUMS.txt")
    # Token is obtained only in memory, never placed in argv, UI, settings or logs.
    auth = subprocess.run([gh_path(), "auth", "token"], capture_output=True, creationflags=CREATE_FLAGS, timeout=30)
    if auth.returncode:
        raise ValueError("อ่านข้อมูลล็อกอิน GitHub ไม่สำเร็จ")
    token = auth.stdout.decode().strip()
    sums = read_small_asset(storage, checksum, token).decode("utf-8-sig")
    matches = [line.split()[0] for line in sums.splitlines() if len(line.split()) == 2 and line.split()[1].lstrip("*") == filename]
    if len(matches) != 1 or not re.fullmatch(r"[0-9a-fA-F]{64}", matches[0]):
        raise ValueError("ไม่พบ SHA-256 ของ IPA ที่เลือก")
    expected = matches[0].lower()
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / download_filename(profile)
    partial = dest / (filename + ".download")
    receipt = dest / "download-state.json"
    total = sum(a["size"] for a in assets)
    fingerprint = {"storage": storage, "tag": tag, "sha256": expected, "size": total,
                   "assets": [[a["id"], a["size"]] for a in assets]}
    if target.exists():
        raise ValueError("มี IPA ชื่อนี้ในโฟลเดอร์แล้ว กรุณาเลือกโฟลเดอร์ส่งออกใหม่")
    if partial.exists():
        if not receipt.is_file() or json.loads(receipt.read_text()) != fingerprint:
            raise ValueError("ไฟล์ดาวน์โหลดค้างเป็นคนละชุด กรุณาเลือกโฟลเดอร์ส่งออกใหม่")
    else:
        receipt.write_text(json.dumps(fingerprint), encoding="utf-8")
    done = partial.stat().st_size if partial.exists() else 0
    if done > total or shutil.disk_usage(dest).free < total - done:
        raise ValueError("ขนาดไฟล์ค้างไม่ถูกต้องหรือพื้นที่ว่างไม่พอ")
    ctx.log(f"ดาวน์โหลด {filename} • {size_text(total)} • เริ่มต่อที่ {size_text(done)}")
    with partial.open("ab") as out, concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        base = 0
        for asset in assets:
            offset = max(0, done - base)
            while offset < asset["size"]:
                ctx.check()
                url, body = private_location(storage, asset["id"], token)
                if body is not None:
                    if len(body) != asset["size"]:
                        raise ValueError("ขนาด asset ไม่ตรงกับ metadata")
                    out.write(body[offset:])
                    offset = asset["size"]
                else:
                    ranges = [(n, min(n + 4 * 1024**2, asset["size"]) - 1)
                              for n in range(offset, min(offset + 24 * 1024**2, asset["size"]), 4 * 1024**2)]
                    futures = [pool.submit(read_range, url, a, b, ctx) for a, b in ranges]
                    for future in futures:
                        ctx.check()
                        out.write(future.result())
                    offset = ranges[-1][1] + 1
                out.flush()
                done = base + offset
                ctx.progress(done / total * 100, f"ดาวน์โหลด {size_text(done)} / {size_text(total)}")
            base += asset["size"]
    report = validate_ipa(partial, profile, ctx, expected, expected_romfs)
    report.update(release=release["html_url"])
    report = finish_download(partial, profile, dest, report, ctx)
    ctx.progress(100, "ดาวน์โหลดและตรวจ IPA ผ่านแล้ว")
    return report


def download_run(repo, storage, profile, run_id, dest, ctx, expected_romfs=None):
    status = run_status(repo, run_id, ctx)
    if status["status"] != "completed" or status["conclusion"] != "success":
        raise ValueError("Build ยังไม่สำเร็จ จึงยังดาวน์โหลด IPA ไม่ได้")
    if Path(status["workflow_path"].split("@")[0]).name != profile.workflow:
        raise ValueError("Run ID เป็นคนละ Workflow กับเกมที่เลือก")
    if profile.release_prefix:
        tag = f"{profile.release_prefix}-{int(run_id)}-{status['attempt']}"
        return download_release(storage, tag, profile, dest, ctx, expected_romfs)
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    if (dest / download_filename(profile)).exists():
        raise ValueError("มี IPA ชื่อนี้แล้ว กรุณาเลือกโฟลเดอร์ใหม่")
    artifacts = gh_json(f"repos/{validate_repo(repo)}/actions/runs/{int(run_id)}/artifacts", ctx)
    active = [a for a in artifacts.get("artifacts", []) if not a.get("expired")]
    if not active:
        raise ValueError("Artifact หมดอายุหรือยังไม่มีไฟล์ กรุณา Build ใหม่")
    work = dest / ("artifact-" + uuid.uuid4().hex[:8])
    ctx.progress(-1, "ดาวน์โหลด Artifact ด้วย GitHub CLI")
    command([gh_path(), "run", "download", str(int(run_id)), "-R", repo, "--dir", work], ctx, timeout=6 * 3600)
    files = list(work.rglob(profile.filename))
    if len(files) != 1:
        raise ValueError("Artifact ไม่มี IPA รุ่นปกติตรงตามโปรไฟล์")
    report = validate_ipa(files[0], profile, ctx, expected_romfs=expected_romfs)
    report.update(run_url=status["url"])
    report = finish_download(files[0], profile, dest, report, ctx)
    ctx.progress(100, "ตรวจ IPA ผ่านแล้ว • Artifact ไม่มี checksum ต้นทางสำหรับเทียบ")
    return report
