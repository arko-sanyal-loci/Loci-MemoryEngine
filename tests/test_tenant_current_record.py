"""Current-record citations do not require or disclose the history API."""
from dataclasses import replace
import hashlib
import json
import sqlite3

import pytest

from loci_engine.tenant_storage import Identity, IsolationError, TenantStore
from loci_engine.tenant_access import (
    AccessDenied, AccessPolicy, Grant, TenantAccess, VerifiedSession,
)


def make_store(tmp_path, principal='recipient', workspace='team', scope='work'):
    return TenantStore(tmp_path/'stores', Identity(principal, workspace, scope))


def damage_revision(store, revision_id, column, value):
    # Disposable corruption fixture; restore original guard before public reads.
    conn = sqlite3.connect(store.path)
    try:
        trigger = conn.execute("SELECT sql FROM sqlite_master WHERE name='revisions_no_update'").fetchone()[0]
        conn.execute('DROP TRIGGER revisions_no_update')
        conn.execute(f'UPDATE revisions SET {column}=? WHERE revision_id=?', (value, revision_id))
        conn.execute(trigger)
        conn.commit()
    finally:
        conn.close()


def test_latest_correction_returns_only_current_metadata_and_parent(tmp_path, monkeypatch):
    store = make_store(tmp_path)
    first = store.put('note:fixture', 'first historical fixture value', expected_parent=None)
    second = store.put('note:fixture', 'corrected fixture value', expected_parent=first)
    monkeypatch.setattr(store, 'history', lambda *a, **k: pytest.fail('history must not be loaded'))
    record = store.get_record('note:fixture')
    assert set(record) == {'record_id', 'revision_id', 'parent_id', 'value',
                           'content_sha256', 'recorded_at', 'provenance'}
    assert record['record_id'] == 'note:fixture'
    assert record['revision_id'] == second and record['parent_id'] == first
    assert record['value'] == 'corrected fixture value'
    assert record['content_sha256'] == hashlib.sha256(record['value'].encode()).hexdigest()
    assert record['provenance'] == 'application'
    assert 'first historical fixture value' not in json.dumps(record)
    assert store.get('note:fixture') == record['value']  # Existing API remains intact.
    assert store.get_record('note:absent') is None


def test_first_revision_and_missing_record_do_not_fabricate_metadata(tmp_path):
    store = make_store(tmp_path)
    assert store.get_record('note:absent') is None
    revision = store.put('note:first', 'first', expected_parent=None)
    record = store.get_record('note:first')
    assert record['revision_id'] == revision and record['parent_id'] is None


def test_owner_workspace_and_scope_remain_physical_boundaries(tmp_path):
    stores = [make_store(tmp_path), make_store(tmp_path, principal='other'),
              make_store(tmp_path, workspace='other'), make_store(tmp_path, scope='personal')]
    for i, store in enumerate(stores):
        store.put('note:same', f'fixture-{i}', personal_consent=store.identity.scope=='personal')
    assert [s.get_record('note:same', personal_consent=s.identity.scope=='personal')['value']
            for s in stores] == ['fixture-0', 'fixture-1', 'fixture-2', 'fixture-3']
    with pytest.raises(IsolationError):
        stores[-1].get_record('note:same', personal_consent=False)


@pytest.fixture
def access_fixture(tmp_path):
    grants = tuple(Grant('recipient', 'team', 'personal', op, 200) for op in ('get', 'put'))
    state = {'policy': AccessPolicy('issuer', 'subject', 'recipient', 'team', True, 200, False, grants)}
    def verify(credential):
        if credential != 'valid':
            raise ValueError('fixture credential unavailable')
        return VerifiedSession('issuer', 'subject', 200)
    access = TenantAccess(tmp_path/'stores', verify=verify,
                          policy=lambda *args: state['policy'], clock=lambda:100)
    return access, state


def test_current_metadata_needs_get_but_no_history_grant(access_fixture):
    access, _ = access_fixture
    first = access.put('valid', 'team', 'personal', 'note:fixture', 'old')
    latest = access.put('valid', 'team', 'personal', 'note:fixture', 'current', expected_parent=first)
    record = access.get_record('valid', 'team', 'personal', 'note:fixture',
                               expected_identity=Identity('recipient', 'team', 'personal'))
    assert record['revision_id'] == latest and record['parent_id'] == first
    with pytest.raises(AccessDenied):
        access.history('valid', 'team', 'personal', 'note:fixture')


