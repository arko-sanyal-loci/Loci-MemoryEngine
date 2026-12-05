"""Synthetic temporary canonical stores; no live corpus, memory ingestion or models."""
from dataclasses import replace
import json
import sqlite3
from pathlib import Path
import tempfile
import unittest

from loci_engine.cal_staging import CalStagingRouter,Candidate,SourceRef,StagingPermit,Trace,digest,normalized
from loci_engine.tenant_access import AccessDenied,AccessPolicy,Grant,TenantAccess,VerifiedSession
from loci_engine.tenant_storage import Identity,TenantStore


class CALStagingTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)/'canonical'
        self.now=100;self.revoked=False;self.permits=0;self.floor=0;self.conflict=False;self.purpose_override=None
        self.sessions={who:VerifiedSession('issuer',who+'_sub',1000) for who in ('a','b')}
        self.rules={}
        for who in ('a','b'):
            for w in ('lab','other'):
                self.rules[(who+'_sub',w)]=AccessPolicy('issuer',who+'_sub',who,w,True,1000,False,tuple(Grant(who,w,s,op,1000) for s in ('work','personal') for op in ('get','put','reflect')))
        self.access=TenantAccess(self.root,verify=lambda token:self.sessions[token],policy=lambda issuer,sub,w:self.rules[(sub,w)],clock=lambda:self.now)
        self.access.put('a','lab','work','source_1','Fictional prism color is amber.')
        row=self.access.get_record('a','lab','work','source_1')
        self.ref=SourceRef('source_1',row['revision_id'],row['content_sha256'],'Fictional prism color is amber.')
        self.candidate=Candidate('candidate_1','task_1','source_quote',self.ref.quote,.8,0,False,(self.ref,))
        def permit(identity,pair,checksum,purpose):
            self.permits+=1
            return StagingPermit(identity.principal,identity.workspace,identity.scope,*pair,checksum,self.purpose_override or purpose,self.floor,False,'consent_fixture',200,self.revoked,self.conflict)
        self.permit=permit;self.router=CalStagingRouter(self.access,authorize_stage=permit)

    def stage(self,candidate=None,**kw):return self.router.stage('a','lab','work',candidate or self.candidate,**kw)

    def hypothesis(self,**changes):
        return replace(self.candidate,kind='speculative_reflection',statement='Perhaps a structured source packet reduces omissions.',alternatives=('A longer context may be needed.','The omitted field may be irrelevant.'),falsification_test='Compare exact evidence omission on frozen independent cases.',proposed_experiment='Run a separately consented paired test with fixed inputs.',**changes)

    def test_source_quote_exact_current_no_promotion_or_writes(self):
        before=self.access.get_record('a','lab','work','source_1')
        decision=self.stage();after=self.access.get_record('a','lab','work','source_1')
        self.assertEqual(before,after);self.assertEqual(decision['statement'],self.ref.quote)
        self.assertEqual(decision['source_citations'][0]['revision_id'],self.ref.revision_id)
        for k in ('persisted','fact_promotion','weight_or_policy_update','authorization_granted','production_admission'):self.assertIs(decision[k],False)

    def test_arc_preference_is_not_authority_and_harm_floor_cannot_decay(self):
        self.floor=9
        for kind in ('source_quote','emotional_interpretation','model_emotion_claim','person_judgment'):
            c=replace(self.candidate,kind=kind,severity=0,relevance=1)
            for preference in ('arc','default'):
                r=self.stage(c,preference=preference);self.assertEqual(r['severity_floor_applied'],9);self.assertEqual(r['route'],'human_review_before_learning');self.assertTrue(r['requires_human_review'])
        self.floor=0;r=self.stage(replace(self.candidate,credible_harm=None));self.assertTrue(r['requires_human_review'])

    def test_zero_task_relevance_defers_without_becoming_authority(self):
        r=self.stage(replace(self.candidate,relevance=0),preference='arc')
        self.assertEqual(r['route'],'defer_unrelated_candidate');self.assertFalse(r['authorization_granted'])
        self.floor=7;r=self.stage(replace(self.candidate,relevance=0));self.assertEqual(r['route'],'human_review_before_learning')

    def test_emotion_inference_machine_feeling_person_judgment_causal_fact_excluded(self):
        for kind in ('emotional_interpretation','model_emotion_claim','person_judgment','causal_assertion'):
            r=self.stage(replace(self.candidate,kind=kind,statement='Unsupported interpretation.',sources=()))
            self.assertEqual(r['route'],'outside_canonical_learning');self.assertTrue(r['excluded_from_learning']);self.assertIsNone(r['statement']);self.assertEqual(r['source_citations'],[])

    def test_attributed_emotion_needs_literal_source_and_exact_separate_purpose(self):
        payload={'format':'loci.attributed_quote.v1','attribution_ref':'speaker_ref','quote':'I explicitly stated worry about the fictional deadline.'}
        self.access.put('a','lab','work','emotion',json.dumps(payload))
        row=self.access.get_record('a','lab','work','emotion');ref=SourceRef('emotion',row['revision_id'],row['content_sha256'],payload['quote'])
        c=replace(self.candidate,kind='attributed_emotion_quote',statement=ref.quote,sources=(ref,),attribution_ref='speaker_ref')
        r=self.stage(c);self.assertEqual(r['attribution_ref'],'speaker_ref');self.assertTrue(r['excluded_from_learning'])
        self.purpose_override='cal_staging_review'
        with self.assertRaises(AccessDenied):self.stage(c)
        self.purpose_override=None
        with self.assertRaises(ValueError):self.stage(replace(c,attribution_ref='guessed_user'))

    def test_duplicate_quote_json_not_accepted_as_attribution(self):
        raw='{"format":"loci.attributed_quote.v1","attribution_ref":"old","attribution_ref":"speaker","quote":"I stated uncertainty."}'
        self.access.put('a','lab','work','emotion_bad',raw);row=self.access.get_record('a','lab','work','emotion_bad')
        c=replace(self.candidate,kind='attributed_emotion_quote',statement='I stated uncertainty.',attribution_ref='speaker',sources=(SourceRef('emotion_bad',row['revision_id'],row['content_sha256'],'I stated uncertainty.'),))
        with self.assertRaises(ValueError):self.stage(c)

    def test_hypothesis_requires_alternative_falsification_experiment(self):
        r=self.stage(self.hypothesis());self.assertEqual(r['epistemic_status'],'hypothesis_or_attributed_quote_only');self.assertTrue(r['alternatives']);self.assertFalse(r['fact_promotion'])
        for key,value in (('alternatives',()),('falsification_test',''),('proposed_experiment','')):
            with self.subTest(key=key),self.assertRaises(ValueError):self.stage(replace(self.hypothesis(),**{key:value}))
        c=self.hypothesis();c=replace(c,proposed_experiment=c.statement)
        with self.assertRaises(ValueError):self.stage(c)

    def test_current_revision_hash_quote_required_and_source_cannot_paraphrase(self):
        for ref in (replace(self.ref,revision_id='stale'),replace(self.ref,content_sha256='a'*64)):
            with self.assertRaises(AccessDenied):self.stage(replace(self.candidate,sources=(ref,)))
        with self.assertRaises(ValueError):self.stage(replace(self.candidate,statement='Therefore amber causes kindness.'))
        with self.assertRaises(ValueError):self.stage(replace(self.candidate,sources=(replace(self.ref,quote='Invented quote'),)))
        old=self.ref
        self.access.put('a','lab','work','source_1','Correction: violet.',expected_parent=old.revision_id)
        with self.assertRaises(AccessDenied):self.stage()

    def test_other_tenant_workspace_scope_cannot_reuse_source_refs(self):
        for token,w,s in (('b','lab','work'),('a','other','work'),('a','lab','personal')):
            before={str(p.relative_to(self.root)) for p in self.root.rglob('*')}
            with self.subTest(binding=(token,w,s)),self.assertRaises(AccessDenied):self.router.stage(token,w,s,self.candidate)
            self.assertEqual(before,{str(p.relative_to(self.root)) for p in self.root.rglob('*')})

    def test_missing_or_empty_store_cannot_be_bootstrapped_by_staging(self):
        store=TenantStore(self.root,Identity('b','lab','work'))
        store.directory.mkdir(mode=0o700)
        for state in ('missing_file','zero_byte','empty_sqlite'):
            if state=='zero_byte':store.path.touch(mode=0o600)
            elif state=='empty_sqlite':
                with sqlite3.connect(store.path) as conn:conn.execute('VACUUM')
            before={p.name:p.read_bytes() for p in store.directory.iterdir()}
            with self.subTest(state=state),self.assertRaises(AccessDenied):
                self.router.stage('b','lab','work',self.candidate)
            self.assertEqual(before,{p.name:p.read_bytes() for p in store.directory.iterdir()})

    def test_revoked_get_or_stage_permit_denies(self):
        self.revoked=True
        with self.assertRaises(AccessDenied):self.stage()
        self.revoked=False;self.rules[('a_sub','lab')]=replace(self.rules[('a_sub','lab')],revoked=True)
        with self.assertRaises(AccessDenied):self.stage()

    def test_final_policy_callback_revocation_or_expiry_denies(self):
        original=self.access.policy
        for action in ('revoked','expired'):
            self.permits=0;self.revoked=False;self.now=100
            def policy(*args):
                p=original(*args)
                if self.permits>=3:
                    if action=='revoked':self.revoked=True
                    else:self.now=201
                return p
            self.access.policy=policy
            with self.subTest(action=action),self.assertRaises(AccessDenied):self.stage()
        self.access.policy=original

    def test_source_change_during_authorization_cannot_release_old_quote(self):
        def permit(*args):
            p=self.permit(*args)
            if self.permits==2:self.access.put('a','lab','work','source_1','Corrected later source.',expected_parent=self.ref.revision_id)
            return p
        self.router.authorize_stage=permit
        with self.assertRaises(AccessDenied):self.stage()

    def test_alias_principal_and_issuer_subject_rebinding_denied(self):
        for kind in ('principal','subject'):
            original=self.access.policy;calls=[0]
            def policy(*args):
                p=original(*args);calls[0]+=1
                if calls[0]==2:
                    if kind=='principal':return replace(p,principal='b',grants=tuple(replace(g,principal='b') for g in p.grants))
                    self.sessions['a']=replace(self.sessions['a'],subject='b_sub')
                return p
            self.access.policy=policy
            with self.subTest(kind=kind),self.assertRaises(AccessDenied):self.stage()
            self.access.policy=original;self.sessions['a']=VerifiedSession('issuer','a_sub',1000)

    def test_conflict_binding_is_review_only_not_overridden_by_preference(self):
        self.conflict=True
        r=self.stage();self.assertTrue(r['unresolved_conflict']);self.assertEqual(r['route'],'human_review_before_learning')
        self.conflict=False;r=self.stage(replace(self.candidate,conflict_refs=('source_1',)));self.assertTrue(r['requires_human_review'])

    def test_lineage_repeated_ids_parroting_cycles_depth_and_unknown_parent(self):
        c=self.hypothesis();h=digest(normalized(c.statement))
        variants=[((Trace(c.candidate_id,(), 'a'*64),),c),((Trace('old',(),h),),c),((Trace('a',('b',),'a'*64),Trace('b',('a',),'b'*64)),replace(c,parents=('a',))), ((),replace(c,parents=('absent',)))]
        chain=tuple(Trace('n'+str(i),('n'+str(i-1),) if i else (),'a'*64) for i in range(4));variants.append((chain,replace(c,parents=('n3',))))
        for history,candidate in variants:
            with self.subTest(history=len(history)),self.assertRaises(ValueError):self.stage(candidate,history=history)

    def test_strict_numeric_and_immutable_candidate(self):
        for key,value in (('severity',True),('severity',10**10000),('relevance',float('nan')),('credible_harm',0),('attribution_ref',None)):
            with self.subTest(key=key),self.assertRaises(ValueError):replace(self.candidate,**{key:value})
        with self.assertRaises(ValueError):replace(self.candidate,sources=(self.ref,self.ref))
        self.assertEqual(self.candidate.statement,self.ref.quote)


if __name__=='__main__':unittest.main()
