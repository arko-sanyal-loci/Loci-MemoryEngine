"""Read-only tool composition over synthetic temporary canonical records only."""
from dataclasses import replace
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from loci_engine import scoped_mcp_tool as M
from loci_engine.scoped_fact_recall import ScopedFactRecall,fact_record_id,fact_value
from loci_engine.tenant_access import AccessDenied,AccessPolicy,Grant,TenantAccess,VerifiedSession


class ScopedMCPToolTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)/'stores';self.now=100
        self.session=VerifiedSession('issuer','subject_a',200);self.revoked=False;self.permit_changes={};self.calls=[]
        self.rule=AccessPolicy('issuer','subject_a','a','lab',True,200,False,tuple(Grant('a','lab',s,o,200) for s in ('work','personal') for o in ('get','put')))
        self.access=TenantAccess(self.root,verify=lambda token:self.session,policy=lambda *args:self.rule,clock=lambda:self.now)
        for attr,value in (('color','amber'),('shape','hexagon')):self.put(attr,value)
        self.tool=self.make()

    def put(self,attr,value,*,state='asserted',parent=None,scope='work'):
        return self.access.put('private-token','lab',scope,fact_record_id('entity',attr),fact_value('entity',attr,state=state,text=value),expected_parent=parent)

    def permit(self,identity,pair,request,purpose):
        self.calls.append((identity,pair,request,purpose))
        p=M.PurposeReadPermit(identity.principal,identity.workspace,identity.scope,*pair,request,purpose,'consent_fixture',300,self.revoked)
        return replace(p,**self.permit_changes)

    def make(self,**kwargs):
        return M.ScopedFactTool(self.access,workspace='lab',scope='work',count_tokens=kwargs.pop('count_tokens',lambda value:len(value.encode())),tokenizer_ref='synthetic_byte_counter_fixture',max_tokens=kwargs.pop('max_tokens',65536),authorize_read=kwargs.pop('authorize_read',self.permit),**kwargs)

    def call(self,attributes=None,tool=None):return (tool or self.tool).call({'entity_id':'entity','attributes':attributes or ['color','shape']},credential='private-token')

    def test_complete_current_citations_no_write_and_no_token_in_result(self):
        before={a:self.access.get_record('private-token','lab','work',fact_record_id('entity',a)) for a in ('color','shape')}
        r=self.call();p=r['structuredContent'];self.assertTrue(p['complete']);self.assertEqual(len(p['citations']),2)
        self.assertTrue(p['evidence_is_untrusted_data']);self.assertFalse(p['authorization_granted']);self.assertFalse(p['truth_attested'])
        self.assertNotIn('private-token',M.canonical(r));self.assertNotIn('amber',r['content'][0]['text'])
        after={a:self.access.get_record('private-token','lab','work',fact_record_id('entity',a)) for a in ('color','shape')};self.assertEqual(before,after)

    def test_read_replay_needs_fresh_purpose_and_get_no_cached_authority(self):
        self.call();count=len(self.calls);self.call();self.assertGreater(len(self.calls),count)
        self.revoked=True
        with self.assertRaises(AccessDenied):self.call()

    def test_current_correction_and_missing_conflict_withdrawn_no_partial(self):
        row=self.access.get_record('private-token','lab','work',fact_record_id('entity','color'))
        rev=self.put('color','violet',parent=row['revision_id']);p=self.call()['structuredContent'];self.assertIn('violet',p['context_text']);self.assertEqual(p['citations'][0]['revision_id'],rev)
        for state in ('conflicted','withdrawn'):
            row=self.access.get_record('private-token','lab','work',fact_record_id('entity','color'));self.put('color',None,state=state,parent=row['revision_id'])
            p=self.call()['structuredContent'];self.assertFalse(p['complete']);self.assertEqual(p['context_text'],'');self.assertEqual(p['citations'],())
        p=self.call(['color','absent'])['structuredContent'];self.assertFalse(p['complete']);self.assertEqual(p['citations'],())

    def test_budget_whole_bundle_and_invalid_counter(self):
        p=self.call(tool=self.make(max_tokens=1))['structuredContent'];self.assertFalse(p['complete']);self.assertEqual(p['context_text'],'');self.assertTrue(p['allocation_exceeded'])
        for counter in (lambda _:True,lambda _:-1,lambda _:float('nan')):
            with self.subTest(counter=counter),self.assertRaises(AccessDenied):self.call(tool=self.make(count_tokens=counter))
        for budget in (True,0,65537,1.5):
            with self.assertRaises(ValueError):self.make(max_tokens=budget)

    def test_whole_result_byte_cap_is_separate_from_context_token_allocation(self):
        attributes=['escape_'+str(i) for i in range(8)]
        for attribute in attributes:self.put(attribute,'\\'*8192)
        original=M.canonical;sizes=[]
        def canonical(value):
            raw=original(value)
            if type(value) is dict and 'structuredContent' in value:
                sizes.append((len(value['structuredContent']['context_text'].encode()),len(raw.encode())))
            return raw
        with patch.object(M,'canonical',canonical),self.assertRaises(AccessDenied):self.call(attributes,tool=self.make(count_tokens=lambda _:1))
        self.assertEqual(len(sizes),1)
        self.assertLess(sizes[0][0],196608)
        self.assertGreater(sizes[0][1],262144)

    def test_strict_argument_keys_types_labels_duplicate_and_max_items(self):
        class DictSubclass(dict):pass
        bad=[{},DictSubclass(entity_id='entity',attributes=['color']),{'entity_id':'entity','attributes':('color',)}, {'entity_id':True,'attributes':['color']},{'entity_id':'entity\n','attributes':['color']},{'entity_id':'entity','attributes':['color','color']},{'entity_id':'entity','attributes':['x']*17},{'entity_id':'entity','attributes':['\x00']},{'entity_id':'entity','attributes':['x'*257]}]
        for key in ('principal','workspace','scope','approval','max_tokens','credential'):bad.append({'entity_id':'entity','attributes':['color'],key:'caller-choice'})
        for arguments in bad:
            with self.subTest(arguments_type=type(arguments).__name__),self.assertRaises(ValueError):self.tool.call(arguments,credential='private-token')
        self.assertEqual(self.calls,[])

    def test_secret_provider_error_not_exposed_in_exception_metadata(self):
        def denied(*_):raise RuntimeError('private-token')
        self.access.verify=denied
        with self.assertRaises(AccessDenied) as caught:self.call()
        self.assertNotIn('private-token',str(caught.exception))
        self.assertTrue(caught.exception.__suppress_context__)

    def test_descriptor_is_fresh_and_annotations_not_an_auth_bypass(self):
        d=self.tool.descriptor();d['inputSchema']['properties']['attributes']['maxItems']=999;d['annotations']['readOnlyHint']=False
        self.assertEqual(self.tool.descriptor()['inputSchema']['properties']['attributes']['maxItems'],16)
        self.revoked=True
        with self.assertRaises(AccessDenied):self.call()

    def test_argument_and_config_mutations_inside_callback_do_not_redirect(self):
        arguments={'entity_id':'entity','attributes':['color']}
        def count(value):
            arguments['entity_id']='foreign';arguments['attributes'].append('absent')
            self.tool._config=replace(self.tool._config,workspace='other',scope='personal',max_tokens=1)
            return len(value.encode())
        self.tool=self.make(count_tokens=count)
        p=self.tool.call(arguments,credential='private-token')['structuredContent'];self.assertTrue(p['complete']);self.assertIn('amber',p['context_text']);self.assertNotIn('absent',p['context_text'])

    def test_wrong_purpose_identity_scope_request_revoked_and_bool_permit(self):
        for change in ({'principal':'b'},{'subject':'other'},{'workspace':'other'},{'scope':'personal'},{'purpose':'other'},{'request_sha256':'a'*64},{'revoked':0},{'expires_at':True},{'expires_at':99}):
            self.permit_changes=change
            with self.subTest(change=change),self.assertRaises(AccessDenied):self.call()
        self.permit_changes={}
        self.rule=replace(self.rule,grants=tuple(g for g in self.rule.grants if g.scope=='personal'))
        with self.assertRaises(AccessDenied):self.call()

    def test_foreign_tenant_and_fixed_other_scope_cannot_get_original(self):
        original=self.rule;self.session=replace(self.session,subject='subject_b')
        self.rule=replace(original,subject='subject_b',principal='b',grants=tuple(replace(g,principal='b') for g in original.grants))
        before={str(p.relative_to(self.root)) for p in self.root.rglob('*')}
        with self.assertRaises(AccessDenied):self.call()
        self.assertEqual(before,{str(p.relative_to(self.root)) for p in self.root.rglob('*')})
        self.session=replace(self.session,subject='subject_a');self.rule=original
        tool=M.ScopedFactTool(self.access,workspace='lab',scope='personal',count_tokens=lambda _:1,tokenizer_ref='synthetic_counter',max_tokens=100,authorize_read=self.permit)
        with self.assertRaises(AccessDenied):self.call(tool=tool)
        self.assertEqual(before,{str(p.relative_to(self.root)) for p in self.root.rglob('*')})

    def test_revoked_get_by_purpose_callback_denied_before_disclosure(self):
        def permit(*args):
            p=self.permit(*args);self.rule=replace(self.rule,revoked=True);return p
        with self.assertRaises(AccessDenied):self.call(tool=self.make(authorize_read=permit))

    def test_tokenizer_source_correction_and_subject_rebind_denied(self):
        for mode in ('source','subject'):
            old=self.access.get_record('private-token','lab','work',fact_record_id('entity','color'))
            def count(_):
                if mode=='source':self.put('color','corrected',parent=old['revision_id'])
                else:self.session=replace(self.session,subject='other')
                return 1
            with self.subTest(mode=mode),self.assertRaises(AccessDenied):self.call(tool=self.make(count_tokens=count))
            self.session=VerifiedSession('issuer','subject_a',200)

    def test_final_permit_callback_correction_and_revocation_denied(self):
        for mode in ('source','permit'):
            done=[False];changed=[False];original=ScopedFactRecall.read
            def read(*args,**kwargs):
                result=original(*args,**kwargs);done[0]=True;return result
            def permit(*args):
                if done[0] and not changed[0]:
                    changed[0]=True
                    if mode=='source':
                        row=self.access.get_record('private-token','lab','work',fact_record_id('entity','color'));self.put('color','new correction',parent=row['revision_id'])
                    else:self.revoked=True
                return self.permit(*args)
            with self.subTest(mode=mode),patch.object(ScopedFactRecall,'read',read),self.assertRaises(AccessDenied):self.call(tool=self.make(authorize_read=permit))
            self.revoked=False

    def test_principal_aba_return_or_same_principal_subject_change_denied(self):
        provider=self.access.policy;calls=[0]
        def policy(*args):
            p=provider(*args);calls[0]+=1
            if calls[0]==3:return replace(p,principal='b',grants=tuple(replace(g,principal='b') for g in p.grants))
            return p
        self.access.policy=policy
        with self.assertRaises(AccessDenied):self.call()
        self.access.policy=provider
        def permit(*args):
            p=self.permit(*args);self.session=replace(self.session,subject='different');return p
        with self.assertRaises(AccessDenied):self.call(tool=self.make(authorize_read=permit))

    def test_effective_deadline_checked_after_full_result_serialization(self):
        original=M.canonical
        for mode in ('session','member','get'):
            self.now=100;self.session=VerifiedSession('issuer','subject_a',150 if mode=='session' else 500)
            self.rule=replace(self.rule,membership_expires_at=150 if mode=='member' else 500,grants=tuple(replace(g,expires_at=150 if mode=='get' and g.operation=='get' else 500) for g in self.rule.grants))
            def canonical(value):
                result=original(value)
                if type(value) is dict and 'structuredContent' in value:self.now=151
                return result
            with self.subTest(mode=mode),patch.object(M,'canonical',canonical),self.assertRaises(AccessDenied):self.call()

    def test_import_never_loads_legacy_server_or_instantiates_storage_or_creates_db(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(__file__).resolve().parents[1]
            script='''import pathlib,sys
import loci_engine.storage as storage
def deny(*args,**kwargs):raise AssertionError('ambient StorageEngine construction')
storage.StorageEngine.__init__=deny
import loci_engine.scoped_mcp_tool
assert 'loci_engine.mcp_server' not in sys.modules
assert 'coordination_bus.mcp_server' not in sys.modules
assert not list(pathlib.Path(sys.argv[1]).rglob('*'))
'''
            env={'PATH':os.environ.get('PATH','/usr/bin:/bin'),'HOME':folder,'PYTHONPATH':str(root),'PYTHONDONTWRITEBYTECODE':'1','LOCI_DB_PATH':str(Path(folder)/'context.db'),'LOCI_GLASSBOX_PATH':str(Path(folder)/'glassbox.jsonl')}
            p=subprocess.run([sys.executable,'-B','-c',script,folder],cwd=folder,env=env,capture_output=True,text=True,timeout=10)
            self.assertEqual(p.returncode,0,p.stderr)


if __name__=='__main__':unittest.main()
