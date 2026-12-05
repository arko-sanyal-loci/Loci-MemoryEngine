"""Synthetic received-value views; no personal history, GPU or external identity service."""
from dataclasses import replace
import json

import pytest

from loci_engine.gratitude import ReceivedValueView, GratitudePolicy, BenefitPermit, ValueWeight
from loci_engine.tenant_access import TenantAccess, VerifiedSession, AccessPolicy, Grant, AccessDenied
from loci_engine.tenant_storage import Identity


@pytest.fixture
def rig(tmp_path):
    class Rig:
        now = 100
        identity = Identity('recipient', 'team', 'personal')
        policy = GratitudePolicy(identity, 'prefs-v1',
                                 (ValueWeight('help', 'minutes', '2'),
                                  ValueWeight('help', 'BDT', '1')), 200)
        denied = False
        def membership(self, issuer, subject, workspace):
            return AccessPolicy(issuer, subject, self.identity.principal, workspace,
                                True, 200, False,
                                tuple(Grant(self.identity.principal, workspace, 'personal', op, 200)
                                      for op in ('put', 'get', 'history', 'gratitude')) if not self.denied else ())
        def review(self, identity, rid, digest, policy_revision):
            return BenefitPermit(identity, rid, digest, policy_revision, 'independent-review', 'consent-v1', 200)
        def receipt(self):
            return {'schema':1, 'recipient':{'principal':'recipient','workspace':'team','scope':'personal'},
                    'benefit_id':'benefit-1','contribution_id':'correction-1','task_id':'task-1',
                    'outcome_ref':'outcome-1','acknowledgment_ref':'recipient-ack',
                    'provenance_ref':'source-1','category':'help','occurred_at':10,'observed_at':20,
                    'values':[{'unit':'minutes','quantity':'10'},{'unit':'BDT','quantity':'5'}],
                    'attribution':[{'contributor':'helper','role':'source','share':'0.6'},
                                   {'contributor':'reviewer','role':'review','share':'0.2'}],
                    'qualitative':'A helpful correction, not a debt.'}
        def put(self, rid, data):
            return self.access.put('valid', 'team', 'personal', rid, json.dumps(data))
        def summary(self, ids=('receipt-1',)):
            return self.view.summarize('valid','team','personal',ids)
    r=Rig()
    def verify(token):
        if token != 'valid':
            raise ValueError('invalid credential')
        return VerifiedSession('issuer','opaque-recipient',200)
    r.access=TenantAccess(tmp_path/'existing-canonical-stores', verify=verify,
                          policy=r.membership,clock=lambda:r.now)
    r.view=ReceivedValueView(r.access,policy=lambda i:r.policy,review=r.review,clock=lambda:r.now)
    r.put('receipt-1',r.receipt())
    return r


def test_weighting_conserves_units_roles_and_never_mints_retrieval_credit(rig):
    first=rig.summary(('receipt-1','receipt-1'))
    assert first == rig.summary()
    assert first['repayment_obligation'] is False
    assert first['complete_history'] is False
    dims=first['benefits'][0]['dimensions']
    assert dims[0]['weighted_value']=='20'
    assert dims[0]['attribution'][0]['weighted_value']=='12.0'
    assert dims[0]['unattributed_value']=='4.0'
    assert {t['unit'] for t in first['totals']}=={'minutes','BDT'}
    assert len(rig.access.history('valid','team','personal','receipt-1'))==1


def test_identical_copies_count_once_but_new_verified_increment_is_distinct(rig):
    r=rig.receipt();rig.put('copy',r)
    assert len(rig.summary(('receipt-1','copy'))['benefits'])==1
    r.update(benefit_id='benefit-2',task_id='task-2',outcome_ref='outcome-2')
    r['values']=[{'unit':'minutes','quantity':'1'}];rig.put('later',r)
    assert len(rig.summary(('receipt-1','later'))['benefits'])==2


@pytest.mark.parametrize('change', [
    {'values':[{'unit':'minutes','quantity':'11'}]},
    {'benefit_id':'alias'},
])
def test_conflicting_or_renamed_copies_require_reconciliation(rig,change):
    r=rig.receipt();r.update(change);rig.put('copy',r)
    with pytest.raises(ValueError):rig.summary(('receipt-1','copy'))


def test_qualitative_value_is_acknowledged_without_fabricated_measurement(rig):
    r=rig.receipt();r['values']=[];rig.put('receipt-1',r)
    s=rig.summary();assert s['totals']==[]
    assert s['benefits'][0]['receipt']['qualitative']==r['qualitative']


