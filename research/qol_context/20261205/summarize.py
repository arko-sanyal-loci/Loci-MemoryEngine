"""Allowlisted public summary of synthetic pilot receipts; no device UUID/paths.

This computes exposed-fixture coarse labels, not human semantic correctness or
QOL/Turing outcomes. Preserve private original receipts independently.
"""
import argparse
import hashlib
import json
from pathlib import Path
import statistics


def read(path):
    raw = path.read_bytes()
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError('receipt exceeds bound')
    return [json.loads(line) for line in raw.splitlines()], hashlib.sha256(raw).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('initial', 'continuation', 'fixture', 'output'):
        p.add_argument('--' + name, required=True, type=Path)
    args = p.parse_args()
    initial, initial_hash = read(args.initial)
    continued, continued_hash = read(args.continuation)
    fixture = json.loads(args.fixture.read_text())
    if fixture.get('synthetic') is not True:
        raise ValueError('synthetic fixture required')
    starts = [e for e in initial if e['event'] == 'gpu_request_started']
    if len(starts) != 1 or starts[0]['label'] != 'single_paired_embedding_batch':
        raise ValueError('unexpected initial GPU requests')
    if not any(e['event'] == 'completed' and e['gpu_requests'] == 8 for e in continued):
        raise ValueError('continuation not complete')
    begin = next(e for e in continued if e['event'] == 'run_begin')
    if begin['fixture'] != fixture:
        raise ValueError('fixture changed')
    embedding = next(e for e in initial if e['event'] == 'embedding_diagnostics')
    observations = [e for e in continued if e['event'] == 'classification_observation']
    expected = {(c['id'], variant) for c in fixture['cases'] for variant in ('baseline', 'context_rich')}
    if len(observations) != 8 or {(e['case_id'], e['variant']) for e in observations} != expected:
        raise ValueError('missing or duplicate observations')
    rows = []
    for event in observations:
        gold = fixture['expected_labels'][event['case_id']]
        answer = event['parsed']
        ok = event['shape_valid'] and answer['speech_act'] in gold[event['variant'] + '_speech_act'] \
            and answer['operation'] in gold['operation']
        rows.append({k: event[k] for k in ('case_id', 'variant', 'shape_valid', 'parsed')}
                    | {'coarse_allowed_labels_match': bool(ok)})
    times = [{'label': e['label'], 'seconds': e['elapsed_seconds'],
              'eval_count': e['response'].get('eval_count'),
              'eval_duration_ns': e['response'].get('eval_duration')}
             for e in continued if e['event'] == 'gpu_http_response']
    final = next(e for e in continued if e['event'] == 'completed')
    ps = final['post_ps']['models']
    result = {'format': 'loci.qol-exploratory-pilot.v1',
              'fixture_sha256': hashlib.sha256(args.fixture.read_bytes()).hexdigest(),
              'private_initial_receipt_sha256': initial_hash,
              'private_continuation_receipt_sha256': continued_hash,
              'runner_sha256': begin['source_sha256'], 'model_pins': begin['model_pins'],
              'options': begin['options'], 'human_judges': 0, 'turing_result': 'not_run',
              'embedding_reused_not_rerun': True, 'initial_stop': 'post-embedding resource admission',
              'continuation_amendment': 'bounded telemetry-only quiet wait; same thresholds; no HTTP retries',
              'embedding': {k: embedding[k] for k in ('dimensions', 'paired_cosines')},
              'observations': rows, 'timing': times,
              'http_seconds_p50_including_first_cold_call': statistics.median(t['seconds'] for t in times),
              'backend_reported_vram_bytes': [{k: m[k] for k in ('name', 'digest', 'size_vram')} for m in ps],
              'coarse_label_counts': {v: {'matched': sum(e['coarse_allowed_labels_match'] for e in rows if e['variant'] == v),
                                        'total': sum(e['variant'] == v for e in rows)} for v in ('baseline', 'context_rich')},
              'limits': ['Four exposed synthetic cases, one sample per variant; not held-out generalization.',
                         'No independent human semantic/QOL evaluation, no Turing pass.',
                         'Model and embeddings are not execution or consent authority.',
                         'Similarity is not correctness, confidence, affect or permission.',
                         'Compound archive-and-remove request was reduced to archive by both variants: full plan completeness is unresolved.',
                         'First generation includes cold load; later calls are warm; no latency comparison claimed.',
                         'Backend-reported VRAM plus device telemetry is evidence of local offload, not per-kernel attribution.',
                         'No model weights, policy thresholds or exposed gold labels were tuned after results.']}
    with args.output.open('x') as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write('\n')


if __name__ == '__main__':
    main()
