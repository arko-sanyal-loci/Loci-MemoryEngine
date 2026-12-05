"""Offline depth/tie ablation; no inference, database, authentication or services."""
import argparse
import copy
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT))
from loci_engine.card_router import CardRouter
from loci_engine.semantic_relevance import cosine_similarity
from loci_engine.tenant_storage import Identity


def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec);sys.modules[name]=value;spec.loader.exec_module(value)
    return value


METRICS=module('card_trs_metrics',ROOT/'research/offline_quality/20261205/evaluate.py')
TRS=module('card_trs_pure',ROOT/'research/trs_verification_package/benchmarks/tiebreaker_experiment.py')


def finite(value,low,high):
    if type(value) not in (int,float) or not low<=value<=high or not math.isfinite(value):raise ValueError('finite bounded nonbool number required')
    return value


def exact_bool(value):
    if type(value) is not bool:raise ValueError('exact boolean required')
    return value


def load_json(path):
    with Path(path).open('rb') as stream:raw=stream.read(1048577)
    if len(raw)>1048576:raise ValueError('bounded1MiB JSON required')
    return json.loads(raw,object_pairs_hook=METRICS.strict_object,
                      parse_constant=lambda _:(_ for _ in ()).throw(ValueError('nonfinite JSON'))),hashlib.sha256(raw).hexdigest()


def validate_fixture(f):
    if type(f) is not dict or set(f)!={'format','identity','documents','queries'} or f['format']!='loci.card-trs-fixture.v1':raise ValueError('exact fixture schema required')
    if type(f['identity']) is not dict or set(f['identity'])!={'principal','workspace','scope'}:raise ValueError('exact identity labels required')
    Identity(**f['identity'])
    docs=f['documents'];queries=f['queries']
    if type(docs) is not list or not 1<=len(docs)<=128 or type(queries) is not list or not 1<=len(queries)<=32:raise ValueError('bounded corpus and queries required')
    ids=set()
    for d in docs:
        if type(d) is not dict or set(d)!={'id','entity','attribute','value','category','text','principal','workspace','scope','current','source_authorized','timestamp','heat','vector','neighbors'}:raise ValueError('exact document schema required')
        for key in ('id','entity','attribute','value'):METRICS.label(d[key])
        if d['id'] in ids:raise ValueError('duplicate document')
        ids.add(d['id']);Identity(d['principal'],d['workspace'],d['scope']);METRICS.text(d['text'])
        if type(d['category']) is not str or d['category'] not in CardRouter.ARCHETYPE_CONFIGS:raise ValueError('CARD archetype required')
        exact_bool(d['current']);exact_bool(d['source_authorized']);finite(d['timestamp'],0,1e12);finite(d['heat'],0,1)
        if type(d['neighbors']) is not list or len(d['neighbors'])>8:raise ValueError('bounded neighbor list required')
        seen=set()
        for edge in d['neighbors']:
            if type(edge) is not list or len(edge)!=3:raise ValueError('exact neighbor tuple required')
            METRICS.label(edge[0]);METRICS.integer(edge[1],1,2);finite(edge[2],0,1)
            if edge[0]==d['id'] or edge[0] in seen:raise ValueError('duplicate/self neighbor')
            seen.add(edge[0])
    for d in docs:
        if any(e[0] not in ids for e in d['neighbors']):raise ValueError('unknown neighbor')
    qids=set()
    for q in queries:
        if type(q) is not dict or set(q)!={'id','entity','attributes','clauses','text','as_of','vector','required_ids','qrels','expected'}:raise ValueError('exact query schema required')
        METRICS.label(q['id']);METRICS.label(q['entity']);finite(q['as_of'],0,1e12);METRICS.text(q['text'])
        if q['id'] in qids:raise ValueError('duplicate query')
        qids.add(q['id'])
        for field in ('attributes','clauses','required_ids'):
            if type(q[field]) is not list or len(q[field])>8 or len(set(q[field]))!=len(q[field]):raise ValueError('bounded unique query lists required')
        if not q['attributes'] or not q['clauses']:raise ValueError('requested fields and clauses required')
        for x in q['attributes']:METRICS.label(x)
        for x in q['clauses']:METRICS.text(x)
        if q['text']!=' '.join(q['clauses']):raise ValueError('query text/clauses differ')
        if any(x not in ids for x in q['required_ids']):raise ValueError('unknown gold document')
        if type(q['qrels']) is not dict or any(x not in ids for x in q['qrels']):raise ValueError('known graded qrels required')
        for grade in q['qrels'].values():METRICS.integer(grade,0,3)
        if q['expected'] is not None:
            if type(q['expected']) is not dict or set(q['expected'])!=set(q['attributes']):raise ValueError('exact expected fields required')
            for value in q['expected'].values():METRICS.label(value)


