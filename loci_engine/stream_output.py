"""Closed quote proposals over selected context; NOT semantic truth or authority.

Trusted caller supplies the current admitted retrieval plan and operator field
manifest. No network, current source reads, consent lookup, persistence or actions.
"""
import hashlib
import json
import re


MAX_WIRE_BYTES=32768


def _json(raw):
    if type(raw) is not str or len(raw.encode())>MAX_WIRE_BYTES:
        raise ValueError('bounded JSON required')
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ValueError('duplicate JSON key')
            result[key]=value
        return result
    def invalid(value):raise ValueError('nonfinite JSON rejected')
    try:return json.loads(raw,object_pairs_hook=unique,parse_constant=invalid)
    except (ValueError,RecursionError):raise ValueError('strict JSON required') from None


def _context(fields,plan):
    if (type(fields) is not tuple or not 1<=len(fields)<=8
            or any(type(k) is not str or re.fullmatch('[a-z][a-z0-9_]{0,31}',k) is None for k in fields)
            or len(set(fields))!=len(fields)):
        raise ValueError('bounded unique operator field manifest required')
    if (type(plan) is not dict or plan.get('format')!='loci.stream-relevance-plan.v1'
            or plan.get('retrieval_gate_passed') is not True
            or plan.get('review_reasons')!=[]):raise ValueError('passing retrieval plan required; never override failed gate')
    ids=plan.get('selected_ids');ranked=plan.get('ranked')
    if type(ids) is not list or not 1<=len(ids)<=7 or any(type(k) is not str or re.fullmatch('[0-9a-f]{64}',k) is None for k in ids) or len(set(ids))!=len(ids):raise ValueError('bounded selected point IDs required')
    if type(ranked) is not list or len(ranked)>128 or any(type(p) is not dict for p in ranked):raise ValueError('bounded ranked evidence required')
    points={}
    for p in ranked:
        identifier=p.get('id')
        if type(identifier) is not str or identifier in points:raise ValueError('unique ranked IDs required')
        points[identifier]=p
    context=_json(plan.get('context_text'))
    if type(context) is not list or len(context)!=len(ids):raise ValueError('exact selected context required')
    selected={}
    for identifier,row in zip(ids,context):
        p=points.get(identifier)
        if p is None or type(row) is not dict or set(row)!={'id','quote','record_id','revision_id'}:raise ValueError('selected context mismatch')
        if row!={'id':identifier,'quote':p.get('text'),'record_id':p.get('record_id'),'revision_id':p.get('revision_id')}:raise ValueError('selected context changed')
        for key in ('text','record_id','revision_id'):
            if type(p.get(key)) is not str or not p[key] or len(p[key].encode())>(2048 if key=='text' else 128):raise ValueError('bounded exact source text and IDs required')
        if type(p.get('content_sha256')) is not str or re.fullmatch('[0-9a-f]{64}',p['content_sha256']) is None:raise ValueError('source hash required')
        if any(type(p.get(k)) is not int for k in ('start_char','end_char')) or not 0<=p['start_char']<p['end_char']<=65536 or p['end_char']-p['start_char']!=len(p['text']):raise ValueError('exact excerpt offsets required')
        selected[identifier]=p
    return selected


def quote_output_schema(fields,plan):
    """Optional local-provider JSON schema. Validator remains mandatory.

    Grammar guidance alone is not source admission, accuracy or instruction safety.
    Field relevance still needs semantic review even for a literal valid quote.
    """
    selected=_context(fields,plan)
    choices=[{'type':'object','properties':{'point_id':{'type':'string','enum':[k]},'quote':{'type':'string','enum':[p['text']]}},'required':['point_id','quote'],'additionalProperties':False} for k,p in selected.items()]
    return {'type':'object','properties':{'answers':{'type':'object','properties':{key:{'type':'array','maxItems':3,'items':{'anyOf':choices}} for key in fields},'required':list(fields),'additionalProperties':False}},'required':['answers'],'additionalProperties':False}


def validate_quote_output(raw,*,fields,plan):
    """Return only literal review proposals. Unknown fields use empty arrays.

    Never coerce free prose, contacts, dates or legacy diagnostic shapes. This
    checks quote membership, not entailment, source reliability, freshness or
    consent. Before disclosure/private use, re-admit current sources/identity and
    purpose; before learning, use the canonical CAL checks and human review.
    """
    selected=_context(fields,plan);data=_json(raw)
    if type(data) is not dict or set(data)!={'answers'} or type(data['answers']) is not dict or set(data['answers'])!=set(fields):raise ValueError('exact quote answer shape required')
    output={}
    for field in fields:
        refs=data['answers'][field]
        if type(refs) is not list or len(refs)>3:raise ValueError('bounded quote reference list required')
        seen=set();rows=[]
        for ref in refs:
            if type(ref) is not dict or set(ref)!={'point_id','quote'} or type(ref['point_id']) is not str or ref['point_id'] in seen:raise ValueError('unique exact quote references required')
            p=selected.get(ref['point_id'])
            if p is None or type(ref['quote']) is not str or ref['quote']!=p['text']:raise ValueError('quote absent from selected evidence')
            seen.add(ref['point_id'])
            rows.append({'point_id':p['id'],'quote':p['text'],'source':{k:p[k] for k in ('record_id','revision_id','content_sha256','start_char','end_char')},'field_relevance_verified':False})
        output[field]=rows
    return {'format':'loci.quote-output-review.v1','fields':output,
        'selected_context_sha256':hashlib.sha256(plan['context_text'].encode()).hexdigest(),
        'source_status':'literal_membership_only_current_admission_required',
        'requires_semantic_and_CAL_review':True,'fact_promotion':False,
        'contact_creation':False,'authorization_granted':False,'persisted':False,
        'production_admission':False}
