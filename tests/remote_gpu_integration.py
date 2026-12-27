"""Run inside the application container against its loopback API; no secrets printed."""
import http.cookiejar
import json
import os
import subprocess
import time
import urllib.error
import urllib.request

BASE = 'http://127.0.0.1:8098/api'
http = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def api(path, method='GET', value=None):
    request = urllib.request.Request(BASE+path, method=method, data=json.dumps(value).encode() if value is not None else None,
                                     headers={'Content-Type': 'application/json'})
    return json.load(http.open(request, timeout=60))


def audio_hash(path):
    return subprocess.check_output([os.environ['FFMPEG'], '-v', 'error', '-i', path, '-map', '0:a', '-c', 'copy', '-f', 'hash', '-'], text=True).strip()


api('/login', 'POST', {'name': 'admin', 'password': os.environ['HWENCODERX_ADMIN_PASSWORD']})
state = api('/state')
assert state['gpu']['ready'], state['gpu']
settings = {**state['settings'], 'automatic': False, 'backend': 'qsv', 'codec': 'hevc'}
api('/settings', 'PUT', settings)
result = api('/scan', 'POST')
print('Scan:', result, flush=True)
deadline = time.monotonic()+180
while time.monotonic()<deadline:
    state=api('/state')
    if state['jobs'] and all(j['state'] not in ('queued', 'running') for j in state['jobs']):
        break
    time.sleep(2)
for job in state['jobs']:
    print(json.dumps({k:job[k] for k in ('source','state','detail','input_size','output_size')},ensure_ascii=False), flush=True)
    if job['state']=='completed':
        before=audio_hash('/input/'+job['source'])
        after=audio_hash(job['output'])
        assert before==after, (job['source'],before,after)
        print('Audio bitstream SHA256 identical:', job['source'], flush=True)
assert state['jobs'] and all(j['state']=='completed' for j in state['jobs']), 'One or more GPU jobs failed'
