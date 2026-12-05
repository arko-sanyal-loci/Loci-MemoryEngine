"""Durable tracking only: no dispatcher, automatic retry or downstream exactly-once proof."""
import sqlite3

import pytest

from coordination_bus.bus import (
    CommittedDeliveryError, CoordinationError, SecureEventBus, TaskBoard, OPS,
)

TARGET = 'synthetic-sink:v1'
SHA = 'a' * 40


class Sink:
    def __init__(self, failure=None):
        self.calls = []
        self.failure = failure

    def record_event(self, event):
        self.calls.append(event)
        if self.failure:
            raise self.failure


class Crash(BaseException):
    """An interrupted process cannot turn a durable marker into an acknowledged delivery."""


def configured(path=':memory:', sink=None, target=TARGET):
    bus = SecureEventBus(str(path), memory_sink=sink, delivery_target=target)
    bus.register_agent('worker', 'w' * 32, projects={'lab'}, operations=set(OPS))
    return bus


def publish(bus):
    return bus.publish(sender_agent='worker', project_id='lab', event_type='memory.summary',
                       operation='record_memory', payload={'synthetic': 'no private records'})


def test_pending_survives_interrupt_before_callback_and_reopen_has_no_dispatch(tmp_path, monkeypatch):
    path = tmp_path / 'tracking.sqlite3'
    sink = Sink()
    bus = configured(path, sink)

    def interrupt(*args):
        raise Crash()

    monkeypatch.setattr(bus, '_deliver_callback', interrupt)
    with pytest.raises(Crash):
        publish(bus)
    event = bus.events('lab')[0]
    record = bus.delivery_record(event.event_id, target_id=TARGET)
    assert record['status'] == 'pending'
    assert record['attempted_at'] is None and record['finished_at'] is None
    assert sink.calls == []
    bus.close()
    reopened_sink = Sink()
    reopened = configured(path, reopened_sink)
    assert reopened.delivery_record(event.event_id, target_id=TARGET) == record
    assert reopened_sink.calls == []
    assert reopened.accept(event) is False
    assert reopened_sink.calls == []
    assert reopened.delivery_record(event.event_id, target_id=TARGET) == record
    reopened.close()


def test_attempting_survives_interrupted_callback_and_no_retarget_or_replay(tmp_path):
    path = tmp_path / 'tracking.sqlite3'
    sink = Sink(Crash())
    bus = configured(path, sink)
    with pytest.raises(Crash):
        publish(bus)
    event = bus.events('lab')[0]
    record = bus.delivery_record(event.event_id, target_id=TARGET)
    assert record['status'] == 'attempting' and record['attempted_at'] is not None
    assert record['finished_at'] is None and len(sink.calls) == 1
    bus.close()
    other_sink = Sink()
    reopened = configured(path, other_sink, target='other-sink:v2')
    assert reopened.delivery_record(event.event_id, target_id='other-sink:v2') is None
    assert reopened.delivery_record(event.event_id, target_id=TARGET) == record
    assert reopened.accept(event) is False
    assert other_sink.calls == []
    reopened.close()


def test_callback_returned_metadata_only_and_attempt_marker_visible_before_callback(tmp_path):
    path = tmp_path / 'tracking.sqlite3'

    class ObservingSink(Sink):
        def record_event(self, event):
            with sqlite3.connect(str(path)) as observer:
                status = observer.execute('SELECT status FROM coordination_outbox WHERE event_id=?',
                                          (event.event_id,)).fetchone()[0]
            assert status == 'attempting'
            super().record_event(event)

    sink = ObservingSink()
    bus = configured(path, sink)
    event = publish(bus)
    record = bus.delivery_record(event.event_id, target_id=TARGET)
    assert set(record) == {'event_id', 'target_id', 'status', 'created_at', 'attempted_at',
                           'finished_at', 'updated_at'}
    assert record['status'] == 'callback_returned'
    assert record['created_at'] <= record['attempted_at'] <= record['finished_at']
    assert record['updated_at'] == record['finished_at']
    assert bus.delivery_record(event.event_id, target_id='another') is None
    assert bus.accept(event) is False and len(sink.calls) == 1
    assert [row[1] for row in bus.db.execute('PRAGMA table_info(coordination_outbox)')] == list(record)
    bus.close()


def test_callback_exception_marks_unknown_without_rollback_or_redelivery():
    sink = Sink(RuntimeError('acknowledgement lost'))
    bus = configured(sink=sink)
    with pytest.raises(CommittedDeliveryError) as caught:
        publish(bus)
    error = caught.value
    assert error.target_id == TARGET and error.committed and error.delivery_unknown
    record = bus.delivery_record(error.event_id, target_id=TARGET)
    assert record['status'] == 'unknown' and record['finished_at'] is not None
    event = bus.events('lab')[0]
    assert bus.accept(event) is False and len(sink.calls) == 1
    bus.close()


@pytest.mark.parametrize('failed_status', ['attempting', 'callback_returned', 'unknown'])
def test_tracking_failure_never_claims_rollback_or_blindly_invokes_sink(monkeypatch, failed_status):
    sink = Sink(RuntimeError('external failed') if failed_status == 'unknown' else None)
    bus = configured(sink=sink)
    transition = bus._delivery_transition

    def fail(event_id, target_id, previous, status):
        if status == failed_status:
            raise sqlite3.OperationalError('synthetic tracking failure')
        return transition(event_id, target_id, previous, status)

    monkeypatch.setattr(bus, '_delivery_transition', fail)
    with pytest.raises(CommittedDeliveryError) as caught:
        publish(bus)
    event = bus.events('lab')[0]
    assert caught.value.event_id == event.event_id
    assert caught.value.target_id == TARGET and caught.value.committed
    assert len(sink.calls) == (0 if failed_status == 'attempting' else 1)
    record = bus.delivery_record(event.event_id, target_id=TARGET)
    assert record['status'] == ('pending' if failed_status == 'attempting' else 'attempting')
    assert bus.accept(event) is False
    bus.close()


