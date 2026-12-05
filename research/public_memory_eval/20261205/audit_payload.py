"""Aggregate structural inspection only; no semantic answer inspection or inference."""
from pathlib import Path
from collections import Counter,defaultdict
from datetime import datetime,timezone
import hashlib,importlib.util,json,time
import argparse,os
os.umask(0o077)
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--payload',type=Path,required=True)
parser.add_argument('--output-dir',type=Path,required=True)
parser.add_argument('--mode',choices=('strict','occurrences'),default='strict')
args=parser.parse_args()
root=args.output_dir
if root.exists():raise SystemExit('Output exists; preserve prior results instead of replacing them')
source=args.payload
pins=json.loads(Path(__file__).with_name('source-pins.json').read_text())
entry=next(e for e in pins['original_dataset_files'] if e['path']=='longmemeval_s_cleaned.json')
policy={'file':entry['path'],'expected_bytes':entry['size'],'expected_sha256':entry['lfs_sha256'],'dataset_revision':pins['original_dataset_revision']}
if source.stat().st_size!=policy['expected_bytes']:raise SystemExit('Payload changed; no parsing')
h=hashlib.sha256()
with source.open('rb') as f:
    for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
if source.stat().st_size!=policy['expected_bytes'] or h.hexdigest()!=policy['expected_sha256']:raise SystemExit('Payload changed; no parsing')
started=time.monotonic()
def pairs(values):
    result={}
    for k,v in values:
        if k in result:raise ValueError('duplicate JSON key')
        result[k]=v
    return result
def invalid(value):raise ValueError('nonfinite JSON')
with source.open(encoding='utf-8') as f:rows=json.load(f,object_pairs_hook=pairs,parse_constant=invalid)
if type(rows) is not list or len(rows)!=500:raise SystemExit('Expected pinned 500-case array')
modules={}
for name in ('adapter','history_plan'):
    path=Path(__file__).with_name(name+'.py')
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);modules[name]=m
A,H=modules['adapter'],modules['history_plan']
failures=[];counts=Counter();types=Counter();fields=Counter();partitions=Counter();turn_fields=Counter();sizes=defaultdict(list)
session_banks=defaultdict(set);session_partitions=defaultdict(set);source_digests=Counter();qid_seen=set();case_receipts=[];accepted_indices=[];case_parent=list(range(500))
def find(x):
    while case_parent[x]!=x:case_parent[x]=case_parent[case_parent[x]];x=case_parent[x]
    return x
def union(a,b):
    a,b=find(a),find(b)
    if a!=b:case_parent[max(a,b)]=min(a,b)
for index,case in enumerate(rows):
    if type(case) is not dict:
        failures.append({'index':index,'stage':'schema','reason':'case is not object'});continue
    for k in case:fields[k]+=1
    qid=case.get('question_id')
    if type(qid) is not str:
        failures.append({'index':index,'stage':'schema','reason':'question_id not string'});continue
    if qid in qid_seen:counts['duplicate_question_ids']+=1
    qid_seen.add(qid)
    split_hash=hashlib.sha256(('LOCI-public-eval-query-split-v1\0'+qid).encode()).digest()
    partition='development' if int.from_bytes(split_hash[:8],'big')%5==0 else 'heldout'
    partitions[partition]+=1
    qtype=case.get('question_type')
    types[qtype if type(qtype) is str else 'invalid_type']+=1
    try:
        view=(A.retrieval_input if args.mode=='strict' else A.retrieval_input_occurrences)(case,namespace_salt='LOCI-public-S-structural-audit-v1')
        counts['adapter_accepted']+=1;accepted_indices.append(index)
    except (ValueError,TypeError,KeyError,RecursionError) as exc:
        failures.append({'index':index,'stage':'adapter','reason':str(exc)[:160]});continue
    bank_bytes=0;turn_count=0
    for raw_session,session in zip(case['haystack_sessions'],view['sources']):
        payload=[]
        for raw_turn,turn in zip(raw_session,session['turns']):
            for key in raw_turn:turn_fields[key]+=1
            size=len(turn['content'].encode());sizes['turn_bytes'].append(size);bank_bytes+=size;turn_count+=1
            payload.append([turn['role'],turn['content']])
        fingerprint=hashlib.sha256(json.dumps(payload,ensure_ascii=True,separators=(',',':')).encode()).hexdigest()
        if session_banks[fingerprint]:union(index,next(iter(session_banks[fingerprint])))
        session_banks[fingerprint].add(index);session_partitions[fingerprint].add(partition);source_digests[fingerprint]+=1
    sizes['bank_bytes'].append(bank_bytes);sizes['turns_per_case'].append(turn_count);sizes['sessions_per_case'].append(len(view['sources']))
    counts['abstention_cases']+=int(qid.endswith('_abs'))
    counts['empty_evidence_session_sets']+=int(not case['answer_session_ids'])
    try:
        plan=H.plan_history(view,content_bytes=1024,max_chunks=32768)
        counts['planner_accepted']+=1;sizes['chunks_per_case'].append(len(plan['chunks']))
        reconstructed={}
        for chunk in plan['chunks']:
            digest=reconstructed.setdefault(chunk['turn_id'],hashlib.sha256());digest.update(chunk['content'].encode())
        for session in view['sources']:
            for turn in session['turns']:
                if reconstructed[turn['id']].hexdigest()!=hashlib.sha256(turn['content'].encode()).hexdigest():raise ValueError('reconstruction differs')
        counts['lossless_reconstruction_verified']+=1
        case_receipts.append({'case_index':index,'question_id_sha256':hashlib.sha256(qid.encode()).hexdigest(),'candidate_partition':partition,'sessions':len(view['sources']),'turns':turn_count,'chunks':len(plan['chunks']),'content_bytes':bank_bytes})
    except (ValueError,TypeError,KeyError) as exc:failures.append({'index':index,'stage':'planner','reason':str(exc)[:160]})
