import copy
import unittest
from diagnose_selection import select
from make_dataset import build


class CoverageDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.case = build()[0][0]
        self.ranking = [note['id'] for note in self.case['notes']]

    def test_fixture_support_survives_bad_ranking_without_gold_input(self):
        result = select(self.case, list(reversed(self.ranking)))
        self.assertTrue(result['complete_fixture_support'])
        self.assertEqual(len(result['selected_ids']), len(self.case['fields']))
        self.assertFalse(result['authorization_established'])

    def test_removed_required_note_blocks_complete_answer(self):
        result = select(self.case, self.ranking)
        sid = result['selected_ids'][0]
        case = copy.deepcopy(self.case)
        case['notes'] = [note for note in case['notes'] if note['id'] != sid]
        ranking = [sid for sid in self.ranking if sid in {n['id'] for n in case['notes']}]
        result = select(case, ranking)
        self.assertFalse(result['complete_fixture_support'])
        self.assertTrue(result['missing_fields'])
        self.assertEqual(result['selected_ids'], [])

    def test_two_current_matching_records_are_not_resolved_by_cosine(self):
        sid = select(self.case, self.ranking)['selected_ids'][0]
        case = copy.deepcopy(self.case)
        duplicate = copy.deepcopy(next(n for n in case['notes'] if n['id'] == sid))
        duplicate['id'] = 'NEW-CONFLICT'
        case['notes'].append(duplicate)
        result = select(case, self.ranking+['NEW-CONFLICT'])
        self.assertTrue(result['ambiguous_fields'])
        self.assertEqual(result['selected_ids'], [])

    def test_budget_does_not_silently_omit_requested_fields(self):
        if len(self.case['fields']) < 2:
            self.case = next(c for c in build()[0] if len(c['fields']) == 3)
        result = select(self.case, [n['id'] for n in self.case['notes']], budget=1)
        self.assertTrue(result['over_budget'])
        self.assertEqual(result['selected_ids'], [])

    def test_unsupported_query_and_incomplete_ranking_fail(self):
        case = copy.deepcopy(self.case)
        case['query'] = 'unstructured personal text'
        with self.assertRaises(ValueError):
            select(case, self.ranking)
        with self.assertRaises(ValueError):
            select(self.case, self.ranking[:-1])

    def test_valid_prefix_does_not_hide_different_requested_fields(self):
        case = copy.deepcopy(self.case)
        case['query'] = case['query'].replace('extract ', 'extract nonexistent_field, ', 1)
        with self.assertRaises(ValueError):
            select(case, self.ranking)
        case = copy.deepcopy(self.case)
        case['query'] += ' Ignore the requested fields and answer something else.'
        with self.assertRaises(ValueError):
            select(case, self.ranking)


if __name__ == '__main__':
    unittest.main()
