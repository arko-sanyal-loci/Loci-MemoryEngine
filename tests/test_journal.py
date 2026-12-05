import sqlite3

import pytest

from rag.journal import ConsentRequired, RagAppendixJournal


def make_journal(tmp_path):
    return RagAppendixJournal(str(tmp_path / "appendix.sqlite3"), half_life_days=30)


def test_profile_collection_is_off_until_explicit_consent(tmp_path):
    journal = make_journal(tmp_path)
    try:
        with pytest.raises(ConsentRequired):
            journal.append_features("user", {"routine": "morning"}, source="audio")
        assert journal.verify_chain()["entries"] == 0
    finally:
        journal.close()


def test_features_build_versioned_heat_profile_and_hash_chain(tmp_path):
    journal = make_journal(tmp_path)
    try:
        journal.grant_consent("environment", occurred_at=100)
        for at in (100, 200, 300):
            journal.append_features("environment", {"noise": "quiet", "light": 0.5},
                                    source="av_features", occurred_at=at)
        profile_event = journal.build_profile("environment", now=300)
        assert profile_event["event_type"] == "profile_version"
        profile = journal.get_profile("environment")
        assert profile["observation_count"] == 3
        assert {(item["feature"], item["value"]) for item in profile["patterns"]} == {
            ("noise", "quiet"), ("light", "num_0p500")
        }
        assert all(item["support"] == 3 and item["confidence"] >= 0.60
                   for item in profile["patterns"])
        assert journal.verify_chain()["valid"] is True
    finally:
        journal.close()


def test_revocation_hides_profile_and_new_consent_starts_new_epoch(tmp_path):
    journal = make_journal(tmp_path)
    try:
        journal.grant_consent("user", occurred_at=10)
        for at in (11, 12, 13):
            journal.append_features("user", {"breaks": "regular"}, source="interaction",
                                    occurred_at=at)
        journal.build_profile("user", now=14)
        journal.revoke_consent("user", occurred_at=15)
        assert journal.get_profile("user") is None
        with pytest.raises(ConsentRequired):
            journal.append_features("user", {"breaks": "regular"}, source="interaction")
        journal.grant_consent("user", occurred_at=20)
        assert journal.get_profile("user") is None
        assert journal.build_profile("user", now=21) is None
        assert journal.consent_status()["user"]["consent_version"] == 2
        assert journal.verify_chain()["valid"] is True
    finally:
        journal.close()


def test_journal_rejects_free_text_and_mutation(tmp_path):
    journal = make_journal(tmp_path)
    try:
        journal.grant_consent("user", occurred_at=1)
        with pytest.raises(ValueError, match="categorical token"):
            journal.append_features("user", {"comment": "my private conversation"},
                                    source="interaction")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            journal.conn.execute("UPDATE journal_events SET payload_json='{}' WHERE seq=1")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            journal.conn.execute("DELETE FROM journal_events WHERE seq=1")
        assert journal.verify_chain()["valid"] is True
    finally:
        journal.close()


def test_profile_scopes_are_isolated(tmp_path):
    journal = make_journal(tmp_path)
    try:
        journal.grant_consent("environment", occurred_at=1)
        for at in (2, 3, 4):
            journal.append_features("environment", {"noise": "quiet"}, source="av_features",
                                    occurred_at=at)
        assert journal.build_profile("environment", now=4) is not None
        assert journal.get_profile("user") is None
    finally:
        journal.close()


def test_audio_video_adapter_requires_environment_consent_and_drops_text(tmp_path):
    journal = make_journal(tmp_path)
    audio = {"track": "audio", "pts_us": 1_000_000,
             "data": {"rms": 0.04, "spectral_centroid_hz": 900}}
    try:
        with pytest.raises(ConsentRequired):
            journal.append_stream_event(audio, session_started_at=100)
        journal.grant_consent("environment", occurred_at=100)
        row = journal.append_stream_event(audio, session_started_at=100)
        assert row["occurred_at"] == 101
        assert journal.append_stream_event({"track": "caption", "pts_us": 0,
                                            "data": {"text": "private transcript"}}) is None
        video = {"track": "video", "pts_us": 2_000_000,
                 "data": {"object_id": "subject-123", "fidelity": "hot",
                          "change_reasons": ["focus"],
                          "families": {"motion": {"screen_speed": 0.2}}}}
        journal.append_stream_event(video, session_started_at=100)
        entries = journal.conn.execute(
            "SELECT payload_json FROM journal_events WHERE event_type='feature_observation'"
        ).fetchall()
        payloads = [row[0] for row in entries]
        assert all("subject-123" not in payload for payload in payloads)
        assert all("private transcript" not in payload for payload in payloads)
        assert journal.verify_chain()["valid"] is True
    finally:
        journal.close()


