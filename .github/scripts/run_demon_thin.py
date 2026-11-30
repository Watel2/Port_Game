"""Run the thin build and expose measured progress for the private CI heartbeat."""
import argparse
import json
import subprocess
import threading
import time
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument('status', type=Path)
p.add_argument('shader_status', type=Path)
p.add_argument('command', nargs=argparse.REMAINDER)
a = p.parse_args()
args = a.command[1:] if a.command and a.command[0] == '--' else a.command
state = {'state': 'building', 'name': 'Preparing normal IPA build'}
stop = threading.Event()


def publish():
    while not stop.wait(2):
        result = dict(state, updated=time.time())
        if state.get('phase') != 'pack' and a.shader_status.is_file():
            try:
                result.update(json.loads(a.shader_status.read_text()), name='iOS shaders')
            except (OSError, ValueError):
                pass
        tmp = a.status.with_suffix('.tmp')
        tmp.write_text(json.dumps(result))
        tmp.replace(a.status)


thread = threading.Thread(target=publish, daemon=True)
thread.start()
proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
try:
    for line in proc.stdout:
        print(line, end='', flush=True)
        if line.startswith('Rewriting '):
            state.update(name=line.strip())
        if 'app: Demon Slayer 2' in line or 'xcodebuild (Release' in line:
            state.update(name='Compiling and packaging the iOS app', phase='pack')
    result = proc.wait()
finally:
    stop.set()
    thread.join(timeout=3)
state.update(state='verified' if result == 0 else 'failed', name='IPA verified' if result == 0 else 'IPA build failed', updated=time.time())
a.status.write_text(json.dumps(state))
raise SystemExit(result)
