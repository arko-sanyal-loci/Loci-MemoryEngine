"""Synthetic SQLite state/event atomicity; no queue/consent or external exactly-once claim."""
from concurrent.futures import ThreadPoolExecutor
import threading

import pytest

from coordination_bus.bus import (
    CommittedDeliveryError, CoordinationError, LeaseError, OPS, SecureEventBus, TaskBoard,
)

SHA = 'a' * 40


def configured(path=':memory:', sink=None):
    bus = SecureEventBus(str(path), memory_sink=sink)
    for name in ('creator', 'worker-a', 'worker-b', 'reviewer'):
        bus.register_agent(name, name * 32, projects={'lab'}, operations=set(OPS),
                           reviewer=name == 'reviewer')
    return bus, TaskBoard(bus)


def create(board):
    return board.create(agent='creator', project='lab', title='Synthetic change',
                        base_commit=SHA, allowed_paths=('tests/',))


def snapshot(bus):
    return tuple(tuple(tuple(row) for row in bus.db.execute(f'SELECT * FROM {table} ORDER BY rowid'))
                 for table in ('tasks', 'events', 'conflicts'))


@pytest.mark.parametrize('operation', ['create', 'claim', 'heartbeat', 'complete',
                                        'request_review', 'approve', 'open_conflict'])
def test_every_task_mutation_rolls_back_with_event_on_publish_failure(monkeypatch, operation):
    bus, board = configured()
    task = None if operation == 'create' else create(board)
    if operation in ('heartbeat', 'complete', 'request_review', 'approve', 'open_conflict'):
        board.claim(agent='worker-a', task_id=task)
    if operation in ('request_review', 'approve'):
        board.complete(agent='worker-a', task_id=task, commit_sha=SHA, tests_passed=True)
    if operation == 'approve':
        board.request_review(agent='worker-a', task_id=task)
    before = snapshot(bus)
    original = bus.publish

    def fail_after_insert(**kwargs):
        original(**kwargs)
        raise RuntimeError('synthetic failure after event insert')

    monkeypatch.setattr(bus, 'publish', fail_after_insert)
    actions = {
        'create': lambda: create(board),
        'claim': lambda: board.claim(agent='worker-a', task_id=task),
        'heartbeat': lambda: board.heartbeat(agent='worker-a', task_id=task),
        'complete': lambda: board.complete(agent='worker-a', task_id=task,
                                           commit_sha=SHA, tests_passed=True),
        'request_review': lambda: board.request_review(agent='worker-a', task_id=task),
        'approve': lambda: board.approve(reviewer='reviewer', task_id=task),
        'open_conflict': lambda: board.open_conflict(agent='worker-a', task_id=task,
                                                     details={'reason': 'Synthetic conflict'}),
    }
    with pytest.raises(RuntimeError, match='after event insert'):
        actions[operation]()
    assert snapshot(bus) == before
    assert bus.db.in_transaction is False
    monkeypatch.setattr(bus, 'publish', original)
    actions[operation]()  # A failed operation does not poison later transactions.
    bus.close()


def test_independent_connections_claim_race_has_one_winner(tmp_path):
    first, board_a = configured(tmp_path / 'queue.sqlite3')
    second, board_b = configured(tmp_path / 'queue.sqlite3')
    task = create(board_a)
    barrier = threading.Barrier(2)

    def attempt(board, agent):
        barrier.wait(timeout=2)
        try:
            board.claim(agent=agent, task_id=task)
            return agent
        except LeaseError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(attempt, board_a, 'worker-a')
        b = pool.submit(attempt, board_b, 'worker-b')
        results = [a.result(timeout=3), b.result(timeout=3)]
    winners = [winner for winner in results if winner]
    assert len(winners) == 1
    assert board_a._task(task)['owner'] == winners[0]
    events = first.events('lab')
    assert len([event for event in events if event.event_type == 'task.claimed']) == 1
    first.close()
    second.close()


def test_same_instance_concurrent_publish_serializes_sequences():
    bus, _ = configured()

    def publish(n):
        return bus.publish(sender_agent='creator', project_id='lab', event_type='agent.message',
                           operation='send_message', payload={'n': n})

    with ThreadPoolExecutor(max_workers=8) as pool:
        events = list(pool.map(publish, range(32)))
    assert sorted(event.sequence for event in events) == list(range(1, 33))
    assert len(bus.verified_events('lab')) == 32
    bus.close()


