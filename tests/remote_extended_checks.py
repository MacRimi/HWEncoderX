import json
import os
import subprocess
import urllib.error
# Reuse the small authenticated HTTP client without executing its fixture workflow.
import http.cookiejar
import urllib.request
BASE='http://127.0.0.1:8098/api'
http=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def api(path,method='GET',value=None):
    r=urllib.request.Request(BASE+path,method=method,data=json.dumps(value).encode() if value is not None else None,headers={'Content-Type':'application/json'})
    return json.load(http.open(r,timeout=60))
api('/login','POST',{'name':'admin','password':os.environ['HWENCODERX_ADMIN_PASSWORD']})
state=api('/state')
assert len([j for j in state['jobs'] if j['state']=='completed'])>=3
assert api('/scan','POST')['added']==0
try:
    api('/jobs','POST',{'path':'../../etc/passwd'})
    raise AssertionError('Traversal accepted')
except urllib.error.HTTPError as e:
    assert e.code==409
try:
    api('/settings','PUT',{**state['settings'],'quality':99})
    raise AssertionError('Bad quality accepted')
except urllib.error.HTTPError as e:
    assert e.code==422
try:
    urllib.request.urlopen(BASE+'/state')
    raise AssertionError('Unauthenticated API access accepted')
except urllib.error.HTTPError as e:
    assert e.code==401
before=state['settings']['automatic']
api('/settings','PUT',{**state['settings'],'automatic':True})
assert api('/state')['settings']['automatic']
api('/settings','PUT',{**state['settings'],'automatic':before})
hdr=next(j for j in state['jobs'] if 'hdr10-pq' in j['source'])
command=[os.environ['FFPROBE'],'-v','error','-select_streams','v:0','-show_entries','stream=codec_name,pix_fmt,color_space,color_transfer,color_primaries','-of','json',hdr['output']]
info=json.loads(subprocess.check_output(command))['streams'][0]
assert info['codec_name']=='hevc' and info['color_transfer']=='bt709' and info['color_primaries']=='bt709', info
print('API auth, duplicate scan, traversal guard, settings validation and auto toggle: PASS')
print('HDR10 output:',json.dumps(info))
for j in state['jobs']:
    if 'subtitles' in j['source']:
        def subtitles(path):
            return subprocess.check_output([os.environ['FFMPEG'],'-v','error','-i',path,'-map','0:s:0','-f','srt','-'])
        assert subtitles('/input/'+j['source'])==subtitles(j['output'])
        print('Subtitle contents/timestamps preserved: PASS')
