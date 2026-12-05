"""Matched CPU-only before/after timing with retained local Nomic vectors.

No inference, API, weights, thresholds or golden labels are used to alter ranking.
The original generation studies and source-tree fixtures are never executed.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import statistics
import sys
import time
from loci_engine.stream_relevance import plan_recall

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
FIXTURE=ROOT/'research/stream_relevance/20261205'

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m

def run(vectors_path,output):
    raw=Path(vectors_path).read_bytes();v=json.loads(raw)
    inputs=json.loads((FIXTURE/'embedding-inputs.json').read_text());f=json.loads((FIXTURE/'fixture.json').read_text())
    if hashlib.sha256((FIXTURE/'fixture.json').read_bytes()).hexdigest()!=v['fixture_sha256']:raise ValueError('fixture mismatch')
    if hashlib.sha256((FIXTURE/'embedding-inputs.json').read_bytes()).hexdigest()!=v['input_sha256']:raise ValueError('vector input mismatch')
    baseline=load('loci_engine._preparation_baseline_stream',HERE/'baseline_stream.py')
    arithmetic=load('loci_engine._preparation_baseline_semantic',HERE/'baseline_semantic.py')
    baseline.cosine_similarity=arithmetic.cosine_similarity
    idx={d['id']:vector for d,vector in zip(inputs['documents']+inputs['queries']+inputs['anchors'],v['vectors'])}
    def args(q,adaptive):return dict(requested_categories=tuple(q['categories']),mode='semantic',adaptive=adaptive,
        query_vector=idx[q['id']],point_vectors={p['id']:idx[p['id']] for p in f['points']},
        category_vectors={k:idx[k] for k in f['anchors']},space={'model_digest':v['model_digest'],'dimensions':768,'query_prefix':'search_query: ','document_prefix':'search_document: '},
        minimum_score=f['protocol']['minimum_score'],minimum_margin=f['protocol']['minimum_margin'],max_bytes=f['protocol']['max_bytes'])
    methods={'baseline':baseline.plan_recall,'prepared':plan_recall}
    equivalence=[]
    for adaptive in (False,True):
        for q in f['queries']:
            a=baseline.plan_recall(q['text'],f['points'],**args(q,adaptive));b=plan_recall(q['text'],f['points'],**args(q,adaptive))
            if a!=b:raise AssertionError('full output drift: '+q['id'])
            equivalence.append({'query':q['id'],'adaptive':adaptive,'exact_full_output_equal':True})
    rows=[]
    for repeat in range(7):
        order=['baseline','prepared'] if repeat%2==0 else ['prepared','baseline']
        for name in order:
            durations=[];start=time.perf_counter()
            for q in f['queries']:
                t=time.perf_counter();methods[name](q['text'],f['points'],**args(q,True));durations.append(time.perf_counter()-t)
            rows.append({'repeat':repeat,'arm':name,'seconds_12_queries':time.perf_counter()-start,'query_seconds':durations})
    summary={name:{'median_12_query_seconds':statistics.median(r['seconds_12_queries'] for r in rows if r['arm']==name),'median_query_ms':1000*statistics.median(t for r in rows if r['arm']==name for t in r['query_seconds'])} for name in methods}
    summary['shorter_median_batch_pct']=100*(1-summary['prepared']['median_12_query_seconds']/summary['baseline']['median_12_query_seconds'])
    result={'format':'loci.vector-preparation-benchmark.v1','vectors_sha256':hashlib.sha256(raw).hexdigest(),'model_calls':0,'quality_tuning':False,'equivalence':equivalence,'rows':rows,'summary':summary,'scope':'same frozen known cases, Cloud CPU, not end-to-end/local GPU latency or heldout quality'}
    Path(output).write_text(json.dumps(result,indent=2));return result

if __name__=='__main__':print(json.dumps(run(sys.argv[1],sys.argv[2])['summary'],indent=2))
