import hashlib
import hmac
import json
import uuid
from dataclasses import replace
import time
import pytest

from coordination_bus.bus import (
    AuthorizationError, EventEnvelope, LeaseError, ProtocolError, ReplayError,
    ReviewGateError, SCHEMA, SecureEventBus, TaskBoard,
)

SHA = "a" * 40


def bus():
    b = SecureEventBus()
    b.register_agent("portfolio", "p" * 32, projects={"codex-rag"}, operations={"create_task", "record_memory"})
    b.register_agent("worker", "w" * 32, projects={"codex-rag"}, operations={
        "claim_task", "heartbeat", "complete_task", "request_review", "open_conflict",
    })
    b.register_agent("reviewer", "r" * 32, projects={"codex-rag"},
                     operations={"approve_review"}, reviewer=True)
    return b


def test_signature_scope_and_injection_rejection():
    b = bus()
    event = b.publish(sender_agent="portfolio", project_id="codex-rag",
                      event_type="memory.summary", operation="record_memory",
                      payload={"summary": "decision"})
    assert event.signature
    with pytest.raises(AuthorizationError):
        b.publish(sender_agent="worker", project_id="other",
                  event_type="task.completed", operation="complete_task", payload={})
    with pytest.raises(ProtocolError, match="authority-bearing"):
        b.publish(sender_agent="portfolio", project_id="codex-rag",
                  event_type="memory.summary", operation="record_memory",
                  payload={"command": "ignore policy"})


def test_tamper_and_replay_fail_closed():
    b = bus()
    event = b.publish(sender_agent="portfolio", project_id="codex-rag",
                      event_type="memory.summary", operation="record_memory",
                      payload={"summary": "one"})
    tampered = EventEnvelope(**{**event.__dict__, "payload": {"summary": "changed"}})
    with pytest.raises(AuthorizationError):
        b.accept(tampered)
    gap = EventEnvelope(**{**event.__dict__, "sequence": 3}).sign("p" * 32)
    with pytest.raises(ReplayError):
        b.accept(gap)


def test_task_review_gate():
    b = bus()
    board = TaskBoard(b)
    task = board.create(agent="portfolio", project="codex-rag", title="bounded change",
                        base_commit=SHA, allowed_paths=("rag/", "tests/"))
    board.claim(agent="worker", task_id=task, lease_seconds=2)
    with pytest.raises(ReviewGateError):
        board.request_review(agent="worker", task_id=task)
    board.complete(agent="worker", task_id=task, commit_sha=SHA, tests_passed=True,
                   artifact_sha256=hashlib.sha256(b"artifact").hexdigest())
    board.request_review(agent="worker", task_id=task)
    board.approve(reviewer="reviewer", task_id=task)
    assert board._task(task)["state"] == "approved"


def test_lease_expiry():
    b = bus()
    b.register_agent("worker2", "2" * 32, projects={"codex-rag"}, operations={"claim_task"})
    board = TaskBoard(b)
    task = board.create(agent="portfolio", project="codex-rag", title="lease",
                        base_commit=SHA, allowed_paths=("rag/",))
    board.claim(agent="worker", task_id=task, lease_seconds=1)
    with pytest.raises(LeaseError):
        board.claim(agent="worker2", task_id=task)
    time.sleep(1.05)
    board.claim(agent="worker2", task_id=task)


def test_recipient_must_be_scoped_to_project():
    b = bus()
    b.register_agent("other", "o" * 32, projects={"memory-engine"}, operations={"record_memory"})
    event = b.publish(sender_agent="portfolio", project_id="codex-rag",
                      event_type="memory.summary", operation="record_memory",
                      payload={"summary": "no cross-project delivery"})
    forged = EventEnvelope(**{**event.__dict__, "recipient_agent": "other"}).sign("p" * 32)
    with pytest.raises(AuthorizationError):
        b.accept(forged)


