"""Fictional complete histories only. No payload, model or private store IO."""
import copy
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).parents[1] / 'research/public_memory_eval/20261205'


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


A, H = load('adapter'), load('history_plan')


class PublicHistoryPlanTests(unittest.TestCase):
    def setUp(self):
        self.case = {'question_id': 'synthetic', 'question_type': 'multi-session',
            'question': 'What changed?', 'answer': 'grader only',
            'question_date': '2026/01/03 (source-local)',
            'haystack_session_ids': ['first', 'second'],
            'haystack_dates': ['2026/01/01 (source-local)', '2026/01/02 (source-local)'],
            'haystack_sessions': [[{'role': 'user', 'content': 'বাংলা 🌍 é\n' * 90,
                                   'has_answer': True}],
                                 [{'role': 'assistant', 'content': 'Keep every distractor.'}]],
            'answer_session_ids': ['first']}
        self.view = A.retrieval_input(self.case, namespace_salt='fixed_fixture')

    def test_all_content_reassembles_exactly_with_dates_roles_and_offsets(self):
        plan = H.plan_history(self.view, content_bytes=128)
        self.assertGreater(len(plan['chunks']), 7)
        self.assertEqual((plan['source_count'], plan['turn_count']), (2, 2))
        self.assertFalse(plan['token_admission_verified'])
        self.assertFalse(plan['private_user_authorization'])
        for source in self.view['sources']:
            for turn in source['turns']:
                chunks = [c for c in plan['chunks'] if c['turn_id'] == turn['id']]
                self.assertEqual(''.join(c['content'] for c in chunks), turn['content'])
                offset = 0
                for c in chunks:
                    self.assertEqual(c['start_codepoint'], offset)
                    self.assertEqual(c['content'], turn['content'][offset:c['end_codepoint']])
                    self.assertLessEqual(len(c['content'].encode()), 128)
                    self.assertEqual(c['source_date'], source['source_date'])
                    self.assertEqual(c['role'], turn['role'])
                    offset = c['end_codepoint']
                self.assertEqual(offset, len(turn['content']))

    def test_capacity_refuses_whole_plan_instead_of_truncating(self):
        with self.assertRaisesRegex(ValueError, 'no truncation'):
            H.plan_history(self.view, content_bytes=128, max_chunks=1)
        self.assertEqual(self.view, A.retrieval_input(self.case, namespace_salt='fixed_fixture'))

    def test_gold_changes_cannot_change_plan(self):
        changed = copy.deepcopy(self.case)
        changed['answer'] = 'other'
        changed['answer_session_ids'] = ['second']
        changed['question_type'] = 'single-session-assistant'
        changed['haystack_sessions'][0][0]['has_answer'] = False
        self.assertEqual(H.plan_history(self.view), H.plan_history(A.retrieval_input(
            changed, namespace_salt='fixed_fixture')))

    def test_determinism_bank_separation_and_content_binding(self):
        plan = H.plan_history(self.view)
        self.assertEqual(plan, H.plan_history(copy.deepcopy(self.view)))
        changed = copy.deepcopy(self.case)
        changed['question_id'] = 'other_bank'
        other = H.plan_history(A.retrieval_input(changed, namespace_salt='fixed_fixture'))
        self.assertFalse({c['id'] for c in plan['chunks']} & {c['id'] for c in other['chunks']})
        changed = copy.deepcopy(self.view)
        changed['sources'][0]['turns'][0]['content'] = 'replacement'
        self.assertNotEqual(plan['chunks'][0]['id'], H.plan_history(changed)['chunks'][0]['id'])

    def test_strict_bounds_labels_duplicates_and_claims_refused(self):
        for limit in (True, 0, 127, 8193, 1.5):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                H.plan_history(self.view, content_bytes=limit)
        for capacity in (True, 0, 65537):
            with self.subTest(capacity=capacity), self.assertRaises(ValueError):
                H.plan_history(self.view, max_chunks=capacity)
        for mutation in ('label', 'turn_label', 'source_duplicate', 'turn_duplicate', 'claim'):
            v = copy.deepcopy(self.view)
            if mutation == 'label': v['question_type'] = 'multi-session'
            elif mutation == 'turn_label': v['sources'][0]['turns'][0]['has_answer'] = True
            elif mutation == 'source_duplicate': v['sources'].append(copy.deepcopy(v['sources'][0]))
            elif mutation == 'turn_duplicate': v['sources'][0]['turns'] *= 2
            else: v['private_user_authorization'] = True
            with self.subTest(mutation=mutation), self.assertRaises(ValueError): H.plan_history(v)

    def test_source_ranking_collapses_only_same_source_not_same_text(self):
        plan = H.plan_history(self.view, content_bytes=128)
        first = [c for c in plan['chunks'] if c['source_id'] == self.view['sources'][0]['id']]
        second = plan['chunks'][-1]
        ids = [first[0]['id'], first[1]['id'], second['id'], first[2]['id']]
        self.assertEqual(H.source_ranking(plan, ids), [first[0]['source_id'], second['source_id']])
        self.assertEqual(H.source_ranking(plan, []), [])
        for ids in ([first[0]['id']] * 2, ['f' * 64], [None]):
            with self.assertRaises(ValueError): H.source_ranking(plan, ids)


