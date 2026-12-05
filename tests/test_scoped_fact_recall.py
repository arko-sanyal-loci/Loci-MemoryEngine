"""Synthetic real-store boundary checks; no provider calls or private fixtures."""
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from loci_engine.tenant_access import TenantAccess, VerifiedSession, AccessPolicy, Grant, AccessDenied
from loci_engine.scoped_fact_recall import ScopedFactRecall, FactRecallDenied, fact_record_id, fact_value


class ScopedFactRecallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.session = VerifiedSession('issuer', 'subject-a', 200)
        self.rule = self.policy('alice', 'team')
        self.access = TenantAccess(Path(tmp.name)/'stores', verify=lambda _: self.session,
                                   policy=lambda *args: self.rule, clock=lambda: 100)

    def policy(self, principal, workspace):
        grants = tuple(Grant(principal, workspace, s, o, 200)
                       for s in ('work','personal') for o in ('get','put','history'))
        return AccessPolicy(self.session.issuer, self.session.subject, principal,
                            workspace, True, 200, False, grants)

    def put(self, attr, text='synthetic', scope='work', workspace='team', parent=None, raw=None, state='asserted'):
        return self.access.put('token', workspace, scope, fact_record_id('entity', attr),
                               raw if raw is not None else fact_value('entity', attr, state=state, text=text),
                               expected_parent=parent)

    def reader(self, count=None, **kwargs):
        return ScopedFactRecall(self.access, count_tokens=count or (lambda s: len(s.encode())),
                                tokenizer_ref='synthetic-byte-counter', max_tokens=kwargs.pop('max_tokens',65536), **kwargs)

    def read(self, attrs, **kwargs):
        return self.reader(**kwargs).read('token','team','work','entity',attrs)

    def test_three_attributes_and_current_revision_not_old_fallback(self):
        revisions = {a:self.put(a,a+' old') for a in ('gain','offset','interval')}
        newest = self.put('gain','gain current',parent=revisions['gain'])
        result = self.read(['gain','offset','interval'])
        self.assertTrue(result['complete'])
        facts = json.loads(result['context_text'])['facts']
        self.assertEqual([f['attribute_id'] for f in facts], ['gain','offset','interval'])
        self.assertEqual(facts[0]['text'], 'gain current')
        self.assertEqual(facts[0]['citation']['revision_id'], newest)
        self.assertNotIn('gain old',result['context_text'])
        self.assertFalse(result['truth_attested'])

    def test_isolation_principal_workspace_scope_and_real_grant_denial(self):
        self.put('a','alice work')
        self.put('a','alice personal',scope='personal')
        self.rule = self.policy('alice','other')
        self.put('a','other workspace',workspace='other')
        result = self.reader().read('token','other','work','entity',['a'])
        self.assertIn('other workspace',result['context_text'])
        self.session = replace(self.session,subject='subject-b')
        self.rule = self.policy('bob','team')
        self.assertFalse(self.read(['a'])['complete'])
        self.put('a','bob work')
        self.assertIn('bob work',self.read(['a'])['context_text'])
        self.session = replace(self.session,subject='subject-a')
        self.rule = self.policy('alice','team')
        self.assertIn('alice work',self.read(['a'])['context_text'])
        self.assertIn('alice personal',self.reader().read('token','team','personal','entity',['a'])['context_text'])
        self.rule = replace(self.rule,grants=tuple(g for g in self.rule.grants if g.scope=='work'))
        with self.assertRaises(AccessDenied): self.reader().read('token','team','personal','entity',['a'])
        with self.assertRaises(AccessDenied): self.reader().read('token','other','work','entity',['a'])

    def test_subject_or_issuer_swap_same_principal_is_denied(self):
        self.put('a')
        original_session, original_rule = self.session,self.rule
        for change in ({'subject':'subject-swapped'},{'issuer':'issuer-swapped'}):
            self.session,self.rule = original_session,original_rule
            def counter(text):
                self.session = replace(self.session,**change)
                self.rule = self.policy('alice','team')
                return 1
            with self.assertRaises(AccessDenied): self.read(['a'],count=counter)

    def test_revoked_during_tokenization_and_revision_mutation_deny(self):
        rev = self.put('a')
        original = self.rule
        def revoke(text): self.rule=replace(self.rule,revoked=True); return 1
        with self.assertRaises(AccessDenied): self.read(['a'],count=revoke)
        self.rule=original
        def mutate(text): self.put('a','new',parent=rev); return 1
        with self.assertRaises(FactRecallDenied): self.read(['a'],count=mutate)

    def test_unavailable_never_returns_partial_or_older_claim(self):
        self.put('good')
        for state in ('missing','withdrawn','conflicted'):
            attr='a-'+state
            if state!='missing':
                old=self.put(attr,'old')
                self.put(attr,None,parent=old,state=state)
            result=self.read(['good',attr])
            self.assertFalse(result['complete'])
            self.assertEqual(result['context_text'],'')
            self.assertEqual(result['citations'],())
            self.assertEqual(result['unavailable_attributes'],(attr,))

    def test_malformed_duplicate_json_and_mismatched_envelope_deny_all(self):
        self.put('good')
        bad = ['not json', '{"schema":"loci.fact.v1","schema":"loci.fact.v1"}',
               fact_value('other-entity','bad',state='asserted',text='wrong key'),
               '{"schema":"loci.fact.v1","entity_id":"entity","attribute_id":"bad","state":"asserted","text":NaN}']
        parent=None
        for raw in bad:
            parent=self.put('bad',raw=raw,parent=parent)
            with self.assertRaises(FactRecallDenied): self.read(['good','bad'])

    def test_storage_record_key_and_digest_mismatch_fail_closed(self):
        from unittest.mock import patch
        self.put('a')
        original = TenantAccess.get_record
        for changes in ({'record_id':'different-key'}, {'content_sha256':'0'*64},
                        {'revision_id':'not-a-revision'}):
            def corrupt(access, *args, **kwargs):
                row = original(access, *args, **kwargs)
                return {**row, **changes}
            with patch.object(TenantAccess, 'get_record', corrupt):
                with self.assertRaises(FactRecallDenied): self.read(['a'])

    def test_exact_context_counter_budget_edges_includes_citations(self):
        self.put('a','λ🙂 source text')
        seen=[]
        def counter(text): seen.append(text); return len(text.encode('utf-8'))
        result=self.read(['a'],count=counter)
        self.assertEqual(seen,[result['context_text']])
        self.assertIn('revision_id',seen[0]); self.assertIn('content_sha256',seen[0])
        n=len(seen[0].encode('utf-8'))
        self.assertEqual(result['context_tokens'],n)
        self.assertTrue(self.read(['a'],count=counter,max_tokens=n)['complete'])
        denied=self.read(['a'],count=counter,max_tokens=n-1)
        self.assertFalse(denied['complete']);self.assertTrue(denied['allocation_exceeded'])
        self.assertEqual(denied['context_text'],'');self.assertEqual(denied['citations'],())

    def test_invalid_counters_and_options(self):
        self.put('a')
        for invalid in (True,-1,float('nan'),1.5,10000001,None):
            with self.subTest(counter=invalid):
                with self.assertRaises(FactRecallDenied): self.read(['a'],count=lambda s,v=invalid:v)
        for option in ('max_tokens','max_notes'):
            for value in (True,-1,0,float('nan'),1.5,65537):
                with self.subTest(option=option,value=value):
                    with self.assertRaises(ValueError): self.reader(**{option:value})
        def broken(text):raise RuntimeError('counter offline')
        with self.assertRaises(FactRecallDenied):self.read(['a'],count=broken)

    def test_duplicate_excess_attributes_and_note_limit(self):
        self.put('a');self.put('b')
        for attrs in ([],['a','a'],[str(i) for i in range(17)]):
            with self.assertRaises(ValueError):self.read(attrs)
        result=self.read(['a','b'],max_notes=1)
        self.assertFalse(result['complete']);self.assertTrue(result['allocation_exceeded'])
        self.assertEqual(result['context_text'],'')

    def test_caller_attribute_list_frozen_before_verifier(self):
        self.put('a','requested');self.put('b','not requested')
        attrs=['a']
        def verify(token):attrs[:]=['b'];return self.session
        self.access.verify=verify
        result=self.read(attrs)
        self.assertEqual(attrs,['b'])
        self.assertEqual(json.loads(result['context_text'])['facts'][0]['attribute_id'],'a')
        self.assertNotIn('not requested',result['context_text'])


if __name__=='__main__':unittest.main()
