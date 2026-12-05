"""Unmounted sidecar -> actual proxy handler; backend transport is always mocked."""
from dataclasses import replace
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import httpx
from loci_proxy import staged_compression_adapter as A
from test_staged_compression import packet

ROOT=Path(__file__).resolve().parents[1]


class StagedProxyAdapterTests(unittest.TestCase):
    def setUp(self):
        self.phases=[];self.revoked=False;self.calls=[]
        self.body={'model':'fixture-ollama','messages':[{'role':'system','content':'Preserve exact instructions.'},{'role':'user','content':'Read fixture facts.'}],'stream':False,'max_tokens':64}
        self.packet=packet()
        self.adapter=A.ResearchCompressionAdapter(enabled=True,binder=self.binder,clock=lambda:100)

    def binder(self,phase,digest):
        self.phases.append(phase)
        if self.revoked:return None
        return A.Admission('fictional_a','lab','work','issuer','subject','consent_r1',digest,200)

    def test_default_disabled_and_no_client_configuration(self):
        adapter=A.ResearchCompressionAdapter();prepared=adapter.prepare(self.body)
        sent=[];result=adapter.dispatch(prepared,lambda body:sent.append(body) or {'answer':'unchanged'})
        self.assertEqual(sent,[self.body]);self.assertEqual(result,{'answer':'unchanged'});self.assertEqual(self.phases,[])
        for bad in (dict(self.body,operator_packet={}),dict(self.body,stream=True),{'model':'fixture','prompt':'legacy'},{'model':'fixture','input':'embedding'}):
            with self.subTest(keys=list(bad)),self.assertRaises(ValueError):self.adapter.prepare(bad,operator_packet=self.packet)
        self.assertEqual(self.phases,[])

    def test_immutable_operator_snapshot_survives_prepare_callback_mutation(self):
        original_text=self.packet['facts'][0].text
        def binder(phase,digest):
            if phase=='prepare':
                self.packet['protected']['system_instructions']=['malicious late replacement']
                self.packet['checkpoint']['goal_id']='late_goal'
                self.packet['facts']=(replace(self.packet['facts'][0],text='late replacement'),)+self.packet['facts'][1:]
            return self.binder(phase,digest)
        adapter=A.ResearchCompressionAdapter(enabled=True,binder=binder,clock=lambda:100)
        prepared=adapter.prepare(self.body,operator_packet=self.packet)
        forwarded=json.loads(prepared.body_json)
        self.assertEqual(forwarded['messages'][:2],self.body['messages'])
        source=forwarded['messages'][-1]['content'];self.assertNotIn('malicious late replacement',source);self.assertNotIn('late_goal',source);self.assertIn(original_text,source)

    def test_forged_replaced_cross_instance_and_replay_denied_before_send(self):
        prepared=self.adapter.prepare(self.body,operator_packet=self.packet)
        forged=replace(prepared,body_json=json.dumps(dict(self.body,messages=[])))
        with self.assertRaises(PermissionError):self.adapter.dispatch(forged,lambda _:self.calls.append('forged'))
        foreign=A.ResearchCompressionAdapter(enabled=True,binder=self.binder,clock=lambda:100)
        with self.assertRaises(PermissionError):foreign.dispatch(prepared,lambda _:self.calls.append('foreign'))
        self.adapter.dispatch(prepared,lambda _:self.calls.append('real') or {'answer':'ok'})
        with self.assertRaises(PermissionError):self.adapter.dispatch(prepared,lambda _:self.calls.append('replayed'))
        self.assertEqual(self.calls,['real'])

    def test_mode_change_after_private_prepare_denies_before_send(self):
        p=self.adapter.prepare(self.body,operator_packet=self.packet);self.adapter.enabled=False
        with self.assertRaises(PermissionError):self.adapter.dispatch(p,lambda _:self.fail('must not dispatch private packet'))
        adapter=A.ResearchCompressionAdapter();p=adapter.prepare(self.body);adapter.enabled=True;adapter.binder=self.binder
        with self.assertRaises(PermissionError):adapter.dispatch(p,lambda _:self.fail('disabled preparation not admitted'))

    def test_binder_revocation_prepare_dispatch_release_and_subject_remap(self):
        for stage in ('prepare','dispatch','release'):
            def binder(phase,digest):
                return None if phase==stage else self.binder(phase,digest)
            adapter=A.ResearchCompressionAdapter(enabled=True,binder=binder,clock=lambda:100);sent=[]
            with self.subTest(stage=stage),self.assertRaises(PermissionError):
                prepared=adapter.prepare(self.body,operator_packet=self.packet);adapter.dispatch(prepared,lambda _:sent.append(True) or {'answer':'ok'})
            self.assertEqual(len(sent),1 if stage=='release' else 0)
        def remap(phase,digest):return replace(self.binder(phase,digest),subject='other') if phase=='dispatch' else self.binder(phase,digest)
        adapter=A.ResearchCompressionAdapter(enabled=True,binder=remap,clock=lambda:100);p=adapter.prepare(self.body,operator_packet=self.packet)
        with self.assertRaises(PermissionError):adapter.dispatch(p,lambda _:self.fail('must not send'))

    def test_dispatch_exception_is_unknown_and_single_use(self):
        p=self.adapter.prepare(self.body,operator_packet=self.packet)
        def send(_):raise TimeoutError('synthetic ambiguous transport completion')
        with self.assertRaises(A.DispatchOutcomeUnknown):self.adapter.dispatch(p,send)
        with self.assertRaises(PermissionError):self.adapter.dispatch(p,lambda _:self.fail('no blind retry'))

    def test_plain_output_tool_arguments_and_metadata_unchanged(self):
        p=self.adapter.prepare(self.body,operator_packet=self.packet)
        response={'choices':[{'message':{'content':'Uncertain prose with citation [s:r1].','tool_calls':[{'id':'call1','function':{'arguments':'{  "x": 1 }'}}]},'finish_reason':'tool_calls'}],'usage':{'completion_tokens':4},'refusal':False,'uncertainty':['unconfirmed']}
        import copy
        before=copy.deepcopy(response)
        self.assertEqual(self.adapter.dispatch(p,lambda _:response),before)
        self.assertEqual(response,before)

    def test_release_check_after_output_transform(self):
        p=self.adapter.prepare(self.body,operator_packet=self.packet);original=A.compact_output
        def transform(value):self.revoked=True;return original(value)
        with patch.object(A,'compact_output',side_effect=transform),self.assertRaises(PermissionError):
            self.adapter.dispatch(p,lambda _: {'choices':[{'message':{'content':'{ "answer": "ok" }'}}]})

    def test_bounded_outstanding_preparations(self):
        for _ in range(32):self.adapter.prepare(self.body,operator_packet=self.packet)
        with self.assertRaises(ValueError):self.adapter.prepare(self.body,operator_packet=self.packet)
        self.assertEqual(len(self.adapter._issued),32)

    def test_actual_proxy_auth_and_nonstream_ollama_ipex_composition(self):
        # Disable dotenv and point configuration to absent fixture path: no real secrets read.
        with tempfile.TemporaryDirectory() as folder,patch('dotenv.load_dotenv',return_value=False),patch.dict(os.environ,{'LOCI_PROXY_CONFIG':str(Path(folder)/'absent.yaml'),'LOCI_API_KEY':'synthetic-proxy-key'},clear=False):
            spec=importlib.util.spec_from_file_location('staged_fixture_proxy',ROOT/'loci_proxy/proxy.py');proxy=importlib.util.module_from_spec(spec);spec.loader.exec_module(proxy)
        proxy.MODEL_ROUTES={'fixture-ollama':'ollama','fixture-ipex':'ipex'}
        inner={'answer':'code_1','citations':[{'source_id':'source_1','revision':'r1'}],'refusal':False,'uncertainty':['fixture only'],'unknown_field':{'preserved':True}}
        content=json.dumps(inner,indent=2);backend_calls=[]
        class Backend:
            def __init__(self,**_):pass
            async def __aenter__(self):return self
            async def __aexit__(self,*_):pass
            async def post(self,url,*,json):
                backend_calls.append((url,json))
                if url.endswith('/api/chat'):payload={'message':{'content':content},'done':True}
                else:payload={'choices':[{'message':{'role':'assistant','content':content,'tool_calls':[]},'finish_reason':'stop'}],'usage':{'completion_tokens':30},'uncertainty':'upstream metadata retained'}
                return httpx.Response(200,json=payload,request=httpx.Request('POST',url))
        with patch.object(proxy.httpx,'AsyncClient',Backend),TestClient(proxy.app) as client:
            missing=client.post('/v1/chat/completions',json=self.body);self.assertEqual(missing.status_code,401);self.assertEqual(backend_calls,[])
            for model in ('fixture-ollama','fixture-ipex'):
                adapter=A.ResearchCompressionAdapter(enabled=True,binder=self.binder,clock=lambda:100)
                body=dict(self.body,model=model);prepared=adapter.prepare(body,operator_packet=self.packet);raw=[]
                def send(forwarded):
                    response=client.post('/v1/chat/completions',json=forwarded,headers={'Authorization':'Bearer synthetic-proxy-key'});self.assertEqual(response.status_code,200);raw.append(response.json());return raw[-1]
                result=adapter.dispatch(prepared,send)
                self.assertEqual(json.loads(result['choices'][0]['message']['content']),inner)
                self.assertLess(len(result['choices'][0]['message']['content'].encode()),len(content.encode()))
                expected=raw[0];expected['choices'][0]['message']['content']=result['choices'][0]['message']['content'];self.assertEqual(result,expected)
                self.assertEqual(backend_calls[-1][1]['messages'][:2],self.body['messages'])
            self.assertEqual(len(backend_calls),2)
            # Enabled streaming / legacy rejected before actual HTTP handler/backend.
            for body in (dict(self.body,stream=True),{'model':'fixture-ollama','prompt':'legacy'}):
                with self.assertRaises(ValueError):self.adapter.prepare(body,operator_packet=self.packet)
            self.assertEqual(len(backend_calls),2)
        self.assertEqual(self.phases[-3:],['prepare','dispatch','release'])


if __name__=='__main__':unittest.main()
