"""Existing-only scoped reads refuse initialization and preserve current WAL data."""
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from loci_engine import tenant_storage
from loci_engine.tenant_storage import Identity, IsolationError, TenantStore
from loci_engine.tenant_access import AccessDenied, AccessPolicy, Grant, TenantAccess, VerifiedSession
from loci_engine.scoped_fact_recall import ScopedFactRecall, fact_record_id, fact_value


class ExistingOnlyRecallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'canonical'
        self.store = TenantStore(self.root, Identity('fixture_user', 'fixture_work', 'work'))

    def access(self, scope='work'):
        grant = Grant('fixture_user', 'fixture_work', scope, 'get', 200)
        policy = AccessPolicy('issuer', 'subject', 'fixture_user', 'fixture_work', True, 200, False, (grant,))
        return TenantAccess(self.root, verify=lambda _: VerifiedSession('issuer', 'subject', 200),
                            policy=lambda *args: policy, clock=lambda: 100)

    def test_missing_root_directory_and_database_never_created(self):
        with self.assertRaises(IsolationError):
            self.store.get_record('record', existing_only=True)
        self.assertFalse(self.root.exists())
        self.root.mkdir(mode=0o700)
        with self.assertRaises(IsolationError):
            self.store.get_record('record', existing_only=True)
        self.assertEqual(list(self.root.iterdir()), [])
        self.store.directory.mkdir(mode=0o700)
        with self.assertRaises(IsolationError):
            self.store.get_record('record', existing_only=True)
        self.assertEqual(list(self.store.directory.iterdir()), [])

    def test_zero_byte_or_empty_sqlite_database_is_not_initialized(self):
        self.root.mkdir(mode=0o700)
        self.store.directory.mkdir(mode=0o700)
        self.store.path.touch(mode=0o600)
        for initialized_header in (False, True):
            if initialized_header:
                with sqlite3.connect(self.store.path) as conn:
                    conn.execute('VACUUM')
            before = self.store.path.read_bytes()
            with self.subTest(initialized_header=initialized_header), self.assertRaises(IsolationError):
                self.store.get_record('record', existing_only=True)
            self.assertEqual(self.store.path.read_bytes(), before)
            self.assertEqual(list(self.store.directory.iterdir()), [self.store.path])
            with sqlite3.connect(self.store.path) as conn:
                self.assertEqual(conn.execute('SELECT name FROM sqlite_master').fetchall(), [])

    def test_existing_latest_revision_and_missing_record_without_file_mutation(self):
        first = self.store.put('record', 'old')
        latest = self.store.put('record', 'current', expected_parent=first)
        before = self.store.path.read_bytes()
        row = self.store.get_record('record', existing_only=True)
        self.assertEqual((row['value'], row['revision_id']), ('current', latest))
        self.assertIsNone(self.store.get_record('absent', existing_only=True))
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(list(self.store.directory.iterdir()), [self.store.path])

    def test_connection_enforces_sql_readonly(self):
        self.store.put('record', 'source')
        conn = self.store._connect(None, existing_only=True)
        try:
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute('CREATE TABLE forbidden (value TEXT)')
        finally:
            conn.close()

    def test_existing_only_does_not_ignore_committed_wal_revision(self):
        first = self.store.put('record', 'checkpointed')
        keeper = sqlite3.connect(self.store.path)
        try:
            self.assertEqual(keeper.execute('PRAGMA journal_mode=WAL').fetchone()[0], 'wal')
            keeper.execute('BEGIN')
            keeper.execute('SELECT revision_id FROM latest').fetchall()
            latest = self.store.put('record', 'committed in WAL', expected_parent=first)
            self.assertTrue(Path(str(self.store.path) + '-wal').exists())
            row = self.store.get_record('record', existing_only=True)
            self.assertEqual((row['value'], row['revision_id']), ('committed in WAL', latest))
        finally:
            keeper.close()

    def test_file_removed_after_check_is_not_recreated(self):
        self.store.put('record', 'source')
        original = tenant_storage._check_file

        def remove_after_check(path, **kwargs):
            original(path, **kwargs)
            if path == self.store.path:
                path.unlink()

        with patch.object(tenant_storage, '_check_file', remove_after_check):
            with self.assertRaises(sqlite3.OperationalError):
                self.store.get_record('record', existing_only=True)
        self.assertFalse(self.store.path.exists())

    def test_access_and_fact_reader_propagate_existing_only_and_personal_scope(self):
        for scope in ('work', 'personal'):
            access = self.access(scope)
            reader = ScopedFactRecall(access, count_tokens=len, tokenizer_ref='fixture-character-counter',
                                      max_tokens=10000, existing_only=True)
            with self.subTest(scope=scope), self.assertRaises(IsolationError):
                access.get_record('credential', 'fixture_work', scope, 'record', existing_only=True)
            with self.subTest(scope=scope), self.assertRaises(IsolationError):
                reader.read('credential', 'fixture_work', scope, 'entity', ['attribute'])
            self.assertFalse(self.root.exists())
        rid = fact_record_id('entity', 'attribute')
        self.store.put(rid, fact_value('entity', 'attribute', state='asserted', text='current fictional fact'))
        result = ScopedFactRecall(self.access(), count_tokens=len, tokenizer_ref='fixture-character-counter',
                                  max_tokens=10000, existing_only=True).read(
                                      'credential', 'fixture_work', 'work', 'entity', ['attribute'])
        self.assertTrue(result['complete'])
        self.assertIn('current fictional fact', result['context_text'])

    def test_legacy_default_and_strict_mode_types_preserved(self):
        self.assertIsNone(self.store.get_record('missing'))
        self.assertTrue(self.store.path.exists())
        with self.assertRaises(IsolationError):
            self.store.get_record('missing', existing_only=1)
        with self.assertRaises(AccessDenied):
            self.access().get_record('credential', 'fixture_work', 'work', 'missing', existing_only=1)
        with self.assertRaises(ValueError):
            ScopedFactRecall(self.access(), count_tokens=len, tokenizer_ref='fixture', max_tokens=10, existing_only=1)


if __name__ == '__main__':
    unittest.main()
