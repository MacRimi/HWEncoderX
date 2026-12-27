import json, os, urllib.request, http.cookiejar
jar=http.cookiejar.CookieJar()
http=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
base='http://127.0.0.1:8098/api'
req=urllib.request.Request(base+'/login',data=json.dumps({'name':'admin','password':os.environ['HWENCODERX_ADMIN_PASSWORD']}).encode(),headers={'Content-Type':'application/json'})
http.open(req).read()
state=json.load(http.open(base+'/state'))
print(json.dumps({'gpu':state['gpu'],'jobs':[{k:j[k] for k in ('id','source','state','progress','detail')} for j in state['jobs']]},ensure_ascii=False,indent=2))
