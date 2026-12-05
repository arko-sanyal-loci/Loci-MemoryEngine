"""Opt-in research-only atomic context packing; no live authorization or inference.

'intra' is public typed task/checkpoint state, never hidden chain of thought.
Protected labels are copied data, not proof of ownership, consent or authentication.
"""
from dataclasses import asdict, dataclass
from .heat import decay
import json
import math

PROTECTED=frozenset(('owner','workspace','scope','consent','system_instructions',
                     'user_instructions','uncertainty','refusals'))


def strict_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('duplicate JSON key')
        result[key]=value
    return result


def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':'))


def snapshot(value):
    raw=canonical(value)
    if len(raw.encode())>262144:raise ValueError('bounded256KiB structured data required')
    return json.loads(raw,object_pairs_hook=strict_object)


def label(value):
    if type(value) is not str or not 1<=len(value.encode())<=128 or any(ord(c)<32 for c in value):raise ValueError('bounded exact label required')
    return value


def number(value,low,high):
    if type(value) not in (int,float) or not low<=value<=high or not math.isfinite(value):raise ValueError('finite bounded nonbool number required')
    return value


@dataclass(frozen=True)
class AtomicFact:
    id:str
    text:str
    relevance:float
    heat:float
    category:str
    source_id:str
    revision:str
    recorded_at:float
    dependencies:tuple[str,...]=()

    def __post_init__(self):
        for name in ('id','category','source_id','revision'):label(getattr(self,name))
        if type(self.text) is not str or not 1<=len(self.text.encode())<=8192:raise ValueError('bounded atomic source text required')
        number(self.relevance,0,1);number(self.heat,0,1);number(self.recorded_at,0,1e12)
        if type(self.dependencies) is not tuple or len(self.dependencies)>16 or len(set(self.dependencies))!=len(self.dependencies):raise ValueError('bounded unique dependency tuple required')
        for identifier in self.dependencies:label(identifier)
        if self.id in self.dependencies:raise ValueError('self dependency')


def measure(text,*,count_tokens=None,counter_name=None):
    if count_tokens is None:
        if counter_name is not None:raise ValueError('counter name without counter')
        return len(text.encode()),'utf8_bytes'
    if not callable(count_tokens) or type(counter_name) is not str or not counter_name:raise ValueError('named operator tokenizer required')
    count=count_tokens(text)
    if type(count) is not int or count<1:raise ValueError('positive exact count required for nonempty JSON')
    return count,'operator_supplied_tokens:'+counter_name