def test_task_event_and_tracking_row_roll_back_together(monkeypatch):
    sink = Sink()
    bus = configured(sink=sink)
    board = TaskBoard(bus)
    task = board.create(agent='worker', project='lab', title='Synthetic change',
                        base_commit=SHA, allowed_paths=())
    board.claim(agent='worker', task_id=task)
    original = bus.publish

    def fail_after_enqueue(**kwargs):
        original(**kwargs)
        assert bus.db.execute('SELECT status FROM coordination_outbox').fetchone()[0] == 'pending'
        raise RuntimeError('after tracking enqueue')

    monkeypatch.setattr(bus, 'publish', fail_after_enqueue)
    with pytest.raises(RuntimeError, match='after tracking enqueue'):
        board.complete(agent='worker', task_id=task, commit_sha=SHA, tests_passed=True)
    assert board._task(task)['state'] == 'claimed'
    assert len(bus.events('lab')) == 2
    assert bus.db.execute('SELECT COUNT(*) FROM coordination_outbox').fetchone()[0] == 0
    assert sink.calls == []
    bus.close()


def test_deferred_callback_and_target_are_captured_without_retargeting():
    original, replacement = Sink(), Sink()
    bus = configured(sink=original)
    with bus._transaction():
        event = publish(bus)
        original.record_event = replacement.record_event
        bus.memory_sink = replacement
        bus.delivery_target = 'new-target'
    assert [item.event_id for item in original.calls] == [event.event_id]
    assert replacement.calls == []
    assert bus.delivery_record(event.event_id, target_id=TARGET)['status'] == 'callback_returned'
    assert bus.delivery_record(event.event_id, target_id='new-target') is None
    bus.close()


@pytest.mark.parametrize('failure', [None, RuntimeError('legacy unknown')])
def test_default_optout_preserves_untracked_callback_semantics(failure):
    sink = Sink(failure)
    bus = configured(sink=sink, target=None)
    if failure:
        with pytest.raises(CommittedDeliveryError) as caught:
            publish(bus)
        assert caught.value.target_id is None
    else:
        publish(bus)
    assert len(sink.calls) == 1
    event = bus.events('lab')[0]
    assert bus.delivery_record(event.event_id, target_id=TARGET) is None
    assert bus.accept(event) is False and len(sink.calls) == 1
    bus.close()


@pytest.mark.parametrize('target', ['', 'x' * 129, 'with space', '../path', 'é', 123, True])
def test_invalid_target_has_no_database_effect(tmp_path, target):
    path = tmp_path / 'must-not-exist.sqlite3'
    with pytest.raises(CoordinationError, match='target'):
        SecureEventBus(str(path), memory_sink=Sink(), delivery_target=target)
    assert not path.exists() and list(tmp_path.iterdir()) == []


@pytest.mark.parametrize('sink', [None, object(), type('BadSink', (), {'record_event': 1})()])
def test_tracked_target_requires_callable_sink_before_database_creation(tmp_path, sink):
    path = tmp_path / 'must-not-exist.sqlite3'
    with pytest.raises(CoordinationError, match='callable'):
        SecureEventBus(str(path), memory_sink=sink, delivery_target=TARGET)
    assert not path.exists() and list(tmp_path.iterdir()) == []


@pytest.mark.parametrize('wrapper', ['urn:uuid:{}', '{{{}}}'])
def test_direct_admitted_uuid_forms_can_lookup_exact_tracking_record(wrapper):
    from dataclasses import replace
    import uuid

    sink = Sink()
    bus = configured(sink=sink)
    original = publish(bus)
    event_id = wrapper.format(uuid.uuid4())
    signed = replace(original, event_id=event_id, idempotency_key='uuid-alias-synthetic',
                     sequence=2).sign('w' * 32)
    assert bus.accept(signed) is True
    record = bus.delivery_record(event_id, target_id=TARGET)
    assert record['event_id'] == event_id and record['status'] == 'callback_returned'
    assert len(sink.calls) == 2
    bus.close()


def test_failed_sql_attempt_marker_commit_does_not_invoke_callback():
    sink = Sink()
    bus = configured(sink=sink)
    bus.db.execute("""CREATE TRIGGER synthetic_marker_failure BEFORE UPDATE ON coordination_outbox
                      WHEN NEW.status='attempting' BEGIN SELECT RAISE(ABORT,'synthetic failure'); END""")
    bus.db.commit()
    with pytest.raises(CommittedDeliveryError) as caught:
        publish(bus)
    assert isinstance(caught.value.__cause__, sqlite3.IntegrityError)
    assert bus.delivery_record(caught.value.event_id, target_id=TARGET)['status'] == 'pending'
    assert sink.calls == [] and bus.db.in_transaction is False
    bus.close()


def test_optout_missing_sink_method_keeps_postcommit_unknown_behavior():
    bus = configured(sink=object(), target=None)
    with pytest.raises(CommittedDeliveryError) as caught:
        publish(bus)
    assert caught.value.committed and caught.value.target_id is None
    assert len(bus.events('lab')) == 1
    assert bus.delivery_record(caught.value.event_id, target_id=TARGET) is None
    bus.close()
