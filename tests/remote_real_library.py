"""Opt-in real-media validation, run only inside the authorized test container.
Never scans/queues the whole library, alters originals, or overwrites outputs.
"""
import hashlib
import json
import os
import time
import urllib.request
import http.cookiejar
from pathlib import Path
from hwencoderx import media

REPORT = Path('/config/real-library-final.json')

client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

def api(path, method='GET', body=None):
    request = urllib.request.Request('http://localhost:8098/api'+path,
        data=json.dumps(body).encode() if body is not None else None,
        method=method, headers={'Content-Type':'application/json'})
    with client.open(request, timeout=120) as response:
        return json.load(response)

def checksum(path):
    result=hashlib.sha256()
    with Path(path).open('rb') as handle:
        for block in iter(lambda: handle.read(4*1024*1024), b''):
            result.update(block)
    return result.hexdigest()

def audio_hash(path):
    return media.run([media.FFMPEG,'-v','error','-i',str(path),'-map','0:a','-c','copy','-f','streamhash','-hash','sha256','-'],timeout=180)

def main():
    api("/login", "POST", {"name": "admin", "password": os.environ["HWENCODERX_ADMIN_PASSWORD"]})
    result={'status':'preparing','jobs':[]}
    def save():
        REPORT.write_text(json.dumps(result,indent=2,ensure_ascii=False))
    save()
    previous=api('/state')['settings'].copy()
    try:
        assert not previous['automatic']
        assert not [j for j in api('/state')['jobs'] if j['state'] in ('queued','running')]
        existing=json.loads(Path('/config/real-library-validation.json').read_text())
        full=next(j for j in existing['jobs'] if not j['sample'])
        api('/settings','PUT',{**previous,'automatic':False,'backend':'qsv','quality_mode':'balanced','bit_depth':'auto','gpu':'auto','max_parallel':2})
        api('/jobs/'+full['id']+'/reconvert','POST')
        newer=next(j for j in api('/state')['jobs'] if j['source']==existing['short'] and j['id']!=full['id'] and j['kind']=='full')
        result['jobs'].append({'id':newer['id'],'source':newer['source'],'before_sha256':existing['original_hash']})
        files=api('/files')
        series=next(f for f in files if 'El hombre y la tierra S02E44' in f['path'])
        original_path=Path('/input')/series['path']
        before=checksum(original_path)
        api('/settings','PUT',{**previous,'automatic':False,'backend':'nvenc','quality_mode':'balanced','bit_depth':'auto','gpu':'auto','max_parallel':2})
        ident=api('/jobs','POST',{'path':series['path']})['id']
        assert ident
        result['jobs'].append({'id':ident,'source':series['path'],'before_sha256':before})
        result['status']='encoding';save()
        deadline=time.time()+1500
        while time.time()<deadline:
            state=api('/state');jobs=[j for j in state['jobs'] if j['id'] in {r['id'] for r in result['jobs']}]
            result['progress']=[{k:j.get(k) for k in ('id','state','progress','detail','backend')} for j in jobs];save()
            if all(j['state'] not in ('queued','running') for j in jobs):break
            time.sleep(2)
        else:raise AssertionError('Timed out: inspect active jobs; no cancellation performed')
        assert all(j['state']=='completed' for j in jobs),result['progress']
        for rec in result['jobs']:
            j=next(j for j in jobs if j['id']==rec['id']);src=Path('/input')/rec['source']
            rec.update(output=j['output'],input_size=j['input_size'],output_size=j['output_size'],resolved=j['resolved'])
            rec['source_unchanged']=checksum(src)==rec['before_sha256']
            rec['audio_bitstream_identical']=audio_hash(src)==audio_hash(j['output'])
            assert rec['source_unchanged'] and rec['audio_bitstream_identical']
        library=api('/library');result['summary']=library['summary']
        assert library['summary']['count']==2,library['summary']
        clip=next(i for i in library['items'] if i['id']==newer['id'])
        assert len(clip['versions'])==1,'Earlier output must be retained without inflating totals'
        result['status']='passed';save()
    except Exception as exc:
        result.update(status='failed',error=str(exc));save();raise
    finally:
        api('/settings','PUT',{**previous,'automatic':False,'backend':'auto','gpu':'auto','quality_mode':'balanced'})

if __name__=='__main__':
    if os.getenv('RUN_REAL_LIBRARY_TESTS') != '1':
        raise SystemExit('Opt-in only: RUN_REAL_LIBRARY_TESTS=1; requires the authorized real test dataset and its previous validation report')
    main()
