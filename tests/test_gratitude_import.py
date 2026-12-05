"""Actual ReviewedImporter -> canonical TenantStore -> ReceivedValueView round trip."""
from dataclasses import replace
import json

import pytest

from tests.test_gratitude import rig  # noqa: fixture shared for scoped synthetic records
from loci_engine.reviewed_import import ReviewedImporter, ImportPermit, ImportInterrupted, plan
from loci_engine.tenant_access import AccessDenied, Grant


def packet(rig):
    return {'owner':'recipient','workspace':'team','scope':'personal',
            'review_status':'approved','reviewer_ref':'source-review','consent_ref':'source-consent',
            'claims':[{'source_sha256':'a'*64,'json_pointer':'/receipts/0',
                       'text':json.dumps(rig.receipt()),'event_time':'1970-01-01T00:00:10Z',
                       'observed_time':'1970-01-01T00:00:20Z','expected_parent':None}]}


def importer(rig, p):
    original=rig.access.policy
    def membership(*args):
        policy=original(*args)
        return replace(policy,grants=policy.grants+(Grant('recipient','team','personal','import',200),))
    rig.access.policy=membership
    permit=ImportPermit('recipient','team','personal',plan(p)['packet_sha256'],
                        'source-review','source-consent',200)
    return ReviewedImporter(rig.access,authorize_import=lambda *a:permit,clock=lambda:rig.now)


def test_reviewed_import_roundtrip_replay_and_unchanged_history(rig):
    p=packet(rig);i=importer(rig,p);key=i.apply('valid',p)[0][0]
    i.apply('valid',p)
    result=rig.summary((key,))
    assert result['benefits'][0]['reviewed_source']['source_sha256']=='a'*64
    assert result['benefits'][0]['reviewed_source']['json_pointer']=='/receipts/0'
    assert result['benefits'][0]['dimensions'][0]['weighted_value']=='20'
    assert len(rig.access.history('valid','team','personal',key))==1
    # The source envelope can coexist with a raw identical receipt without double credit.
    assert len(rig.summary((key,'receipt-1'))['benefits'])==1


def test_import_correction_preserves_prior_receipt_and_requires_new_benefit_review(rig):
    p=packet(rig);key=importer(rig,p).apply('valid',p)[0][0]
    old=rig.access.history('valid','team','personal',key)[0]
    r=rig.receipt();r['values'][0]['quantity']='2';p['claims'][0]['text']=json.dumps(r)
    with pytest.raises(ImportInterrupted):importer(rig,p).apply('valid',p)
    p['claims'][0]['expected_parent']=old['revision_id'];importer(rig,p).apply('valid',p)
    assert rig.summary((key,))['benefits'][0]['dimensions'][0]['weighted_value']=='4'
    history=rig.access.history('valid','team','personal',key)
    assert len(history)==2 and history[0]==old
    rig.view.review=lambda *args:None  # Import approval alone does not authorize gratitude.
    with pytest.raises(AccessDenied):rig.summary((key,))


@pytest.mark.parametrize('change', [
    {'owner':'other'}, {'source_sha256':'b'*64},
    {'observed_time':'1970-01-01T00:02:00Z'},
    {'event_time':'1970-01-01T00:00:30Z'},
    {'source_sha256':'not-a-hash'}, {'text':'not-json'},
])
def test_bad_or_misbound_envelopes_fail_closed(rig,change):
    p=packet(rig);key=importer(rig,p).apply('valid',p)[0][0]
    raw=json.loads(rig.access.get('valid','team','personal',key));raw.update(change)
    rig.access.put('valid','team','personal',key,json.dumps(raw))
    with pytest.raises((ValueError,AccessDenied)):rig.summary((key,))


def test_revoke_private_view_after_import_keeps_canonical_original(rig):
    p=packet(rig);key=importer(rig,p).apply('valid',p)[0][0]
    assert rig.summary((key,))['benefits']
    rig.denied=True
    with pytest.raises(AccessDenied):rig.summary((key,))
    rig.denied=False
    assert len(rig.access.history('valid','team','personal',key))==1