def test_same_instance_reader_cannot_see_partial_task_before_rollback(monkeypatch):
    bus, board = configured()
    inserted = threading.Event()
    release = threading.Event()
    reader_started = threading.Event()
    task_id = '11111111-1111-1111-1111-111111111111'

    def block_publish(**kwargs):
        inserted.set()
        assert release.wait(timeout=2)
        raise RuntimeError('rollback synthetic task')

    monkeypatch.setattr(bus, 'publish', block_publish)

    def writer():
        return board.create(agent='creator', project='lab', title='Pending synthetic task',
                            base_commit=SHA, allowed_paths=(), task_id=task_id)

    def reader():
        reader_started.set()
        return board._task(task_id)

    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = pool.submit(writer)
        assert inserted.wait(timeout=1)
        reading = pool.submit(reader)
        assert reader_started.wait(timeout=1)
        assert not reading.done()
        release.set()
        with pytest.raises(RuntimeError, match='rollback'):
            pending.result(timeout=2)
        with pytest.raises(CoordinationError, match='task not found'):
            reading.result(timeout=2)
    assert bus.events('lab') == []
    bus.close()


def test_unmanaged_transaction_is_rejected_without_committing_or_rolling_back():
    bus, board = configured()
    task = create(board)
    bus.db.execute("UPDATE tasks SET title='Caller-owned uncommitted' WHERE task_id=?", (task,))
    for operation in (lambda: board.claim(agent='worker-a', task_id=task),
                      lambda: bus.events('lab'), lambda: bus.verified_events('lab'),
                      lambda: bus.verified_event_page('lab'), lambda: board._task(task),
                      lambda: TaskBoard(bus)):
        with pytest.raises(CoordinationError, match='unmanaged'):
            operation()
        assert bus.db.in_transaction is True
        assert bus.db.execute('SELECT title FROM tasks').fetchone()[0] == 'Caller-owned uncommitted'
    bus.db.rollback()
    assert board._task(task)['title'] == 'Synthetic change'
    bus.close()


def test_sink_failure_reports_committed_state_and_does_not_replay_sink():
    class FailingSink:
        calls = 0
        bus = None
        board = None

        def record_event(self, event):
            self.calls += 1
            assert self.bus.db.in_transaction is False
            # Another thread must acquire the shared-instance lock during callback.
            with ThreadPoolExecutor(max_workers=1) as pool:
                row = pool.submit(self.board._task, event.task_id).result(timeout=1)
            assert row['state'] == 'completed'
            raise RuntimeError('external acknowledgement lost')

    sink = FailingSink()
    bus, board = configured(sink=sink)
    sink.bus, sink.board = bus, board
    task = create(board)
    board.claim(agent='worker-a', task_id=task)
    with pytest.raises(CommittedDeliveryError) as caught:
        board.complete(agent='worker-a', task_id=task, commit_sha=SHA, tests_passed=True)
    error = caught.value
    assert error.committed is True and error.delivery_unknown is True
    assert error.task_id == task and error.project_id == 'lab'
    assert error.event_id in str(error) and task in str(error)
    assert board._task(task)['state'] == 'completed'
    event = next(event for event in bus.events('lab') if event.event_id == error.event_id)
    assert event.event_type == 'task.completed'
    assert bus.accept(event) is False
    assert sink.calls == 1
    bus.close()


@pytest.mark.parametrize('direct_accept', [False, True])
def test_deferred_sink_uses_detached_nested_payload_snapshot(direct_accept):
    from dataclasses import replace

    class SnapshotSink:
        delivered = None

        def record_event(self, event):
            self.delivered = event

    sink = SnapshotSink()
    bus, _ = configured(sink=sink)
    source = {'nested': [{'value': 'accepted original'}]}
    with bus._transaction():
        event = bus.publish(sender_agent='creator', project_id='lab', event_type='memory.summary',
                            operation='record_memory', payload=source)
        if direct_accept:
            # The first accepted event belongs to this transaction too; the second
            # exercises the externally supplied signed-envelope boundary directly.
            import uuid
            event = replace(event, event_id=str(uuid.uuid4()), sequence=2,
                            idempotency_key='second-synthetic', payload=source).sign('creator' * 32)
            assert bus.accept(event) is True
        source['nested'][0]['value'] = 'caller mutation'
        event.payload['nested'][0]['value'] = 'returned/supplied event mutation'
        assert sink.delivered is None
    delivered = sink.delivered
    assert delivered.payload == {'nested': [{'value': 'accepted original'}]}
    stored = bus.events('lab')[-1]
    assert delivered.signature == stored.signature
    assert delivered.unsigned() == stored.unsigned()
    assert bus._verified_row(bus.db.execute('SELECT rowid,* FROM events ORDER BY rowid DESC').fetchone())
    bus.close()
