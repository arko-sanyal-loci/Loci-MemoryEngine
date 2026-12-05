import importlib.util
from pathlib import Path
import sys
import unittest

spec=importlib.util.spec_from_file_location('fear_regression',Path(__file__).parents[1]/'research/fear_and_absence/fear_and_absence_harness.py')
m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)

class FearAbsenceRegressions(unittest.TestCase):
    def test_invalid_confidence_and_source(self):
        v=m.LabelValidityConstraint()
        for value in (-1,1.1,float('nan'),float('inf'),True,'0.5'):
            with self.assertRaises(ValueError):v.validate(value,m.EvidenceSource.FIRSTHAND)
        with self.assertRaises(ValueError):v.validate(.5,'firsthand')
        self.assertFalse(v.validate(.5).is_valid)
    def test_detect_always_attaches_lvc(self):
        e=m.DetectorEngine(use_embeddings=False)
        for utterances in ([],[m.Utterance('user','A synthetic statement.',t=0)]):
            result=e.detect('user',utterances,0)
            self.assertIsNotNone(result.lvc_result)
            self.assertEqual(result.lvc_result.evidence_source,m.EvidenceSource.UNKNOWN)
            self.assertFalse(result.lvc_result.is_valid)
        result=e.detect('user',[m.Utterance('user','A synthetic statement.')],0,evidence_source=m.EvidenceSource.HEARSAY,absolute_label_attempted=True)
        self.assertTrue(result.lvc_result.recursive_loop_detected)
        self.assertLessEqual(result.confidence,.35)
    def test_invalid_utterance_metric(self):
        e=m.DetectorEngine(use_embeddings=False)
        with self.assertRaises(ValueError):e.detect('user',[m.Utterance('user','x',entropy_score=float('nan'))],0)
    def test_filtered_sessions_preserve_labels(self):
        class Fake:
            def detect(self,*args,**kwargs):return m.DetectionResult('user',10,inferred_type='balanced')
        r=m.run_blind_validation(Fake(),[{'id':'empty','utterances':[],'true_label':'defector'},{'id':'kept','utterances':[m.Utterance('user','Synthetic')],'true_label':'balanced'}],verbose=False)
        self.assertEqual(r['accuracy'],1)
        self.assertEqual(r['predictions'][0]['true_label'],'balanced')