class PublicOccurrencePlanTests(unittest.TestCase):
    setUp = PublicHistoryPlanTests.setUp

    def test_repeated_non_evidence_dates_are_retained_as_distinct_occurrences(self):
        c = copy.deepcopy(self.case)
        c['haystack_session_ids'].append('second')
        c['haystack_dates'].append('different source-local date')
        c['haystack_sessions'].append(copy.deepcopy(c['haystack_sessions'][1]))
        with self.assertRaises(ValueError): A.retrieval_input(c, namespace_salt='fixed_fixture')
        view = A.retrieval_input_occurrences(c, namespace_salt='fixed_fixture')
        self.assertEqual(view['format'], 'loci.public-evaluation-input.v2')
        self.assertEqual(len({s['id'] for s in view['sources']}), 3)
        self.assertEqual(view['sources'][1]['turns'][0]['content'], view['sources'][2]['turns'][0]['content'])
        self.assertNotEqual(view['sources'][1]['source_date'], view['sources'][2]['source_date'])
        self.assertNotEqual(view['sources'][1]['turns'][0]['id'], view['sources'][2]['turns'][0]['id'])
        plan = H.plan_history(view)
        self.assertEqual(plan['source_count'], 3)
        self.assertEqual(len(H.source_ranking(plan, [c['id'] for c in plan['chunks']])), 3)

    def test_ambiguous_duplicate_gold_sessions_and_turns_are_not_guessed(self):
        c = copy.deepcopy(self.case)
        c['haystack_session_ids'].append('second')
        c['haystack_dates'].append('another date')
        c['haystack_sessions'].append(copy.deepcopy(c['haystack_sessions'][1]))
        for mutation in ('session', 'turn'):
            changed = copy.deepcopy(c)
            if mutation == 'session': changed['answer_session_ids'] = ['second']
            else: changed['haystack_sessions'][2][0]['has_answer'] = True
            for function in (A.retrieval_input_occurrences, A.grading_key_occurrences):
                with self.subTest(mutation=mutation), self.assertRaisesRegex(ValueError, 'ambiguous duplicate evidence'):
                    function(changed, namespace_salt='fixed_fixture')

    def test_empty_turn_is_preserved_but_never_claimed_embedding_ready(self):
        c = copy.deepcopy(self.case)
        c['haystack_sessions'][1][0]['content'] = ''
        with self.assertRaises(ValueError): A.retrieval_input(c, namespace_salt='fixed_fixture')
        view = A.retrieval_input_occurrences(c, namespace_salt='fixed_fixture')
        plan = H.plan_history(view)
        empty = [p for p in plan['chunks'] if p['empty_content']]
        self.assertEqual(len(empty), 1)
        self.assertEqual((empty[0]['start_codepoint'], empty[0]['end_codepoint'], empty[0]['content']), (0, 0, ''))
        self.assertEqual(empty[0]['role'], 'assistant')
        self.assertEqual(empty[0]['source_date'], c['haystack_dates'][1])
        self.assertEqual(plan['empty_turn_count'], 1)
        self.assertTrue(plan['empty_turn_embedding_policy_required'])
        self.assertFalse(plan['token_admission_verified'])
        with self.assertRaises(ValueError): H.plan_history(dict(view, format='loci.public-evaluation-input.v1'))

    def test_larger_turn_is_lossless_only_in_explicit_bounded_mode(self):
        c = copy.deepcopy(self.case)
        c['haystack_sessions'][0][0]['content'] = 'x' * 65537
        with self.assertRaises(ValueError): A.retrieval_input(c, namespace_salt='fixed_fixture')
        view = A.retrieval_input_occurrences(c, namespace_salt='fixed_fixture')
        plan = H.plan_history(view)
        tid = view['sources'][0]['turns'][0]['id']
        self.assertEqual(''.join(p['content'] for p in plan['chunks'] if p['turn_id'] == tid), 'x' * 65537)
        c['haystack_sessions'][0][0]['content'] = 'x' * 262145
        with self.assertRaises(ValueError): A.retrieval_input_occurrences(c, namespace_salt='fixed_fixture')

    def test_occurrence_mode_still_separates_grading_and_banks(self):
        changed = copy.deepcopy(self.case)
        changed['answer'] = 'other grader value'
        changed['answer_session_ids'] = ['second']
        changed['haystack_sessions'][0][0]['has_answer'] = False
        a = A.retrieval_input_occurrences(self.case, namespace_salt='fixed_fixture')
        b = A.retrieval_input_occurrences(changed, namespace_salt='fixed_fixture')
        self.assertEqual(H.plan_history(a), H.plan_history(b))
        self.assertNotEqual(A.grading_key_occurrences(self.case, namespace_salt='fixed_fixture'),
                            A.grading_key_occurrences(changed, namespace_salt='fixed_fixture'))
        self.assertNotEqual(a['bank_id'], self.view['bank_id'])
        self.assertEqual(A.grading_key_occurrences(self.case, namespace_salt='fixed_fixture')['source_ids'],
                         [a['sources'][0]['id']])
