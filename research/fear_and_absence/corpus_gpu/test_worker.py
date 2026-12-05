import os
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import worker

class WorkerTests(unittest.TestCase):
    def test_exclusions_and_bounds(self):
        rows=[dict(role='user',text='a'*2600,truncated=False,credential_redaction=0),dict(role='user',text='password=syntheticvalue',truncated=False,credential_redaction=0),dict(role='user',text='excluded',source_status='excluded_private_gift_workspace')]
        chunks,counts=worker.chunks(rows,2)
        self.assertEqual(len(chunks),2);self.assertEqual(counts['excluded'],2)
        self.assertTrue(all(len(t)<=1280 for _,_,t in chunks))
    def test_invalid_vectors_json_and_redirect(self):
        for v in ([0.]*768,[float('nan')]*768,[1.]):
            with self.assertRaises(ValueError):worker.validate_vector(v)
        with self.assertRaises(ValueError):worker.strict('{"x":1,"x":2}')
        with self.assertRaises(ValueError):worker.NoRedirect().redirect_request(None,None,None,None,None,None)
    def test_pilot_and_residency_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'input.json'
            source.write_text(json.dumps([dict(source_status='end_of_reader',messages=[dict(role='user',text='Synthetic example',truncated=False,credential_redaction=0)])]))
            harness=Path(os.environ.get('CORPUS_METRIC_HARNESS',str(Path(__file__).resolve().parent/'fixtures/frozen_metric_harness.py')))
            def api(port,path,payload=None,timeout=30):
                if path=='/api/tags':return {'models':[{'name':worker.MODEL,'digest':worker.DIGEST}]}
                if path=='/api/embed':
                    self.assertFalse(payload['truncate']);return {'model':worker.MODEL,'embeddings':[[1.]*768]}
                return {'models':[{'name':worker.MODEL,'digest':worker.DIGEST,'size':10,'size_vram':10}]}
            with patch.object(worker,'api',api):
                self.assertEqual(worker.run(source,root/'run','intel',worker.DIGEST,harness,worker.sha(harness.read_bytes())),1)
            self.assertNotIn('Synthetic example',(root/'run/records.jsonl').read_text())
            with patch.object(worker,'api',lambda *a,**k:{'models':[]}):
                with self.assertRaises(ValueError):worker.run(source,root/'failure','intel',worker.DIGEST,harness,worker.sha(harness.read_bytes()))
            self.assertEqual(json.loads((root/'failure/summary.json').read_text())['completed_gpu_chunks'],0)

    def test_continuation_cursor_no_overlap(self):
        rows=[dict(role='user',text='a'*2600,truncated=False,credential_redaction=0)]
        first,c1=worker.chunks(rows,2)
        second,c2=worker.chunks(rows,2,start_chunk=2)
        self.assertEqual(c1['eligible_chunks'],3)
        self.assertEqual(c2['eligible_chunks'],3)
        self.assertEqual([start for _,start,_ in first],[0,1280])
        self.assertEqual([start for _,start,_ in second],[2560])
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'source';source.write_text('[]')
            with self.assertRaises(ValueError):worker.run(source,Path(tmp)/'out','intel',worker.DIGEST,'unused','unused',start_chunk=1)
            self.assertFalse((Path(tmp)/'out').exists())
