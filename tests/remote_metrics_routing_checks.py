import http.cookiejar,json,os,pathlib,time,urllib.request
http=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def api(path,method='GET',value=None):
    r=urllib.request.Request('http://127.0.0.1:8098/api'+path,method=method,data=json.dumps(value).encode() if value is not None else None,headers={'Content-Type':'application/json'})
    return json.load(http.open(r,timeout=60))
api('/login','POST',{'name':'admin','password':os.environ['HWENCODERX_ADMIN_PASSWORD']})
original=api('/state')['settings'];assert not any(j['state'] in ('running','queued') for j in api('/state')['jobs'])
try:
    api('/settings','PUT',{**original,'backend':'qsv','gpu':'auto'})
    intel=api('/jobs','POST',{'path':'metrics-intel-final.mkv'})['id'];assert intel
    api('/settings','PUT',{**original,'backend':'auto','gpu':'auto'})
    hdr=api('/jobs','POST',{'path':'auto-hdr-routing.mp4'})['id'];assert hdr
    found=False;end=time.monotonic()+120
    while time.monotonic()<end:
        s=api('/state');jobs=[j for j in s['jobs'] if j['id'] in (intel,hdr)]
        for p in s['gpu']['processes']:
            if p['job_id']==intel and p.get('gpu_memory_mib') is not None and not found:
                print('Real Intel resident DRM memory:',p['gpu_memory_mib'],'MiB; engines:',p['engines'],flush=True);found=True
        if any(j['state']=='failed' for j in jobs):
            for j in jobs:print(j['source'],j['state'],j['detail'],flush=True)
            raise AssertionError('Unexpected job failure')
        if len(jobs)==2 and all(j['state']=='completed' for j in jobs):break
        time.sleep(1)
    assert found,'Resident DRM metrics were not observed'
    hdrjob=next(j for j in jobs if j['id']==hdr)
    assert hdrjob['state']=='completed' and hdrjob['backend']=='qsv' and hdrjob['info']['hdr']=='Dolby Vision',hdrjob['detail']
    print('Auto HDR routing to enabled Intel QSV route: PASS; no NVIDIA HDR output attempted.',flush=True)
finally:api('/settings','PUT',original)
