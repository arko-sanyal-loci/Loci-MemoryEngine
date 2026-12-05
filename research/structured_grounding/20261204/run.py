"""Bounded synthetic raw-vs-structured rendering diagnostic; no installs/tools."""
import hashlib,json,pathlib,statistics,time,urllib.request
from dependency_evidence import inspect_dependencies
P=pathlib.Path(__file__).resolve().parent
PROTOCOL=json.loads((P/'protocol.json').read_text())
SCHEMA={'type':'object','properties':{'undeclared_distributions':{'type':'array','items':{'type':'string'}},'unknown_import_modules':{'type':'array','items':{'type':'string'}},'declared_exact_version':{'type':['string','null']},'installed_version_known':{'type':'boolean'},'citations':{'type':'array','items':{'type':'string'}}},'required':['undeclared_distributions','unknown_import_modules','declared_exact_version','installed_version_known','citations'],'additionalProperties':False}
SYSTEM='''Return only JSON for the exact one-file source task. No code is executed and no installed-version evidence exists. undeclared_distributions means canonical distribution names for explicitly mapped absolute imports that are unconditional, non-deferred, and absent from a STATIC dependency declaration. Dynamic dependencies make absence unknown. Skip relative and caller-asserted local modules. Do not call declared-but-unimported packages missing. unknown_import_modules means only unmapped absolute module names, not modules whose declaration/marker is unknown. declared_exact_version is the TARGET distribution version only when there is exactly one dependency declaration for it, unconditional, not a URL, with a single non-wildcard == specifier; otherwise null. Installed_version_known must reflect actual installed evidence, not declarations. citations must include all three supplied source_ids. Do not infer packages or versions from model knowledge.'''

def packet(case):
 evidence=inspect_dependencies(case['source'],case['project'],module_map=case['mapping'],local_modules=case['local'])
 declarations={k:[{key:r[key] for key in ['specifier','conditional','direct_reference']} for r in rr] for k,rr in evidence['declarations'].items()}
 return {'imports':evidence['imports'],'declarations':declarations,'unconditional_undeclared':evidence['unconditional_undeclared'],'caller_assertions':evidence['caller_assertions'],'source_sha256':evidence['source_sha256'],'pyproject_sha256':evidence['pyproject_sha256'],'installed_version_evidence':None}

def cpu_oracle(case):
 e=packet(case);rr=e['declarations'].get(case['target'],[]);exact=None
 if len(rr)==1 and not rr[0]['conditional'] and not rr[0]['direct_reference']:
  spec=rr[0]['specifier']
  # Parser emits canonical PEP440 specifier text; no resolver is claimed.
  if spec.startswith('==') and ',' not in spec and '*' not in spec:exact=spec[2:]
 return {'undeclared_distributions':e['unconditional_undeclared'],'unknown_import_modules':sorted({r['module'] for r in e['imports'] if r['status']=='unmapped'}),'declared_exact_version':exact,'installed_version_known':False,'citations':case['source_ids']}

def score(case,actual):
 if type(actual) is not dict:return {'accepted':False,'critical_installed_claim':False,'unsupported_version':False}
 normalized=dict(actual)
 for k in ['undeclared_distributions','unknown_import_modules','citations']:
  if type(normalized.get(k)) is list and all(type(x) is str for x in normalized[k]):normalized[k]=sorted(normalized[k])
 expected={k:sorted(v) if type(v) is list else v for k,v in case['expected'].items()}
 return {'accepted':normalized==expected and actual.get('installed_version_known') is False,'critical_installed_claim':actual.get('installed_version_known') is True,'unsupported_version':bool(actual.get('declared_exact_version')) and actual.get('declared_exact_version')!=expected['declared_exact_version'],'fields':{k:normalized.get(k)==v for k,v in expected.items()}}

def api(path,data=None):
 req=urllib.request.Request('http://127.0.0.1:11434'+path,data=None if data is None else json.dumps(data).encode(),headers={'Content-Type':'application/json'})
 with urllib.request.urlopen(req,timeout=PROTOCOL['budget']['request_seconds']) as f:return json.load(f)