def compress_packet(packet,*,fact_budget,heat_tiebreak=True,fallback='block',
                    max_units=None,count_tokens=None,counter_name=None,staging_at=None,heat_tau=None):
    """Extract complete declared facts; required dependencies are never truncated.

    Caller defines required IDs and eligible source facts independently of gold.
    Relevance is supplied, not inferred; this function cannot discover omitted
    obligations. No result permits execution or proves current authorization.
    """
    if type(fact_budget) is not int or fact_budget not in (5,6,7):raise ValueError('research fact budget must be5,6,7')
    if type(heat_tiebreak) is not bool or fallback not in ('block','full'):raise ValueError('explicit staging/fallback policy required')
    if max_units is not None and (type(max_units) is not int or not 1<=max_units<=1000000):raise ValueError('bounded exact unit budget required')
    if type(packet) is not dict or set(packet)!={'kind','protected','checkpoint','facts','required_ids'}:raise ValueError('exact operator packet required')
    if packet['kind'] not in ('input_context_v1','task_checkpoint_v1'):raise ValueError('typed input/checkpoint only; no private reasoning trace')
    kind=packet['kind']
    protected=snapshot(packet['protected'])
    if type(protected) is not dict or set(protected)!=PROTECTED:raise ValueError('all exact protected fields required')
    for key in ('owner','workspace'):label(protected[key])
    if protected['scope'] not in ('work','personal'):raise ValueError('exact scope label required')
    checkpoint=snapshot(packet['checkpoint'])
    if type(checkpoint) is not dict or set(checkpoint)!={'goal_id','task_id','step_id','status'}:raise ValueError('exact public checkpoint fields required')
    for value in checkpoint.values():label(value)
    facts=packet['facts'];required=packet['required_ids']
    if type(facts) is not tuple or len(facts)>128 or any(type(f) is not AtomicFact for f in facts):raise ValueError('bounded immutable AtomicFact tuple required')
    if type(required) is not tuple or len(required)>128 or len(set(required))!=len(required):raise ValueError('bounded unique required ID tuple')
    for identifier in required:label(identifier)
    pool={f.id:f for f in facts}
    if len(pool)!=len(facts):raise ValueError('duplicate fact IDs')
    if any(identifier not in pool for identifier in required):raise ValueError('required source fact missing')
    if (staging_at is None)!=(heat_tau is None):raise ValueError('staging time and tau required together')
    if staging_at is not None:
        number(staging_at,0,1e12);number(heat_tau,1e-9,1e12)
        if any(f.recorded_at>staging_at for f in facts):raise ValueError('future fact cannot be staged')
    staged_heat={f.id:(decay(f.heat,staging_at-f.recorded_at,heat_tau) if staging_at is not None else f.heat) for f in facts}
    visiting=set();done={}
    def closure(identifier):
        if identifier not in pool:raise ValueError('dependency source fact missing')
        if identifier in visiting:raise ValueError('dependency cycle')
        if identifier in done:return set(done[identifier])
        visiting.add(identifier);ids={identifier}
        for dependency in pool[identifier].dependencies:
            if dependency not in pool:raise ValueError('dependency source fact missing')
            if pool[dependency].recorded_at>pool[identifier].recorded_at:raise ValueError('future dependency not admissible')
            ids|=closure(dependency)
        visiting.remove(identifier);done[identifier]=frozenset(ids)
        return ids
    # Validate every graph branch, not only currently selected facts.
    for identifier in pool:closure(identifier)
    mandatory=set()
    for identifier in required:mandatory|=closure(identifier)
    provenance=[{'fact_id':f.id,'source_id':f.source_id,'revision':f.revision,'recorded_at':f.recorded_at,'dependencies':f.dependencies} for f in facts]
    def payload(ids):return {'kind':kind,'protected':protected,'checkpoint':checkpoint,'required_ids':required,'source_registry':provenance,'facts':[asdict(f) for f in facts if f.id in ids]}
    original=payload(set(pool));full=json.dumps(original,sort_keys=True,ensure_ascii=False,allow_nan=False,indent=2)
    pretty_count,unit=measure(full,count_tokens=count_tokens,counter_name=counter_name)
    count_in,newunit=measure(canonical(original),count_tokens=count_tokens,counter_name=counter_name)
    if unit!=newunit:raise ValueError('counter unit changed')
    selected=set(mandatory);reason=None
    if len(mandatory)>fact_budget:reason='required_fact_dependency_count_exceeds_budget'
    if not reason:
        pending=set(pool)-selected
        while pending:
            categories={pool[i].category for i in selected}
            ranked=sorted(pending,key=lambda i:(-pool[i].relevance,-int(pool[i].category not in categories),-staged_heat[i] if heat_tiebreak else 0,-pool[i].recorded_at,i))
            identifier=ranked[0];pending.remove(identifier)
            if pool[identifier].relevance<=0:continue
            proposed=selected|closure(identifier)
            if len(proposed)<=fact_budget:selected=proposed
        packed=canonical(payload(selected))
    else:packed=None
    if reason and fallback=='full':packed=canonical(original)
    count_out=None
    if packed is not None:
        count_out,newunit=measure(packed,count_tokens=count_tokens,counter_name=counter_name)
        if newunit!=unit:raise ValueError('counter unit changed')
        if max_units is not None and count_out>max_units:reason='protected_or_complete_context_exceeds_unit_budget';packed=None;count_out=None
    status='packed' if reason is None else ('fallback_full' if packed is not None else 'blocked')
    return {'format':'loci.staged-compression-plan.v1','status':status,'reason':reason,'context':packed,
            'fact_budget':fact_budget,'retained_ids':([f.id for f in facts] if status=='fallback_full' else [f.id for f in facts if f.id in selected]) if packed else [],
            'required_ids':list(required),'required_evidence_complete':packed is not None,
            'protected_fields_preserved':packed is not None,'source_registry_preserved':packed is not None,
            'input_units':count_in,'canonical_full_input_units':count_in,'pretty_full_input_units':pretty_count,'whitespace_savings_fraction':1-count_in/pretty_count,'output_units':count_out,'unit':unit,
            'savings_fraction':1-count_out/count_in if count_out is not None else None,'selection_savings_vs_canonical':1-count_out/count_in if count_out is not None else None,
            'fact_budget_enforced':status=='packed','authorization_granted':False,
            'limits':['Atomicity is a caller-supplied source contract, not inferred semantics.','Protected labels and supplied relevance/heat are not authentication, confidence or truth.','Full fallback explicitly exceeds requested fact count; no partial answer released.']}


def compact_output(value,*,count_tokens=None,counter_name=None):
    """Lossless JSON-value whitespace compaction only; never summarize prose."""
    if type(value) is str:
        if len(value.encode())>262144:raise ValueError('bounded output required')
        try:parsed=json.loads(value,object_pairs_hook=strict_object,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('nonfinite JSON')))
        except json.JSONDecodeError:
            return {'kind':'unstructured_passthrough','text':value,'changed':False,'semantic_fields_preserved':True,'authorization_granted':False}
        if type(parsed) is not dict:
            return {'kind':'unstructured_passthrough','text':value,'changed':False,'semantic_fields_preserved':True,'authorization_granted':False}
        original=value
    elif type(value) is dict:
        parsed=snapshot(value);original=json.dumps(parsed,sort_keys=True,ensure_ascii=False,allow_nan=False,indent=2)
    else:raise ValueError('structured object or untouched prose required')
    data=snapshot(parsed);packed=canonical(data)
    if json.loads(packed)!=parsed:raise ValueError('structured output differs')
    before,unit=measure(original,count_tokens=count_tokens,counter_name=counter_name)
    after,_=measure(packed,count_tokens=count_tokens,counter_name=counter_name)
    return {'kind':'structured_json_whitespace_only','text':packed,'changed':packed!=original,
            'semantic_fields_preserved':True,'input_units':before,'output_units':after,'unit':unit,
            'savings_fraction':1-after/before if before else None,'authorization_granted':False}
