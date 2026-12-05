"""Closed quote membership and invalid output guards; no model calls."""
import copy
import json
from pathlib import Path
import unittest

from loci_engine.stream_output import quote_output_schema,validate_quote_output
from loci_engine.stream_relevance import extract_points,plan_recall
from tests import test_stream_relevance as fixtures


class StreamOutputTests(unittest.TestCase):
    def setUp(self):
        f=fixtures.StreamRelevanceTests();f.setUp()
        points=extract_points((f.source,),identity=f.identity)
        self.plan=plan_recall('care schedule',points,**f.vectors(points))
        self.point=self.plan['ranked'][0];self.fields=('contact','other')
        self.response={'answers':{'contact':[{'point_id':self.point['id'],'quote':self.point['text']}],'other':[]}}

    def validate(self,data=None,**kwargs):return validate_quote_output(json.dumps(self.response if data is None else data),fields=self.fields,plan=kwargs.get('plan',self.plan))

    def test_literal_quote_proposal_retains_exact_citations_no_authority(self):
        r=self.validate();row=r['fields']['contact'][0]
        self.assertEqual(row['quote'],self.point['text']);self.assertEqual(row['source']['content_sha256'],self.point['content_sha256']);self.assertFalse(row['field_relevance_verified'])
        for key in ('fact_promotion','contact_creation','authorization_granted','persisted','production_admission'):self.assertFalse(r[key])
        self.assertTrue(r['requires_semantic_and_CAL_review']);self.assertEqual(r['fields']['other'],[])
        schema=quote_output_schema(self.fields,self.plan)
        self.assertFalse(schema['additionalProperties']);self.assertEqual(schema['properties']['answers']['required'],list(self.fields))

    def test_reject_extra_missing_coerced_and_free_prose(self):
        cases=[{'contact':'Mira'},dict(self.response,execute=True),{'answers':{'contact':[]}},{'answers':{'contact':'quoted text','other':[]}},{'answers':{'contact':[],'other':[],'admin':[]}}]
        for data in cases:
            with self.subTest(data_type=type(data).__name__),self.assertRaises(ValueError):self.validate(data)

    def test_nonliteral_or_unselected_or_duplicate_citation_refused(self):
        ref=self.response['answers']['contact'][0]
        for refs in ([dict(ref,quote=ref['quote']+' inferred')],[dict(ref,point_id='f'*64)],[ref,ref],[dict(ref,execute=True)],[ref]*4):
            with self.subTest(kind=len(refs)),self.assertRaises(ValueError):self.validate({'answers':{'contact':refs,'other':[]}})

    def test_failed_unknown_or_conflicted_gate_cannot_be_overridden(self):
        for changed in ({'retrieval_gate_passed':False},{'retrieval_gate_passed':1},{'review_reasons':['source conflict']}):
            with self.assertRaises(ValueError):self.validate(plan=dict(self.plan,**changed))

    def test_context_id_quote_revision_and_hash_mutation_refused(self):
        for field,value in (('text','changed'),('revision_id','different'),('content_sha256','bad'),('start_char',True),('end_char',999999)):
            p=copy.deepcopy(self.plan);next(x for x in p['ranked'] if x['id']==self.point['id'])[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):self.validate(plan=p)
        p=copy.deepcopy(self.plan);p['selected_ids'].append(p['selected_ids'][0])
        with self.assertRaises(ValueError):self.validate(plan=p)

    def test_strict_json_duplicate_nonfinite_depth_size(self):
        for raw in ('{"answers":{},"answers":{}}','{"answers":NaN}','['*2000+']'*2000,'x'*32769):
            with self.assertRaises(ValueError):validate_quote_output(raw,fields=self.fields,plan=self.plan)

    def test_manifest_and_record_types_are_bounded(self):
        for fields in ((),('contact','contact'),('Contact',),['contact'],('x'*33,)):
            with self.assertRaises(ValueError):quote_output_schema(fields,self.plan)

    def test_old_diagnostic_outputs_fail_closed_without_coercion(self):
        p=Path(__file__).parents[1]/'research/stream_relevance/20261205/generation-output.json'
        for job in json.loads(p.read_text())['jobs']:
            with self.subTest(arm=job['arm']),self.assertRaises(ValueError):validate_quote_output(job['response'],fields=self.fields,plan=self.plan)

    def test_literal_membership_is_not_field_entailment(self):
        # The same exact source can be placed under a wrong requested field.
        # Validator explicitly refuses to certify its semantic field relevance.
        r=validate_quote_output(json.dumps({'answers':{'deadline':[{'point_id':self.point['id'],'quote':self.point['text']}]}}),fields=('deadline',),plan=self.plan)
        self.assertFalse(r['fields']['deadline'][0]['field_relevance_verified'])
        self.assertTrue(r['requires_semantic_and_CAL_review'])