components=Counter(find(i) for i in accepted_indices)
def stats(values):
    if not values:return {'count':0,'min':None,'median':None,'p95_nearest_rank':None,'max':None,'sum':0}
    values=sorted(values);n=len(values)
    return {'count':n,'min':values[0],'median':(values[(n-1)//2]+values[n//2])/2,'p95_nearest_rank':values[max(0,(95*n+99)//100-1)],'max':values[-1],'sum':sum(values)}
shared=sum(len(v)>1 for v in session_banks.values());cross=sum(len(v)>1 for v in session_partitions.values())
report={'format':'loci.public-S-structural-audit.v1','adapter_mode':args.mode,'at_utc':datetime.now(timezone.utc).isoformat(),'dataset_revision':policy['dataset_revision'],'payload_bytes':source.stat().st_size,'payload_sha256':h.hexdigest(),'records':len(rows),'counts':dict(counts),'question_types':dict(types),'top_level_fields':dict(fields),'turn_field_counts':dict(turn_fields),'candidate_query_partitions':dict(partitions),'size_distributions':{k:stats(v) for k,v in sizes.items()},'exact_session_overlap':{'unique_session_fingerprints':len(session_banks),'session_occurrences':sum(source_digests.values()),'fingerprints_in_multiple_cases':shared,'fingerprints_crossing_candidate_query_splits':cross,'connected_case_components':len(components),'largest_case_component':max(components.values(),default=0),'all_case_component_sizes':sorted(components.values(),reverse=True),'component_population':'adapter-accepted cases only; failed cases excluded from overlap assessment'},'failures':failures,'all_schema_and_plans_accepted':counts['adapter_accepted']==500 and counts['planner_accepted']==500 and counts['duplicate_question_ids']==0,'independent_history_split_admitted':False,'split_gate_explanation':'Candidate query split is not admitted; inspect exact-session overlap before selecting a development/test policy. No semantic test answers inspected or scores generated.','token_admission_verified':False,'model_calls':0,'embedding_calls':0,'private_data_reads':0,'audit_elapsed_seconds':round(time.monotonic()-started,3)}
root.mkdir(mode=0o700,parents=False,exist_ok=False)
for name,data in (('structural-audit.json',report),('structural-case-receipts.json',case_receipts)):
    with (root/name).open('x') as f:json.dump(data,f,indent=2);f.write('\n')
compact={k:report[k] for k in ('records','counts','question_types','size_distributions','exact_session_overlap','all_schema_and_plans_accepted','independent_history_split_admitted','token_admission_verified','audit_elapsed_seconds')}
compact['failure_count']=len(failures);compact['first_failures']=failures[:3]
print(json.dumps(compact))

# Exit success means structural compatibility only, never inference/split admission.
raise SystemExit(0 if report['all_schema_and_plans_accepted'] else 1)
