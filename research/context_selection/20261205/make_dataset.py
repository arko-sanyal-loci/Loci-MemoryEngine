"""Synthetic extraction fixtures only. No network, models, or private inputs."""
import hashlib
import json
import random
from pathlib import Path

DOMAINS = {
    'instrument_calibration': ('instrument', [('offset', 'calibration offset'), ('gain', 'calibration gain'), ('interval', 'recalibration interval')]),
    'software_release': ('release', [('build', 'build identifier'), ('runtime', 'runtime version'), ('artifact', 'artifact identifier')]),
    'bibliographic_edition': ('edition', [('catalog', 'catalog identifier'), ('imprint', 'imprint'), ('pages', 'page count')]),
    'dependency_record': ('package', [('version', 'declared version'), ('registry', 'registry identifier'), ('checksum', 'checksum identifier')]),
}
SEED = 'arc-context-selection-synthetic-v1-20261205'


def value_for(domain, field, rng):
    token = ''.join(rng.choices('abcdefghjkmnpqrstuvwxyz23456789', k=10))
    if field == 'offset': return f'{rng.randint(101, 999)/100:.2f} mV'
    if field == 'gain': return f'{rng.randint(1001, 1999)/1000:.3f}'
    if field == 'interval': return f'{rng.randint(17, 183)} days'
    if field in ('runtime', 'version'): return f'{rng.randint(2, 19)}.{rng.randint(0, 39)}.{rng.randint(0, 99)}'
    if field == 'pages': return str(rng.randint(121, 987))
    if field == 'imprint': return 'Press-' + token
    return field + '-' + token


def build():
    cases, answers = [], []
    for index in range(64):
        case_id = f'synthetic-{index:03d}'
        seed = hashlib.sha256(f'{SEED}:{case_id}'.encode()).hexdigest()
        rng = random.Random(int(seed, 16))
        domain = rng.choice(list(DOMAINS))
        entity, fields = DOMAINS[domain]
        count = rng.randint(1, 3)
        selected = rng.sample(fields, count)
        target = entity.upper() + '-' + ''.join(rng.choices('ABCDEFGHJKLMNPQRSTUVWXYZ23456789', k=7))
        records, facts = [], {}
        ids = rng.sample(range(100000, 999999), 6)
        for j in range(6):
            key, label = selected[j] if j < count else rng.choice(fields)
            subject = target if j < count else target + '-' + str(j-count+1)
            value = value_for(domain, key, rng)
            if j >= count:
                while value in [v['value'] for v in facts.values()]:
                    value = value_for(domain, key, rng)
            source_id = f'SRC-{ids[j]}'
            text = (f'Current approved {entity} record for {subject}. '
                    f'The {label} for {subject} is {value}. '
                    'This record applies only to the exact identifier stated here; '
                    'similarly named identifiers are separate records.')
            records.append({'id': source_id, 'text': text})
            if j < count:
                facts[key] = {'value': value, 'source': source_id}
        rng.shuffle(records)
        labels = ', '.join(f'{key} ({label})' for key, label in selected)
        question = (f'For the exact {entity} identifier {target}, extract {labels} from the supplied notes. '
                    'Return each requested field as an object with value (the exact string, including units) '
                    'and source (the single supporting note ID). '
                    'Do not substitute records for similarly named identifiers.')
        cases.append({'id': case_id, 'domain': domain, 'query': question,
                      'fields': [key for key, _ in selected], 'notes': records})
        answers.append((case_id, facts))
    return cases, dict(answers)


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode()


def main():
    root = Path(__file__).resolve().parent
    for name, content in zip(('dataset.json', 'gold.json'), build()):
        data = encoded(content)
        (root / name).write_bytes(data)
        print(name, hashlib.sha256(data).hexdigest())


if __name__ == '__main__': main()
