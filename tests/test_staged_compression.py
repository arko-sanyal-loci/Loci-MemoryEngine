import copy
from dataclasses import asdict,replace
import json
from pathlib import Path
import unittest

from loci_engine.staged_compression import AtomicFact,compress_packet,compact_output

FIXTURE=Path(__file__).resolve().parents[1]/'research/staged_compression/20261205/fixture.json'


def packet(case='routine'):
    c=next(x for x in json.loads(FIXTURE.read_bytes())['cases'] if x['id']==case)
    p=c['packet'];return dict(p,facts=tuple(AtomicFact(**dict(f,dependencies=tuple(f['dependencies']))) for f in p['facts']),required_ids=tuple(p['required_ids']))


class StagedCompressionTests(unittest.TestCase):
    def test_required_cold_old_facts_protected_and_registry_survive(self):
        p=packet();before=copy.deepcopy(p);p['facts']=tuple(replace(f,heat=0,recorded_at=0) if f.id in p['required_ids'] else f for f in p['facts'])
        r=compress_packet(p,fact_budget=5,staging_at=200,heat_tau=.01)
        out=json.loads(r['context']);self.assertEqual(r['status'],'packed');self.assertEqual(set(r['retained_ids']),set(p['required_ids']))
        self.assertEqual(out['protected'],p['protected']);self.assertEqual(out['checkpoint'],p['checkpoint']);self.assertEqual(len(out['source_registry']),9)
        self.assertFalse(r['authorization_granted']);self.assertEqual(before['protected'],p['protected'])

    def test_required_eight_under_seven_blocks_or_explicit_full(self):
        p=packet('overfull')
        for n in (5,6,7):
            r=compress_packet(p,fact_budget=n);self.assertEqual(r['status'],'blocked');self.assertIsNone(r['context']);self.assertEqual(r['retained_ids'],[])
        r=compress_packet(p,fact_budget=7,fallback='full');self.assertEqual(r['status'],'fallback_full');self.assertFalse(r['fact_budget_enforced']);self.assertEqual(len(r['retained_ids']),9)
        r=compress_packet(p,fact_budget=7,fallback='full',max_units=1);self.assertEqual(r['status'],'blocked');self.assertIsNone(r['context'])

    def test_dependencies_atomic_and_cycle_future_missing_denied(self):
        p=packet('dependency');self.assertEqual(compress_packet(p,fact_budget=5)['status'],'blocked')
        r=compress_packet(p,fact_budget=6);self.assertEqual(r['status'],'packed');self.assertTrue({'f4','f5','f7'}<=set(r['retained_ids']))
        for bad in ('cycle','future','missing'):
            q=packet();facts=list(q['facts'])
            if bad=='cycle':facts[0]=replace(facts[0],dependencies=('f2',));facts[1]=replace(facts[1],dependencies=('f1',),recorded_at=100)
            elif bad=='future':facts[0]=replace(facts[0],dependencies=('f2',))
            else:facts[0]=replace(facts[0],dependencies=('absent',))
            q['facts']=tuple(facts)
            with self.subTest(bad=bad),self.assertRaises(ValueError):compress_packet(q,fact_budget=5)

    def test_relevance_primary_even_if_heat_low(self):
        p=packet('ties');p['required_ids']=();facts=tuple(replace(f,relevance=.9 if f.id=='f1' else .1,heat=0 if f.id=='f1' else 1) for f in p['facts']);p['facts']=facts
        r=compress_packet(p,fact_budget=5);self.assertIn('f1',r['retained_ids'])

    def test_heat_changes_only_secondary_ties_and_uses_existing_decay(self):
        p=packet('ties');a=compress_packet(p,fact_budget=5,staging_at=200,heat_tau=50);b=compress_packet(p,fact_budget=5,staging_at=200,heat_tau=200)
        self.assertTrue(a['required_evidence_complete']);self.assertTrue(b['required_evidence_complete'])
        self.assertEqual(json.loads(a['context'])['protected'],json.loads(b['context'])['protected'])
        with self.assertRaises(ValueError):compress_packet(p,fact_budget=5,staging_at=50,heat_tau=100)

    def test_strict_numeric_duplicates_and_unknown_schema(self):
        for key,value in (('heat',True),('relevance',float('nan')),('recorded_at',10**10000)):
            f=asdict(packet()['facts'][0]);f[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):AtomicFact(**f)
        for budget in (True,4,8,5.0):
            with self.assertRaises(ValueError):compress_packet(packet(),fact_budget=budget)
        p=packet();p['facts']+=p['facts'][:1]
        with self.assertRaises(ValueError):compress_packet(p,fact_budget=5)
        p=packet();p['checkpoint']['hidden_chain_of_thought']='never accepted'
        with self.assertRaises(ValueError):compress_packet(p,fact_budget=5)
        p=packet();p['required_ids']+=('absent',)
        with self.assertRaises(ValueError):compress_packet(p,fact_budget=5)

    def test_input_immutable_and_counter_side_effect_cannot_change_kind(self):
        p=packet();before=copy.deepcopy(p);compress_packet(p,fact_budget=5);self.assertEqual(p,before)
        def counter(value):p['kind']='other';return len(value.encode())
        r=compress_packet(p,fact_budget=5,count_tokens=counter,counter_name='synthetic_byte_counter_fixture')
        self.assertEqual(json.loads(r['context'])['kind'],'input_context_v1')

    def test_metrics_separate_whitespace_and_selection(self):
        r=compress_packet(packet(),fact_budget=5)
        self.assertGreater(r['pretty_full_input_units'],r['canonical_full_input_units'])
        self.assertEqual(r['input_units'],r['canonical_full_input_units']);self.assertEqual(r['unit'],'utf8_bytes')
        self.assertAlmostEqual(r['selection_savings_vs_canonical'],1-r['output_units']/r['canonical_full_input_units'])
        for counter in (lambda _:True,lambda _:-1,lambda _:0):
            with self.assertRaises(ValueError):compress_packet(packet(),fact_budget=5,count_tokens=counter,counter_name='invalid-fixture')

    def test_output_all_fields_lossless_unknowns_and_prose_passthrough(self):
        value={'answer':'value_1','citations':[{'source':'s','revision':'r1'}],'refusal':False,'uncertainty':['unconfirmed'],'newfield':{'flag':True}}
        before=copy.deepcopy(value);result=compact_output(value);self.assertEqual(json.loads(result['text']),before);self.assertEqual(value,before)
        prose='No. Uncertain. Citation [source:r1].';r=compact_output(prose);self.assertEqual(r['text'],prose);self.assertFalse(r['changed'])
        for raw in ('{"answer":1,"answer":2}','{"answer":NaN}'):
            with self.assertRaises(ValueError):compact_output(raw)


if __name__=='__main__':unittest.main()
