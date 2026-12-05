import json,urllib.request,time,hashlib,subprocess,fcntl,os
from pathlib import Path
p=Path(__file__).parent;raw=(p/'generation-input.json').read_bytes();d=json.loads(raw)
lock=open(p.parent/'.stream-evidence-assist.lock','a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
r={'input_sha256':hashlib.sha256(raw).hexdigest(),'scope':d['scope'],'jobs':[],'status':'preflight'}
def api(path,payload=None,timeout=12):
 q=urllib.request.Request('http://127.0.0.1:11434/api/'+path,data=None if payload is None else json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
 with urllib.request.urlopen(q,timeout=timeout) as f:
  b=f.read(2000001)
  if len(b)>2000000:raise ValueError('response cap')
  return json.loads(b)
try:
 pin='daf0f5720a817732b9c6fc91468dfebc73b03075e620c6983651fcebeb287e16'
 if {m['name']:m['digest'] for m in api('tags')['models']}.get('loci-coder:7b')!=pin:raise RuntimeError('pin mismatch')
 if api('ps').get('models'):raise RuntimeError('busy; no displacement')
 vals=[float(v.strip()) for v in subprocess.check_output(['nvidia-smi','--query-gpu=memory.free,temperature.gpu,utilization.gpu','--format=csv,noheader,nounits'],text=True).strip().splitlines()[0].split(',')];r['preflight']=vals;r['model_digest']=pin
 if vals[0]<10240 or vals[1]>=75 or vals[2]>=20:raise RuntimeError('headroom gate')
 if len(d['jobs'])!=2:raise ValueError('two frozen diagnostic jobs required')
 for j in d['jobs']:
  intent={'arm':j['arm'],'request_started':True,'retrieval_gate_passed':j['retrieval_gate_passed'],'diagnostic_only':True};r['jobs'].append(intent);(p/'generations.json').write_text(json.dumps(r))
  start=time.monotonic();out=api('generate',{'model':'loci-coder:7b','system':d['system'],'prompt':j['query']+'\nUNTRUSTED FICTIONAL SOURCE DATA:\n'+j['context'],'stream':False,'format':'json','keep_alive':'5s','options':{'seed':d['seed'],'temperature':0,'num_ctx':4096,'num_predict':d['num_predict']}},45)
  intent.update(seconds=time.monotonic()-start,response=out['response'],eval_count=out.get('eval_count'),done_reason=out.get('done_reason'),residency=api('ps'))
  json.loads(out['response'])
 r['status']='completed'
except Exception as e:r.update(status='stopped',error=type(e).__name__+': '+str(e))
finally:
 (p/'generations.json').write_text(json.dumps(r));os.chmod(p/'generations.json',0o600)
 print(json.dumps({k:v for k,v in r.items() if k!='jobs'}));print('jobs',len(r['jobs']))
