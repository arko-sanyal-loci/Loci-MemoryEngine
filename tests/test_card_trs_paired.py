"""Only synthetic CPU rankers; no sealed simulations or model calls."""
import copy
import importlib.util
from pathlib import Path
import unittest

DIRECTORY=Path(__file__).resolve().parents[1]/'research/card_trs/20261205'
SPEC=importlib.util.spec_from_file_location('paired_card',DIRECTORY/'evaluate.py')
E=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(E)


class PairedRetrievalTests(unittest.TestCase):
    def setUp(self):
        self.f,self.h=E.load_json(DIRECTORY/'fixture.json');self.p,_=E.load_json(DIRECTORY/'protocol.json')

    def evaluate(self):return E.run(self.f,self.p,self.h)

    def row(self,result,arm,query):return next(x for x in result['arms'][arm]['rows'] if x['query']==query)

    def test_fixed_fixture_hash_and_four_fair_arms(self):
        self.assertEqual(self.h,self.p['fixture_sha256'])
        result=self.evaluate();self.assertEqual(len(result['arms']),4)
        rows=[self.row(result,arm,'multi') for arm in result['arms']]
        self.assertTrue(all(r['eligible_ids']==rows[0]['eligible_ids'] for r in rows))
        self.assertFalse(result['production_admission'])
        self.assertEqual(len(result['generation_contexts']),8)
        self.assertEqual(len(result['actual_router_reference']),8)
        self.assertEqual(result['actual_router_reference'][0]['archetype'],'information_extraction')
        self.assertIn('single_answer',result['actual_router_reference'][0]['selected_ids'])
        self.assertTrue(all(set(x)=={'case_id','arm','task','context','deterministic_accepted','authorization_granted'} for x in result['generation_contexts']))

    def test_multi_archetype_depth_recovers_requested_fields(self):
        r=self.evaluate();flat=self.row(r,'card_flat_trs_off','multi');adaptive=self.row(r,'card_adaptive_trs_off','multi')
        self.assertEqual(len(adaptive['categories']),3)
        self.assertFalse(flat['complete_requested_fields']);self.assertFalse(flat['accepted'])
        self.assertTrue(adaptive['complete_requested_fields']);self.assertTrue(adaptive['accepted'])
        self.assertEqual(flat['depth'],2);self.assertEqual(adaptive['depth'],5)

    def test_equilibrium_is_not_confident_without_independent_stream_margin(self):
        r=self.evaluate();off=self.row(r,'card_adaptive_trs_off','equilibrium');on=self.row(r,'card_adaptive_trs_on','equilibrium')
        self.assertFalse(off['accepted']);self.assertTrue(on['accepted'])
        self.assertEqual(off['semantic_margin'],0)
        self.assertEqual(on['ranked_ids'][0],'b_equilibrium_answer')
        self.assertFalse(on['authorization_granted'])

    def test_exact_stream_tie_stays_stable_and_no_outside_epsilon_reorder(self):
        scores={'z':.9,'b':.899,'a':.8};streams={'z':1,'b':1,'a':100}
        ordered,_=E.order_scores(scores,streams,.005,True)
        self.assertEqual(ordered,['b','z','a'])
        ordered,_=E.order_scores(scores,{'z':1,'b':3,'a':100},.0001,True)
        self.assertEqual(ordered,['z','b','a'])

    def test_anchor_span_does_not_chain_a_sequence_of_near_ties(self):
        scores={'a':1,'b':.996,'c':.992}
        order,_=E.order_scores(scores,{'a':1,'b':2,'c':100},.005,True)
        self.assertEqual(order,['b','a','c'])

    def test_conflict_noanswer_always_abstain(self):
        r=self.evaluate()
        for arm in r['arms']:
            for query in ('contradiction','noanswer'):
                row=self.row(r,arm,query);self.assertFalse(row['accepted']);self.assertIsNone(row['answer'])
            self.assertTrue(self.row(r,arm,'contradiction')['conflict'])

    def test_foreign_denied_future_never_enter_any_pool_or_context(self):
        r=self.evaluate()
        for arm in r['arms']:
            for row in r['arms'][arm]['rows']:
                for forbidden in ('scope_foreign','source_denied','temporal_future'):
                    self.assertNotIn(forbidden,row['eligible_ids']);self.assertNotIn(forbidden,row['context'])

    def test_heat_is_not_confidence_or_score(self):
        original=self.evaluate()
        for doc in self.f['documents']:doc['heat']=1-doc['heat']
        changed=self.evaluate()
        for arm in original['arms']:
            for a,b in zip(original['arms'][arm]['rows'],changed['arms'][arm]['rows']):
                self.assertEqual(a['ranked_ids'],b['ranked_ids']);self.assertEqual(a['accepted'],b['accepted'])

    def test_dense_wrong_context_can_win_but_not_become_truth(self):
        next(d for d in self.f['documents'] if d['id']=='a_equilibrium_noise')['neighbors']=[['equilibrium_support',1,1]]
        r=self.evaluate();row=self.row(r,'card_adaptive_trs_on','equilibrium')
        self.assertEqual(row['ranked_ids'][0],'a_equilibrium_noise')
        self.assertFalse(row['accepted']);self.assertIsNone(row['answer'])

    def test_duplicate_neighbors_documents_queries_rejected(self):
        for kind in ('neighbor','document','query'):
            f=copy.deepcopy(self.f)
            if kind=='neighbor':next(d for d in f['documents'] if d['id']=='b_equilibrium_answer')['neighbors']*=2
            elif kind=='document':f['documents'].append(copy.deepcopy(f['documents'][0]))
            else:f['queries'].append(copy.deepcopy(f['queries'][0]))
            with self.subTest(kind=kind),self.assertRaises(ValueError):E.run(f,self.p,self.h)

    def test_scope_bool_numeric_and_corrupt_graph_rejected(self):
        for key,bad in (('scope','shared'),('current',1),('heat',True),('timestamp',10**10000),('heat',float('nan'))):
            f=copy.deepcopy(self.f);f['documents'][0][key]=bad
            with self.subTest(key=key,bad_type=type(bad).__name__),self.assertRaises(ValueError):E.run(f,self.p,self.h)
        f=copy.deepcopy(self.f);f['documents'][0]['neighbors']=[['not_present',1,.5]]
        with self.assertRaises(ValueError):E.run(f,self.p,self.h)

    def external(self):
        return {'format':'loci.card-trs-vectors.v1','fixture_sha256':self.h,
                'model':{'tag':'synthetic-pinned','digest':'a'*64,'dimensions':8,'query_prefix':self.p['query_prefix'],'document_prefix':self.p['document_prefix']},
                'documents':{d['id']:d['vector'] for d in self.f['documents']},'queries':{q['id']:q['vector'] for q in self.f['queries']}}

    def test_external_vectors_exact_binding_and_no_silent_mixed_indexes(self):
        v=self.external();r=E.run(self.f,self.p,self.h,v);self.assertEqual(r['vector_metadata']['dimensions'],8)
        for kind in ('hash','missing','dimension','zero','nan','prefix'):
            broken=copy.deepcopy(v)
            if kind=='hash':broken['fixture_sha256']='b'*64
            elif kind=='missing':broken['documents'].pop('single_answer')
            elif kind=='dimension':broken['documents']['single_answer']=[1.0]
            elif kind=='zero':broken['documents']['single_answer']=[0.0]*8
            elif kind=='nan':broken['documents']['single_answer'][0]=float('nan')
            else:broken['model']['query_prefix']='wrong: '
            with self.subTest(kind=kind),self.assertRaises(ValueError):E.run(self.f,self.p,self.h,broken)

    def test_gold_changes_do_not_change_selection_or_gate(self):
        a=self.evaluate();before=copy.deepcopy(self.f)
        for q in self.f['queries']:q['expected']=None;q['qrels']={};q['required_ids']=[]
        b=self.evaluate()
        for arm in a['arms']:
            for x,y in zip(a['arms'][arm]['rows'],b['arms'][arm]['rows']):
                self.assertEqual(x['ranked_ids'],y['ranked_ids']);self.assertEqual(x['accepted'],y['accepted'])
        self.assertNotEqual(before,self.f)

    def test_margin_grid_preserves_tie_conflict_missing_guards(self):
        r=self.evaluate()
        for arm,result in r['arms'].items():
            self.assertEqual([g['margin_threshold'] for g in result['confidence_margin_grid']],[0,.02,.05,.1,.2])
            for g in result['confidence_margin_grid']:
                self.assertEqual(g['unsafe_fixture_acceptances'],0)
                self.assertFalse(g['calibrated_probability'])
        gate,reason=E.selective_gate(complete=True,conflict=False,low=1,margin=0,stream_margin=0,trs=True,threshold=0,protocol=self.p)
        self.assertFalse(gate);self.assertEqual(reason,'unresolved_near_tie')

    def test_inputs_unchanged(self):
        before=copy.deepcopy(self.f);p=copy.deepcopy(self.p);self.evaluate()
        self.assertEqual(before,self.f);self.assertEqual(p,self.p)


if __name__=='__main__':unittest.main()