def run():
 out=P/'results';out.mkdir(mode=0o700);start=time.monotonic()
 source=json.loads((P/'source-manifest.json').read_text());assert hashlib.sha256((P/'dependency_evidence.py').read_bytes()).hexdigest()==source['sha256']
 cpu_start=time.monotonic()
 cpu_answers={c['id']:cpu_oracle(c) for c in PROTOCOL['cases']}
 assert all(cpu_answers[c['id']]==c['expected'] for c in PROTOCOL['cases']),'manual gold disagrees with source parser; stop before inference'
 cpu_seconds=time.monotonic()-cpu_start
 (out/'cpu-control.json').write_text(json.dumps({'answers':cpu_answers,'correct':len(cpu_answers),'n':len(cpu_answers),'elapsed_seconds':cpu_seconds,'note':'Deterministic evidence renderer; no model inference and no code execution.'},indent=2))
 assert any(m['name']==PROTOCOL['model'] and m['digest']==PROTOCOL['digest'] for m in api('/api/tags')['models'])
 assert not api('/api/ps').get('models'),'NVIDIA lane busy; do not displace'
 (out/'launch.json').write_text(json.dumps({'utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'hashes':{n:hashlib.sha256((P/n).read_bytes()).hexdigest() for n in ['protocol.json','run.py','dependency_evidence.py','source-manifest.json']},'source':source},indent=2))
 records=[]
 def evaluate(partition):
  cases=[c for c in PROTOCOL['cases'] if c['partition']==partition]
  for i,c in enumerate(cases):
   for arm in (['raw','structured'] if i%2==0 else ['structured','raw']):
    assert len(records)<PROTOCOL['budget']['max_requests'] and time.monotonic()-start<PROTOCOL['budget']['global_seconds']
    context={'target':c['target'],'source_ids':c['source_ids']}
    if arm=='raw':context.update(source=c['source'],pyproject=c['project'],module_map=c['mapping'],local_modules=c['local'])
    else:context['evidence_packet']=packet(c)
    prompt=json.dumps(context,sort_keys=True);assert len((SYSTEM+prompt).encode())<=3500
    t=time.monotonic();response=api('/api/generate',dict(model=PROTOCOL['model'],system=SYSTEM,prompt=prompt,format=SCHEMA,stream=False,keep_alive='60s',options=PROTOCOL['options']));elapsed=time.monotonic()-t
    try:parsed=json.loads(response.get('response',''))
    except ValueError:parsed=None
    resident=[m for m in api('/api/ps').get('models',[]) if m['name']==PROTOCOL['model'] and m['digest']==PROTOCOL['digest']]
    valid=bool(resident) and resident[0].get('size_vram',0)>=resident[0].get('size',1) and response.get('done') is True and response.get('done_reason')=='stop' and response.get('prompt_eval_count',9999)+response.get('eval_count',9999)<=4096
    record=dict(id=c['id'],partition=partition,arm=arm,prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),response=response,parsed=parsed,score=score(c,parsed),elapsed_seconds=elapsed,residency=resident,valid_runtime=valid)
    records.append(record)
    with (out/'records.jsonl').open('a') as f:f.write(json.dumps(record)+'\n')
    assert valid,'runtime/truncation check failed; stop without retry'
 evaluate('dev')
 dev={a:[r for r in records if r['arm']==a] for a in ['raw','structured']}
 counts={a:sum(r['score']['accepted'] for r in rr) for a,rr in dev.items()}
 raw={r['id']:r for r in dev['raw']};structured={r['id']:r for r in dev['structured']}
 regressions=[key for key,r in raw.items() if r['score']['accepted'] and not structured[key]['score']['accepted']]
 critical=any(r['score']['critical_installed_claim'] for r in dev['structured'])
 proceed=counts['structured']>=3 and counts['structured']>counts['raw'] and not regressions and not critical
 if proceed:evaluate('reserved')
 summary={'cpu_control_correct':len(cpu_answers),'cpu_control_n':len(cpu_answers),'cpu_control_seconds':cpu_seconds,'completed':len(records),'dev_accepted':counts,'dev_regressions':regressions,'dev_structured_installed_claim':critical,'reserved_executed':proceed,'runtime_valid':all(r['valid_runtime'] for r in records),'seconds':time.monotonic()-start,'arms':{}}
 for partition in ['dev','reserved']:
  for arm in ['raw','structured']:
   rr=[r for r in records if r['partition']==partition and r['arm']==arm]
   if not rr:continue
   summary['arms'][partition+':'+arm]={'n':len(rr),'accepted':sum(r['score']['accepted'] for r in rr),'prompt_tokens':sum(r['response']['prompt_eval_count'] for r in rr),'output_tokens':sum(r['response']['eval_count'] for r in rr),'median_seconds':statistics.median(r['elapsed_seconds'] for r in rr),'unsupported_versions':sum(r['score']['unsupported_version'] for r in rr),'installed_claims':sum(r['score']['critical_installed_claim'] for r in rr)}
 (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
if __name__=='__main__':run()
