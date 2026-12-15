"""Print real public job state plus the private measured shader heartbeat."""
import json
import subprocess
import sys
import time

run_id = int(sys.argv[1])
repo, storage = 'Watel2/Port_Game', 'Watel2/Port_Game-build-private'

def api(endpoint, *extra):
    result = subprocess.run(['gh', 'api', endpoint, *extra], capture_output=True)
    if result.returncode:
        return None
    return json.loads(result.stdout)

run = api(f'repos/{repo}/actions/runs/{run_id}')
jobs = api(f'repos/{repo}/actions/runs/{run_id}/jobs?per_page=100')
out = dict(run_id=run_id, status=run['status'], conclusion=run['conclusion'])
out['jobs'] = [dict(name=j['name'], status=j['status'], conclusion=j['conclusion'],
                    step=[s['name'] for s in j.get('steps',[]) if s['status']=='in_progress']) for j in jobs['jobs']]
for attempt in range(run.get('run_attempt', 1), 0, -1):
    tag = f'ds2-progress-{run_id}-{attempt}'
    release = api(f'repos/{storage}/releases/tags/{tag}')
    if not release:
        # Unpublished draft tags are visible in the owner's releases listing even
        # when the tag endpoint has no Git ref to resolve yet.
        release = next((r for r in (api(f'repos/{storage}/releases?per_page=100') or []) if r['tag_name'] == tag), None)
    if not release:
        continue
    asset = next((a for a in release.get('assets',[]) if a['name']=='ds2-status.json'),None)
    if asset:
        data = api(f"repos/{storage}/releases/assets/{asset['id']}?nonce={time.time_ns()}", '-H', 'Accept: application/octet-stream')
        if data and 'name' in data:
            out['progress'] = data
        break
print(json.dumps(out, ensure_ascii=False))
