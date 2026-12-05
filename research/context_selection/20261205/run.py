"""Once-only PUBLIC synthetic context selection; never a private dispatcher.

No resume/retry, weight download, cloud provider, unload, or production admission.
The results directory is the launch fence, not a distributed inference lock.
"""
import datetime
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import random
import re
import signal
import socket
import subprocess
import threading
import time
import urllib.request

ROOT = Path(__file__).resolve().parent
OPENER = None
DEADLINE = None
PROTOCOL = None


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def pairs(items):
    result = {}
    for key, value in items:
        require(key not in result, 'duplicate JSON key')
        result[key] = value
    return result


def invalid_constant(_):
    raise ValueError('nonfinite JSON')


def loads(raw):
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid_constant)


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def save(path, value):
    raw = value if isinstance(value, bytes) else encoded(value)
    with path.open('xb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise RuntimeError('redirect refused')


def api(port, path, data=None, capture=None):
    require(port in (11434, 11435), 'unapproved port')
    timeout = min(PROTOCOL['request_seconds'], DEADLINE - time.monotonic())
    require(timeout > 0, 'global deadline reached')
    request = urllib.request.Request(
        f'http://127.0.0.1:{port}{path}',
        data=None if data is None else encoded(data),
        headers={'Content-Type': 'application/json'})
    with OPENER.open(request, timeout=timeout) as response:
        raw = response.read(8 * 1024 * 1024 + 1)
    if capture is not None:
        save(capture, raw)  # Preserve even invalid runtime output before parsing.
    require(len(raw) <= 8 * 1024 * 1024, 'oversized response')
    require(time.monotonic() <= DEADLINE, 'deadline elapsed in request')
    return loads(raw)


def metadata(port, model, *, idle=False):
    version = api(port, '/api/version')
    require(type(version) is dict and version.get('version') == PROTOCOL['ollama_version'], 'runtime changed')
    tags = model_list(api(port, '/api/tags'))
    require(any(m['name'] == model['name'] and m['digest'] == model['digest']
                for m in tags), 'pinned model missing or changed')
    residents = model_list(api(port, '/api/ps'))
    require(all(not idle and m['name'] == model['name'] and m['digest'] == model['digest']
                for m in residents), 'lane busy with unrelated model')
    return residents


def model_list(response):
    require(type(response) is dict and type(response.get('models')) is list,
            'invalid model metadata container')
    require(all(type(model) is dict and type(model.get('name')) is str
                and type(model.get('digest')) is str for model in response['models']),
            'invalid model metadata entry')
    return response['models']


def allocated_model(port, model):
    residents = metadata(port, model)
    require(len(residents) == 1, 'expected resident model not reported')
    resident = residents[0]
    require(type(resident.get('size')) is int and type(resident.get('size_vram')) is int
            and resident['size'] > 0 and resident['size_vram'] >= resident['size'] * 0.90,
            'requested model GPU residency not confirmed')
    return resident


def cosine(left, right):
    require(len(left) == len(right) == 768, 'wrong embedding dimensions')
    require(all(type(x) in (int, float) and math.isfinite(x) for x in left + right),
            'invalid vector')
    norm = math.sqrt(sum(x*x for x in left) * sum(x*x for x in right))
    require(norm > 0 and math.isfinite(norm), 'zero or invalid vector norm')
    return sum(a*b for a, b in zip(left, right)) / norm


def lexical_ids(case):
    """Offline control; same top3 budget/tie/order, never sent to generator."""
    tokens = lambda text: set(re.findall(r'[a-z0-9]+', text.lower()))
    query = tokens(case['query'])
    def score(note):
        terms = tokens(note['text'])
        return len(query & terms) / len(query | terms)
    return [note['id'] for note in sorted(case['notes'],
            key=lambda note: (-score(note), note['id']))[:3]]


def hardware_snapshot(*, initial=False):
    result = subprocess.run(['nvidia-smi',
        '--query-gpu=uuid,memory.free,temperature.gpu', '--format=csv,noheader,nounits'],
        capture_output=True, text=True, timeout=5, check=True)
    rows = [line.split(',') for line in result.stdout.strip().splitlines()]
    require(len(rows) == 1 and len(rows[0]) == 3, 'unexpected NVIDIA topology')
    uuid, free, temperature = [x.strip() for x in rows[0]]
    require(int(temperature) < 75, 'conservative thermal stop')
    if initial:
        require(int(free) >= 7000, 'insufficient initial NVIDIA memory headroom')
    # This is a sampled stop condition, not a hardware health certification.
    return {'uuid': uuid, 'free_mib': int(free), 'temperature_c': int(temperature)}


def deadline_alarm(signum, frame):
    raise TimeoutError('hard wall-clock study deadline')


def make_prompt(case, note_ids):
    notes = [note for note in case['notes'] if note['id'] in note_ids]
    return ('Use only the supplied fictional records. Return JSON matching the schema. '
            'Each requested field must contain its exact value and the ID of the note '
            'supporting that value. If the evidence is missing, use null for value and source. '
            'No commentary.\nQUESTION: ' + case['query'] + '\nNOTES:\n' +
            json.dumps(notes, ensure_ascii=True))


def answer_schema(fields):
    field = {'type': 'object', 'properties': {
        'value': {'type': ['string', 'null']}, 'source': {'type': ['string', 'null']}},
        'required': ['value', 'source'], 'additionalProperties': False}
    return {'type': 'object', 'properties': {key: field for key in fields},
            'required': list(fields), 'additionalProperties': False}


def validate_fixtures(cases, gold):
    require(type(cases) is list and len(cases) == 64 and type(gold) is dict,
            'unexpected fixture containers/count')
    identifiers = []
    for case in cases:
        require(type(case) is dict and type(case.get('id')) is str and
                type(case.get('query')) is str and type(case.get('fields')) is list and
                1 <= len(case['fields']) <= 3 and all(type(k) is str for k in case['fields']) and
                len(set(case['fields'])) == len(case['fields']), 'invalid case contract')
        identifiers.append(case['id'])
        notes = case.get('notes')
        require(type(notes) is list and len(notes) == 6 and
                all(type(n) is dict and type(n.get('id')) is str and
                    type(n.get('text')) is str for n in notes), 'invalid notes contract')
        ids = {note['id'] for note in notes}
        require(len(ids) == 6, 'duplicate note ID')
        expected = gold.get(case['id'])
        require(type(expected) is dict and set(expected) == set(case['fields']) and
                all(type(v) is dict and set(v) == {'value', 'source'} and
                    type(v['value']) is str and type(v['source']) is str and v['source'] in ids
                    for v in expected.values()), 'invalid gold contract')
    require(len(set(identifiers)) == 64 and set(identifiers) == set(gold),
            'duplicate or mismatched case IDs')


def judge(response_text, expected):
    try:
        actual = loads(response_text)
        valid = (type(actual) is dict and set(actual) == set(expected) and
                 all(type(v) is dict and set(v) == {'value', 'source'} and
                     all(x is None or type(x) is str for x in v.values())
                     for v in actual.values()))
        return {'schema_valid': valid, 'success': bool(valid and actual == expected),
                'actual': actual}
    except (ValueError, RuntimeError, TypeError):
        return {'schema_valid': False, 'success': False, 'actual': None}


def sample_nvidia(out, stop):
    # Observational sampler only. Intel hardware utilization remains unmeasured.
    with (out/'nvidia-samples.jsonl').open('x') as stream:
        while not stop.is_set():
            try:
                result = subprocess.run(['nvidia-smi',
                    '--query-gpu=timestamp,uuid,utilization.gpu,memory.used,temperature.gpu,power.draw',
                    '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=3)
                stream.write(json.dumps({'monotonic': time.monotonic(),
                    'returncode': result.returncode, 'csv': result.stdout[:4096]})+'\n')
                stream.flush()
            except Exception as exc:
                stream.write(json.dumps({'error_type': type(exc).__name__})+'\n')
                stream.flush()
            stop.wait(0.5)
        os.fsync(stream.fileno())


def run():
    global OPENER, DEADLINE, PROTOCOL
    require(socket.gethostname() == 'arko-loci-workstation', 'workstation only')
    os.umask(0o077)
    PROTOCOL = loads((ROOT/'protocol.json').read_bytes())
    for filename, digest in PROTOCOL['frozen_files'].items():
        require(hashlib.sha256((ROOT/filename).read_bytes()).hexdigest() == digest,
                'frozen source/fixture changed')
    OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    lock = (Path.home()/'LOCI-Archive/.gpu-diagnostic.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    out = ROOT/'results'
    out.mkdir(mode=0o700, exist_ok=False)
    DEADLINE = time.monotonic() + PROTOCOL['global_seconds']
    previous_handler = signal.signal(signal.SIGALRM, deadline_alarm)
    signal.setitimer(signal.ITIMER_REAL, PROTOCOL['global_seconds'])
    save(out/'launch.json', {'utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
         'protocol_sha256': hashlib.sha256((ROOT/'protocol.json').read_bytes()).hexdigest(),
         'cooperative_lock_only': True, 'production_admission': False})
    stop = threading.Event()
    sampler = None
    attempted = 0
    completed = 0
    records = []
    try:
        metadata(11434, PROTOCOL['generation'], idle=True)
        metadata(11435, PROTOCOL['embedding'], idle=True)
        save(out/'initial-hardware.json', hardware_snapshot(initial=True))
        cases = loads((ROOT/'dataset.json').read_bytes())
        gold = loads((ROOT/'gold.json').read_bytes())
        validate_fixtures(cases, gold)
        sampler = threading.Thread(target=sample_nvidia, args=(out, stop), daemon=True)
        sampler.start()
        selected = {}
        embedding_cost = []
        # Selection frozen for ALL cases before any generator answer is observed.
        for batch_index in range(4):
            hardware_snapshot()
            batch = cases[batch_index*16:(batch_index+1)*16]
            inputs = []
            for case in batch:
                inputs.extend('search_document: '+note['text'] for note in case['notes'])
                inputs.append('search_query: '+case['query'])
            metadata(11435, PROTOCOL['embedding'])
            payload = {'model': PROTOCOL['embedding']['name'], 'input': inputs,
                       'truncate': False, 'keep_alive': '5m'}
            save(out/f'embed-attempt-{batch_index}.json', payload)
            started = time.monotonic()
            result = api(11435, '/api/embed', payload, out/f'embed-response-{batch_index}.json')
            save(out/f'embed-residency-{batch_index}.json', allocated_model(11435, PROTOCOL['embedding']))
            require(result['model'] == PROTOCOL['embedding']['name'], 'embedding model mismatch')
            vectors = result['embeddings']
            require(len(vectors) == len(inputs), 'embedding count mismatch')
            for index, case in enumerate(batch):
                docs = vectors[index*7:index*7+6]
                query = vectors[index*7+6]
                scores = [(note['id'], cosine(query, vec))
                          for note, vec in zip(case['notes'], docs)]
                ranks = sorted(scores, key=lambda pair: (-pair[1], pair[0]))
                selected[case['id']] = {'ids': [x[0] for x in ranks[:3]], 'ranking': ranks}
            embedding_cost.append({'wall_seconds': time.monotonic()-started,
                                   'prompt_eval_count': result.get('prompt_eval_count')})
        # Diagnose evidence retention for both selectors without changing routing.
        retention = {}
        for case in cases:
            required = {value['source'] for value in gold[case['id']].values()}
            lexical = lexical_ids(case)
            retention[case['id']] = {'nomic_all_required': required <= set(selected[case['id']]['ids']),
                 'lexical_ids': lexical, 'lexical_all_required': required <= set(lexical)}
        save(out/'selection.json', {'cases': selected, 'embedding_cost': embedding_cost,
                                    'offline_evidence_retention': retention})
        # Balanced arm order, independently shuffled from fixture generation.
        rng = random.Random(PROTOCOL['schedule_seed'])
        ordered = list(cases)
        rng.shuffle(ordered)
        arms = [['full', 'selected'] for _ in range(32)] + [['selected', 'full'] for _ in range(32)]
        rng.shuffle(arms)
        schedule = [(case['id'], arm) for case, pair in zip(ordered, arms) for arm in pair]
        save(out/'schedule.json', schedule)
        lookup = {case['id']: case for case in cases}
        for case_id, arm in schedule:
            hardware_snapshot()
            metadata(11434, PROTOCOL['generation'])
            metadata(11435, PROTOCOL['embedding'])
            case = lookup[case_id]
            ids = ([note['id'] for note in case['notes']] if arm == 'full'
                   else selected[case_id]['ids'])
            payload = {'model': PROTOCOL['generation']['name'],
                'prompt': make_prompt(case, ids), 'format': answer_schema(case['fields']),
                'stream': False, 'keep_alive': '5m',
                'options': {'temperature': 0, 'seed': 65331, 'num_ctx': 8192, 'num_predict': 384}}
            attempted += 1
            save(out/f'attempt-{attempted:03}.json', {'case': case_id, 'arm': arm,
                 'payload': payload, 'payload_sha256': hashlib.sha256(encoded(payload)).hexdigest()})
            started = time.monotonic()
            result = api(11434, '/api/generate', payload, out/f'response-{attempted:03}.json')
            save(out/f'residency-{attempted:03}.json', allocated_model(11434, PROTOCOL['generation']))
            require(result.get('model') == PROTOCOL['generation']['name'] and
                    result.get('done') is True and result.get('done_reason') == 'stop' and
                    result.get('truncated', False) is False and
                    type(result.get('response')) is str, 'uncertain/invalid runtime completion')
            for count in ('prompt_eval_count', 'eval_count'):
                require(type(result.get(count)) is int and result[count] >= 0,
                        'missing token accounting')
            require(result['prompt_eval_count'] < 7808, 'context headroom exhausted')
            require(result['eval_count'] <= 384 and
                    result['prompt_eval_count'] + result['eval_count'] <= 8192,
                    'runtime exceeded frozen token options')
            record = {'case': case_id, 'arm': arm, 'attempt': attempted,
                'wall_seconds': time.monotonic()-started,
                'prompt_utf8_bytes': len(payload['prompt'].encode()),
                **{key: result.get(key) for key in ('prompt_eval_count', 'eval_count',
                    'prompt_eval_cached_count', 'total_duration', 'load_duration',
                    'prompt_eval_duration', 'eval_duration')},
                **judge(result['response'], gold[case_id])}
            save(out/f'record-{attempted:03}.json', record)
            records.append(record)
            completed += 1
        save(out/'complete.json', {'attempted': attempted, 'completed': completed,
             'complete_schedule': completed == 128, 'production_admission': False})
    except BaseException as exc:
        save(out/'failure.json', {'error_type': type(exc).__name__, 'message': str(exc)[:500],
             'attempted_generation': attempted, 'completed_generation': completed,
             'uncertain_inflight': attempted > completed, 'retry_allowed': False,
             'production_admission': False})
        raise
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_handler)
        stop.set()
        if sampler is not None:
            sampler.join(timeout=4)
        lock.close()


if __name__ == '__main__':
    run()
