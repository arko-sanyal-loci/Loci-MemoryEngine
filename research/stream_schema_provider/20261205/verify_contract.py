"""Local JSON-schema/manual-validator agreement checks; no inference."""
import copy
import importlib.metadata
import json
from pathlib import Path
import jsonschema
from loci_engine.stream_output import validate_quote_output

HERE=Path(__file__).resolve().parent


def verify():
    plan=json.loads((HERE/'trusted-fixture-plan.json').read_text())
    request=json.loads((HERE/'request.json').read_text())
    fields=tuple(json.loads((HERE/'protocol.json').read_text())['fields'])
    example=json.loads((HERE/'handwritten-schema-example.json').read_text())
    schema=request['format'];jsonschema.Draft202012Validator.check_schema(schema)
    cases=[('handwritten_valid',example,True,True),('unknown_empty',{'answers':{k:[] for k in fields}},True,True)]
    bad=copy.deepcopy(example);bad['execute']=True;cases.append(('extra_top',bad,False,False))
    bad=copy.deepcopy(example);bad['answers'].pop('contact');cases.append(('missing_field',bad,False,False))
    bad=copy.deepcopy(example);bad['answers']['contact'][0]['quote']+=' inferred';cases.append(('altered_quote',bad,False,False))
    bad=copy.deepcopy(example);bad['answers']['contact'][0]['point_id']='f'*64;cases.append(('unselected_id',bad,False,False))
    bad=copy.deepcopy(example);bad['answers']['contact']*=2;cases.append(('duplicate_ref_manual_guard',bad,True,False))
    bad=copy.deepcopy(example);bad['answers']['deadline']=copy.deepcopy(bad['answers']['contact']);cases.append(('field_semantics_not_certified',bad,True,True))
    old=json.loads((HERE.parents[1]/'stream_relevance/20261205/generation-output.json').read_text())
    for j in old['jobs']:cases.append(('historic_'+j['arm'],json.loads(j['response']),False,False))
    rows=[]
    for name,value,expected_schema,expected_manual in cases:
        schema_ok=jsonschema.Draft202012Validator(schema).is_valid(value)
        try:
            output=validate_quote_output(json.dumps(value),fields=fields,plan=plan);manual_ok=True
            assert all(not p['field_relevance_verified'] for refs in output['fields'].values() for p in refs)
        except ValueError:manual_ok=False
        if (schema_ok,manual_ok)!=(expected_schema,expected_manual):raise AssertionError(name)
        rows.append({'case':name,'schema_accepted':schema_ok,'manual_validator_accepted':manual_ok,'expected_results_matched':True})
    result={'format':'loci.schema-contract-check.v1','jsonschema_version':importlib.metadata.version('jsonschema'),'cases':rows,'model_requests':0,'manual_examples_are_model_outputs':False,'entailment_verified':False}
    return result


if __name__=='__main__':
    result=verify();(HERE/'contract-check.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
