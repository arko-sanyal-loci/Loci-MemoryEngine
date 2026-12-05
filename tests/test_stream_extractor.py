"""Disposable canonical SQLite ingestion; fictional streams only."""
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from loci_engine.tenant_access import TenantAccess, VerifiedSession, AccessPolicy, Grant, AccessDenied
from loci_engine.tenant_storage import TenantStore
from loci_engine.stream_extractor import ScopedStreamExtractor, StreamPermit


class StreamExtractorTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'stores'; self.now=100
        self.session=VerifiedSession('issuer','subject',200)
        self.policy=AccessPolicy('issuer','subject','alice','team',True,200,False,
            tuple(Grant('alice','team',s,o,200) for s in ('work','personal') for o in ('get','put','history')))
        self.access=TenantAccess(self.root,verify=self.verify,policy=lambda *a:self.policy,clock=lambda:self.now)
        self.epoch=1; self.denied=False; self.permit_hook=None

    def verify(self, credential):
        if credential!='valid':raise AccessDenied('invalid')
        return self.session

    def authorize(self, identity, pair, stream_id, checksum):
        if self.permit_hook:self.permit_hook()
        return StreamPermit(identity.principal,identity.workspace,identity.scope,*pair,stream_id,
                            'consent_1',self.epoch,200,checksum,revoked=self.denied)

    def extractor(self,scope='work',stream_id='turn_1',**kwargs):
        return ScopedStreamExtractor(self.access,authorize=self.authorize,workspace='team',scope=scope,
                                     stream_id=stream_id,role='user',**kwargs)

    def run_turn(self,e,text=b'fictional source'):
        e.start('valid'); e.feed('valid',0,text); return e.complete('valid')

    def test_split_unicode_exact_source_and_no_early_storage(self):
        e=self.extractor(); e.start('valid'); b='hello 🙂'.encode()
        e.feed('valid',0,b[:-2]); self.assertFalse(self.root.exists())
        e.feed('valid',1,b[-2:]); receipt=e.complete('valid')
        self.assertEqual(receipt['status'],'ingested_source'); self.assertFalse(e._buffer)
        row=self.access.get_record('valid','team','work',receipt['record_id'],existing_only=True)
        value=json.loads(row['value']); self.assertEqual(value['content'],'hello 🙂')
        self.assertEqual(value['payload_sha256'],hashlib.sha256(b).hexdigest())
        self.assertEqual(row['content_sha256'],receipt['content_sha256']); self.assertFalse(value['fact_promotion'])
        self.assertEqual(len(self.access.history('valid','team','work',receipt['record_id'])),1)
        with self.assertRaises(ValueError):e.complete('valid')

    def test_cancel_partial_no_store_or_resume(self):
        e=self.extractor();e.start('valid');e.feed('valid',0,b'partial');e.cancel()
        self.assertFalse(e._buffer);self.assertFalse(self.root.exists())
        with self.assertRaises(ValueError):e.feed('valid',1,b'resume')
        with self.assertRaises(ValueError):e.complete('valid')

    def test_invalid_order_chunk_budget_and_count_abort(self):
        for seq,chunk,kwargs in ((1,b'x',{}),(True,b'x',{}),(0,'text',{}),(0,b'',{}),
                (0,b'x'*4097,{}),(0,b'123',{'max_bytes':2})):
            with self.subTest(seq=seq,kind=type(chunk).__name__):
                e=self.extractor(**kwargs);e.start('valid')
                with self.assertRaises(ValueError):e.feed('valid',seq,chunk)
                self.assertFalse(e._buffer);self.assertFalse(self.root.exists())
        e=self.extractor(max_chunks=1);e.start('valid');e.feed('valid',0,b'x')
        with self.assertRaises(ValueError):e.feed('valid',1,b'y')
        self.assertFalse(e._buffer)

    def test_utf8_empty_truncated_never_written(self):
        for chunk in (None,b' ',b'\xff',b'\xf0\x9f'):
            e=self.extractor();e.start('valid')
            if chunk:e.feed('valid',0,chunk)
            with self.assertRaises(ValueError):e.complete('valid')
            self.assertFalse(self.root.exists());self.assertFalse(e._buffer)

    def test_revocation_regrant_and_expiry_abort_buffer(self):
        for change in ('deny','epoch','expiry','grant'):
            e=self.extractor();e.start('valid');e.feed('valid',0,b'source')
            if change=='deny':self.denied=True
            elif change=='epoch':self.epoch=2
            elif change=='expiry':self.now=200
            else:self.policy=replace(self.policy,grants=())
            with self.assertRaises(AccessDenied):e.complete('valid')
            self.assertFalse(e._buffer);self.assertFalse(self.root.exists())
            self.denied=False;self.epoch=1;self.now=100
            if change=='grant':break

    def test_account_mapping_and_subject_change_are_rejected(self):
        for field,value in (('principal','bob'),('subject','foreign')):
            e=self.extractor();e.start('valid');e.feed('valid',0,b'source')
            if field=='principal':self.policy=replace(self.policy,principal=value)
            else:self.session=replace(self.session,subject=value)
            with self.assertRaises(AccessDenied):e.complete('valid')
            self.assertFalse(self.root.exists());self.assertFalse(e._buffer)
            self.policy=replace(self.policy,principal='alice');self.session=replace(self.session,subject='subject')

    def test_account_change_inside_purpose_callback_rejected(self):
        e=self.extractor();e.start('valid');e.feed('valid',0,b'source')
        self.permit_hook=lambda:setattr(self,'session',replace(self.session,subject='other'))
        with self.assertRaises(AccessDenied):e.complete('valid')
        self.assertFalse(self.root.exists())

    def test_create_only_duplicate_never_overwrites(self):
        first=self.run_turn(self.extractor(),b'original')
        second=self.run_turn(self.extractor(),b'changed')
        self.assertEqual(second['status'],'write_outcome_unknown');self.assertTrue(second['requires_reconciliation'])
        self.assertEqual(len(self.access.history('valid','team','work',first['record_id'])),1)
        self.assertEqual(json.loads(self.access.get('valid','team','work',first['record_id']))['content'],'original')

    def test_scopes_and_users_do_not_share_sources(self):
        first=self.run_turn(self.extractor());other=self.run_turn(self.extractor('personal'))
        self.assertEqual(first['record_id'],other['record_id'])
        self.assertNotEqual(first['revision_id'],other['revision_id'])
        self.session=replace(self.session,subject='bobsub')
        self.policy=replace(self.policy,subject='bobsub',principal='bob',grants=tuple(replace(g,principal='bob') for g in self.policy.grants))
        third=self.run_turn(self.extractor(),b'bob source');self.assertNotEqual(first['revision_id'],third['revision_id'])
        self.assertEqual(json.loads(self.access.get('valid','team','work',third['record_id']))['content'],'bob source')

    def test_lost_reply_reports_unknown_no_automatic_replay(self):
        original=TenantStore.put
        def lost(store,*a,**kw):original(store,*a,**kw);raise OSError('private diagnostic')
        e=self.extractor();e.start('valid');e.feed('valid',0,b'source')
        with patch.object(TenantStore,'put',lost):r=e.complete('valid')
        self.assertEqual(r['status'],'write_outcome_unknown');self.assertNotIn('private',str(r))
        self.assertFalse(e._buffer)
        self.assertEqual(len(self.access.history('valid','team','work',r['record_id'])),1)
        with self.assertRaises(ValueError):e.complete('valid')

    def test_malformed_permit_or_hash_is_not_authority(self):
        original=self.authorize
        for field,value in (('epoch',True),('revoked',0),('payload_sha256','wrong'),('purpose','recall'),('expires_at',float('nan'))):
            e=self.extractor();e.authorize=lambda *args:replace(original(*args),**{field:value})
            with self.assertRaises(AccessDenied):e.start('valid')
            self.assertFalse(self.root.exists())

    def test_no_start_with_invalid_credential_or_unbounded_options(self):
        with self.assertRaises(AccessDenied):self.extractor().start('invalid')
        for kwargs in ({'max_bytes':True},{'max_bytes':65537},{'max_chunks':0}):
            with self.assertRaises(ValueError):self.extractor(**kwargs)
        self.assertFalse(self.root.exists())

    def test_final_write_admission_denied_never_creates_store(self):
        e=self.extractor();e.start('valid');e.feed('valid',0,b'source')
        original=TenantAccess.put
        def revoke(access,*args,**kwargs):
            self.denied=True
            return original(access,*args,**kwargs)
        with patch.object(TenantAccess,'put',revoke):r=e.complete('valid')
        self.assertEqual(r['status'],'write_outcome_unknown')
        self.assertFalse(self.root.exists());self.assertFalse(e._buffer)

    def test_malformed_postcommit_ack_is_unknown(self):
        original=TenantStore.put
        def malformed(store,*args,**kwargs):original(store,*args,**kwargs);return None
        e=self.extractor();e.start('valid');e.feed('valid',0,b'source')
        with patch.object(TenantStore,'put',malformed):r=e.complete('valid')
        self.assertIsNone(r['persisted']);self.assertTrue(r['requires_reconciliation'])
        self.assertEqual(len(self.access.history('valid','team','work',r['record_id'])),1)

    def test_cumulative_bound_and_minimal_grants(self):
        e=self.extractor(max_bytes=3);e.start('valid');e.feed('valid',0,b'ab')
        with self.assertRaises(ValueError):e.feed('valid',1,b'cd')
        self.assertFalse(e._buffer);self.assertFalse(self.root.exists())
        self.policy=replace(self.policy,grants=(Grant('alice','team','work','put',200),))
        r=self.run_turn(self.extractor());self.assertEqual(r['status'],'ingested_source')
        with self.assertRaises(AccessDenied):self.access.get('valid','team','work',r['record_id'])

    def test_membership_change_inside_purpose_callback_rejected(self):
        e=self.extractor();e.start('valid');e.feed('valid',0,b'source')
        self.permit_hook=lambda:setattr(self,'policy',replace(self.policy,member=False))
        with self.assertRaises(AccessDenied):e.complete('valid')
        self.assertFalse(self.root.exists());self.assertFalse(e._buffer)
