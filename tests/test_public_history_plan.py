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
