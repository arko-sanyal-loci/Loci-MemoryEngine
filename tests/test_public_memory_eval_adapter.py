"""Fictional v1-schema records only; no real dataset, model or private data."""
import copy
import importlib.util
from pathlib import Path
import unittest

PATH=Path(__file__).parents[1]/'research/public_memory_eval/20261205/adapter.py'
SPEC=importlib.util.spec_from_file_location('public_memory_adapter',PATH)
A=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(A)


class PublicMemoryAdapterTests(unittest.TestCase):
    def setUp(self):
        self.case={'question_id':'fixture_question','question_type':'single-session-user',
            'question':'What color was stated?','answer':'amber','question_date':'2026/01/03 (source-local)',
            'haystack_session_ids':['answer_visible_id','filler_visible_id'],
            'haystack_dates':['2026/01/01 (source-local)','2026/01/02 (source-local)'],
            'haystack_sessions':[[{'role':'user','content':'The stated color is amber.','has_answer':True}],
                                [{'role':'assistant','content':'An unrelated note.','has_answer':False}]],
            'answer_session_ids':['answer_visible_id']}

    def view(self,c=None):return A.retrieval_input(self.case if c is None else c,namespace_salt='fixed_fixture')

    def test_labels_and_telltale_ids_never_reach_retriever_fields(self):
        r=self.view();g=A.grading_key(self.case,namespace_salt='fixed_fixture')
        self.assertNotIn('question_id',r);self.assertNotIn('question_type',r);self.assertNotIn('answer',r)
        self.assertEqual(r['sources'][0]['turns'][0]['content'],self.case['haystack_sessions'][0][0]['content'])
        self.assertNotIn('has_answer',r['sources'][0]['turns'][0]);self.assertNotIn('answer_',r['sources'][0]['id'])
        self.assertEqual(g['source_ids'],[r['sources'][0]['id']]);self.assertEqual(g['turn_ids'],[r['sources'][0]['turns'][0]['id']])
        self.assertFalse(r['source_file_provenance_verified']);self.assertFalse(r['private_user_authorization'])

    def test_gold_mutation_does_not_change_retrieval_view(self):
        c=copy.deepcopy(self.case);c['answer']='different';c['answer_session_ids']=['filler_visible_id']
        c['question_type']='multi-session';c['haystack_sessions'][0][0]['has_answer']=False;c['haystack_sessions'][1][0]['has_answer']=True
        self.assertEqual(self.view(),self.view(c));self.assertNotEqual(A.grading_key(self.case,namespace_salt='fixed_fixture'),A.grading_key(c,namespace_salt='fixed_fixture'))

    def test_case_bank_separation_even_when_upstream_session_ids_repeat(self):
        c=copy.deepcopy(self.case);c['question_id']='different_question'
        a,b=self.view(),self.view(c)
        self.assertNotEqual(a['bank_id'],b['bank_id']);self.assertNotEqual(a['sources'][0]['id'],b['sources'][0]['id'])
        self.assertEqual(a['sources'][0]['turns'][0]['content'],b['sources'][0]['turns'][0]['content'])

    def test_abstention_is_evaluator_only_and_excluded_from_mrr(self):
        c=copy.deepcopy(self.case);c['question_id']='fixture_question_abs';c['answer_session_ids']=[]
        g=A.grading_key(c,namespace_salt='fixed_fixture');r=self.view(c)
        self.assertTrue(g['is_abstention']);self.assertFalse(g['include_in_retrieval_mrr'])
        self.assertNotIn('is_abstention',r);self.assertNotIn('_abs',r['bank_id'])

    def test_unknown_fields_and_role_changes_refused(self):
        for change in ('metadata','turn_metadata','role','category','grading_flag'):
            c=copy.deepcopy(self.case)
            if change=='metadata':c['v2_trajectory']='not v1'
            elif change=='turn_metadata':c['haystack_sessions'][0][0]['gold_answer']='leak'
            elif change=='role':c['haystack_sessions'][0][0]['role']='system'
            elif change=='category':c['question_type']='dynamic-state-tracking'
            else:c['haystack_sessions'][0][0]['has_answer']=1
            with self.subTest(change=change),self.assertRaises(ValueError):self.view(c)

    def test_duplicate_misaligned_and_missing_evidence_sessions_refused(self):
        for change in ('ids','dates','gold'):
            c=copy.deepcopy(self.case)
            if change=='ids':c['haystack_session_ids']*=2
            elif change=='dates':c['haystack_dates']=[]
            else:c['answer_session_ids']=['nonexistent']
            with self.subTest(change=change),self.assertRaises(ValueError):self.view(c)

    def test_unknown_dates_preserved_without_utc_or_person_inference(self):
        r=self.view();self.assertEqual(r['query_date'],self.case['question_date'])
        self.assertEqual(r['sources'][0]['source_date'],self.case['haystack_dates'][0])
        self.assertEqual(r['time_policy'],'retain_source_strings_no_inferred_timezone')

    def test_bounds_and_grading_nonfinite_refused_no_silent_truncation(self):
        for change in ('content','answer'):
            c=copy.deepcopy(self.case)
            if change=='content':c['haystack_sessions'][0][0]['content']='x'*65537
            else:c['answer']=float('nan')
            with self.subTest(change=change),self.assertRaises(ValueError):self.view(c)
