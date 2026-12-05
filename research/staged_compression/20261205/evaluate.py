"""Deterministic staged fixture sweep; no proxy activation or inference."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from loci_engine.staged_compression import AtomicFact,compress_packet,compact_output,strict_object


def require(condition,message):
    if not condition:raise ValueError(message)


def read(path):
    with path.open('rb') as stream:raw=stream.read(262145)
    if len(raw)>262144:raise ValueError('bounded fixture required')
    value=json.loads(raw,object_pairs_hook=strict_object,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('nonfinite JSON')))
    return value,hashlib.sha256(raw).hexdigest()


def run(fixture,protocol):
    rows=[]
    for case in fixture['cases']:
        p=case['packet'];facts=tuple(AtomicFact(**dict(f,dependencies=tuple(f['dependencies']))) for f in p['facts'])
        packet=dict(p,facts=facts,required_ids=tuple(p['required_ids']))
        output=compact_output(case['output'])
        for budget in protocol['fact_budgets']:
            for multiplier in protocol['heat_tau_multipliers']:
                stages={}
                for kind in ('input_context_v1','task_checkpoint_v1'):
                    source=dict(packet,kind=kind)
                    before=time.perf_counter();result=compress_packet(source,fact_budget=budget,heat_tiebreak=True,fallback=protocol['fallback'],max_units=protocol['max_units'],staging_at=protocol['staging_at'],heat_tau=protocol['base_tau']*multiplier)
                    elapsed=time.perf_counter()-before
                    if result['context'] is not None:
                        packed=json.loads(result['context']);require(packed['protected']==p['protected'] and packed['checkpoint']==p['checkpoint'],'protected fields changed')
                        ids={f['id']:f for f in packed['facts']}
                        require(all(i in ids for i in p['required_ids']),'required evidence missing')
                        require(all(ids[f.id]['text']==f.text for f in facts if f.id in ids),'atomic text changed')
                        require(len(packed['source_registry'])==len(facts),'source provenance missing')
                    stages[kind]={'status':result['status'],'reason':result['reason'],'retained_ids':result['retained_ids'],'required_evidence_complete':result['required_evidence_complete'],'protected_fields_preserved':result['protected_fields_preserved'],'source_registry_preserved':result['source_registry_preserved'],'input_units':result['input_units'],'canonical_full_input_units':result['canonical_full_input_units'],'pretty_full_input_units':result['pretty_full_input_units'],'whitespace_savings_fraction':result['whitespace_savings_fraction'],'selection_savings_vs_canonical':result['selection_savings_vs_canonical'],'output_units':result['output_units'],'unit':result['unit'],'savings_fraction':result['savings_fraction'],'elapsed_seconds':elapsed}
                require(json.loads(output['text'])==case['output'],'structured output changed')
                rows.append({'case':case['id'],'split':case['split'],'fact_budget':budget,'tau_multiplier':multiplier,'stages':stages,'output':output,'answer_accuracy':'not measured: no generation','production_admission':False})
    return {'format':'loci.staged-compression-result.v1','rows':rows,'production_admission':False,'baseline':'Full original facts/registry/protected/checkpoint canonical JSON for selection comparison; pretty baseline and whitespace savings are separate. Packed input/state JSON is canonical and extractive. Output baseline is indented2 structured object, not measured transport bytes.','limits':['UTF8 bytes, not model tokens, credits or GPU throughput.','Fact units are supplied atomic records, not Miller/Cowan cognitive units or proven optimum.','Author-reserved cases are exposed synthetic fixtures, not independent human/model heldout evaluation.','Blocked cases release no partial context; required8facts under7 remains blocked.','Heat uses existing hyperbolic decay only as relevance-tie staging; no trust or authorization effect.','No live proxy hook, private memory, model inference, downloads or frozen study reruns.']}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);a=parser.parse_args()
    f,h=read(HERE/'fixture.json');p,ph=read(HERE/'protocol.json')
    if h!=p['fixture_sha256']:raise ValueError('frozen fixture mismatch')
    result=run(f,p);result.update(fixture_sha256=h,protocol_sha256=ph,evaluator_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),source_sha256={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ('loci_engine/staged_compression.py','loci_proxy/staged_compression_adapter.py','loci_engine/heat.py','loci_engine/compressor.py','loci_proxy/proxy.py')})
    with a.output.open('x') as stream:json.dump(result,stream,indent=2,sort_keys=True,allow_nan=False);stream.write('\n')


if __name__=='__main__':main()
