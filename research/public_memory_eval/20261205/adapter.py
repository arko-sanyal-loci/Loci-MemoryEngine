"""Pure LongMemEval-v1 input/grading separation; no dataset/model/network/store IO.

This converts already admitted public evaluation cases, not private memories or
live user identities. File provenance and a complete-history index are separate
required gates. V2 uses a different schema and is deliberately unsupported here.
"""
import hashlib
import json

QUESTION_TYPES=frozenset(('single-session-user','single-session-assistant',
    'single-session-preference','temporal-reasoning','knowledge-update','multi-session'))
REQUIRED=frozenset(('question_id','question_type','question','answer','question_date',
    'haystack_session_ids','haystack_dates','haystack_sessions','answer_session_ids'))


def text(value,limit):
    if type(value) is not str or not value or len(value.encode())>limit:
        raise ValueError('bounded nonempty source string required')
    return value


def opaque(parts):
    return hashlib.sha256(json.dumps(parts,ensure_ascii=True,separators=(',',':')).encode()).hexdigest()


def _prepare(case,*,namespace_salt):
    text(namespace_salt,128)
    if type(case) is not dict or set(case)!=REQUIRED:raise ValueError('exact reviewed v1 case schema required')
    qid=text(case['question_id'],128);text(case['question'],8192);text(case['question_date'],128)
    if type(case['question_type']) is not str or case['question_type'] not in QUESTION_TYPES:raise ValueError('unsupported evaluation category')
    try:answer=json.dumps(case['answer'],allow_nan=False,ensure_ascii=False)
    except (ValueError,TypeError,OverflowError,RecursionError):raise ValueError('bounded JSON grading answer required') from None
    if len(answer.encode())>32768:raise ValueError('grading answer bound exceeded')
    ids,dates,sessions=case['haystack_session_ids'],case['haystack_dates'],case['haystack_sessions']
    if any(type(v) is not list for v in (ids,dates,sessions)) or not 1<=len(ids)<=512 or not len(ids)==len(dates)==len(sessions):raise ValueError('aligned bounded full histories required')
    for identifier in ids:text(identifier,256)
    if len(set(ids))!=len(ids):raise ValueError('duplicate session ID within bank')
    evidence=case['answer_session_ids']
    if type(evidence) is not list or len(evidence)>512:raise ValueError('bounded grading session IDs required')
    for identifier in evidence:text(identifier,256)
    if len(set(evidence))!=len(evidence) or not set(evidence)<=set(ids):raise ValueError('invalid grading session references')
    bank=opaque(['loci.public-evaluation-bank.v1',namespace_salt,qid]);sources=[];turn_gold=[];total_bytes=0;total_turns=0
    source_map={sid:opaque([bank,sid]) for sid in ids}
    for sid,date,session in zip(ids,dates,sessions):
        text(date,128)
        if type(session) is not list or not 1<=len(session)<=4096:raise ValueError('bounded nonempty session turns required')
        turns=[]
        for index,turn in enumerate(session):
            if type(turn) is not dict or not {'role','content'}<=set(turn) or set(turn)-{'role','content','has_answer'}:raise ValueError('unsupported turn metadata; do not forward it')
            if type(turn['role']) is not str or turn['role'] not in ('user','assistant'):raise ValueError('explicit v1 conversational role required')
            content=text(turn['content'],65536)
            if 'has_answer' in turn and type(turn['has_answer']) is not bool:raise ValueError('strict grading flag required')
            total_bytes+=len(content.encode());total_turns+=1
            if total_bytes>8*1024*1024 or total_turns>32768:raise ValueError('case resource bound exceeded; no truncation')
            identifier=opaque([bank,sid,index])
            turns.append({'id':identifier,'role':turn['role'],'content':content})
            if turn.get('has_answer') is True:turn_gold.append(identifier)
        sources.append({'id':source_map[sid],'source_date':date,'turns':turns})
    retriever={'format':'loci.public-evaluation-input.v1','bank_id':bank,
        'query':case['question'],'query_date':case['question_date'],'sources':sources,
        'time_policy':'retain_source_strings_no_inferred_timezone',
        'source_file_provenance_verified':False,'private_user_authorization':False}
    abstention=qid.endswith('_abs')
    grading={'format':'loci.public-evaluation-key.v1','question_id':qid,
        'question_type':case['question_type'],'answer':json.loads(answer),
        'source_ids':[source_map[sid] for sid in evidence],'turn_ids':turn_gold,
        'is_abstention':abstention,'include_in_retrieval_mrr':not abstention}
    return retriever,grading


def retrieval_input(case,*,namespace_salt):
    """Only this view may reach the retriever/embedding/reader pipeline.

    IDs are opaque per question; they do not expose `_abs` or `answer_` prefixes.
    Explicit dates/roles/content remain task evidence. Labels never become fields.
    """
    return _prepare(case,namespace_salt=namespace_salt)[0]


def grading_key(case,*,namespace_salt):
    """Evaluator-only view, never send to the retriever, reader or training."""
    return _prepare(case,namespace_salt=namespace_salt)[1]
