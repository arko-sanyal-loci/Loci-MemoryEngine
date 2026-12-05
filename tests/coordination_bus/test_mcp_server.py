import pytest

from coordination_bus import mcp_server as coordination_mcp
from coordination_bus.bus import AuthorizationError, CoordinationError, EventEnvelope, ReplayError, SecureEventBus, TaskBoard
from coordination_bus.mcp_server import CoordinationRuntime

SHA = "a" * 40
CLAUDE_SECRET = "c" * 32
CODEX_SECRET = "d" * 32
PORTFOLIO_SECRET = "p" * 32
REVIEWER_SECRET = "r" * 32


def _runtime(bus, agent_id, operations, reviewer=False):
    return CoordinationRuntime(
        agent_id=agent_id,
        bus=bus,
        board=TaskBoard(bus),
        projects=frozenset({"codex-rag"}),
        operations=frozenset(operations),
        reviewer=reviewer,
    )


@pytest.fixture
def shared_runtime(tmp_path, monkeypatch):
    db = tmp_path / "coordination.sqlite3"
    bus = SecureEventBus(str(db))
    bus.register_agent("claude-code", CLAUDE_SECRET, projects={"codex-rag"},
                       operations={"send_message"})
    bus.register_agent("codex", CODEX_SECRET, projects={"codex-rag"},
                       operations={"send_message", "claim_task", "complete_task",
                                   "request_review"})
    bus.register_agent("portfolio", PORTFOLIO_SECRET, projects={"codex-rag"},
                       operations={"create_task"})
    bus.register_agent("reviewer", REVIEWER_SECRET, projects={"codex-rag"},
                       operations={"approve_review"}, reviewer=True)
    runtime = _runtime(bus, "claude-code", {"send_message"})
    monkeypatch.setattr(coordination_mcp, "_runtime", runtime)
    yield bus
    bus.close()


def test_cross_agent_message_is_scoped_and_integrity_checked(shared_runtime, monkeypatch):
    event = coordination_mcp.coordination_send_message(
        "codex-rag", "codex", "The bounded test completed."
    )
    assert event["event_type"] == "agent.message"
    assert event["recipient_agent"] == "codex"

    monkeypatch.setattr(
        coordination_mcp, "_runtime", _runtime(shared_runtime, "codex", {"send_message"})
    )
    visible = coordination_mcp.coordination_read_events_v2("codex-rag")["events"]
    assert any(item["event_id"] == event["event_id"] for item in visible)

    original = shared_runtime.events("codex-rag")[0]
    tampered = EventEnvelope(**{**original.__dict__, "payload": {"message": "forged"}}).sign(
        CLAUDE_SECRET
    )
    with pytest.raises((AuthorizationError, ReplayError)):
        shared_runtime.accept(tampered)

    monkeypatch.setattr(
        coordination_mcp, "_runtime", _runtime(shared_runtime, "claude-code", {"send_message"})
    )
    with pytest.raises(AuthorizationError):
        coordination_mcp.coordination_read_events_v2("other-project")


def test_mcp_task_flow_requires_review(shared_runtime, monkeypatch):
    monkeypatch.setattr(
        coordination_mcp, "_runtime", _runtime(shared_runtime, "portfolio", {"create_task"})
    )
    task = coordination_mcp.coordination_create_task(
        "codex-rag", "MCP adapter", SHA, ["rag/", "tests/"]
    )
    assert task["state"] == "ready"

    monkeypatch.setattr(
        coordination_mcp, "_runtime",
        _runtime(shared_runtime, "codex", {
            "claim_task", "complete_task", "request_review", "send_message"
        }),
    )
    assert coordination_mcp.coordination_claim_task(task["task_id"])["state"] == "claimed"
    completed = coordination_mcp.coordination_complete_task(
        task["task_id"], SHA, True
    )
    assert completed["state"] == "completed"
    pending = coordination_mcp.coordination_request_review(task["task_id"])
    assert pending["review_status"] == "pending"

    monkeypatch.setattr(
        coordination_mcp, "_runtime",
        _runtime(shared_runtime, "reviewer", {"approve_review"}, reviewer=True),
    )
    approved = coordination_mcp.coordination_approve_review(task["task_id"])
    assert approved["state"] == "approved"

