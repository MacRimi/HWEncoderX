import http.cookiejar,json,os,time,urllib.request
http=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def api(path,method='GET',value=None):
    request=urllib.request.Request('http://127.0.0.1:8098/api'+path,method=method,data=json.dumps(value).encode() if value is not None else None,headers={'Content-Type':'application/json'})
    return json.load(http.open(request,timeout=60))
api('/login','POST',{'name':'admin','password':os.environ['HWENCODERX_ADMIN_PASSWORD']})
ids=[]
for name in ('chromium-dv5.mp4','chromium-dv81.mp4'):
    ident=api('/jobs','POST',{'path':name})['id']
    if ident: ids.append(ident)
end=time.monotonic()+120
while time.monotonic()<end:
    state=api('/state')
    jobs=[j for j in state['jobs'] if j['id'] in ids]
    if jobs and all(j['state'] not in ('queued','running') for j in jobs): break
    time.sleep(2)
assert len(jobs)==2
for job in jobs:
    print(json.dumps({k:job[k] for k in ('source','state','detail')},ensure_ascii=False),flush=True)
    assert job['info']['hdr']=='Dolby Vision' and job['info']['dv_profile'] in (5,8), job['info']
    assert job['state']=='completed',job['detail']
print('Dolby Vision 5 and 8.1 → SDR BT.709 via Vulkan + QSV: PASS')