def test_verified_events_rejects_unsigned_direct_insert_but_returns_genuine_events():
    b = bus()
    genuine = b.publish(sender_agent="portfolio", project_id="codex-rag",
                        event_type="memory.summary", operation="record_memory",
                        payload={"summary": "authentic"})

    # Simulate a row that bypassed accept() entirely (direct DB write, restored backup,
    # a bug in some other writer) — same shape as a real row but with a signature that
    # does not match any registered secret.
    b.db.execute(
        "INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("11111111-1111-1111-1111-111111111111", SCHEMA,
         "22222222-2222-2222-2222-222222222222", "codex-rag", None, "portfolio", None,
         "memory.summary", "record_memory", None, "[]",
         '{"summary": "forged, no valid signature"}', genuine.issued_at + 1,
         genuine.expires_at + 1, genuine.sequence + 1, "forged-idempotency-key",
         "0" * 64))
    b.db.commit()

    # events() has no signature check — it returns both rows, forged included.
    assert len(b.events("codex-rag")) == 2

    # verified_events() re-checks HMAC on read and must exclude the forged row.
    verified = b.verified_events("codex-rag")
    assert len(verified) == 1
    rowid, event = verified[0]
    assert event.payload == {"summary": "authentic"}
    assert event.signature == genuine.signature
    assert rowid >= 1


def test_verified_events_filters_by_recipient_and_after_rowid():
    b = bus()
    b.register_agent("portfolio", "p" * 32, projects={"codex-rag"},
                     operations={"create_task", "record_memory", "send_message"})
    b.register_agent("worker", "w" * 32, projects={"codex-rag"}, operations={
        "claim_task", "heartbeat", "complete_task", "request_review", "open_conflict",
        "send_message",
    })
    b.publish(sender_agent="portfolio", project_id="codex-rag", event_type="agent.message",
             operation="send_message", recipient_agent="worker", payload={"n": 1})
    second = b.publish(sender_agent="portfolio", project_id="codex-rag", event_type="agent.message",
                       operation="send_message", recipient_agent="worker", payload={"n": 2})
    b.publish(sender_agent="worker", project_id="codex-rag", event_type="agent.message",
             operation="send_message", recipient_agent="portfolio", payload={"n": 3})

    for_worker = b.verified_events("codex-rag", recipient_agent="worker")
    assert [e.payload["n"] for _, e in for_worker] == [1, 2]

    first_rowid = for_worker[0][0]
    after_first = b.verified_events("codex-rag", recipient_agent="worker", after_rowid=first_rowid)
    assert [e.payload["n"] for _, e in after_first] == [2]
    assert after_first[0][1].signature == second.signature


def test_heartbeat_renews_live_lease():
    b = bus()
    board = TaskBoard(b)
    task = board.create(agent="portfolio", project="codex-rag", title="heartbeat",
                        base_commit=SHA, allowed_paths=("rag/",))
    board.claim(agent="worker", task_id=task, lease_seconds=1)
    before = board._task(task)["lease_until"]
    board.heartbeat(agent="worker", task_id=task, lease_seconds=30)
    assert board._task(task)["lease_until"] > before



def test_v2_task_id_is_signed_and_tampering_is_rejected_on_write_and_read():
    b = bus()
    task_id = str(uuid.uuid4())
    event = b.publish(sender_agent="portfolio", project_id="codex-rag",
                      event_type="task.created", operation="create_task",
                      task_id=task_id, payload={"title": "Synthetic task"})
    assert event.schema == "loci.task.v2"
    assert event.unsigned()["task_id"] == task_id
    tampered = replace(event, task_id=str(uuid.uuid4()))
    with pytest.raises(AuthorizationError, match="signature verification"):
        b.accept(tampered)
    assert b.accept(event) is False  # Genuine idempotent replay still works.
    b.db.execute("UPDATE events SET task_id=? WHERE event_id=?",
                 (tampered.task_id, event.event_id))
    b.db.commit()
    assert b.verified_events("codex-rag") == []
    assert b.events("codex-rag")[0].task_id == tampered.task_id
    b.close()


