"""Deliver the normal IPA from private storage and match its local RomFS."""
import argparse
import json
import sys
import time
from pathlib import Path

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / 'PortGameStudio'))
from studio.core import Context, download_run
from studio.profiles import Profile

p = argparse.ArgumentParser()
p.add_argument('run_id', type=int)
a = p.parse_args()
out = root / 'Output_IPA/DemonSlayer2-1.81'
data = json.loads((out/'data-verification.json').read_text(encoding='utf-8'))
profile = Profile('0100AD80208A8000','Demon Slayer 2','Demon Slayer 2','1.81',983040,
                  'build-demon-slayer-2.yml','DemonSlayer2-1.81-unsigned.ipa','Demon Slayer 2','#766ab0','DS',
                  release_prefix='ds2')
shown = [0]

def progress(value, text):
    if time.monotonic() - shown[0] >= 4:
        print(text, flush=True)
        shown[0] = time.monotonic()

result = download_run('Watel2/Port_Game','Watel2/Port_Game-build-private', profile,a.run_id,
                      out/'IPA',Context(log=lambda t:print(t,flush=True),progress=progress),data['romfs']['identity'])
print(json.dumps(result,indent=2),flush=True)
