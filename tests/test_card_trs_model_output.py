import importlib.util
from pathlib import Path
import unittest

PATH=Path(__file__).resolve().parents[1]/'research/card_trs/20261205/validate_model_output.py'
SPEC=importlib.util.spec_from_file_location('card_output',PATH)
M=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(M)

class OutputChecks(unittest.TestCase):
    def check(self,raw,refs=None):
        return M.validate_response(raw,entity='prism',fields=['color'],references=refs or [{'id':'a','entity':'prism','attribute':'color','value':'violet'}])

    def test_supported_answer_and_consistent_abstention(self):
        self.assertTrue(self.check('{"answer":{"color":"violet"},"citations":["a"],"abstain":false}')['admit_answer'])
        v=self.check('{"answer":null,"citations":[],"abstain":true}')
        self.assertTrue(v['valid']);self.assertFalse(v['admit_answer']);self.assertFalse(v['execution_authority'])

    def test_actual_green_plus_abstain_failure_is_rejected(self):
        v=self.check('{"answer":{"color":"green"},"citations":[],"abstain":true}')
        self.assertFalse(v['valid']);self.assertFalse(v['admit_answer']);self.assertEqual(v['reason'],'inconsistent_abstention')

    def test_fabricated_or_duplicate_citations_and_unsupported_value(self):
        for raw in ('{"answer":{"color":"violet"},"citations":["invented"],"abstain":false}',
                    '{"answer":{"color":"green"},"citations":["a"],"abstain":false}',
                    '{"answer":{"color":"violet"},"citations":["a","a"],"abstain":false}'):
            with self.subTest(raw=raw):self.assertFalse(self.check(raw)['valid'])

    def test_ambiguity_cannot_be_resolved_by_model_assertion(self):
        refs=[{'id':'a','entity':'prism','attribute':'color','value':'violet'},
              {'id':'b','entity':'prism','attribute':'color','value':'amber'}]
        self.assertEqual(self.check('{"answer":{"color":"violet"},"citations":["a"],"abstain":false}',refs)['reason'],'conflicting_selected_evidence')

    def test_duplicate_json_or_type_confusion_denied(self):
        for raw in ('{"answer":null,"answer":{},"citations":[],"abstain":true}',
                    '{"answer":null,"citations":[],"abstain":"true"}','not json'):
            with self.subTest(raw=raw):self.assertFalse(self.check(raw)['valid'])

if __name__=='__main__':unittest.main()
