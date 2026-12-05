"""Post-hoc fixture-grammar diagnostic ONLY; no runtime adapter or model calls.

Demonstrates exact entity + requested-field coverage using the exposed synthetic
record grammar. Not a natural-language parser, version resolver or authorization
boundary. Learned after results; never new held-out quality evidence.
"""
from pathlib import Path
import json
import re
import sys
from make_dataset import DOMAINS

ROOT = Path(__file__).resolve().parent


def select(case, ranking, budget=3):
    if type(budget) is not int or not 1 <= budget <= 6:
        raise ValueError('bounded whole-note budget required')
    entity, labels = DOMAINS[case['domain']]
    match = re.match(r'For the exact '+re.escape(entity)+r' identifier ([A-Z0-9-]+), extract ',
                     case['query'])
    if not match:
        raise ValueError('unsupported fictional query grammar')
    target = match[1]
    fields = case['fields']
    if not fields or len(set(fields)) != len(fields) or not set(fields) <= dict(labels).keys():
        raise ValueError('invalid requested fields')
    requested = ', '.join(f'{field} ({dict(labels)[field]})' for field in fields)
    expected_query = (f'For the exact {entity} identifier {target}, extract {requested} from the supplied notes. '
        'Return each requested field as an object with value (the exact string, including units) '
        'and source (the single supporting note ID). '
        'Do not substitute records for similarly named identifiers.')
    if case['query'] != expected_query:
        raise ValueError('unsupported query tail or requested-field disagreement')
    notes = case['notes']
    ids = [note['id'] for note in notes]
    if len(ids) != len(set(ids)) or set(ranking) != set(ids) or len(ranking) != len(ids):
        raise ValueError('unique complete ranking required')
    candidates = {field: [] for field in fields}
    for note in notes:
        # Full grammar match, including both identical entity occurrences. Prefix
        # or substring matches would wrongly admit TARGET-1 for TARGET.
        for field in fields:
            label = dict(labels)[field]
            pattern = (r'Current approved '+re.escape(entity)+r' record for '+re.escape(target)+
                r'\. The '+re.escape(label)+r' for '+re.escape(target)+r' is ([^\n]+?)\. '+
                r'This record applies only to the exact identifier stated here; '+
                r'similarly named identifiers are separate records\.')
            parsed = re.fullmatch(pattern, note['text'])
            if parsed:
                candidates[field].append(note['id'])
    missing = [field for field, values in candidates.items() if not values]
    ambiguous = [field for field, values in candidates.items() if len(values) > 1]
    required = {sid for values in candidates.values() for sid in values}
    eligible = not missing and not ambiguous and len(required) <= budget
    return {'selected_ids': [sid for sid in ranking if sid in required] if eligible else [],
            'missing_fields': missing, 'ambiguous_fields': ambiguous,
            'over_budget': len(required) > budget, 'complete_fixture_support': eligible,
            'authorization_established': False}


def replay():
    cases = json.loads((ROOT/'dataset.json').read_bytes())
    # Frozen, previously measured rankings. Gold is only loaded AFTER selection.
    raw = json.loads((ROOT/'results/measured-results.json').read_bytes())
    import hashlib
    protocol = json.loads((ROOT/'protocol.json').read_bytes())
    for name in ('dataset.json', 'gold.json'):
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest() != protocol['frozen_files'][name]:
            raise ValueError('frozen fixture changed')
    verified = Path(sys.argv[1])
    selection_path = verified/'selection.json'
    manifest = json.loads((ROOT/'results/receipt-hashes.json').read_bytes())
    if hashlib.sha256(selection_path.read_bytes()).hexdigest() != manifest['results/selection.json']:
        raise ValueError('measured selection receipt changed')
    rankings = json.loads(selection_path.read_bytes())['cases']
    outcomes = {case['id']: select(case, [pair[0] for pair in rankings[case['id']]['ranking']])
                for case in cases}
    gold = json.loads((ROOT/'gold.json').read_bytes())
    retained = {case['id']: {v['source'] for v in gold[case['id']].values()} <=
                set(outcomes[case['id']]['selected_ids']) for case in cases}
    return {'post_hoc_exposed_fixture_diagnostic': True,
        'cases': len(cases), 'all_gold_sources_retained': sum(retained.values()),
        'prior_nomic_all_sources_retained': raw['nomic_all_required_retained'],
        'new_generation_calls': 0, 'new_embedding_calls': 0,
        'answer_quality_unmeasured': True, 'production_admission': False,
        'version_resolution_tested': False, 'outcomes': outcomes}


if __name__ == '__main__':
    print(json.dumps(replay(), indent=2, sort_keys=True))
