"""Synthetic fixtures only: no model, socket, private records or package installs."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT/'research/offline_quality/20261205'
SPEC = importlib.util.spec_from_file_location('offline_quality', DIRECTORY/'evaluate.py')
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class OfflineQualityTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads((DIRECTORY/'fixture.json').read_bytes())

    def test_known_first_relevant_rank_and_cutoff(self):
        qrels = {'q': {'direct': 3, 'context': 1}}
        run = {'q': [{'id': 'noise', 'score': 3}, {'id': 'context', 'score': 2},
                     {'id': 'direct', 'score': 1}]}
        result = MODULE.retrieval_metrics(qrels, run, k=2)
        self.assertEqual(result['mrr_at_k'], .5)
        self.assertEqual(result['mean_recall_at_k'], .5)
        self.assertAlmostEqual(result['mean_ndcg_at_k'], (1/(__import__('math').log2(3)))/(7+1/__import__('math').log2(3)))
        self.assertEqual(MODULE.retrieval_metrics(qrels, run, k=1)['mrr_at_k'], 0)

    def test_empty_ranking_abstention_is_not_relevance_success(self):
        result = MODULE.retrieval_metrics({'q': {'a': 1}}, {'q': []}, k=3)
        self.assertEqual(result['mrr_at_k'], 0)
        self.assertEqual(result['abstentions_all_queries'], 1)

    def test_no_positive_judgments_have_no_mrr_denominator(self):
        result = MODULE.retrieval_metrics({'a': {}, 'b': {'noise': 0}},
                                         {'a': [], 'b': [{'id':'noise','score':0}]}, k=1)
        self.assertIsNone(result['mrr_at_k'])
        self.assertIsNone(result['mean_ndcg_at_k'])
        self.assertEqual(result['mrr_denominator_queries'], 0)
        self.assertEqual(result['abstentions_no_positive_queries'], 1)
        json.dumps(result, allow_nan=False)

    def test_empty_query_set_and_missing_extra_query_ids_are_invalid(self):
        for qrels, run in (({}, {}), ({'q':{}}, {}), ({'q':{}}, {'q':[], 'extra':[]})):
            with self.subTest(qrels=qrels, run=run), self.assertRaises(ValueError):
                MODULE.retrieval_metrics(qrels, run, k=3)

    def test_duplicates_rejected_instead_of_rank_inflation(self):
        with self.assertRaises(ValueError):
            MODULE.ranked([{'id':'a','score':1}, {'id':'a','score':2}])
        duplicate = copy.deepcopy(self.fixture['queries'][0])
        self.fixture['queries'].append(duplicate)
        with self.assertRaises(ValueError):MODULE.evaluate(self.fixture)

    def test_ties_are_stable_document_id_order_not_input_order(self):
        for ids in (('b','a'), ('a','b')):
            self.assertEqual(MODULE.ranked([{'id':x,'score':1} for x in ids]), ['a','b'])

    def test_strict_numeric_grade_and_score_boundaries(self):
        for bad in (True, '1', float('nan'), float('inf'), 10**10000):
            with self.subTest(kind='score', bad=type(bad).__name__), self.assertRaises(ValueError):
                MODULE.ranked([{'id':'a','score':bad}])
        for bad in (True, -1, 4, 1.5, '1'):
            with self.subTest(kind='grade', bad=bad), self.assertRaises(ValueError):
                MODULE.retrieval_metrics({'q':{'a':bad}}, {'q':[]}, k=3)
        for bad in (True, 0, 257, 1.5):
            with self.subTest(kind='k', bad=bad), self.assertRaises(ValueError):
                MODULE.retrieval_metrics({'q':{}}, {'q':[]}, k=bad)

    def test_whole_document_budget_does_not_truncate_facts(self):
        docs={'large':'alpha beta gamma', 'small':'answer=mint;'}
        original=copy.deepcopy(docs)
        kept=MODULE.pack_whole_documents(['large','small'], docs, 2)
        self.assertEqual(kept,['small'])
        self.assertEqual(MODULE.render(kept,docs),'[small] answer=mint;')
        self.assertEqual(docs,original)
        self.assertEqual(MODULE.pack_whole_documents(['large'],docs,1),[])

    def test_qrels_not_available_to_packer_and_input_immutable(self):
        before=copy.deepcopy(self.fixture)
        MODULE.evaluate(self.fixture)
        self.assertEqual(before,self.fixture)
        changed=copy.deepcopy(self.fixture)
        changed['queries'][0]['expected']='violet'
        a=MODULE.evaluate(before)['runs']['candidate']['compression']['rows'][0]
        b=MODULE.evaluate(changed)['runs']['candidate']['compression']['rows'][0]
        self.assertEqual(a['kept_document_ids'], b['kept_document_ids'])
        self.assertNotEqual(a['full_fixture_answer_exact_match'],b['full_fixture_answer_exact_match'])

    def test_better_mrr_can_hide_lost_answer_evidence(self):
        result=MODULE.evaluate(self.fixture)['runs']
        self.assertGreater(result['candidate']['retrieval']['mrr_at_k'],result['baseline']['retrieval']['mrr_at_k'])
        row=result['candidate']['compression']['rows'][0]
        self.assertEqual(row['input_exact_evidence_retained'],1)
        self.assertEqual(row['output_exact_evidence_retained'],0)
        self.assertTrue(row['full_fixture_answer_exact_match'])
        self.assertFalse(row['packed_fixture_answer_exact_match'])

    def test_unknown_or_absent_evidence_documents_denied(self):
        for change in ('ranking','qrel','fragment'):
            f=copy.deepcopy(self.fixture)
            if change=='ranking':f['runs']['baseline']['lamp_query'][0]['id']='absent'
            elif change=='qrel':f['queries'][0]['qrels']['absent']=3
            else:f['queries'][0]['required_evidence'][0]['text']='not actually in source'
            with self.subTest(change=change), self.assertRaises(ValueError):MODULE.evaluate(f)

    def test_empty_malformed_fixture_and_evidence_duplicates(self):
        variants=[]
        for key in ('documents','queries'):
            f=copy.deepcopy(self.fixture); f[key]={} if key=='documents' else []; variants.append(f)
        f=copy.deepcopy(self.fixture);f['queries'][0]['required_evidence']*=2;variants.append(f)
        f=copy.deepcopy(self.fixture);f['runs']['candidate'].pop('tea_query');variants.append(f)
        for fixture in variants:
            with self.subTest(fixture_type=type(fixture).__name__), self.assertRaises(ValueError):
                MODULE.evaluate(fixture)

    def test_cli_rejects_oversized_fixture_without_output(self):
        with tempfile.TemporaryDirectory() as name:
            folder=Path(name); fixture=folder/'too-large.json'; output=folder/'result.json'
            fixture.write_bytes(b' ' * 262145)
            result=subprocess.run([sys.executable,'-B',str(DIRECTORY/'evaluate.py'),
                                   str(fixture),'--output',str(output)],
                                  capture_output=True,timeout=5)
            self.assertNotEqual(result.returncode,0)
            self.assertIn(b'fixture exceeds256KiB',result.stderr)
            self.assertFalse(output.exists())

    def test_cli_duplicate_json_and_exclusive_output(self):
        with tempfile.TemporaryDirectory() as name:
            folder=Path(name); fixture=folder/'fixture.json';output=folder/'result.json'
            fixture.write_text('{"format":"x","format":"y"}')
            command=[sys.executable,'-B',str(DIRECTORY/'evaluate.py'),str(fixture),'--output',str(output)]
            result=subprocess.run(command,capture_output=True,timeout=5)
            self.assertNotEqual(result.returncode,0)
            self.assertFalse(output.exists())
            fixture.write_bytes((DIRECTORY/'fixture.json').read_bytes())
            first=subprocess.run(command,capture_output=True,timeout=5)
            self.assertEqual(first.returncode,0,first.stderr.decode())
            saved=output.read_bytes()
            second=subprocess.run(command,capture_output=True,timeout=5)
            self.assertNotEqual(second.returncode,0)
            self.assertEqual(output.read_bytes(),saved)


if __name__=='__main__':unittest.main()
