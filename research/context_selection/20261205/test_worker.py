import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import run


class WorkerBoundaryTests(unittest.TestCase):
    def test_malformed_or_duplicate_json_never_scores(self):
        expected = {'gain': {'value': '1.300', 'source': 'SRC-1'}}
        for text in ('not json', '{"gain":1,"gain":2}', '{"gain":NaN}',
                     '{"gain":{"value":"1.300","source":"SRC-2"}}',
                     '{"gain":{"value":1.3,"source":"SRC-1"}}'):
            self.assertFalse(run.judge(text, expected)['success'])
        self.assertTrue(run.judge(run.encoded(expected), expected)['success'])

    def test_malformed_idle_metadata_rejected(self):
        for value in ({}, {'models': {}}, {'models': ''}, {'models': [None]},
                      {'models': [{'name': 'x', 'digest': None}]}):
            with self.assertRaises(RuntimeError):
                run.model_list(value)
        self.assertEqual(run.model_list({'models': []}), [])

    def test_invalid_embeddings_rejected(self):
        for left in ([0.]*768, [float('nan')]*768, [1.]*767, [True]*768):
            with self.assertRaises(RuntimeError):
                run.cosine(left, [1.]*768)
        self.assertAlmostEqual(run.cosine([1.]*768, [1.]*768), 1.)

    def test_schema_contains_no_gold_values_or_source_ids(self):
        schema = run.encoded(run.answer_schema(['gain', 'offset'])).decode()
        self.assertNotIn('SRC-', schema)
        self.assertNotIn('const', schema)
        self.assertNotIn('enum', schema)

    def test_receipts_do_not_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'receipt'
            run.save(path, {'original': True})
            with self.assertRaises(FileExistsError):
                run.save(path, {'original': False})
            self.assertTrue(run.loads(path.read_bytes())['original'])

    def test_hardware_stop_does_not_change_configuration(self):
        class Result:
            stdout = 'GPU-fake, 12000, 75\n'
        with patch.object(run.subprocess, 'run', return_value=Result()):
            with self.assertRaises(RuntimeError):
                run.hardware_snapshot()


if __name__ == '__main__':
    unittest.main()