@pytest.mark.parametrize('change', [
    {'values':[{'unit':'minutes','quantity':'NaN'}]},
    {'values':[{'unit':'minutes','quantity':True}]},
    {'values':[{'unit':'minutes','quantity':'-1'}]},
    {'values':[{'unit':'minutes','quantity':'1e9'}]},
    {'values':[{'unit':'minutes','quantity':'1'},{'unit':'minutes','quantity':'2'}]},
    {'values':[{'unit':'unknown','quantity':'1'}]},
    {'attribution':[{'contributor':'h','role':'source','share':'1.01'}]},
    {'attribution':[{'contributor':'h','role':'source','share':'0.6'},
                    {'contributor':'h','role':'source','share':'0.2'}]},
    {'attribution':[{'contributor':'a','role':'source','share':'0.6'},
                    {'contributor':'b','role':'relay','share':'0.5'}]},
    {'observed_at':101},{'occurred_at':30},{'schema':True},
    {'values':[],'qualitative':''}, {'verified':True},
])
def test_invalid_or_unreviewed_shapes_never_return_partial_credit(rig,change):
    r=rig.receipt();r.update(change);rig.put('receipt-1',r)
    with pytest.raises((ValueError,AccessDenied)):rig.summary()


def test_scope_and_identity_labels_do_not_grant_access(rig):
    r=rig.receipt();r['recipient']['principal']='other';rig.put('receipt-1',r)
    with pytest.raises(AccessDenied):rig.summary()
    with pytest.raises(AccessDenied):rig.view.summarize({'email':'admin'},'team','personal',['receipt-1'])
    with pytest.raises(AccessDenied):rig.view.summarize('valid','other','personal',['receipt-1'])
    with pytest.raises(AccessDenied):rig.view.summarize('valid','team','work',['receipt-1'])


@pytest.mark.parametrize('field,value', [('revoked',True),('expires_at',100),
    ('record_id','other'),('content_sha256','0'*64),('policy_revision','other'),
    ('identity',Identity('other','team','personal'))])
def test_permit_exact_binding_and_revocation(rig,field,value):
    original=rig.review
    rig.view.review=lambda *args:replace(original(*args),**{field:value})
    with pytest.raises(AccessDenied):rig.summary()
    assert len(rig.access.history('valid','team','personal','receipt-1'))==1


@pytest.mark.parametrize('field,value',[('revoked',True),('expires_at',100),
    ('identity',Identity('other','team','personal'))])
def test_policy_is_recipient_owned_and_current(rig,field,value):
    rig.policy=replace(rig.policy,**{field:value})
    with pytest.raises(AccessDenied):rig.summary()


def test_revocation_and_correction_during_review_fail_without_partial_view(rig):
    original=rig.review
    def revoke(*args):
        rig.denied=True
        return original(*args)
    rig.view.review=revoke
    with pytest.raises(AccessDenied):rig.summary()
    rig.denied=False
    calls=[]
    def correct(*args):
        if not calls:
            r=rig.receipt();r['qualitative']='Corrected attribution pending review.'
            rig.put('receipt-1',r);calls.append(1)
        return original(*args)
    rig.view.review=correct
    with pytest.raises(AccessDenied):rig.summary()
    assert len(rig.access.history('valid','team','personal','receipt-1'))==2


def test_newcomer_gets_no_invented_debt_or_policy_defaults(rig):
    r=rig.receipt();r['attribution']=[];rig.put('receipt-1',r)
    s=rig.summary();assert s['totals']==[]
    assert s['benefits'][0]['dimensions'][0]['unattributed_value']=='20'
    rig.policy=replace(rig.policy,weights=())
    with pytest.raises(ValueError):rig.summary()


def test_ambient_decimal_context_cannot_allow_excess_attribution(rig):
    from decimal import localcontext
    r=rig.receipt()
    r['attribution']=[{'contributor':'a','role':'source','share':'0.6000001'},
                      {'contributor':'b','role':'review','share':'0.4000001'}]
    rig.put('receipt-1',r)
    with localcontext() as ctx:
        ctx.prec=6
        with pytest.raises(ValueError):rig.summary()


def test_renaming_contribution_does_not_duplicate_same_outcome(rig):
    r=rig.receipt();r.update(benefit_id='alias',contribution_id='relay-copy')
    rig.put('copy',r)
    with pytest.raises(ValueError):rig.summary(('receipt-1','copy'))


def test_policy_or_review_revoked_during_callback_is_rechecked(rig):
    original=rig.review
    calls=[]
    def changed(*args):
        calls.append(1)
        if len(calls)==1:
            rig.policy=replace(rig.policy,revoked=True)
        return original(*args)
    rig.view.review=changed
    with pytest.raises(AccessDenied):rig.summary()
    rig.policy=replace(rig.policy,revoked=False);calls.clear()
    def revoked(*args):
        calls.append(1)
        return replace(original(*args),revoked=len(calls)>1)
    rig.view.review=revoked
    with pytest.raises(AccessDenied):rig.summary()


def test_ambient_decimal_exponents_and_disabled_traps_do_not_corrupt_results(rig):
    from decimal import localcontext
    expected=rig.summary()
    with localcontext() as ctx:
        ctx.prec=2
        ctx.Emax=0
        ctx.Emin=0
        for signal in ctx.traps:
            ctx.traps[signal]=False
        assert rig.summary()==expected