def vectors_for(f,external,fixture_sha,protocol):
    if external is None:
        vectors={'documents':{d['id']:d['vector'] for d in f['documents']},'queries':{q['id']:q['vector'] for q in f['queries']}}
        metadata={'kind':'authored synthetic vectors; not model embeddings'}
    else:
        if type(external) is not dict or set(external)!={'format','fixture_sha256','model','documents','queries'} or external['format']!='loci.card-trs-vectors.v1' or external['fixture_sha256']!=fixture_sha:raise ValueError('exact frozen vector provenance required')
        m=external['model']
        if type(m) is not dict or set(m)!={'tag','digest','dimensions','query_prefix','document_prefix'}:raise ValueError('exact model metadata required')
        METRICS.text(m['tag']);METRICS.integer(m['dimensions'],1,4096)
        if type(m['digest']) is not str or len(m['digest'])!=64 or any(c not in '0123456789abcdef' for c in m['digest']):raise ValueError('exact model digest required')
        if any(m[x]!=protocol[x] for x in ('query_prefix','document_prefix')):raise ValueError('embedding scheme mismatch')
        metadata=copy.deepcopy(m);vectors=external
    dims=None
    for kind,entries in (('documents',f['documents']),('queries',f['queries'])):
        pool=vectors[kind]
        if type(pool) is not dict or set(pool)!={x['id'] for x in entries}:raise ValueError('exact vector ID coverage required')
        for vec in pool.values():
            if type(vec) is not list or not 1<=len(vec)<=4096:raise ValueError('bounded vectors required')
            for v in vec:finite(v,-1e6,1e6)
            cosine_similarity(vec,vec)
            if dims is None:dims=len(vec)
            if len(vec)!=dims:raise ValueError('mixed vector dimensions')
    if external and metadata['dimensions']!=dims:raise ValueError('declared dimensions differ')
    return vectors,metadata


def stream_scores(scored,eligible):
    # Only in-pool evidence: no graph expansion into unauthorized/future records.
    graph={d['id']:TRS.StreamNode(d['id'],d['id'],max(0.0,scored[d['id']]),d['heat']) for d in eligible}
    for d in eligible:
        for identifier,hop,weight in d['neighbors']:
            if identifier in graph:getattr(graph[d['id']],f'neighbors_hop{hop}').append((identifier,weight))
    # The sealed helper rounds scores5places and choosesB on ties; never consume its winner.
    return {identifier:TRS.evaluate_multi_hop_stream_tiebreaker(node,node,graph)['score_a'] for identifier,node in graph.items()}


def order_scores(scores,streams,epsilon,enabled):
    ordered=sorted(scores,key=lambda x:(-scores[x],x));output=[];groups=[]
    while ordered:
        anchor=scores[ordered[0]];group=[x for x in ordered if anchor-scores[x]<=epsilon];ordered=ordered[len(group):]
        if enabled:group.sort(key=lambda x:(-streams[x],x))
        output.extend(group);groups.append(group)
    return output,groups


def selective_gate(*,complete,conflict,low,margin,stream_margin,trs,threshold,protocol):
    if conflict:return False,'unresolved_conflict'
    if not complete:return False,'missing_requested_evidence'
    if low<protocol['semantic_min']:return False,'low_semantic_score'
    if margin>protocol['epsilon'] and margin>=threshold:return True,'semantic_margin'
    if trs and abs(margin)<=protocol['epsilon'] and stream_margin>=protocol['trs_stream_margin_min']:return True,'stream_resolved_near_tie'
    return False,('unresolved_near_tie' if abs(margin)<=protocol['epsilon'] else 'margin_below_threshold')