def test_revoked_get_and_identity_changes_cannot_read_metadata(access_fixture):
    access, state = access_fixture
    access.put('valid', 'team', 'personal', 'note:fixture', 'current')
    original = state['policy']
    for changes in ({'grants': ()}, {'revoked': True},
                    {'grants': (Grant('recipient', 'team', 'personal', 'get', 200, True),)}):
        state['policy'] = replace(original, **changes)
        with pytest.raises(AccessDenied):
            access.get_record('valid', 'team', 'personal', 'note:fixture')
    state['policy'] = original
    with pytest.raises(AccessDenied):
        access.get_record('valid', 'team', 'personal', 'note:fixture',
                          expected_identity=Identity('other', 'team', 'personal'))
    for credential, workspace, scope in [('invalid', 'team', 'personal'),
                                         ('valid', 'other', 'personal'), ('valid', 'team', 'work')]:
        with pytest.raises(AccessDenied):
            access.get_record(credential, workspace, scope, 'note:fixture')


@pytest.mark.parametrize('mode', ['dangling', 'foreign_record', 'stale', 'missing'])
def test_damaged_latest_projection_fails_without_returning_other_record(tmp_path, mode):
    store = make_store(tmp_path)
    first = store.put('note:fixture', 'first')
    store.put('note:fixture', 'latest')
    foreign = store.put('note:other', 'other value must not leak')
    conn = sqlite3.connect(store.path)
    try:
        if mode == 'missing':
            conn.execute("DELETE FROM latest WHERE record_id='note:fixture'")
        else:
            revision = {'dangling': '0'*32, 'foreign_record': foreign, 'stale': first}[mode]
            conn.execute("UPDATE latest SET revision_id=? WHERE record_id='note:fixture'", (revision,))
        conn.commit()
    finally:
        conn.close()
    before = store.path.read_bytes()
    with pytest.raises(IsolationError):
        store.get_record('note:fixture')
    assert store.path.read_bytes() == before


@pytest.mark.parametrize('column,value', [
    ('content_sha256', '0'*64), ('content_sha256', 'not-a-hash'),
    ('value', 'tampered value without its hash'), ('value', b'invalid current text'),
    ('record_id', 'note:other'),
    ('parent_id', '0'*32), ('parent_id', 'not-a-revision'),
    ('recorded_at', 'not-a-date'), ('recorded_at', '2026-12-04T12:00:00'),
    ('recorded_at', 'x'*129), ('provenance', 'unsupported-provider'),
    ('provenance', '{"source":"bound-entries-v1","snapshot_sha256":"wrong"}'),
    ('provenance', '{"source":"bound-entries-v1","source":"bound-entries-v1","snapshot_sha256":"'+'a'*64+'"}'),
    ('provenance', 'x'*4097),
])
def test_damaged_current_metadata_or_hash_is_not_citation_material(tmp_path, column, value):
    store = make_store(tmp_path)
    first = store.put('note:fixture', 'first')
    latest = store.put('note:fixture', 'current', expected_parent=first)
    damage_revision(store, latest, column, value)
    before = store.path.read_bytes()
    with pytest.raises(IsolationError):
        store.get_record('note:fixture')
    assert store.path.read_bytes() == before


def test_parent_from_another_record_is_rejected(tmp_path):
    store = make_store(tmp_path)
    store.put('note:fixture', 'first')
    latest = store.put('note:fixture', 'current')
    other = store.put('note:other', 'different record')
    damage_revision(store, latest, 'parent_id', other)
    with pytest.raises(IsolationError):
        store.get_record('note:fixture')


def test_missing_historical_value_permission_does_not_block_current_projection(tmp_path):
    store = make_store(tmp_path)
    first = store.put('note:fixture', 'old')
    latest = store.put('note:fixture', 'current', expected_parent=first)
    damage_revision(store, first, 'value', b'not historical UTF8 \xff')
    # This is deliberately not a full-history integrity audit or disclosure.
    record = store.get_record('note:fixture')
    assert record['revision_id'] == latest and record['value'] == 'current'


def test_known_legacy_migration_provenance_remains_readable(tmp_path):
    store = make_store(tmp_path)
    store.put('note:fixture', 'current')
    conn = sqlite3.connect(store.path)
    try:
        conn.execute('DROP TABLE latest')
        for trigger in ('revisions_no_update', 'revisions_no_delete', 'revisions_no_replace'):
            conn.execute('DROP TRIGGER '+trigger)
        conn.execute('DROP TABLE revisions')
        conn.execute('CREATE TABLE entries(record_id TEXT PRIMARY KEY,value TEXT NOT NULL)')
        conn.execute("INSERT INTO entries VALUES('note:legacy','legacy value')")
        conn.commit()
    finally:
        conn.close()
    store.migrate()
    record = store.get_record('note:legacy')
    assert json.loads(record['provenance'])['source'] == 'bound-entries-v1'
    assert record['parent_id'] is None


def test_missing_parent_identifier_in_damaged_history_is_not_no_parent(tmp_path):
    store = make_store(tmp_path)
    first = store.put('note:fixture', 'first')
    latest = store.put('note:fixture', 'current')
    damage_revision(store, first, 'revision_id', None)
    damage_revision(store, latest, 'parent_id', None)
    with pytest.raises(IsolationError):
        store.get_record('note:fixture')