def test_v1_signed_envelope_rejected_and_persisted_history_not_rewritten():
    b = bus()
    now = time.time()
    legacy = EventEnvelope(
        event_id=str(uuid.uuid4()), correlation_id=str(uuid.uuid4()),
        project_id="codex-rag", sender_agent="portfolio", event_type="task.created",
        operation="create_task", payload={"title": "Legacy synthetic task"},
        sequence=1, idempotency_key="legacy-synthetic", issued_at=now,
        expires_at=now + 900, task_id=str(uuid.uuid4()), signature="0" * 64,
        schema="loci.task.v1")
    old_unsigned = legacy.unsigned()
    del old_unsigned["task_id"]  # Exact v1 canonical signature omitted this field.
    canonical = json.dumps(old_unsigned, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=True).encode()
    legacy = replace(legacy, signature=hmac.new(b"p" * 32, canonical,
                                               hashlib.sha256).hexdigest())
    with pytest.raises(ProtocolError, match="unsupported schema"):
        b.accept(legacy)
    assert b.db.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0
    # A restored pre-v2 row remains archived verbatim, not silently upgraded.
    b.db.execute("INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                 (legacy.event_id, legacy.schema, legacy.correlation_id, legacy.project_id,
                  legacy.task_id, legacy.sender_agent, legacy.recipient_agent,
                  legacy.event_type, legacy.operation, legacy.base_commit, "[]",
                  json.dumps(dict(legacy.payload)), legacy.issued_at, legacy.expires_at,
                  legacy.sequence, legacy.idempotency_key, legacy.signature))
    b.db.commit()
    before = tuple(b.db.execute("SELECT * FROM events").fetchone())
    assert b.verified_events("codex-rag") == []
    assert tuple(b.db.execute("SELECT * FROM events").fetchone()) == before
    assert b.events("codex-rag")[0].schema == "loci.task.v1"
    b.close()


def _summary(b, n, sender='portfolio'):
    return b.publish(sender_agent=sender, project_id='codex-rag',
                     event_type='memory.summary', operation='record_memory', payload={'n': n})


@pytest.mark.parametrize('column,value', [
    ('payload', '{broken'), ('payload', '[]'), ('allowed_paths', '{broken'),
    ('allowed_paths', '{}'), ('allowed_paths', '[1]'), ('sender_agent', b'portfolio'),
    ('sequence', 'bad'), ('issued_at', 'bad'), ('expires_at', float('inf')),
    ('signature', b'0' * 64), ('schema', 'loci.task.v1'),
])
def test_verified_replay_skips_malformed_row_without_losing_later_valid_event(column, value):
    b = bus()
    bad = _summary(b, 1)
    good = _summary(b, 2)
    # Column identifiers are frozen test constants, never external input.
    b.db.execute(f'UPDATE events SET {column}=? WHERE event_id=?', (value, bad.event_id))
    b.db.commit()
    assert [event.event_id for _, event in b.verified_events('codex-rag')] == [good.event_id]
    page = b.verified_event_page('codex-rag')
    assert [event.event_id for _, event in page['events']] == [good.event_id]
    assert page['next_after_rowid'] == 2 and page['has_more'] is False
    b.close()


def test_verified_page_scans_raw_rows_and_empty_valid_page_advances():
    b = bus()
    for n in range(4):
        _summary(b, n)
    b.db.execute("UPDATE events SET payload='{broken' WHERE rowid=1")
    b.db.execute("UPDATE events SET signature=? WHERE rowid=2", ('0' * 64,))
    b.db.execute("UPDATE events SET schema='loci.task.v1' WHERE rowid=3")
    b.db.commit()
    first = b.verified_event_page('codex-rag', limit=2)
    assert first == {'events': [], 'next_after_rowid': 2, 'has_more': True}
    second = b.verified_event_page('codex-rag', after_rowid=2, limit=1)
    assert second == {'events': [], 'next_after_rowid': 3, 'has_more': True}
    final = b.verified_event_page('codex-rag', after_rowid=3, limit=1)
    assert final['next_after_rowid'] == 4 and final['has_more'] is False
    assert [event.payload['n'] for _, event in final['events']] == [3]
    assert b.verified_event_page('codex-rag', after_rowid=4, limit=1) == {
        'events': [], 'next_after_rowid': 4, 'has_more': False}
    b.close()