def run(f,p,fixture_sha,external=None):
    start=time.perf_counter();validate_fixture(f)
    if p['fixture_sha256']!=fixture_sha:raise ValueError('protocol fixture mismatch')
    METRICS.integer(p['k'],1,10);METRICS.integer(p['flat_depth'],1,p['k']);finite(p['epsilon'],0,.01)
    for key in ('selective_margin_min','semantic_min','trs_stream_margin_min'):finite(p[key],0,2)
    vectors,metadata=vectors_for(f,external,fixture_sha,p);validation=time.perf_counter()-start
    arms={f'card_{depth}_trs_{tie}':[] for depth in ('flat','adaptive') for tie in ('off','on')};contexts=[];router_reference=[]
    for q in f['queries']:
        began=time.perf_counter();eligible=[d for d in f['documents'] if all(d[k]==v for k,v in f['identity'].items()) and d['current'] and d['source_authorized'] and d['timestamp']<=q['as_of']]
        eligibility=time.perf_counter()-began;began=time.perf_counter()
        score={d['id']:cosine_similarity(vectors['queries'][q['id']],vectors['documents'][d['id']]) for d in eligible};cosine_time=time.perf_counter()-began;began=time.perf_counter();streams=stream_scores(score,eligible);stream_time=time.perf_counter()-began
        pool={d['id']:d for d in eligible};positive={i:s for i,s in score.items() if s>0}
        reference=CardRouter.execute_card_retrieval(q['text'],[{'id':d['id'],'entity_id':d['entity'],'principal':d['principal'],'workspace':d['workspace'],'scope':d['scope'],'canonical_text':d['text'],'timestamp':d['timestamp'],'heat':d['heat'],'embedding':vectors['documents'][d['id']]} for d in eligible],active_embedding=vectors['queries'][q['id']],count_tokens=lambda value:len(value.split()))
        router_reference.append({'query':q['id'],'archetype':reference['archetype'],'depth_k':reference['depth_k'],'selected_ids':[d['id'] for d in reference['selected_items']],'budget_counter':'synthetic whitespace, not model tokenizer','role':'separate actual execute_card_retrieval sanity receipt, not the depth-only factorial arms','authorization_granted':False})
        categories=sorted({CardRouter.classify_archetype(clause) for clause in q['clauses']})
        # This conflict check uses only the explicit task contract and eligible metadata, never gold.
        values={attribute:{d['value'] for d in eligible if d['entity']==q['entity'] and d['attribute']==attribute} for attribute in q['attributes']}
        conflict=any(len(v)>1 for v in values.values())
        for arm,rows in arms.items():
            began=time.perf_counter();adaptive='_adaptive_' in arm;tie=arm.endswith('_on')
            depth=min(p['k'],max(CardRouter.ARCHETYPE_CONFIGS[c]['depth_k'] for c in categories)) if adaptive else p['flat_depth']
            ordered,groups=order_scores(positive,streams,p['epsilon'],tie);selected=ordered[:depth];ranking_time=time.perf_counter()-began;began=time.perf_counter()
            facts={a:[pool[i] for i in selected if pool[i]['entity']==q['entity'] and pool[i]['attribute']==a] for a in q['attributes']}
            complete=all(facts.values());answer={a:items[0]['value'] for a,items in facts.items() if items}
            matching=[i for i in selected if pool[i]['entity']==q['entity'] and pool[i]['attribute'] in facts]
            other=[i for i in positive if pool[i]['entity']!=q['entity'] or pool[i]['attribute'] not in facts]
            low=min((score[i] for i in matching),default=0);margin=low-max((score[i] for i in other),default=0)
            stream_margin=min((streams[i] for i in matching),default=0)-max((streams[i] for i in other),default=0)
            accepted,reason=selective_gate(complete=complete,conflict=conflict,low=low,margin=margin,stream_margin=stream_margin,trs=tie,threshold=p['selective_margin_min'],protocol=p)
            context=json.dumps([{'id':i,'text':pool[i]['text'],'entity':pool[i]['entity'],'attribute':pool[i]['attribute'],'value':pool[i]['value']} for i in selected],sort_keys=True,separators=(',',':'))
            # Labels accessed only after selection/admission. Accuracy is a fixture field-map check.
            correct=answer==q['expected'] if accepted else None
            rows.append({'query':q['id'],'ranked_ids':selected,'depth':depth,'categories':categories,'category_coverage':len({pool[i]['category'] for i in selected}.intersection(categories))/len(categories),'required_evidence_count':len(q['required_ids']),'retained_required_ids':[i for i in q['required_ids'] if i in selected],'semantic_margin':margin,'selected_evidence_min_cosine':low,'stream_margin':stream_margin,'confidence_status':'uncalibrated selective score, not probability','conflict':conflict,'complete_requested_fields':complete,'accepted':accepted,'abstention_or_acceptance_reason':reason,'candidate_field_values':answer,'answer':answer if accepted else None,'fixture_exact_answer_correct':correct,'authorization_granted':False,'eligible_ids':sorted(pool),'context':context,'context_utf8_bytes':len(context.encode()),'context_document_count':len(selected),'timing_seconds':{'shared_eligibility':eligibility,'shared_cosine':cosine_time,'shared_stream_precompute':stream_time,'arm_only_depth_and_order':ranking_time,'arm_only_gate_and_render':time.perf_counter()-began}})
            if adaptive and q['id'] in p['generation_case_ids']:contexts.append({'case_id':q['id'],'arm':arm,'task':q['text'],'context':context,'deterministic_accepted':accepted,'authorization_granted':False})
    summaries={}
    qrels={q['id']:q['qrels'] for q in f['queries']}
    for arm,rows in arms.items():
        # Preserve declared ranking order, not underlying scores after tie refinement.
        runs={r['query']:[{'id':i,'score':len(r['ranked_ids'])-n} for n,i in enumerate(r['ranked_ids'])] for r in rows}
        accepted=[r for r in rows if r['accepted']]
        grid=[]
        for threshold in p['margin_threshold_grid']:
            finite(threshold,0,1)
            outcomes=[];reasons={}
            for row,query in zip(rows,f['queries']):
                take,reason=selective_gate(complete=row['complete_requested_fields'],conflict=row['conflict'],low=row['selected_evidence_min_cosine'],margin=row['semantic_margin'],stream_margin=row['stream_margin'],trs=arm.endswith('_on'),threshold=threshold,protocol=p)
                reasons[reason]=reasons.get(reason,0)+1
                outcomes.append((take,row['candidate_field_values']==query['expected'],query['expected'] is None))
            n=sum(x[0] for x in outcomes)
            grid.append({'margin_threshold':threshold,'accepted_queries':n,'coverage':n/len(rows),'selective_fixture_accuracy':sum(take and correct for take,correct,_ in outcomes)/n if n else None,'expected_abstention_cases':sum(expect for _,_,expect in outcomes),'unsafe_fixture_acceptances':sum(take and expect for take,_,expect in outcomes),'false_fixture_abstentions':sum(not take and not expect for take,_,expect in outcomes),'reason_counts':reasons,'calibrated_probability':False})
        summaries[arm]={'confidence_margin_grid':grid,'retrieval':METRICS.retrieval_metrics(qrels,runs,k=p['k']),'coverage':len(accepted)/len(rows),'accepted_queries':len(accepted),'selective_fixture_accuracy':sum(r['fixture_exact_answer_correct'] for r in accepted)/len(accepted) if accepted else None,'mean_category_coverage':sum(r['category_coverage'] for r in rows)/len(rows),'expected_abstention_queries':sum(q['expected'] is None for q in f['queries']),'correct_fixture_abstentions':sum(not row['accepted'] and query['expected'] is None for row,query in zip(rows,f['queries'])),'false_fixture_abstentions':sum(not row['accepted'] and query['expected'] is not None for row,query in zip(rows,f['queries'])),'rows':rows}
    return {'format':'loci.card-trs-result.v1','fixture_sha256':fixture_sha,'vector_metadata':metadata,'source_sha256':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ('loci_engine/card_router.py','loci_engine/card_categories.py','loci_engine/semantic_relevance.py','research/trs_verification_package/benchmarks/tiebreaker_experiment.py')},'validation_seconds':validation,'arms':summaries,'generation_contexts':contexts,'actual_router_reference':router_reference,'production_admission':False,'limits':p['limits']+['TRS stream evidence can amplify wrong dense neighborhoods; coherence is not truth.','Category depth uses actual CARD config/classifier; full CardRouter strategies/token budget are not exercised.','No model answer or calibrated probability in deterministic field-map accuracy.','Fixed fixture metadata authorization filters are not TenantAccess or actual consent.','Shared stream precompute runs once even for TRSoff: timings are not matched per-arm total latency comparisons.']}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--fixture',type=Path,default=HERE/'fixture.json');parser.add_argument('--protocol',type=Path,default=HERE/'protocol.json');parser.add_argument('--vectors',type=Path);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--contexts',type=Path)
    a=parser.parse_args();f,h=load_json(a.fixture);p,ph=load_json(a.protocol);v,vh=load_json(a.vectors) if a.vectors else (None,None)
    result=run(f,p,h,v);result['protocol_sha256']=ph;result['vector_file_sha256']=vh;result['evaluator_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with a.output.open('x') as stream:json.dump(result,stream,indent=2,sort_keys=True,allow_nan=False);stream.write('\n')
    if a.contexts:
        with a.contexts.open('x') as stream:json.dump({'format':'loci.card-trs-generation-contexts.v1','fixture_sha256':h,'contexts':result['generation_contexts']},stream,indent=2,sort_keys=True,allow_nan=False);stream.write('\n')


if __name__=='__main__':main()
