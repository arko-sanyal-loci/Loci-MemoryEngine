import json,urllib.request,time,hashlib,os,subprocess,math,fcntl
from pathlib import Path
p=Path(__file__).parent;raw=(p/'embedding-inputs.json').read_bytes();d=json.loads(raw)
r={'input_sha256':hashlib.sha256(raw).hexdigest(),'fixture_sha256':hashlib.sha256((p/'fixture.json').read_bytes()).hexdigest(),'request_started':False,'status':'preflight'}
lock=open(p.parent/'.stream-evidence-assist.lock','a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
def api(path,payload=None,timeout=10):
 q=urllib.request.Request('http://127.0.0.1:11434/api/'+path,data=None if payload is None else json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
 with urllib.request.urlopen(q,timeout=timeout) as f:
  raw=f.read(2000001)
  if len(raw)>2000000:raise ValueError('response cap')
  return json.loads(raw)
try:
 pin='0a109f422b47e3a30ba2b10eca18548e944e8a23073ee3f3e947efcf3c45e59f'
 if {m['name']:m['digest'] for m in api('tags')['models']}.get('nomic-embed-text:v1.5')!=pin:raise RuntimeError('pin mismatch')
 if api('ps').get('models'):raise RuntimeError('endpoint busy; no displacement')
 vals=[float(v.strip()) for v in subprocess.check_output(['nvidia-smi','--query-gpu=memory.free,temperature.gpu,utilization.gpu','--format=csv,noheader,nounits'],text=True).strip().splitlines()[0].split(',')];r['gpu_preflight']=vals
 if vals[0]<10240 or vals[1]>=75 or vals[2]>=20:raise RuntimeError('headroom gate')
 texts=[x['text'] for x in d['documents']+d['queries']+d['anchors']]
 if len(texts)>64 or any(len(t.encode())>2048 for t in texts):raise ValueError('input cap')
 r['request_started']=True;(p/'vectors.json').write_text(json.dumps(r))
 start=time.monotonic();out=api('embed',{'model':'nomic-embed-text:v1.5','input':texts,'truncate':False,'keep_alive':'5s'},30);vv=out['embeddings']
 if len(vv)!=len(texts) or any(len(v)!=768 or any(type(x) not in (int,float) or not math.isfinite(x) for x in v) for v in vv):raise ValueError('invalid vectors')
 r.update(status='completed',vectors=vv,seconds=time.monotonic()-start,model_digest=pin,residency=api('ps'))
except Exception as e:r.update(status='stopped',error=type(e).__name__+': '+str(e))
finally:
 (p/'vectors.json').write_text(json.dumps(r));os.chmod(p/'vectors.json',0o600)
 print(json.dumps({k:v for k,v in r.items() if k not in ('vectors','residency')}))