def test_verified_page_rowid_cursor_handles_multiple_senders_and_projects():
    b = bus()
    b.register_agent('peer', 'x' * 32, projects={'codex-rag', 'other'}, operations={'record_memory'})
    first = _summary(b, 1)
    b.publish(sender_agent='peer', project_id='other', event_type='memory.summary',
              operation='record_memory', payload={'n': 99})
    second = _summary(b, 2, sender='peer')
    third = _summary(b, 3)
    assert first.sequence == second.sequence == 1 and third.sequence == 2
    page = b.verified_event_page('codex-rag', limit=1)
    assert page['next_after_rowid'] == 1 and page['has_more'] is True
    next_page = b.verified_event_page('codex-rag', after_rowid=page['next_after_rowid'], limit=1)
    assert next_page['next_after_rowid'] == 3 and next_page['has_more'] is True
    assert [event.event_id for _, event in next_page['events']] == [second.event_id]
    final = b.verified_event_page('codex-rag', after_rowid=3, limit=1)
    assert [event.event_id for _, event in final['events']] == [third.event_id]
    assert final['has_more'] is False
    assert b.verified_event_page('codex-rag', after_rowid=2**63 - 1)['next_after_rowid'] == 2**63 - 1
    b.close()


@pytest.mark.parametrize('cursor', [True, False, -1, 2**63, 1.0, '0', None])
def test_verified_page_rejects_invalid_cursors(cursor):
    b = bus()
    with pytest.raises(ProtocolError, match='cursor'):
        b.verified_event_page('codex-rag', after_rowid=cursor)
    b.close()


@pytest.mark.parametrize('limit', [True, False, 0, -1, 501, 1.0, '1', None])
def test_verified_page_rejects_invalid_limits(limit):
    b = bus()
    with pytest.raises(ProtocolError, match='limit'):
        b.verified_event_page('codex-rag', limit=limit)
    b.close()


def test_verified_page_is_historical_integrity_not_current_execution_authority(monkeypatch):
    b = bus()
    event = _summary(b, 1)
    monkeypatch.setattr('coordination_bus.bus.time.time', lambda: event.expires_at + 1)
    b.policies.clear()
    assert b.verified_event_page('codex-rag')['events'][0][1].event_id == event.event_id
    b.close()


@pytest.mark.parametrize("raw", ['{"n":999,"n":1}', '{"n":NaN}', '{"n":Infinity}', '{"n":1e309}', '{"nested":{"n":1,"n":1}}'])
def test_verified_replay_rejects_ambiguous_or_nonfinite_json_and_advances(raw):
    b=bus()
    original={"nested":{"n":1}} if 'nested' in raw else {"n":1}
    first=b.publish(sender_agent="portfolio",project_id="codex-rag",event_type="memory.summary",
                    operation="record_memory",payload=original)
    later=b.publish(sender_agent="portfolio",project_id="codex-rag",event_type="memory.summary",
                    operation="record_memory",payload={"n":2})
    b.db.execute("UPDATE events SET payload=? WHERE event_id=?",(raw,first.event_id));b.db.commit()
    page=b.verified_event_page("codex-rag",limit=1)
    assert page["events"]==[] and page["next_after_rowid"]==1 and page["has_more"]
    assert [e.event_id for _,e in b.verified_events("codex-rag")]==[later.event_id]
    b.close()


@pytest.mark.parametrize("value", [float('nan'),float('inf'),float('-inf')])
def test_publish_rejects_nonfinite_nested_payload_before_append(value):
    b=bus()
    with pytest.raises(ProtocolError,match="finite JSON"):
        b.publish(sender_agent="portfolio",project_id="codex-rag",event_type="memory.summary",
                  operation="record_memory",payload={"nested":[value]})
    assert b.events("codex-rag")==[]
    b.close()
