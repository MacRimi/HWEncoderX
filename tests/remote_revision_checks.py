"""GPU/filter checks on revision-only fixture copies. Restore user's profile in finally."""
import http.cookiejar,json,os,subprocess,time,urllib.request
http=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def api(path,method='GET',value=None):
    request=urllib.request.Request('http://127.0.0.1:8098/api'+path,method=method,data=json.dumps(value).encode() if value is not None else None,headers={'Content-Type':'application/json'})
    return json.load(http.open(request,timeout=60))
def wait(ident):
    end=time.monotonic()+100
    while time.monotonic()<end:
        j=next(j for j in api('/state')['jobs'] if j['id']==ident)
        if j['state'] not in ('queued','running'):
            assert j['state']=='completed',j['detail']
            return j
        time.sleep(1)
    raise AssertionError('Encode timeout')
def hash_audio(path):
    return subprocess.check_output([os.environ['FFMPEG'],'-v','error','-i',path,'-map','0:a','-c','copy','-f','hash','-'],text=True)
api('/login','POST',{'name':'admin','password':os.environ['HWENCODERX_ADMIN_PASSWORD']})
state=api('/state');original=state['settings']
assert not any(j['state'] in ('queued','running') for j in state['jobs']),'Existing user work: do not change settings'
assert state['gpu']['ready']
devices=state['gpu']['hardware']['devices']
intel=next(d for d in devices if d['device']=='/dev/dri/renderD128')
assert intel['vendor']=='Intel' and intel['driver']=='i915'
assert '46a3' in intel['device_id']
assert intel['memory_type']=='Compartida con el sistema'
assert state['gpu']['ffmpeg_version']
print('GPU identity:',json.dumps(intel,ensure_ascii=False),flush=True)
try:
    values={**original,'automatic':False,'backend':'qsv','denoise':True,'denoise_strength':'medium',
            'sharpen':'light','brightness':.02,'contrast':1.05,'saturation':.95,'gamma':1.02,
            'deinterlace':True,'deinterlace_mode':'all','resolution':'720'}
    api('/settings','PUT',values)
    ident=api('/jobs','POST',{'path':'revision-filters-sdr.mkv'})['id'];assert ident
    job=wait(ident)
    assert hash_audio('/input/revision-filters-sdr.mkv')==hash_audio(job['output'])
    print('Combined denoise, sharpen, image controls, forced deinterlace, 720p cap: PASS; audio SHA256 unchanged',flush=True)
    for mapping in ('mobius','reinhard'):
        values={**original,'automatic':False,'backend':'qsv','tone_mapping':mapping,'resolution':'720'}
        api('/settings','PUT',values)
        name='revision-dv5-'+mapping+'.mp4'
        ident=api('/jobs','POST',{'path':name})['id'];assert ident
        job=wait(ident)
        assert job['info']['dv_profile']==5
        probe=json.loads(subprocess.check_output([os.environ['FFPROBE'],'-v','error','-select_streams','v:0','-show_entries','stream=width,height,color_transfer,color_primaries','-of','json',job['output']]))['streams'][0]
        assert probe['width']==1280 and probe['height']==720 and probe['color_transfer']=='bt709' and probe['color_primaries']=='bt709',probe
        print('DV5 → SDR '+mapping+' + actual 1080p→720p: PASS',flush=True)
finally:
    api('/settings','PUT',original)
    assert api('/state')['settings']==original
    print('User profile restored.',flush=True)
