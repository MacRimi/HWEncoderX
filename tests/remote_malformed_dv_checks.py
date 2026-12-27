import http.cookiejar,json,os,time,urllib.request
http=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def api(path,method='GET',value=None):
    request=urllib.request.Request('http://127.0.0.1:8098/api'+path,method=method,data=json.dumps(value).encode() if value is not None else None,headers={'Content-Type':'application/json'})
    return json.load(http.open(request,timeout=60))
api('/login','POST',{'name':'admin','password':os.environ['HWENCODERX_ADMIN_PASSWORD']})
state=api('/state')
old=next(j for j in state['jobs'] if j['source']=='dolby-glass-profile5.mp4')
api('/jobs/'+old['id']+'/retry','POST')
ident=api('/jobs','POST',{'path':'dolby-glass-profile81.mp4'})['id']
ids={old['id'],ident}
end=time.monotonic()+90
while time.monotonic()<end:
    jobs=[j for j in api('/state')['jobs'] if j['id'] in ids]
    if len(jobs)==2 and all(j['state'] not in ('queued','running') for j in jobs): break
    time.sleep(2)
for j in jobs:
    assert j['state']=='failed' and 'sin configuración' in j['detail'],j
    print(j['source']+': malformed Dolby Vision blocked without publishing output')
