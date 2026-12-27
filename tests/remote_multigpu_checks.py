import http.cookiejar,json,os,subprocess,time,urllib.error,urllib.request
http=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def api(path,method='GET',value=None):
    request=urllib.request.Request('http://127.0.0.1:8098/api'+path,method=method,data=json.dumps(value).encode() if value is not None else None,headers={'Content-Type':'application/json'})
    return json.load(http.open(request,timeout=60))
def wait_done(ident,timeout=180):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        j=next(j for j in api('/state')['jobs'] if j['id']==ident)
        if j['state'] not in ('queued','running'):
            assert j['state']=='completed',j
            return j
        time.sleep(1)
    raise AssertionError('Job timeout')
def audio(path):
    return subprocess.check_output([os.environ['FFMPEG'],'-v','error','-i',path,'-map','0:a','-c','copy','-f','hash','-'],text=True)
api('/login','POST',{'name':'admin','password':os.environ['HWENCODERX_ADMIN_PASSWORD']})
state=api('/state');original=state['settings']
assert not any(j['state'] in ('queued','running') for j in state['jobs'])
print('Engines:',json.dumps(state['gpu']['backends'],ensure_ascii=False),flush=True)
assert len({e['gpu_id'] for e in state['gpu']['backends']})==2
settings={**original,'automatic':False,'backend':'auto','gpu':'auto','max_parallel':2,'codec':'hevc'}
ids=[];overlap=[];samples=[]
try:
    api('/settings','PUT',settings)
    for source in ('parallel-intel-nvidia-a.mkv','parallel-intel-nvidia-b.mkv'):
        ident=api('/jobs','POST',{'path':source})['id'];assert ident;ids.append(ident)
    deadline=time.monotonic()+150
    while time.monotonic()<deadline:
        state=api('/state');jobs=[j for j in state['jobs'] if j['id'] in ids]
        if any(j['state']=='failed' for j in jobs):raise AssertionError(jobs)
        processes=[p for p in state['gpu']['processes'] if p['job_id'] in ids]
        if len(processes)==2 and len({p['gpu_id'] for p in processes})==2:
            overlap.append(time.monotonic())
            samples.append(processes)
            if len(overlap)>=4 and overlap[-1]-overlap[0]>=3:break
        if jobs and all(j['state']=='completed' for j in jobs):break
        time.sleep(1)
    assert len(overlap)>=2,'No proven overlapping FFmpeg processes on distinct GPUs'
    print('Concurrent GPU processes observed:',len(overlap),'samples',flush=True)
    print('Per-process telemetry:',json.dumps(samples[-1],ensure_ascii=False),flush=True)
    state=api('/state');jobs=[j for j in state['jobs'] if j['id'] in ids]
    nv=next(j for j in jobs if j['backend']=='nvenc');intel=next(j for j in jobs if j['backend']=='qsv')
    if nv['state']=='running' and intel['state']=='running':
        api('/jobs/'+nv['id']+'/cancel','POST')
        assert next(j for j in api('/state')['jobs'] if j['id']==intel['id'])['state'] in ('running','completed')
        print('Cancellation isolated to NVIDIA job; Intel unaffected.',flush=True)
        end=time.monotonic()+30
        while True:
            try:api('/jobs/'+nv['id']+'/retry','POST');break
            except urllib.error.HTTPError as e:
                if e.code!=409 or time.monotonic()>end:raise
                time.sleep(.5)
    for ident in ids:
        job=wait_done(ident)
        assert audio('/input/'+job['source'])==audio(job['output'])
        print('Completed:',job['source'],job['backend'],job['gpu_id'],'audio SHA256 identical',flush=True)
finally:
    # Preserve all image/metadata choices. Leave multi-GPU enabled as requested.
    api('/settings','PUT',{**original,'backend':'auto','gpu':'auto','max_parallel':2})
    print('Multi-GPU auto mode enabled; other settings preserved.',flush=True)
