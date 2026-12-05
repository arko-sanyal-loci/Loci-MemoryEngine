"""Mocked producer admission: no model, network, GPU or private data activity."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

HERE=Path(__file__).parents[1]/'research/stream_schema_provider/20261205'


class StreamSchemaProducerTests(unittest.TestCase):
    def setUp(self):
        spec=importlib.util.spec_from_file_location('schema_producer',HERE/'producer.py')
        self.module=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.module)
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)/'evidence';root.mkdir()
        for name in ('protocol.json','request.json'):shutil.copyfile(HERE/name,root/name)
        self.module.ROOT=root;self.module.RESULT=root/'provider-receipt.json'
        self.protocol=json.loads((root/'protocol.json').read_text());self.calls=[]
        self.resident=False;self.fail_generate=False;self.pin_ok=True
        self.addCleanup(os.umask,os.umask(0o077))

    def api(self,path,payload=None,timeout=8):
        self.calls.append(path)
        if path=='tags':return {'models':[{'name':'loci-coder:7b','digest':self.protocol['pinned_model_digest'] if self.pin_ok else 'bad'}]}
        if path=='ps':return {'models':[{'name':'another_job'}] if self.resident else []}
        if path=='generate':
            if self.fail_generate:raise TimeoutError('response unavailable')
            return {'response':json.dumps({'answers':{}}),'eval_count':8,'done_reason':'stop'}
        raise AssertionError(path)

    def run_probe(self,metrics='15000,40,0'):
        with patch.object(self.module,'api',self.api),patch.object(self.module.subprocess,'check_output',return_value=metrics):return self.module.main()

    def test_resident_or_low_headroom_causes_zero_generation_requests(self):
        self.resident=True;r=self.run_probe('8000,40,0')
        self.assertEqual(r['requests_started'],0);self.assertEqual(r['status'],'blocked_before_dispatch')
        self.assertIn('resident_models_present',r['reasons']);self.assertIn('insufficient_reserved_headroom',r['reasons']);self.assertNotIn('generate',self.calls)

    def test_pinned_idle_lane_dispatches_once_but_does_not_certify_output(self):
        r=self.run_probe();self.assertEqual(self.calls.count('generate'),1)
        self.assertEqual(r['status'],'response_received_unvalidated');self.assertEqual(r['requests_started'],1)
        self.assertEqual(json.loads(self.module.RESULT.read_text())['requests_started'],1)
        with self.assertRaises(FileExistsError):self.run_probe()
        self.assertEqual(self.calls.count('generate'),1)

    def test_interrupted_post_is_unknown_and_cannot_silently_replay(self):
        self.fail_generate=True;r=self.run_probe();self.assertEqual(r['status'],'outcome_unknown')
        self.assertEqual(r['requests_started'],1)
        with self.assertRaises(FileExistsError):self.run_probe()
        self.assertEqual(self.calls.count('generate'),1)

    def test_model_mismatch_stops_before_dispatch(self):
        self.pin_ok=False;r=self.run_probe();self.assertEqual(r['status'],'stopped_before_dispatch')
        self.assertEqual(r['requests_started'],0);self.assertNotIn('generate',self.calls)
