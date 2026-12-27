import http.cookiejar,json,os,time,urllib.request,subprocess,pathlib
http=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def api(path,method='GET',value=None):
    req=urllib.request.Request('http://127.0.0.1:8098/api'+path,method=method,data=json.dumps(value).encode() if value is not None else None,headers={'Content-Type':'application/json'})
    return json.load(http.open(req,timeout=60))
api('/login','POST',{'name':'admin','password':os.environ['HWENCODERX_ADMIN_PASSWORD']});original=api('/state')['settings']
assert not any(j['state'] in ('running','queued') for j in api('/state')['jobs'])
try:
    api('/settings','PUT',{**original,'backend':'qsv','gpu':'auto'})
    intel=api('/jobs','POST',{'path':'metrics-intel-sample.mkv'})['id'];assert intel
    api('/settings','PUT',{**original,'backend':'nvenc','gpu':'auto'})
    nv=api('/jobs','POST',{'path':'nvenc-dv5-sample.mp4'})['id'];assert nv
    read=False;end=time.monotonic()+100
    while time.monotonic()<end:
        s=api('/state');jobs=[j for j in s['jobs'] if j['id'] in (intel,nv)]
        for proc in s['gpu']['processes']:
            if proc['job_id']==intel and not read:
                for p in pathlib.Path('/proc',str(proc['pid']),'fdinfo').glob('*'):
                    try:text=p.read_text()
                    except OSError:continue
                    if 'drm-client-id' in text:
                        print('Intel DRM fdinfo:',text,flush=True);read=True;break
        if len(jobs)==2 and all(j['state'] not in ('running','queued') for j in jobs):break
        time.sleep(1)
    for job in jobs:print('RESULT:',json.dumps({k:job[k] for k in ('source','state','detail','gpu_id','backend')},ensure_ascii=False),flush=True)
    assert all(j['state']=='completed' for j in jobs),jobs
finally:api('/settings','PUT',original)
