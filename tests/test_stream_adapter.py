import unittest
from rag.stream_adapter import ConversationStreamAdapter

class FakeJournal:
    def __init__(self, granted=False):
        self.granted = granted
        self.calls = []
    def consent_status(self):
        return {"user": {"granted": self.granted, "consent_version": 1}}
    def append_features(self, scope, features, *, source, occurred_at=None, expected_consent_version=None):
        self.calls.append((scope, dict(features), source, occurred_at))
        return {"event_hash": "a" * 64}

class StreamAdapterTests(unittest.TestCase):
    def event(self, kind, **extra):
        return {"type": kind, "conversation_id": "c1", "turn_id": "t1", **extra}
    def test_delta_content_never_reaches_journal(self):
        journal = FakeJournal(True); adapter = ConversationStreamAdapter(journal)
        adapter.accept(self.event("turn_started"))
        adapter.accept(self.event("turn_delta", text="private transcript", prompt="secret"))
        self.assertEqual(journal.calls, [])
        result = adapter.accept(self.event("turn_completed", event_id="e1", derived_features={"tone":"calm"}))
        self.assertEqual(result["status"], "journaled")
        self.assertEqual(journal.calls, [("user", {"tone":"calm"}, "conversation_stream", None)])
    def test_consent_off_discards_completion(self):
        journal = FakeJournal(False); adapter = ConversationStreamAdapter(journal)
        adapter.accept(self.event("turn_started"))
        result = adapter.accept(self.event("turn_completed", event_id="e1", derived_features={"topic":"work"}))
        self.assertEqual(result["status"], "consent_required")
        self.assertFalse(journal.calls)
    def test_cancelled_or_incomplete_turn_is_not_journaled(self):
        journal = FakeJournal(True); adapter = ConversationStreamAdapter(journal)
        adapter.accept(self.event("turn_started"))
        self.assertEqual(adapter.accept(self.event("turn_cancelled"))["journaled"], False)
        adapter.accept(self.event("turn_started"))
        self.assertEqual(adapter.accept(self.event("turn_completed", event_id="e2"))["status"], "no_features")
        self.assertFalse(journal.calls)
    def test_duplicate_completion_is_ignored(self):
        journal = FakeJournal(True); adapter = ConversationStreamAdapter(journal)
        adapter.accept(self.event("turn_started"))
        args = self.event("turn_completed", event_id="e3", derived_features={"topic":"work"})
        self.assertEqual(adapter.accept(args)["status"], "journaled")
        adapter.accept(self.event("turn_started"))
        self.assertEqual(adapter.accept(args)["status"], "duplicate")
        self.assertEqual(len(journal.calls), 1)
    def test_invalid_scope_and_dedupe_limit_rejected(self):
        with self.assertRaises(ValueError): ConversationStreamAdapter(FakeJournal(), scope="public")
        with self.assertRaises(ValueError): ConversationStreamAdapter(FakeJournal(), dedupe_limit=0)

if __name__ == "__main__":
    unittest.main()
