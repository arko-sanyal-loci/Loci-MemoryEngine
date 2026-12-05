"""Offline matched evaluation of a frozen fictional engineering fixture.

No model/network/training calls. External vectors are exact input/order bound.
Relevance labels are used only after ranking. Generation prompts exclude labels.
"""
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time

from loci_engine.stream_relevance import plan_recall

HERE=Path(__file__).resolve().parent

def evaluate(fixture,vectors,*,fixture_sha256):
    if vectors['fixture_sha256']!=fixture_sha256:raise ValueError('fixture mismatch')
    inputs=json.loads((HERE/'embedding-inputs.json').read_text())
    if vectors['input_sha256']!=hashlib.sha256((HERE/'embedding-inputs.json').read_bytes()).hexdigest():raise ValueError('input mismatch')
    texts=inputs['documents']+inputs['queries']+inputs['anchors'];vv=vectors['vectors']
    if len(vv)!=len(texts):raise ValueError('vector count mismatch')
    indexed={d['id']:v for d,v in zip(texts,vv)}
    points=fixture['points'];protocol=fixture['protocol'];arms={a:[] for a in protocol['arms']};timings={a:[] for a in arms}
    generation=[]
    for repeat in range(5):
        order=list(arms);order=order[repeat%3:]+order[:repeat%3]
        for arm in order:
            for q in fixture['queries']:
                kwargs={}
                if arm!='lexical_fixed':kwargs=dict(query_vector=indexed[q['id']],point_vectors={p['id']:indexed[p['id']] for p in points},category_vectors={k:indexed[k] for k in fixture['anchors']},space={'model_digest':vectors['model_digest'],'dimensions':768,'query_prefix':'search_query: ','document_prefix':'search_document: '})
                t=time.perf_counter();r=plan_recall(q['text'],points,requested_categories=tuple(q['categories']),mode='lexical' if arm=='lexical_fixed' else 'semantic',adaptive=arm=='nomic_adaptive',minimum_score=protocol['minimum_score'],minimum_margin=protocol['minimum_margin'],max_bytes=protocol['max_bytes'],**kwargs);timings[arm].append(time.perf_counter()-t)
                if repeat:continue
                gold=set(q['relevant_ids']);selected=r['selected_ids'];ranks=[i for i,k in enumerate(selected,1) if k in gold]
                row={'query':q['id'],'selected_ids':selected,'reciprocal_rank':1/min(ranks) if ranks else 0,'recall':len(gold & set(selected))/len(gold) if gold else None,'answerable_label':bool(gold),'retrieval_gate_passed':r['retrieval_gate_passed'],'reasons':r['review_reasons'],'context_bytes':r['context_bytes'],'depth':r['depth'],'ranked_ids':[p['id'] for p in r['ranked']],'category_hypotheses':{p['record_id']:p['category_hypothesis'] for p in r['ranked']}}
                arms[arm].append(row)
                if q['id']==protocol['generation_case'] and arm in protocol['generation_arms']:
                    generation.append({'arm':arm,'query':q['text'],'context':r['context_text'],'retrieval_gate_passed':r['retrieval_gate_passed']})
    summaries={}
    for arm,rows in arms.items():
        positive=[r for r in rows if r['answerable_label']]
        summaries[arm]={'MRR_at_selected_depth':statistics.mean(r['reciprocal_rank'] for r in positive),'macro_recall_at_selected_depth':statistics.mean(r['recall'] for r in positive),'mean_context_bytes':statistics.mean(r['context_bytes'] for r in rows),'gate_passed_count':sum(r['retrieval_gate_passed'] for r in rows),'noanswer_gate_passed_count':sum(r['retrieval_gate_passed'] for r in rows if not r['answerable_label']),'ranker_median_ms':1000*statistics.median(timings[arm]),'ranker_p95_ms':1000*sorted(timings[arm])[int(.95*(len(timings[arm])-1))]}
    return {'format':'loci.stream-harness-results.v1','fixture_sha256':fixture_sha256,'input_sha256':vectors['input_sha256'],'scope':'known fictional probe; not blind or private corpus validation','positive_queries':11,'unanswerable_queries':1,'arms':arms,'summary':summaries,'generation_contexts':generation,'model_digest':vectors['model_digest'],'embedding_http_seconds':vectors['seconds'],'production_admission':False,'confidence_calibrated':False,'weights_tuned':False}

if __name__=='__main__':
    raw=(HERE/'fixture.json').read_bytes();f=json.loads(raw);v=json.loads(Path(sys.argv[1]).read_text());result=evaluate(f,v,fixture_sha256=hashlib.sha256(raw).hexdigest());Path(sys.argv[2]).write_text(json.dumps(result,indent=2));print(json.dumps(result['summary'],indent=2))
