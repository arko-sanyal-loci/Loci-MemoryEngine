"""Bounded lifecycle and consent epoch/uncertain-write regressions, synthetic only."""
import pytest

from rag.journal import RagAppendixJournal
from rag.stream_adapter import ConversationStreamAdapter
from tests.test_stream_adapter import FakeJournal


def event(kind, turn='t', **kwargs):
    return dict(type=kind, conversation_id='c', turn_id=turn, **kwargs)


def complete(turn='t', **kwargs):
    return event('turn_completed',turn,event_id='e',derived_features={'topic':'work'},**kwargs)


@pytest.mark.parametrize('field,value', [('dedupe_limit',True),('dedupe_limit',1.1),
    ('dedupe_limit',65537),('max_active_turns',False),('max_active_turns',0),
    ('max_active_turns',16385)])
def test_resource_bounds_require_bounded_integer_configuration(field,value):
    with pytest.raises(ValueError):ConversationStreamAdapter(FakeJournal(True),**{field:value})


def test_capacity_rejection_preserves_existing_turn_and_cancel_frees_slot():
    a=ConversationStreamAdapter(FakeJournal(True),max_active_turns=1)
    assert a.accept(event('turn_started'))['status']=='started'
    assert a.accept(event('turn_delta'))['delta_count']==1
    assert a.accept(event('turn_started'))['resumed'] is True
    assert a.accept(event('turn_delta'))['delta_count']==2
    assert a.accept(event('turn_started','other'))['status']=='capacity_exceeded'
    a.accept(event('turn_cancelled'))
    assert a.accept(event('turn_started','other'))['status']=='started'


def test_consent_absent_at_start_cannot_be_added_to_old_turn():
    journal=FakeJournal(False);a=ConversationStreamAdapter(journal)
    a.accept(event('turn_started'));journal.granted=True
    assert a.accept(complete())['status']=='consent_changed'
    assert not journal.calls
    a.accept(event('turn_started'))
    assert a.accept(complete())['status']=='duplicate'
    assert not journal.calls


def test_deny_then_grant_does_not_revive_discarded_completion():
    journal=FakeJournal(False);a=ConversationStreamAdapter(journal)
    a.accept(event('turn_started'));assert a.accept(complete())['status']=='consent_required'
    journal.granted=True;a.accept(event('turn_started'))
    assert a.accept(complete())['status']=='duplicate'
    assert not journal.calls


@pytest.mark.parametrize('after_write',[False,True])
def test_backend_exception_is_unknown_not_silently_retried(after_write):
    class Backend(FakeJournal):
        def append_features(self,*args,**kwargs):
            if after_write:super().append_features(*args,**kwargs)
            raise RuntimeError('synthetic private details must not be exposed')
    journal=Backend(True);a=ConversationStreamAdapter(journal)
    a.accept(event('turn_started'));result=a.accept(complete())
    assert result=={'status':'write_outcome_unknown','journaled':None,'requires_reconciliation':True}
    assert a.accept(complete())==result  # Ordinary completion redelivery needs no new start.
    a.accept(event('turn_started'));assert a.accept(complete())==result
    assert len(journal.calls)==int(after_write)


@pytest.mark.parametrize('stamp',[True,float('nan'),float('inf'),10**1000])
def test_nonfinite_or_boolean_times_are_not_written(stamp):
    j=FakeJournal(True);a=ConversationStreamAdapter(j);a.accept(event('turn_started'))
    assert a.accept(complete(occurred_at=stamp))['status']=='ignored'
    assert not j.calls


def test_real_journal_regrant_while_turn_active_rejects_old_epoch(tmp_path):
    j=RagAppendixJournal(str(tmp_path/'fixture.sqlite'))
    try:
        j.grant_consent('user');a=ConversationStreamAdapter(j);a.accept(event('turn_started'))
        j.revoke_consent('user');j.grant_consent('user')
        assert a.accept(complete())['status']=='consent_changed'
        assert j.conn.execute("SELECT count(*) FROM journal_events WHERE event_type='feature_observation'").fetchone()[0]==0
        assert j.verify_chain()['valid']
    finally:j.close()


def test_real_journal_regrant_between_status_and_write_is_rejected(tmp_path):
    j=RagAppendixJournal(str(tmp_path/'fixture.sqlite'))
    try:
        j.grant_consent('user');a=ConversationStreamAdapter(j);a.accept(event('turn_started'))
        original=j.append_features
        def race(*args,**kwargs):
            j.revoke_consent('user');j.grant_consent('user')
            return original(*args,**kwargs)
        j.append_features=race
        assert a.accept(complete())['status']=='write_outcome_unknown'
        assert j.conn.execute("SELECT count(*) FROM journal_events WHERE event_type='feature_observation'").fetchone()[0]==0
        assert j.verify_chain()['valid']
    finally:j.close()


@pytest.mark.parametrize('granted,version',[('yes',1),(1,1),(True,True),(True,'1'),(True,0)])
def test_truthy_or_malformed_consent_does_not_admit_features(granted,version):
    j=FakeJournal(True)
    j.consent_status=lambda:{'user':{'granted':granted,'consent_version':version}}
    a=ConversationStreamAdapter(j);a.accept(event('turn_started'))
    assert a.accept(complete())['status']=='consent_required'
    assert not j.calls


def test_missing_ack_after_backend_write_requires_reconciliation():
    class Backend(FakeJournal):
        def append_features(self,*args,**kwargs):
            super().append_features(*args,**kwargs)
            return {}
    j=Backend(True);a=ConversationStreamAdapter(j);a.accept(event('turn_started'))
    result=a.accept(complete())
    assert result['status']=='write_outcome_unknown' and result['journaled'] is None
    assert a.accept(complete())==result
    a.accept(event('turn_started'))
    assert a.accept(complete())==result
    assert len(j.calls)==1
