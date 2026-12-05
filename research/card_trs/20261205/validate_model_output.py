"""Research-only output checks; no authorization, generation or production wiring."""
import json


def _unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('duplicate JSON key')
        result[key]=value
    return result


def validate_response(raw, *, entity, fields, references):
    """Check structure/evidence, without qrels or expected answers.

    Reference metadata is synthetic host-provided input, not identity or consent.
    A caller still needs independent current authorization and conflict checks
    over the complete eligible source set before any real answer release.
    """
    def result(valid,reason,answer=None,abstain=True):
        return {'valid':valid,'reason':reason,'answer':answer,'abstain':abstain,
                'admit_answer':valid and not abstain,'execution_authority':False}
    if type(raw) is not str or not 0<len(raw.encode())<=16384:return result(False,'response_bound')
    try:value=json.loads(raw,object_pairs_hook=_unique)
    except (ValueError,TypeError):return result(False,'invalid_json')
    if type(value) is not dict or set(value)!={'answer','citations','abstain'} or type(value['abstain']) is not bool:return result(False,'schema')
    if type(value['citations']) is not list or any(type(x) is not str for x in value['citations']) or len(set(value['citations']))!=len(value['citations']):return result(False,'citations_schema')
    if value['abstain']:
        if value['answer'] is not None or value['citations']:return result(False,'inconsistent_abstention')
        return result(True,'consistent_abstention')
    answer=value['answer'];cited=value['citations']
    if type(answer) is not dict or set(answer)!=set(fields) or any(type(v) is not str or not v for v in answer.values()) or not cited:return result(False,'missing_answer_or_citations')
    by_id={d['id']:d for d in references}
    if len(by_id)!=len(references) or not set(cited)<=set(by_id):return result(False,'unrecognized_citation')
    for identifier in cited:
        d=by_id[identifier]
        if d['entity']!=entity or d['attribute'] not in fields:return result(False,'irrelevant_citation')
    for field,value in answer.items():
        eligible={d['value'] for d in references if d['entity']==entity and d['attribute']==field}
        support={by_id[i]['value'] for i in cited if by_id[i]['attribute']==field}
        if len(eligible)>1:return result(False,'conflicting_selected_evidence')
        if value not in eligible or value not in support:return result(False,'unsupported_value')
    return result(True,'supported_fixture_answer',answer,False)