def test_mcp_tool_discovery():
    import asyncio

    # mcp v2 changed the FastMCP API; skip if the installed version is incompatible
    try:
        from mcp.server.fastmcp import FastMCP  # noqa: F401
    except (ImportError, ModuleNotFoundError):
        pytest.skip("mcp<2 required (FastMCP API): pip install 'mcp<2'")

    assert isinstance(coordination_mcp.mcp, FastMCP)
    tools = asyncio.run(coordination_mcp.mcp.list_tools())
    names = {tool.name for tool in tools}
    assert {
        "coordination_identity",
        "coordination_send_message",
        "coordination_claim_task",
        "coordination_complete_task",
        "coordination_request_review",
        "coordination_approve_review",
        "coordination_list_events",
        "coordination_read_events_v2",
    }.issubset(names)


def test_legacy_sequence_reader_requires_explicit_migration(shared_runtime):
    for cursor in (0, 10):
        with pytest.raises(CoordinationError, match="coordination_read_events_v2"):
            coordination_mcp.coordination_list_events("codex-rag", cursor)


def test_mcp_cursor_handles_different_senders_with_same_sequence(shared_runtime, monkeypatch):
    a=shared_runtime.publish(sender_agent="claude-code", project_id="codex-rag",
        event_type="agent.message", operation="send_message", recipient_agent="codex", payload={"message":"fixture-a"})
    b=shared_runtime.publish(sender_agent="codex", project_id="codex-rag",
        event_type="agent.message", operation="send_message", recipient_agent="claude-code", payload={"message":"fixture-b"})
    assert a.sequence==b.sequence==1
    first=coordination_mcp.coordination_read_events_v2("codex-rag", limit=1)
    assert first["schema"]=="loci.coordination.read.v2" and first["has_more"]
    assert [e["event_id"] for e in first["events"]]==[a.event_id]
    second=coordination_mcp.coordination_read_events_v2("codex-rag", after_rowid=first["next_after_rowid"],limit=1)
    assert [e["event_id"] for e in second["events"]]==[b.event_id]
    assert second["events"][0]["cursor_rowid"]==second["next_after_rowid"]
    assert not second["has_more"] and second["historical_integrity_only"]


def test_hidden_recipient_and_corrupt_rows_advance_cursor_without_delivery(shared_runtime, monkeypatch):
    hidden=shared_runtime.publish(sender_agent="claude-code", project_id="codex-rag",
        event_type="agent.message", operation="send_message", recipient_agent="portfolio", payload={"message":"hidden-fixture"})
    corrupt=shared_runtime.publish(sender_agent="claude-code", project_id="codex-rag",
        event_type="agent.message", operation="send_message", recipient_agent="codex", payload={"message":"corrupt-fixture"})
    valid=shared_runtime.publish(sender_agent="claude-code", project_id="codex-rag",
        event_type="agent.message", operation="send_message", recipient_agent="codex", payload={"message":"valid-fixture"})
    shared_runtime.db.execute("UPDATE events SET payload=? WHERE event_id=?", ('{bad',corrupt.event_id));shared_runtime.db.commit()
    monkeypatch.setattr(coordination_mcp,"_runtime",_runtime(shared_runtime,"codex",{"send_message"}))
    cursor=0
    for _ in range(2):
        page=coordination_mcp.coordination_read_events_v2("codex-rag",after_rowid=cursor,limit=1)
        assert page["events"]==[] and page["next_after_rowid"]>cursor and page["has_more"]
        cursor=page["next_after_rowid"]
    final=coordination_mcp.coordination_read_events_v2("codex-rag",after_rowid=cursor,limit=1)
    assert [e["event_id"] for e in final["events"]]==[valid.event_id]
    assert hidden.event_id not in str(final) and not final["has_more"]


def test_mcp_rechecks_local_project_policy_before_return(shared_runtime,monkeypatch):
    original=shared_runtime.verified_event_page
    def revoke_after_read(*args,**kwargs):
        page=original(*args,**kwargs)
        del shared_runtime.policies["claude-code"]
        return page
    monkeypatch.setattr(shared_runtime,"verified_event_page",revoke_after_read)
    with pytest.raises(AuthorizationError):coordination_mcp.coordination_read_events_v2("codex-rag")
