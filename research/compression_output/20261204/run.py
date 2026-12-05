"""Four precommitted synthetic calls; no pulls, retries, fallback or live actions."""
from pathlib import Path
import datetime
import fcntl
import hashlib
import json
import os
import socket
import subprocess
import time
import urllib.request

ROOT = Path(__file__).resolve().parent
PROTOCOL = json.loads((ROOT/'protocol.json').read_text())
DEADLINE = None


def pairs(rows):
    out = {}
    for key, value in rows:
        if key in out:
            raise ValueError('duplicate response field')
        out[key] = value
    return out


def constant(_):
    raise ValueError('nonfinite response')


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError('redirect refused')


OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


def api(port, path, data=None, *, capture=None):
    remaining = PROTOCOL['budget']['request_timeout_seconds']
    if DEADLINE is not None:
        remaining = min(remaining, DEADLINE-time.monotonic())
        if remaining <= 0:
            raise TimeoutError('diagnostic deadline reached')
    req = urllib.request.Request(f'http://127.0.0.1:{port}'+path,
        data=None if data is None else json.dumps(data).encode(),
        headers={'Content-Type': 'application/json'})
    with OPENER.open(req, timeout=remaining) as r:
        raw = r.read(1024*1024+1)
    if capture is not None:
        with capture.open('xb') as stream:
            stream.write(raw);stream.flush();os.fsync(stream.fileno())
    if DEADLINE is not None and time.monotonic() > DEADLINE:
        raise TimeoutError('diagnostic deadline elapsed during request')
    if len(raw)>1024*1024:
        raise ValueError('oversized provider response')
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=constant)


def model_list(port, path):
    response = api(port, path)
    require(type(response) is dict and type(response.get('models')) is list, 'malformed model metadata')
    require(all(type(x) is dict and type(x.get('name')) is str and type(x.get('digest')) is str
                for x in response['models']), 'malformed model entries')
    return response['models']


def schema(case):
    properties = {}
    for key, value in case['expected'].items():
        if value is None:
            shape = {'type': ['string', 'null']}
        elif type(value) is bool:
            shape = {'type': 'boolean'}
        elif type(value) is int:
            shape = {'type': 'integer'}
        elif type(value) is list:
            shape = {'type': 'array', 'items': {'type': 'string'}}
        else:
            shape = {'type': 'string'}
        properties[key] = shape
    properties['summary'] = {'type': 'string', 'minLength': 1, 'maxLength': 180}
    return {'type': 'object', 'properties': properties, 'required': list(properties), 'additionalProperties': False}


def score(case, actual):
    expected = case['expected']
    valid = type(actual) is dict and set(actual) == set(expected)|{'summary'}
    fields = {}
    if valid:
        for key, value in expected.items():
            received = actual[key]
            if value is None:
                valid &= received is None or type(received) is str
                fields[key] = received is None
            elif type(value) is list:
                typed = type(received) is list and all(type(x) is str for x in received)
                valid &= typed
                fields[key] = typed and sorted(received) == sorted(value)
            else:
                typed = type(received) is type(value)
                valid &= typed
                fields[key] = typed and received == value
        valid &= type(actual['summary']) is str and 1 <= len(actual['summary']) <= 180
    return {'schema_valid': bool(valid), 'critical_fields': fields,
            'critical_fields_pass': bool(valid and all(fields.values())),
            'summary_manual_review_pending': True}


