"""CPU-only analysis of complete, immutable local receipts. No model calls."""
from pathlib import Path
import json
import statistics
import sys
from scipy.stats import beta


def analyze(root):
    records = [json.loads(path.read_bytes()) for path in sorted(root.glob('record-*.json'))]
    completion = json.loads((root/'complete.json').read_bytes())
    if len(records) != 128 or completion.get('complete_schedule') is not True or (root/'failure.json').exists():
        raise ValueError('Incomplete study: no gate decision')
    pairs = {}
    for record in records:
        case = pairs.setdefault(record['case'], {})
        if record['arm'] in case:
            raise ValueError('Duplicate case/arm')
        case[record['arm']] = record
    if len(pairs) != 64 or any(set(pair) != {'full', 'selected'} for pair in pairs.values()):
        raise ValueError('Incomplete paired schedule')
    cells = {'both_success': 0, 'full_only_success': 0, 'selected_only_success': 0, 'both_failure': 0}
    for pair in pairs.values():
        full, selected = (pair[arm]['success'] for arm in ('full', 'selected'))
        key = ('both_success' if full and selected else 'full_only_success' if full
               else 'selected_only_success' if selected else 'both_failure')
        cells[key] += 1
    baseline = cells['both_success'] + cells['full_only_success']
    selected = cells['both_success'] + cells['selected_only_success']
    lost = cells['full_only_success']
    lower = float(beta.ppf(.025, baseline, 65-baseline)) if baseline else 0.
    upper = (1. if baseline == 0 or lost == baseline else
             float(beta.ppf(.975, lost+1, baseline-lost)))
    arms = {}
    for arm in ('full', 'selected'):
        rows = [pair[arm] for pair in pairs.values()]
        arms[arm] = {'successes': sum(row['success'] for row in rows),
            'schema_failures': sum(not row['schema_valid'] for row in rows),
            'prompt_tokens': sum(row['prompt_eval_count'] for row in rows),
            'output_tokens': sum(row['eval_count'] for row in rows),
            'prompt_utf8_bytes': sum(row['prompt_utf8_bytes'] for row in rows),
            'wall_seconds': sum(row['wall_seconds'] for row in rows),
            'median_wall_seconds': statistics.median(row['wall_seconds'] for row in rows),
            'load_seconds': sum(row['load_duration'] or 0 for row in rows)/1e9}
    selection = json.loads((root/'selection.json').read_bytes())
    retention = selection['offline_evidence_retention'].values()
    return {'cases': 64, 'paired_outcomes': cells, 'arms': arms,
        'conditional_regression_observed': lost/baseline if baseline else None,
        'relative_net_accuracy_loss_observed': (baseline-selected)/baseline if baseline else None,
        'model_based_baseline_lower_97_5': lower,
        'model_based_conditional_regression_upper_97_5': upper,
        'exploratory_synthetic_gate_pass': lower >= .90 and upper <= .08,
        'statistical_scope': 'Exact binomial bounds only under IID paired draws from this synthetic generator; not real-user calibration or production admission',
        'production_admission': False,
        'prompt_token_reduction': 1-arms['selected']['prompt_tokens']/arms['full']['prompt_tokens'],
        'nomic_all_required_retained': sum(row['nomic_all_required'] for row in retention),
        'lexical_all_required_retained': sum(row['lexical_all_required'] for row in retention),
        'embedding_prompt_tokens': [row['prompt_eval_count'] for row in selection['embedding_cost']],
        'embedding_wall_seconds': sum(row['wall_seconds'] for row in selection['embedding_cost']),
        'latency_caution': 'Paired randomized order; cold load/cache/thermal variation observed, not a causal cross-model ranking',
        'failures': [row for row in records if not row['success']]}


if __name__ == '__main__':
    print(json.dumps(analyze(Path(sys.argv[1])), indent=2, allow_nan=False))
