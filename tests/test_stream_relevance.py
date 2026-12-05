"""Fictional scoped extraction, parallel fusion and CAL regression checks."""
import hashlib
import json
import threading
import time
import unittest
from dataclasses import replace

from loci_engine.stream_relevance import (EvidenceText,extract_points,parallel_sources,plan_recall,
    decode_stream_record,cal_quote_candidate,CATEGORIES)
from loci_engine.tenant_storage import Identity
from loci_engine.cal_staging import CalStagingRouter,StagingPermit
from tests import test_stream_extractor as source_fixture


class StreamRelevanceTests(unittest.TestCase):
    def setUp(self):
        self.identity=Identity('fixture','lab','work')
        self.source=EvidenceText(self.identity,'record','revision','a'*64,
            'Contact mira@example.invalid. Budget is 2.5 units.\nA quote: "hello 🙂"!', 'memory',86400)

    def test_lossless_offsets_email_decimals_unicode_and_no_paraphrase(self):
        points=extract_points((self.source,),identity=self.identity)
        self.assertEqual(len(points),3)
        self.assertIn('mira@example.invalid',points[0]['text']);self.assertIn('2.5',points[1]['text'])
        for p in points:self.assertEqual(p['text'],self.source.text[p['start_char']:p['end_char']])
        self.assertEqual(points,extract_points((self.source,),identity=self.identity))

    def test_scope_mixed_revision_overlong_sentence_and_capacity_fail(self):
        with self.assertRaises(ValueError):extract_points((replace(self.source,identity=Identity('other','lab','work')),),identity=self.identity)
        with self.assertRaises(ValueError):extract_points((self.source,replace(self.source,revision_id='new')),identity=self.identity)
        for text in ('x'*2049,' '.join(['x.']*129)):
            with self.assertRaises(ValueError):extract_points((replace(self.source,text=text),),identity=self.identity)

    def test_parallel_fusion_starts_both_loaders_and_preserves_provenance(self):
        barrier=threading.Barrier(2)
        def memory(deadline):barrier.wait(timeout=1);return (self.source,)
        def document(deadline):barrier.wait(timeout=1);return (replace(self.source,record_id='doc',source_kind='document'),)
        rows=parallel_sources(memory,document,identity=self.identity,deadline=time.monotonic()+2)
        self.assertEqual([s.source_kind for s in rows],['memory','document'])
        self.assertEqual(len(extract_points(rows,identity=self.identity)),6)

    def test_parallel_partial_failure_identity_and_duplicate_refusal(self):
        bad=lambda deadline:(replace(self.source,identity=Identity('foreign','lab','work'),source_kind='document'),)
        with self.assertRaises(ValueError):parallel_sources(lambda d:(self.source,),bad,identity=self.identity,deadline=time.monotonic()+1)
        with self.assertRaises(ValueError):parallel_sources(lambda d:(self.source,),lambda d:(replace(self.source,source_kind='document'),),identity=self.identity,deadline=time.monotonic()+1)
        with self.assertRaises(ValueError):parallel_sources(lambda d:[],lambda d:(),identity=self.identity,deadline=time.monotonic()+1)

    def vectors(self,points):
        anchors={c:[float(i==j) for j in range(5)] for i,c in enumerate(CATEGORIES)}
        vectors={p['id']:anchors[CATEGORIES[i%5]] for i,p in enumerate(points)}
        return dict(query_vector=[1.,0.,0.,0.,0.],point_vectors=vectors,category_vectors=anchors,
            space={'model_digest':'b'*64,'dimensions':5,'query_prefix':'search_query: ','document_prefix':'search_document: '})

    def test_score_tier_and_non_authority_flags(self):
        points=extract_points((self.source,),identity=self.identity)
        r=plan_recall('care schedule',points,requested_categories=('qol',),**self.vectors(points))
        self.assertEqual(r['ranked'][0]['relevance'],1);self.assertEqual(r['ranked'][0]['tier_recommendation'],'hot')
        for key in ('heat_is_confidence','physical_tier_move','fact_promotion','authorization_granted','persisted','production_admission'):self.assertFalse(r[key])
        self.assertIn('hypotheses',r['trend_status']);self.assertLessEqual(r['context_bytes'],4096)
        c=cal_quote_candidate(r['ranked'][0],task_id='task');self.assertIsNone(c.credible_harm)
        self.assertEqual(c.statement,r['ranked'][0]['text']);self.assertEqual(c.sources[0].revision_id,'revision')

    def test_semantic_space_complete_vectors_and_finite_validation(self):
        points=extract_points((self.source,),identity=self.identity);v=self.vectors(points)
        for key,bad in (('query_vector',[0]*5),('point_vectors',{}),('category_vectors',{}),('query_vector',[float('nan')]*5)):
            with self.subTest(key=key),self.assertRaises(ValueError):plan_recall('test',points,**dict(v,**{key:bad}))
        with self.assertRaises(ValueError):plan_recall('test',points,**dict(v,space=dict(v['space'],query_prefix='other')))

    def test_conflicting_attributed_claims_require_review_even_when_relevance_high(self):
        sources=(replace(self.source,text='The slot is morning.',conflict_key='slot',claim_value='morning'),
                 replace(self.source,record_id='other',text='The slot is evening.',conflict_key='slot',claim_value='evening'))
        points=extract_points(sources,identity=self.identity)
        r=plan_recall('slot',points,**self.vectors(points))
        self.assertIn('explicit_source_conflict_requires_review',r['review_reasons']);self.assertFalse(r['retrieval_gate_passed'])

    def test_unanswerable_budget_and_unknown_category_do_not_grant(self):
        points=extract_points((self.source,),identity=self.identity)
        r=plan_recall('zzzz',points,mode='lexical');self.assertFalse(r['retrieval_gate_passed'])
        self.assertIn('weak_retrieval_signal',r['review_reasons'])
        with self.assertRaises(ValueError):plan_recall('test',points,mode='lexical',requested_categories=('person_worth',))

    def test_real_ingested_escaped_source_through_cal_current_quote_checks(self):
        f=source_fixture.StreamExtractorTests();f.setUp();self.addCleanup(f.doCleanups)
        receipt=f.run_turn(f.extractor(),'I said "hello 🙂".'.encode())
        row=f.access.get_record('valid','team','work',receipt['record_id'],existing_only=True)
        identity=f.access.authorized_identity('valid','team','work','get')
        source=decode_stream_record(row,identity,occurred_at=100)
        points=extract_points((source,),identity=identity)
        r=plan_recall('hello',points,mode='lexical')
        candidate=cal_quote_candidate(r['ranked'][0],task_id='fixture_task')
        def permit(i,pair,checksum,purpose):return StagingPermit(i.principal,i.workspace,i.scope,*pair,checksum,purpose,0,None,'cal_consent',200)
        stage=CalStagingRouter(f.access,authorize_stage=permit).stage('valid','team','work',candidate)
        self.assertEqual(stage['statement'],'I said "hello 🙂".');self.assertTrue(stage['requires_human_review'])
        self.assertFalse(stage['fact_promotion']);self.assertFalse(stage['persisted'])
        broken=dict(row,value=row['value']+' ')
        with self.assertRaises(ValueError):decode_stream_record(broken,identity,occurred_at=100)
        f.access.put('valid','team','work',receipt['record_id'],'corrected',expected_parent=receipt['revision_id'])
        with self.assertRaises(PermissionError):CalStagingRouter(f.access,authorize_stage=permit).stage('valid','team','work',candidate)