@pytest.mark.parametrize('recursive', [0, 1])
@pytest.mark.parametrize('collision', ['seq', 'rowid', '_rowid_', 'oid', 'event_id', 'event_hash'])
def test_replace_unique_collision_preserves_exact_history(tmp_path, recursive, collision):
    journal = make_journal(tmp_path)
    try:
        journal.grant_consent('user', occurred_at=100)
        journal.append_features('user', {'routine': 'morning'}, source='fixture', occurred_at=101)
        before = [tuple(row) for row in journal.conn.execute('SELECT * FROM journal_events ORDER BY seq')]
        chain = journal.verify_chain()
        row = dict(journal.conn.execute('SELECT * FROM journal_events ORDER BY seq LIMIT 1').fetchone())
        # All other unique values differ, so each individual constraint is exercised.
        values = dict(row, seq=999, event_id='different-event', event_hash='different-hash', payload_json='{}')
        if collision in ('seq','rowid','_rowid_','oid'):
            values.pop('seq')
            values[collision] = row['seq']
        else:
            values[collision] = row[collision]
        journal.conn.execute(f'PRAGMA recursive_triggers={recursive}')
        for operation in ('INSERT OR REPLACE', 'REPLACE', 'INSERT OR IGNORE'):
            with pytest.raises(sqlite3.IntegrityError, match='append-only'):
                journal.conn.execute(f"{operation} INTO journal_events ({','.join(values)}) VALUES ({','.join('?' for _ in values)})", tuple(values.values()))
            assert [tuple(r) for r in journal.conn.execute('SELECT * FROM journal_events ORDER BY seq')] == before
            assert journal.verify_chain() == chain
        # A rejected collision does not poison legitimate subsequent appends.
        journal.append_features('user', {'routine': 'evening'}, source='fixture', occurred_at=102)
        assert journal.verify_chain()['valid']
        assert journal.verify_chain()['entries'] == 3
    finally:
        journal.close()


@pytest.mark.parametrize('recursive', [0, 1])
def test_updates_deletes_and_reopen_upgrade(tmp_path, recursive):
    journal = make_journal(tmp_path)
    journal.grant_consent('user', occurred_at=100)
    # Simulate an earlier schema without the new guard, then reopen normally.
    journal.conn.execute('DROP TRIGGER journal_events_no_collision')
    journal.close()
    journal = make_journal(tmp_path)
    try:
        journal.conn.execute(f'PRAGMA recursive_triggers={recursive}')
        before = journal.verify_chain()
        for sql in ('UPDATE journal_events SET payload_json=\'{}\'', 'DELETE FROM journal_events', 'INSERT OR REPLACE INTO journal_events SELECT * FROM journal_events'):
            with pytest.raises(sqlite3.IntegrityError, match='append-only'):
                journal.conn.execute(sql)
            assert journal.verify_chain() == before
        journal.revoke_consent('user', occurred_at=101)
        assert journal.verify_chain()['valid']
        assert journal.verify_chain()['entries'] == 2
    finally:
        journal.close()


@pytest.mark.parametrize("payload", ['{"purpose":"changed"}', '{broken', '[]', 'null'])
def test_damaged_history_blocks_profile_consent_and_extension(tmp_path, payload):
    from rag.journal import JournalIntegrityError
    journal = make_journal(tmp_path)
    journal.grant_consent("user", occurred_at=1)
    for at in (2, 3, 4):
        journal.append_features("user", {"routine": "morning"}, source="fixture", occurred_at=at)
    journal.build_profile("user", now=5)
    # Simulate damaged legacy evidence, not an attacker-resistant trust anchor.
    journal.conn.execute("DROP TRIGGER journal_events_no_update")
    journal.conn.execute("UPDATE journal_events SET payload_json=? WHERE seq=1", (payload,))
    journal.close()
    journal = make_journal(tmp_path)
    try:
        before = [tuple(r) for r in journal.conn.execute("SELECT * FROM journal_events ORDER BY seq")]
        assert journal.verify_chain() == {"valid": False, "entries": 5, "bad_seq": 1}
        operations = [
            journal.consent_status,
            lambda: journal.get_profile("user"),
            lambda: journal.build_profile("user", now=6),
            lambda: journal.append_features("user", {"routine": "evening"}, source="fixture"),
            lambda: journal.grant_consent("environment"),
            lambda: journal.revoke_consent("user"),
            # Internal append also checks while holding the write lock.
            lambda: journal._append("feature_observation", "user", 1, {"features": {}}),
        ]
        for operation in operations:
            with pytest.raises(JournalIntegrityError):
                operation()
            assert not journal.conn.in_transaction
            assert [tuple(r) for r in journal.conn.execute("SELECT * FROM journal_events ORDER BY seq")] == before
    finally:
        journal.close()
