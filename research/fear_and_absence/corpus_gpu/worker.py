#!/usr/bin/env python3
"""Bounded local-only corpus embedding pilot. No downloads, retries or labels."""
from datetime import datetime, timezone
import argparse
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import sys
import time
import urllib.request

HARNESS_SHA='e25a7ccf007b6d3897e5bb63d8c859202e48f89b57f623f9a491a128c18b7e8e'
MODEL='nomic-embed-text:v1.5'
DIGEST='0a109f422b47e3a30ba2b10eca18548e944e8a23073ee3f3e947efcf3c45e59f'
PORTS={'nvidia':11434,'intel':11435}
SECRET=re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{16,})|(?:api[_ -]?key|client[_ -]?secret|password|access[_ -]?token)\s*[:=]\s*\S+',re.I)

def sha(data):return hashlib.sha256(data).hexdigest()
def strict(data):
    def pairs(rows):
        result={}
        for k,v in rows:
            if k in result:raise ValueError('duplicate JSON key')
            result[k]=v
        return result
    def invalid(x):raise ValueError('nonfinite JSON')
    return json.loads(data,object_pairs_hook=pairs,parse_constant=invalid)
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError('redirect prohibited')
def api(port,path,payload=None,timeout=30):
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    req=urllib.request.Request(f'http://127.0.0.1:{port}{path}',data=None if payload is None else json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
    with opener.open(req,timeout=timeout) as response:
        raw=response.read(4*1024*1024+1)
    if len(raw)>4*1024*1024:raise ValueError('response too large')
    return strict(raw)
def validate_vector(values):
    if type(values) is not list or len(values)!=768 or any(type(v) not in (int,float) or not math.isfinite(v) for v in values):raise ValueError('invalid embedding')
    norm=math.sqrt(sum(v*v for v in values))
    if not math.isfinite(norm) or norm<=0:raise ValueError('invalid norm')
    return norm

def chunks(records,max_chunks,start_chunk=0):
    if type(start_chunk) is not int or start_chunk<0:raise ValueError('nonnegative chunk cursor required')
    result=[];counts={'records':len(records),'excluded':0,'nonuser':0,'empty':0,'eligible_chunks':0}
    for index,row in enumerate(records):
        if type(row) is not dict:raise ValueError('invalid record')
        if row.get('source_status') in ('privategift','excluded_private_gift_workspace'):counts['excluded']+=1;continue
        if row.get('role')!='user':counts['nonuser']+=1;continue
        text=row.get('text')
        if type(text) is not str:raise ValueError('user text required')
        if row.get('truncated') is not False or row.get('credential_redaction') != 0 or SECRET.search(text):counts['excluded']+=1;continue
        if not text.strip():counts['empty']+=1;continue
        for start in range(0,len(text),1280):
            part=text[start:start+1280];counts['eligible_chunks']+=1
            if counts['eligible_chunks']>start_chunk and len(result)<max_chunks:result.append((index,start,part))
    return result,counts

def run(source,out,lane,digest,harness,harness_sha,*,max_chunks=16,wall_seconds=120,start_chunk=0,source_sha=None):
    if lane not in PORTS or digest!=DIGEST:raise ValueError('pinned lane/digest required')
    if not 1<=max_chunks<=256 or not 10<=wall_seconds<=3600:raise ValueError('bounded pilot limits required')
    raw=Path(source).read_bytes()
    if start_chunk and source_sha!=sha(raw):raise ValueError('continuation requires matching source SHA256')
    if source_sha is not None and source_sha!=sha(raw):raise ValueError('source hash mismatch')
    data=strict(raw)
    if type(data) is not list:raise ValueError('thread array required')
    records=[];source_counts={}
    for ti,thread in enumerate(data):
        if type(thread) is not dict:raise ValueError('invalid thread')
        status=thread.get('source_status','unknown');source_counts[status]=source_counts.get(status,0)+1
        if status!='end_of_reader':continue
        if type(thread.get('messages')) is not list:raise ValueError('message list required')
        for mi,message in enumerate(thread['messages']):
            if type(message) is not dict:raise ValueError('invalid message')
            records.append(dict(message,source_status=status,pointer=f'/{ti}/messages/{mi}',thread_index=ti))
    chosen,counts=chunks(records,max_chunks,start_chunk)
    code=Path(harness).read_bytes()
    if harness_sha!=HARNESS_SHA or sha(code)!=HARNESS_SHA:raise ValueError('harness hash mismatch')
    spec=importlib.util.spec_from_file_location('corpus_metric_harness',harness);module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
    ling=module.LinguisticAnalyzer();prr=module.PronounRegisterAnalyzer(mode='pattern')
    # LTS only on >=3 distinct records; chunk fragments never become new turns.
    texts={i:records[i]['text'][:1280] for i,_,_ in chosen}
    groups={}
    for i,text in texts.items():groups.setdefault(records[i]['thread_index'],[]).append(text)
    lts={str(ti):None if len(ts)<3 else module.LearningTrajectoryAnalyzer().analyze([module.Utterance('source_user',text,t=n) for n,text in enumerate(ts)]) for ti,ts in groups.items()}
    os.umask(0o077);out=Path(out);out.mkdir(mode=0o700,parents=False,exist_ok=False)
    started=time.monotonic();port=PORTS[lane];results=[];previous=None
    manifest={'created_at_utc':datetime.now(timezone.utc).isoformat(),'start_chunk':start_chunk,'worker_sha256':sha(Path(__file__).read_bytes()),'source_sha256':sha(raw),'model':MODEL,'digest':digest,'lane':lane,'harness_sha256':harness_sha,'max_chunks':max_chunks,'wall_seconds':wall_seconds,'counts':counts,'thread_source_status_counts':source_counts,'attribution':'export user role only; person unverified','physical_gpu_attested':False,'coverage':'bounded selected pilot; not all variables or all corpus'}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2))
    def request(path,payload=None):
        remaining=wall_seconds-(time.monotonic()-started)
        if remaining<=0:raise TimeoutError('wall budget exhausted')
        return api(port,path,payload,timeout=min(30,remaining))
    try:
        for i,start,text in chosen:
            tags=request('/api/tags');match=[m for m in tags.get('models',[]) if m.get('name')==MODEL]
            if len(match)!=1 or match[0].get('digest')!=digest:raise ValueError('pinned model unavailable')
            embed_started=time.monotonic()
            response=request('/api/embed',{'model':MODEL,'input':text,'truncate':False,'keep_alive':'2m'})
            if response.get('model')!=MODEL or type(response.get('embeddings')) is not list or len(response['embeddings'])!=1:raise ValueError('invalid embed response')
            embed_wall_seconds=time.monotonic()-embed_started
            vector=response['embeddings'][0];norm=validate_vector(vector)
            ps=request('/api/ps');resident=[m for m in ps.get('models',[]) if m.get('name')==MODEL]
            if len(resident)!=1 or resident[0].get('digest')!=digest or type(resident[0].get('size')) is not int or resident[0]['size']<=0 or resident[0].get('size_vram')!=resident[0]['size']:raise ValueError('reported full residency absent')
            cosine=None if previous is None else sum(a*b for a,b in zip(previous,vector))/(validate_vector(previous)*norm)
            record={'embedding_wall_seconds':embed_wall_seconds,'ollama_total_duration_ns':response.get('total_duration'),'ollama_load_duration_ns':response.get('load_duration'),'record_pointer':records[i]['pointer'],'char_start':start,'chars':len(text),'text_sha256':sha(text.encode()),'embedding_sha256':sha(json.dumps(vector,separators=(',',':')).encode()),'dimension':len(vector),'norm':norm,'adjacency_cosine':cosine,'cpu_lexical':ling.analyze(text),'cpu_prr':prr.analyze(text),'reported_residency':resident[0],'catalog_digest':digest,'lvc':{'source':'unknown','valid':False},'GTR':None,'DS':None,'CS':None,'AS':None,'PS':None,'real_outcomes':None}
            results.append(record);previous=vector
            with (out/'records.jsonl').open('a') as f:f.write(json.dumps(record)+'\n')
        status='completed'
    except Exception as exc:
        status=type(exc).__name__;raise
    finally:
        (out/'summary.json').write_text(json.dumps({'status':locals().get('status','interrupted'),'next_chunk':start_chunk+len(results),'total_eligible_chunks':counts['eligible_chunks'],'start_chunk':start_chunk,'completed_gpu_chunks':len(results),'selected_chunks':len(chosen),'cpu_lts':lts,'elapsed_seconds':time.monotonic()-started,'public_scores_approved':False,'no_psychological_validation':True},indent=2))
    return len(results)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('source','out','lane','digest','harness','harness-sha'):p.add_argument('--'+name,required=True)
    p.add_argument('--max-chunks',type=int,default=16);p.add_argument('--wall-seconds',type=int,default=120);p.add_argument('--start-chunk',type=int,default=0);p.add_argument('--source-sha')
    a=p.parse_args();run(a.source,a.out,a.lane,a.digest,a.harness,a.harness_sha,max_chunks=a.max_chunks,wall_seconds=a.wall_seconds,start_chunk=a.start_chunk,source_sha=a.source_sha)