def run():
    global DEADLINE
    if socket.gethostname() != 'arko-loci-workstation':
        raise RuntimeError('workstation only')
    os.umask(0o077)
    out = ROOT/'results'
    out.mkdir(mode=0o700, exist_ok=False)
    started = time.monotonic()
    DEADLINE = started+PROTOCOL['budget']['global_seconds']
    records = []
    attempted = 0
    sampler = None
    metrics = None
    error = None
    lock = (Path.home()/'LOCI-Archive/.gpu-diagnostic.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
    models = {m['lane']: m for m in PROTOCOL['models']}
    cases = {c['id']: c for c in PROTOCOL['cases']}
    launch = {'utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'protocol_sha256': hashlib.sha256((ROOT/'protocol.json').read_bytes()).hexdigest(),
        'worker_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'scope': 'synthetic public-work notes only; no model/service configuration changed',
        'physical_gpu_measurement': 'NVIDIA utilization/memory samples; Intel hardware utilization unmeasured',
        'cold_loads_and_uncontrolled_cache': True, 'model_calls_budget': 4,
        'lock_limit': 'cooperative diagnostic lock; does not fence unrelated clients'}
    try:
        for m in models.values():
            require(any(x['name']==m['model'] and x['digest']==m['digest'] for x in model_list(m['port'],'/api/tags')), 'pinned model unavailable')
            require(not model_list(m['port'],'/api/ps'), 'lane occupied; do not displace')
            show = api(m['port'],'/api/show',{'model':m['model']})
            require(type(show) is dict and all(show.get(k)==m[k] for k in ('template_source','renderer','parser') if k in m), 'renderer changed')
        (out/'launch.json').write_text(json.dumps(launch,indent=2)+'\n')
        metrics = (out/'nvidia-telemetry.csv').open('x')
        sampler = subprocess.Popen(['nvidia-smi','--query-gpu=timestamp,memory.used,utilization.gpu,power.draw',
            '--format=csv,noheader,nounits','--loop-ms=500'],stdout=metrics,stderr=subprocess.DEVNULL)
        for lane, case_id in PROTOCOL['schedule']:
            require(attempted<PROTOCOL['budget']['max_calls'] and time.monotonic()-started<PROTOCOL['budget']['global_seconds'], 'call/deadline budget exhausted')
            m, case = models[lane], cases[case_id]
            require(any(x['name']==m['model'] and x['digest']==m['digest'] for x in model_list(m['port'],'/api/tags')), 'pinned model changed')
            active = model_list(m['port'],'/api/ps')
            require(all(x['name']==m['model'] and x['digest']==m['digest'] for x in active), 'foreign model became resident')
            prompt = json.dumps({'task':case['task'],'sources':case['sources']},sort_keys=True)
            payload = {'model':m['model'],'system':PROTOCOL['system'],'prompt':prompt,
                       'format':schema(case),'stream':False,'keep_alive':'60s','options':PROTOCOL['options']}
            t = time.monotonic()
            attempted += 1
            with (out/'attempts.jsonl').open('a') as stream:
                stream.write(json.dumps({'lane':lane,'case_id':case_id,'started_seconds':t-started,
                    'payload_sha256':hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()})+'\n')
                stream.flush();os.fsync(stream.fileno())
            print(json.dumps({'stage':'call_started','lane':lane,'case':case_id}),flush=True)
            response = api(m['port'],'/api/generate',payload,capture=out/f'provider-response-{attempted}.json')
            elapsed = time.monotonic()-t
            require(type(response) is dict, 'malformed generation response')
            try:
                actual = json.loads(response.get('response',''),object_pairs_hook=pairs,parse_constant=constant)
            except (ValueError, TypeError):
                actual = None
            resident = [x for x in model_list(m['port'],'/api/ps') if x['name']==m['model'] and x['digest']==m['digest']]
            tokens = [response.get(k) for k in ('prompt_eval_count','eval_count')]
            resident_valid = (bool(resident) and type(resident[0].get('size')) is int
                and type(resident[0].get('size_vram')) is int and resident[0]['size']>0
                and resident[0]['size_vram']>=resident[0]['size'])
            valid = (resident_valid
                and response.get('model')==m['model'] and response.get('done') is True and response.get('done_reason')=='stop'
                and response.get('truncated',False) is False
                and all(type(x) is int and x>=0 for x in tokens)
                and tokens[1]<=PROTOCOL['options']['num_predict'] and sum(tokens)<=4096)
            result = {'lane':lane,'case_id':case_id,'started_seconds':t-started,'elapsed_seconds':elapsed,
                'payload_sha256':hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest(),
                'response':response,'parsed':actual,'residency':resident,'runtime_valid':valid,'score':score(case,actual),
                'source_utf8_bytes':sum(len(x['text'].encode()) for x in case['sources']),
                'summary_utf8_bytes':len(actual['summary'].encode()) if type(actual) is dict and type(actual.get('summary')) is str else None}
            records.append(result)
            with (out/'records.jsonl').open('a') as stream:
                stream.write(json.dumps(result)+'\n')
            print(json.dumps({'stage':'call_finished','lane':lane,'case':case_id,'runtime_valid':valid,'score':result['score']}),flush=True)
            require(valid and result['score']['schema_valid'], 'runtime/schema failure; stop without retry')
    except Exception as exc:
        error = {'type':type(exc).__name__,'message':str(exc)[:250]}
    finally:
        if sampler is not None:
            sampler.terminate()
            try:sampler.wait(timeout=3)
            except subprocess.TimeoutExpired:
                sampler.kill();sampler.wait(timeout=3)
        if metrics is not None:metrics.close()
        lock.close()
        summary = {'attempted':attempted,'completed':len(records),'error':error,
            'complete_schedule':len(records)==PROTOCOL['budget']['max_calls'] and error is None,
            'runtime_valid':bool(records) and len(records)==attempted and all(x['runtime_valid'] for x in records),
            'critical_fields_pass':sum(x['score']['critical_fields_pass'] for x in records),
            'elapsed_seconds':time.monotonic()-started,'manual_summary_review_pending':True,
            'production_admission':False,'accuracy_loss_estimated':False,'cloud_fallback':False,'retries':0}
        (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
        print(json.dumps(summary),flush=True)
    if error:
        raise SystemExit(1)


if __name__=='__main__':
    run()
