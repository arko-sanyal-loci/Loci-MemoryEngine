"""Optional extractive learning plans from already admitted current source text.

No authorization, persistence, model calls, factual promotion or device tier moves.
Identity equality detects mixups; trusted current source/purpose admission is external.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import hashlib
import json
import math
import re
import time

from .card_router import CardRouter
from .heat import tier
from .semantic_relevance import normalized_embedding, lexical_overlap
from .tenant_storage import Identity

CATEGORIES=('qol','memory','contacts','work','documents')


def bounded_text(value, limit):
    if type(value) is not str or not value or len(value.encode())>limit:
        raise ValueError('bounded nonempty text required')


@dataclass(frozen=True)
class EvidenceText:
    identity: Identity
    record_id: str
    revision_id: str
    content_sha256: str
    text: str
    source_kind: str
    occurred_at: float
    conflict_key: str = ''
    claim_value: str = ''

    def __post_init__(self):
        if type(self.identity) is not Identity:raise ValueError('identity binding required')
        bounded_text(self.record_id,128);bounded_text(self.revision_id,128)
        if type(self.content_sha256) is not str or not re.fullmatch('[0-9a-f]{64}',self.content_sha256):raise ValueError('exact source content hash required')
        bounded_text(self.text,65536)
        if type(self.source_kind) is not str or self.source_kind not in ('memory','document'):raise ValueError('explicit source kind required')
        if type(self.occurred_at) not in (int,float) or not math.isfinite(self.occurred_at) or not 0<=self.occurred_at<=1e12:raise ValueError('finite event time required')
        for v in (self.conflict_key,self.claim_value):
            if type(v) is not str or len(v.encode())>256:raise ValueError('bounded attributed conflict metadata required')
        if bool(self.conflict_key)!=bool(self.claim_value):raise ValueError('paired conflict metadata required')


def decode_stream_record(row, identity, *, occurred_at):
    """Decode an authoritative current TenantAccess row, NOT a request body.

    Caller must first authorize current source use for extraction/embedding.
    This checks integrity/format, not ownership, consent, freshness or authorship.
    """
    if type(row) is not dict or type(row.get('value')) is not str:raise ValueError('source row required')
    raw=row['value']
    if len(raw.encode())>524288 or hashlib.sha256(raw.encode()).hexdigest()!=row.get('content_sha256'):raise ValueError('source hash mismatch')
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d:raise ValueError('duplicate source key')
            d[k]=v
        return d
    value=json.loads(raw,object_pairs_hook=unique)
    required={'format','stream_id','role','content','payload_sha256','consent_ref','consent_epoch','source_trust','fact_promotion'}
    if (type(value) is not dict or set(value)!=required or value['format']!='loci.stream-source.v1'
            or value['role'] not in ('user','assistant','tool') or value['source_trust']!='untrusted_attributed_text'
            or value['fact_promotion'] is not False or type(value['consent_epoch']) is not int or value['consent_epoch']<1):raise ValueError('explicit untrusted source format required')
    bounded_text(value['content'],65536)
    if hashlib.sha256(value['content'].encode()).hexdigest()!=value['payload_sha256']:raise ValueError('payload hash mismatch')
    return EvidenceText(identity,row['record_id'],row['revision_id'],row['content_sha256'],value['content'],'memory',occurred_at)


def parallel_sources(memory_loader, document_loader, *, identity, deadline, clock=time.monotonic):
    """Two trusted loaders(deadline) in parallel; reject all partial results on error.

    Loaders must enforce current authorization and their own I/O deadline. Python
    cannot kill a running thread: timeout cancels only pending tasks. Host must bound
    concurrent requests. No credentials, storage or untrusted code are accepted here.
    """
    if type(identity) is not Identity or any(not callable(f) for f in (memory_loader,document_loader,clock)):raise TypeError('trusted loaders/clock and identity required')
    now=clock()
    if type(deadline) not in (int,float) or not math.isfinite(deadline) or not 0<deadline-now<=30:raise ValueError('future bounded deadline required')
    pool=ThreadPoolExecutor(max_workers=2);futures=[]
    try:
        futures=[pool.submit(f,deadline) for f in (memory_loader,document_loader)]
        result=[]
        for kind,f in zip(('memory','document'),futures):
            rows=f.result(timeout=max(0,deadline-clock()))
            if type(rows) is not tuple or len(rows)>32:raise ValueError('bounded immutable source batch required')
            if any(type(s) is not EvidenceText or s.identity!=identity or s.source_kind!=kind for s in rows):raise ValueError('source identity/kind mismatch')
            result.extend(rows)
        if clock()>=deadline:raise TimeoutError('source deadline elapsed')
        keys=[(s.record_id,s.revision_id) for s in result]
        if len(set(keys))!=len(keys) or len({s.record_id for s in result})!=len(result):raise ValueError('duplicate or mixed source revisions')
        return tuple(result)
    finally:
        for f in futures:f.cancel()
        pool.shutdown(wait=False,cancel_futures=True)


def extract_points(sources, *, identity):
    """Literal sentence/line spans with character offsets; never inferred facts.

    A sentence above2048bytes is rejected, not cut mid-qualifier. Unsupported
    multilingual sentence boundaries remain a documented coverage limit.
    """
    if type(identity) is not Identity or type(sources) is not tuple or len(sources)>64:raise ValueError('bounded admitted source tuple required')
    points=[];ids=set()
    for source in sources:
        if type(source) is not EvidenceText or source.identity!=identity:raise ValueError('cross-scope source refused')
        if source.record_id in ids:raise ValueError('duplicate/mixed revisions require current-source resolution')
        ids.add(source.record_id)
        for match in re.finditer(r'.+?(?:(?<=[.!?])(?=\s|$)|(?=\n)|$)',source.text):
            left,right=match.span()
            while left<right and source.text[left].isspace():left+=1
            while right>left and source.text[right-1].isspace():right-=1
            quote=source.text[left:right]
            if not quote:continue
            bounded_text(quote,2048)
            if len(points)>=128:raise ValueError('point capacity exceeded')
            identifier=hashlib.sha256(json.dumps([source.identity.key,source.record_id,source.revision_id,left,right],separators=(',',':')).encode()).hexdigest()
            points.append({'id':identifier,'text':quote,'record_id':source.record_id,'revision_id':source.revision_id,
                'content_sha256':source.content_sha256,'start_char':left,'end_char':right,'timestamp':source.occurred_at,
                'source_kind':source.source_kind,'conflict_key':source.conflict_key,'claim_value':source.claim_value})
    return points


def plan_recall(query, points, *, requested_categories=(), mode='semantic', query_vector=None,
                point_vectors=None, category_vectors=None, space=None, adaptive=True,
                minimum_score=.70, minimum_margin=.04, max_bytes=4096):
    """Experimental retrieval/heat/review plan; scores are NOT calibrated confidence.

    Compatible pinned vectors required for semantic mode; no hidden network fallback.
    All points must already share current admitted identity/purpose. Parameters are
    experimental presets to validate, not biological constants or truth thresholds.
    """
    bounded_text(query,2048)
    if type(points) is not list or len(points)>128 or len({p['id'] for p in points})!=len(points):raise ValueError('bounded unique point list required')
    if type(requested_categories) is not tuple or len(set(requested_categories))!=len(requested_categories) or any(c not in CATEGORIES for c in requested_categories):raise ValueError('explicit unique requested categories required')
    if mode not in ('semantic','lexical') or type(adaptive) is not bool:raise ValueError('explicit ranking mode required')
    for n in (minimum_score,minimum_margin):
        if type(n) not in (int,float) or not math.isfinite(n) or not 0<=n<=1:raise ValueError('finite experimental gate required')
    if type(max_bytes) is not int or not 256<=max_bytes<=65536:raise ValueError('bounded context bytes required')
    if mode=='semantic':
        if (type(space) is not dict or set(space)!= {'model_digest','dimensions','query_prefix','document_prefix'}
                or type(space['model_digest']) is not str or not re.fullmatch('[0-9a-f]{64}',space['model_digest'])
                or type(space['dimensions']) is not int or not 1<=space['dimensions']<=4096
                or space['query_prefix']!='search_query: ' or space['document_prefix']!='search_document: '):raise ValueError('pinned compatible Nomic space required')
        if type(point_vectors) is not dict or set(point_vectors)!={p['id'] for p in points}:raise ValueError('complete exact point index required')
        if type(category_vectors) is not dict or set(category_vectors)!=set(CATEGORIES):raise ValueError('complete category anchors required')
        for vector in [query_vector,*point_vectors.values(),*category_vectors.values()]:
            if type(vector) not in (list,tuple) or len(vector)!=space['dimensions']:raise ValueError('dimension mismatch')
        # Validate and normalize once per request. Nothing survives this call;
        # there is no cross-tenant cache, model-index mixing or new stored state.
        prepared_query=normalized_embedding(query_vector)
        prepared_points={key:normalized_embedding(v) for key,v in point_vectors.items()}
        prepared_categories={key:normalized_embedding(v) for key,v in category_vectors.items()}
        def similarity(a,b):
            return max(-1.0,min(1.0,math.fsum(x*y for x,y in zip(a,b))))
    ranked=[]
    for p in points:
        if mode=='semantic':
            score=similarity(prepared_query,prepared_points[p['id']])
            cats={c:similarity(prepared_points[p['id']],prepared_categories[c]) for c in CATEGORIES}
        else:
            score=lexical_overlap(query,p['text'])
            cats={c:lexical_overlap(c,p['text']) for c in CATEGORIES}
        category=max(CATEGORIES,key=lambda c:(cats[c],c))
        heat=max(0.,min(1.,score))
        ranked.append(dict(p,relevance=score,category_hypothesis=category,category_scores=cats,
                           heat=heat,tier_recommendation=tier(heat)))
    ranked.sort(key=lambda p:(-p['relevance'],p['id']))
    archetype=CardRouter.classify_archetype(query)
    base=min(5,CardRouter.ARCHETYPE_CONFIGS[archetype]['depth_k'])
    depth=min(7,base+max(0,len(requested_categories)-1)) if adaptive else base
    chosen=[]
    if adaptive:
        for category in requested_categories:
            pick=next((p for p in ranked if p['category_hypothesis']==category and p['relevance']>0),None)
            if pick and pick not in chosen:chosen.append(pick)
    chosen=(chosen+[p for p in ranked if p not in chosen and p['relevance']>0])[:depth]
    chosen.sort(key=lambda p:(-p['relevance'],p['id']))
    def wire(rows):return json.dumps([{'id':p['id'],'quote':p['text'],'record_id':p['record_id'],'revision_id':p['revision_id']} for p in rows],ensure_ascii=False,separators=(',',':'))
    retained=[]
    for p in chosen:
        if len(wire(retained+[p]).encode())<=max_bytes:retained.append(p)
    claims={}
    for p in ranked:
        if p['conflict_key']:claims.setdefault(p['conflict_key'],set()).add(p['claim_value'])
    conflict=any(len(v)>1 for v in claims.values())
    top=ranked[0]['relevance'] if ranked else 0
    margin=top-ranked[1]['relevance'] if len(ranked)>1 else top
    reasons=[]
    if conflict:reasons.append('explicit_source_conflict_requires_review')
    if top<minimum_score:reasons.append('weak_retrieval_signal')
    if margin<minimum_margin:reasons.append('ambiguous_retrieval_margin')
    if not retained:reasons.append('no_context')
    # This gate assesses retrieval risk only. No person confidence/ethics score.
    trends={}
    for p in ranked:
        day=int(p['timestamp']//86400);key=(day,p['category_hypothesis'])
        trends[key]=trends.get(key,0)+1
    return {'format':'loci.stream-relevance-plan.v1','archetype':archetype,'depth':depth,
        'ranked':ranked,'selected_ids':[p['id'] for p in retained],'context_text':wire(retained),
        'context_bytes':len(wire(retained).encode()),'review_reasons':reasons,
        'retrieval_gate_passed':not reasons,'semantic_margin':margin,
        'topic_observations':[{'utc_day':d,'category_hypothesis':c,'span_count':n} for (d,c),n in sorted(trends.items())],
        'trend_status':'counts_of_admitted_span_hypotheses_not_emotional_or_person_trends',
        'learning_step':'review_citations_conflicts_alternatives_and_falsification_before_CAL',
        'ethics_step':'contacts_and_QOL_are_source_attributions_not_permission_or_person_judgment',
        'heat_is_confidence':False,'physical_tier_move':False,'fact_promotion':False,
        'authorization_granted':False,'persisted':False,'production_admission':False}


def cal_quote_candidate(point, *, task_id):
    """Exact quoted candidate for current-source CAL review, never fact promotion.

    The CAL router independently rechecks current row/hash/quote and its own
    purpose permit. A caller-supplied point is not authority or evidence alone.
    """
    from .cal_staging import Candidate, SourceRef
    ref=SourceRef(point['record_id'],point['revision_id'],point['content_sha256'],point['text'])
    return Candidate(point['id'],task_id,'source_quote',point['text'],
                     max(0.,min(1.,point['relevance'])),0,None,(ref,))
