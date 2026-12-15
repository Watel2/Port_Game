"""Bridge from PortGameStudio to AndroidPortStudio backend and subprocess runners."""
import importlib.util
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import core

_BACKEND_CACHE = {}


def locate_android_studio(root):
    root = Path(root).resolve()
    for candidate in (root / "AndroidPortStudio", Path(__file__).resolve().parents[2] / "AndroidPortStudio"):
        if (candidate / "backend.py").is_file():
            return candidate
    return None


def _load_backend(root):
    studio_dir = locate_android_studio(root)
    if studio_dir is None:
        raise RuntimeError("ไม่พบโฟลเดอร์ AndroidPortStudio")
    key = str(studio_dir.resolve())
    if key in _BACKEND_CACHE:
        return _BACKEND_CACHE[key], studio_dir
    spec = importlib.util.spec_from_file_location("android_port_studio_backend", studio_dir / "backend.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _BACKEND_CACHE[key] = module
    return module, studio_dir


def default_settings(root, keys_path=""):
    root = Path(root).resolve()
    default_keys = root / "ProdKeys.-v22.5.0/Keys-23.5.0/prod.keys"
    fallback_keys = root / "ProdKeys.-v22.5.0/prod.keys"
    chosen_keys = keys_path or (str(default_keys) if default_keys.is_file() else str(fallback_keys))
    return dict(engine=str(root / "Workspace/nx2arm"), keys=chosen_keys, peanuts_firmware="")


def scan_folder(root, folder):
    backend, _ = _load_backend(root)
    return backend.scan(folder)


def signature(root, rows):
    backend, _ = _load_backend(root)
    return backend.signature(rows)


def stage_selected(root, engine, project_id, rows):
    backend, _ = _load_backend(root)
    return backend.stage(engine, project_id, rows)


def parse_json(root, text):
    backend, _ = _load_backend(root)
    return backend.parse_json(text)


def verify_result(root, result):
    backend, _ = _load_backend(root)
    return backend.verify_result(result)


def build_command(root, settings, args):
    _, studio_dir = _load_backend(root)
    runtime = studio_dir / "runtime/python.exe"
    python_exe = str(runtime) if runtime.is_file() else sys.executable
    if args and args[0] == "peanuts":
        return [python_exe, str(studio_dir / "peanuts_bridge.py"), *map(str, args[1:]), "--engine", settings["engine"]]
    engine = Path(settings["engine"])
    if not (engine / "porter/cli.py").is_file():
        raise ValueError("ยังไม่ได้ติดตั้ง Engine nx2arm กดติดตั้งหรือตั้งค่าโฟลเดอร์ Engine ก่อน")
    return [python_exe, str(studio_dir / "engine_entry.py"), str(engine), *map(str, args)]


def run_android_action(root, settings, args, ctx=None, timeout=12 * 3600):
    ctx = ctx or core.Context()
    ctx.check()
    backend, _ = _load_backend(root)
    cmd = build_command(root, settings, args)
    env = backend.environment(settings)
    cwd = settings["engine"] if Path(settings["engine"]).is_dir() else str(Path(root).resolve())
    proc = subprocess.Popen(
        cmd,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        creationflags=core.CREATE_FLAGS,
    )
    lines = queue.Queue()

    def read():
        for raw in iter(proc.stdout.readline, b""):
            lines.put(raw.decode("utf-8", errors="replace").rstrip())
        lines.put(None)

    threading.Thread(target=read, daemon=True).start()
    output_lines = []
    parsed_result = None
    started = time.monotonic()
    try:
        while True:
            ctx.check()
            if time.monotonic() - started > timeout:
                raise TimeoutError("คำสั่ง Android ใช้เวลาเกินกำหนด")
            try:
                line = lines.get(timeout=0.15)
            except queue.Empty:
                continue
            if line is None:
                break
            clean = core.redact(line)
            output_lines.append(clean)
            ctx.log(clean)
            try:
                ev = json.loads(clean)
                if isinstance(ev, dict):
                    if ev.get("ev") == "result" or (ev.get("apk") and ev.get("data")):
                        parsed_result = ev
                    elif ev.get("ev") == "peanuts_result":
                        parsed_result = ev.get("result")
                    if ev.get("ev") == "progress":
                        frac = ev.get("frac")
                        msg = ev.get("msg") or ev.get("name") or "Android"
                        ctx.progress(float(frac) * 100 if isinstance(frac, (int, float)) else -1, str(msg))
            except ValueError:
                pass
        code = proc.wait(timeout=15)
        text = "\n".join(output_lines)
        if code:
            raise RuntimeError(backend.failure_message(text, code, "studio-android"))
        return dict(code=code, output=text, result=parsed_result)
    finally:
        if proc.poll() is None:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=core.CREATE_FLAGS,
                )
            else:
                proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        proc.stdout.close()
