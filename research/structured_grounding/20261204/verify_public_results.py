"""Recompute published dev scores and file hashes without inference."""
import hashlib,json,pathlib
p=pathlib.Path(__file__).resolve().parent
protocol=json.loads((p/'protocol-public.json').read_text());cases={c['id']:c for c in protocol['dev_cases']}
records=[json.loads(l) for l in (p/'results/records.jsonl').read_text().splitlines()]
launch=json.loads((p/'results/launch.json').read_text())
for name in ['run.py','dependency_evidence.py','source-manifest.json']:
 assert hashlib.sha256((p/name).read_bytes()).hexdigest()==launch['hashes'][name]
assert launch['hashes']['protocol.json']==protocol['full_protocol_sha256']
assert len(records)==8 and len({(r['id'],r['arm']) for r in records})==8
counts={'raw':0,'structured':0}
for r in records:
 assert r['partition']=='dev' and r['valid_runtime']
 actual=dict(r['parsed']);expected=dict(cases[r['id']]['expected'])
 for name in ['undeclared_distributions','unknown_import_modules','citations']:
  actual[name]=sorted(actual[name]);expected[name]=sorted(expected[name])
 accepted=actual==expected and actual['installed_version_known'] is False
 assert accepted==r['score']['accepted'];counts[r['arm']]+=accepted
assert counts=={'raw':1,'structured':2}
print(json.dumps({'verified_dev_calls':8,'accepted':counts,'reserved_model_calls':0}))
