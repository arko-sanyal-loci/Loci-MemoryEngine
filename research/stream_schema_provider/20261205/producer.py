"""One-shot public-fixture local-provider probe; no automatic retry or fallback.

Run only in a fresh owner-only evidence directory. No private endpoint admission
or global reservation proof. Active/resident models must never be displaced.
"""
import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import time
import urllib.request
import fcntl

ROOT=Path(__file__).resolve().parent
RESULT=ROOT/'provider-receipt.json'


def api(path,payload=None,timeout=8):
    request=urllib.request.Request('http://127.0.0.1:11434/api/'+path,
        data=None if payload is None else json.dumps(payload).encode(),
        headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(request,timeout=timeout) as response:
        raw=response.read(262145)
        if len(raw)>262144:raise ValueError('bounded response required')
        return json.loads(raw)


def main():
    os.umask(0o077)
    # Never overwrite a previous uncertain outcome or silently replay this probe.
    with RESULT.open('x') as file:file.write('{}')
    receipt={'format':'loci.schema-provider-receipt.v1','requests_started':0,
        'status':'preflight','recorded_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
    try:
        with (ROOT.parent/'.stream-evidence-assist.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            raw=(ROOT/'request.json').read_bytes();request=json.loads(raw)
            protocol=json.loads((ROOT/'protocol.json').read_text())
            if hashlib.sha256(raw).hexdigest()!=protocol['payload_sha256']:raise ValueError('request hash mismatch')
            if protocol['max_generation_requests']!=1 or request['model']!='loci-coder:7b':raise ValueError('single pinned model request required')
            pin=protocol['pinned_model_digest']
            if {m['name']:m['digest'] for m in api('tags')['models']}.get(request['model'])!=pin:raise ValueError('model digest mismatch')
            receipt['model_digest']=pin
            loaded=api('ps').get('models')
            if type(loaded) is not list:raise ValueError('residency unavailable')
            receipt['resident_model_count']=len(loaded)
            observed=subprocess.check_output(['nvidia-smi','--query-gpu=memory.free,temperature.gpu,utilization.gpu','--format=csv,noheader,nounits'],text=True,timeout=4)
            values=[float(v.strip()) for v in observed.strip().splitlines()[0].split(',')]
            if len(values)!=3 or any(not math.isfinite(v) for v in values):raise ValueError('finite GPU metrics required')
            receipt['gpu']={'free_mib':values[0],'temperature_c':values[1],'utilization_pct':values[2]}
            gates=protocol['resource_gates'];reasons=[]
            if loaded:reasons.append('resident_models_present')
            if values[0]<gates['nvidia_free_mib_min']:reasons.append('insufficient_reserved_headroom')
            if values[1]>=gates['temperature_c_max_exclusive']:reasons.append('temperature_gate')
            if values[2]>=gates['utilization_pct_max_exclusive']:reasons.append('utilization_gate')
            if reasons:
                receipt.update(status='blocked_before_dispatch',reasons=reasons)
                return receipt
            if api('ps').get('models'):receipt.update(status='blocked_before_dispatch',reasons=['residency_changed']);return receipt
            receipt['requests_started']=1;receipt['status']='outcome_unknown';RESULT.write_text(json.dumps(receipt))
            start=time.monotonic();result=api('generate',request,timeout=45)
            receipt.update(status='response_received_unvalidated',http_seconds=time.monotonic()-start,
                response=result.get('response'),eval_count=result.get('eval_count'),done_reason=result.get('done_reason'))
            receipt['residency_after']=api('ps')
    except Exception as error:
        receipt['status']='outcome_unknown' if receipt['requests_started'] else 'stopped_before_dispatch'
        receipt['error_type']=type(error).__name__
    finally:
        RESULT.write_text(json.dumps(receipt,indent=2));RESULT.chmod(0o600)
    return receipt


if __name__=='__main__':
    result=main();print(json.dumps({k:v for k,v in result.items() if k not in ('response','residency_after')}))
