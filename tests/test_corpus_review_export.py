"""Synthetic exact-image review export plus separately permitted canonical import."""
from contextlib import closing
from copy import deepcopy
from dataclasses import replace
import builtins
import hashlib
import sqlite3

import pytest

from loci_engine import corpus_review_export as module
from loci_engine.corpus_review_export import ReviewExportPermit, export_snapshot, SCHEMA
from loci_engine.reviewed_import import (
    ImportInterrupted, ImportPermit, ReviewedImporter, canonical, plan,
)
from loci_engine.tenant_access import (
    AccessDenied, AccessPolicy, Grant, TenantAccess, VerifiedSession,
)

STAMP = '2026-12-04T00:00:00Z'


def sha(value):
    return hashlib.sha256(value).hexdigest()


def records(body='Synthetic source assertion, not an approved memory.'):
    content = sha(body.encode())
    uri = 'file:///synthetic/do-not-open/source.txt'
    source = sha(uri.encode())
    return {
        'documents': [dict(content_hash=content, body=body, media_type='text/plain', created_at=STAMP)],
        'sources': [dict(source_id=source, uri=uri, content_hash=content,
                         source_modified_at=None, imported_at=STAMP, scope='unassigned-legacy')],
        'chunks': [dict(chunk_id=sha((content + ':' + str(n)).encode()), content_hash=content,
                        ordinal=n, body=body[start:start + 1800])
                   for n, start in enumerate(range(0, len(body), 1800))],
        'logical_links': [dict(link_id='synthetic-link', source_id=source,
                               target_database_id='untrusted-not-followed',
                               target_record_id='not-an-authority', relation='reference',
                               verification='unreviewed')],
        'imports': [dict(run_id='synthetic-run', imported_at=STAMP, source_count=1,
                         scope='unassigned-legacy')],
    }


def image_of(rows=None, *, ddl=None, extra_sql=(), primary=True):
    rows = records() if rows is None else rows
    with closing(sqlite3.connect(':memory:')) as db:
        for table, columns in SCHEMA.items():
            declaration = ','.join('"' + name + '" ' +
                ('INTEGER' if name in ('ordinal', 'source_count') else 'TEXT') +
                (' PRIMARY KEY' if primary and index == 0 else '')
                for index, name in enumerate(columns))
            db.execute(ddl.get(table, f'CREATE TABLE "{table}" ({declaration})')
                       if ddl else f'CREATE TABLE "{table}" ({declaration})')
            for row in rows[table]:
                db.execute('INSERT INTO "' + table + '" (' + ','.join('"' + name + '"' for name in columns)
                           + ') VALUES (' + ','.join('?' for _ in columns) + ')',
                           tuple(row[name] for name in columns))
        for sql in extra_sql:
            db.execute(sql)
        db.commit()
        return db.serialize()


def permit_for(image):
    return ReviewExportPermit(sha(image), 'synthetic-reviewer', 'synthetic-consent', 200)


def export(image, permit=None, authorizer=None, clock=lambda: 100):
    permit = permit_for(image) if permit is None else permit
    return export_snapshot(image, sha(image), authorize_review=authorizer or (lambda _: permit), clock=clock)


def test_deterministic_export_pending_exact_bytes_unicode_slices_and_no_owner_assignment():
    rows = records('λ' * 1801 + '🙂' * 20)
    image = image_of(rows)
    artifact = export(image)
    assert canonical(export(image)) == canonical(artifact)
    assert artifact['format'] == 'loci.corpus-review-export.v1'
    assert artifact['source_snapshot_sha256'] == sha(image)
    assert artifact['review_status'] == 'pending'
    assert artifact['reviewer_ref'] == 'synthetic-reviewer'
    assert artifact['consent_ref'] == 'synthetic-consent'
    assert set(artifact) == {'format', 'source_snapshot_sha256', 'reviewer_ref', 'consent_ref',
                             'review_status', 'tables'}
    assert artifact['tables'] == {table: sorted(values, key=lambda row: row[SCHEMA[table][0]])
                                   for table, values in rows.items()}
    chunks = sorted(artifact['tables']['chunks'], key=lambda row: row['ordinal'])
    assert [row['body'] for row in chunks] == [rows['documents'][0]['body'][:1800],
                                               rows['documents'][0]['body'][1800:]]
    assert artifact['tables']['imports'][0]['scope'] == 'unassigned-legacy'
    assert artifact['tables']['logical_links'][0]['target_database_id'] == 'untrusted-not-followed'


def test_export_opens_only_in_memory_and_never_follows_source_uri_or_creates_paths(tmp_path, monkeypatch):
    image = image_of()
    original = module.sqlite3.connect
    opened = []

    def only_memory(database, *args, **kwargs):
        assert database == ':memory:'
        opened.append(database)
        return original(database, *args, **kwargs)

    def no_files(*args, **kwargs):
        raise AssertionError('export must not open a source or destination path')

    monkeypatch.setattr(module.sqlite3, 'connect', only_memory)
    monkeypatch.setattr(builtins, 'open', no_files)
    assert export(image)['review_status'] == 'pending'
    assert opened == [':memory:'] and list(tmp_path.iterdir()) == []


@pytest.mark.parametrize('changed', [
    {'revoked': True}, {'expires_at': 100}, {'expires_at': True},
    {'expires_at': float('nan')}, {'snapshot_sha256': 'b' * 64},
    {'reviewer_ref': ''}, {'reviewer_ref': '../bad'}, {'consent_ref': 'bad consent'},
])
def test_review_permit_denied_before_sqlite_or_image_parse(monkeypatch, changed):
    image = b'not SQLite'
    permit = replace(permit_for(image), **changed)
    monkeypatch.setattr(module.sqlite3, 'connect', lambda *a, **k: pytest.fail('unauthorized SQLite open'))
    with pytest.raises(AccessDenied):
        export(image, permit)


def test_import_permit_is_not_whole_snapshot_export_authority(monkeypatch):
    image = image_of()
    wrong = ImportPermit('account-a', 'lab', 'personal', sha(image), 'review', 'consent', 200)
    monkeypatch.setattr(module.sqlite3, 'connect', lambda *a, **k: pytest.fail('unauthorized SQLite open'))
    with pytest.raises(AccessDenied):
        export(image, wrong)


@pytest.mark.parametrize('at_call', [2, 4, 7])
@pytest.mark.parametrize('change', ['revocation', 'expiry', 'reference'])
def test_authority_rechecked_per_table_and_before_return(at_call, change):
    image = image_of()
    permit = permit_for(image)
    calls = []

    def authority(digest):
        assert digest == sha(image)
        calls.append(digest)
        if len(calls) >= at_call:
            if change == 'revocation':
                return replace(permit, revoked=True)
            if change == 'expiry':
                return replace(permit, expires_at=100)
            return replace(permit, consent_ref='different-review-scope')
        return permit

    with pytest.raises(AccessDenied):
        export(image, authorizer=authority)
    assert len(calls) == at_call


def test_authorizer_slow_call_cannot_reuse_clock_sample_taken_before_callback():
    image = image_of()
    now = [100]
    permit = permit_for(image)

    def authority(_):
        now[0] = 200
        return permit

    with pytest.raises(AccessDenied):
        export(image, authorizer=authority, clock=lambda: now[0])


@pytest.mark.parametrize('change', ['header', 'wal-header', 'page-size', 'page-count', 'truncated'])
def test_malformed_image_header_rejected(change):
    image = bytearray(image_of())
    if change == 'header':
        image[:16] = b'x' * 16
    elif change == 'wal-header':
        image[18:20] = b'\x02\x02'
    elif change == 'page-size':
        image[16:18] = (513).to_bytes(2, 'big')
    elif change == 'page-count':
        image[28:32] = (99999).to_bytes(4, 'big')
    else:
        del image[-1]
    with pytest.raises((ValueError, sqlite3.Error)):
        export(bytes(image))


def test_exact_image_digest_and_immutable_bytes_required():
    image = image_of()
    permit = permit_for(image)
    with pytest.raises(ValueError):
        export_snapshot(image, 'b' * 64,
                        authorize_review=lambda digest: replace(permit, snapshot_sha256=digest), clock=lambda: 100)
    with pytest.raises(ValueError):
        export_snapshot(bytearray(image), sha(image), authorize_review=lambda _: permit, clock=lambda: 100)
    huge = b'x' * (module.MAX_IMAGE_BYTES + 1)
    with pytest.raises(ValueError):
        export(huge)


@pytest.mark.parametrize('sql', [
    'CREATE TABLE extra_private_table(secret TEXT)',
    'CREATE VIEW hidden AS SELECT * FROM documents',
    'CREATE TRIGGER changed AFTER INSERT ON documents BEGIN DELETE FROM chunks; END',
    'CREATE INDEX explicit_source_lookup ON sources(uri)',
    'ALTER TABLE documents ADD COLUMN surprise TEXT',
    'ALTER TABLE documents ADD COLUMN derived TEXT GENERATED ALWAYS AS (body) VIRTUAL',
    'DROP TABLE imports',
])
def test_extra_missing_schema_and_executable_objects_rejected(sql):
    with pytest.raises((ValueError, sqlite3.Error)):
        export(image_of(extra_sql=[sql]))


def test_optional_fts_is_ignored_and_not_exported_or_required():
    image = image_of(extra_sql=[
        'CREATE VIRTUAL TABLE chunks_fts USING fts5(body)',
        "INSERT INTO chunks_fts(body) VALUES ('synthetic search index only')",
    ])
    artifact = export(image)
    assert set(artifact['tables']) == set(SCHEMA)
    assert 'synthetic search index only' not in canonical(artifact)


@pytest.mark.parametrize('table', list(SCHEMA))
def test_duplicate_primary_values_rejected_even_without_sql_primary_key(table):
    rows = records()
    rows[table].append(deepcopy(rows[table][0]))
    with pytest.raises((ValueError, sqlite3.Error)):
        export(image_of(rows, primary=False))


@pytest.mark.parametrize('mutation', [
    lambda r: r['documents'][0].update(content_hash='b' * 64),
    lambda r: r['documents'][0].update(body='changed without changing digest'),
    lambda r: r['sources'][0].update(content_hash='b' * 64),
    lambda r: r['sources'][0].update(source_id='b' * 64),
    lambda r: r['sources'][0].update(uri='file:///different-unopened-source'),
    lambda r: r['chunks'][0].update(chunk_id='b' * 64),
    lambda r: r['chunks'][0].update(content_hash='b' * 64),
    lambda r: r['chunks'][0].update(ordinal=1),
    lambda r: r['chunks'][0].update(body='divergent slice'),
    lambda r: r['chunks'].clear(),
    lambda r: r['logical_links'][0].update(source_id='b' * 64),
])
def test_content_hash_source_chunk_and_link_bindings_fail_closed(mutation):
    rows = records()
    mutation(rows)
    with pytest.raises((ValueError, sqlite3.Error)):
        export(image_of(rows))


def test_extra_chunk_and_noncontiguous_ordinal_rejected():
    rows = records('x' * 1801)
    rows['chunks'][1]['ordinal'] = 2
    rows['chunks'][1]['chunk_id'] = sha((rows['chunks'][1]['content_hash'] + ':2').encode())
    with pytest.raises(ValueError):
        export(image_of(rows))
    rows = records()
    content = rows['documents'][0]['content_hash']
    rows['chunks'].append(dict(chunk_id=sha((content + ':1').encode()), content_hash=content,
                               ordinal=1, body='unexpected extra'))
    with pytest.raises(ValueError):
        export(image_of(rows))


@pytest.mark.parametrize('table,column,value', [
    ('documents', 'body', b'not text'), ('sources', 'source_modified_at', b'not text'),
    ('chunks', 'ordinal', -1), ('chunks', 'ordinal', 1.5),
    ('imports', 'source_count', 1000001), ('imports', 'run_id', 'r' * 513),
    ('documents', 'media_type', 'm' * 8193),
    ('documents', 'body', 'x' * (module.MAX_BODY_BYTES + 1)),
])
def test_field_types_and_bounds_fail_closed(table, column, value):
    rows = records()
    rows[table][0][column] = value
    with pytest.raises((ValueError, sqlite3.Error)):
        export(image_of(rows))


@pytest.mark.parametrize('table', list(SCHEMA))
def test_per_table_row_bounds(table):
    rows = records()
    template = rows[table][0]
    rows[table] = [dict(template, **{SCHEMA[table][0]: f'synthetic-{n:06}'})
                   for n in range(module.ROW_LIMITS[table] + 1)]
    with pytest.raises((ValueError, sqlite3.Error)):
        export(image_of(rows))


def test_export_never_becomes_import_approval_without_separate_scoped_review(tmp_path):
    artifact = export(image_of())
    encoded = canonical(artifact).encode()
    artifact_sha = sha(encoded)
    with pytest.raises(ValueError):
        plan(artifact)  # Pending review data is not an approved import packet.
    pointer = '/tables/chunks/0/body'
    claim_text = artifact['tables']['chunks'][0]['body']
    assert pointer.split('/')[1:] == ['tables', 'chunks', '0', 'body']
    assert sha(encoded) == artifact_sha and artifact['review_status'] == 'pending'
    assert artifact_sha != artifact['source_snapshot_sha256']
    packet = {'owner': 'account-a', 'workspace': 'lab', 'scope': 'personal',
              'review_status': 'approved', 'reviewer_ref': 'separate-import-review',
              'consent_ref': 'separate-account-a-consent',
              'claims': [{'source_sha256': artifact_sha, 'json_pointer': pointer, 'text': claim_text,
                          'event_time': None, 'observed_time': STAMP, 'expected_parent': None}]}
    root = tmp_path / 'canonical-stores'
    revoked = set()

    def verify(credential):
        if credential not in ('account-a', 'account-b'):
            raise AccessDenied('synthetic session rejected')
        return VerifiedSession('synthetic-issuer', credential + '-subject', 200)

    def policy(issuer, subject, workspace):
        principal = subject.removesuffix('-subject')
        return AccessPolicy(issuer, subject, principal, workspace, True, 200, False,
                            tuple(Grant(principal, workspace, 'personal', operation, 200,
                                        principal in revoked)
                                  for operation in ('get', 'put', 'history', 'import')))

    access = TenantAccess(root, verify=verify, policy=policy, clock=lambda: 100)
    # Whole-image export approval is a different type and cannot authorize import.
    wrong = ReviewedImporter(access, authorize_import=lambda *args: permit_for(image_of()), clock=lambda: 100)
    with pytest.raises(ImportInterrupted):
        wrong.apply('account-a', packet)
    assert not root.exists()
    no_permit = ReviewedImporter(access, authorize_import=lambda *args: None, clock=lambda: 100)
    with pytest.raises(ImportInterrupted):
        no_permit.apply('account-a', packet)
    assert not root.exists()
    prepared = plan(packet)
    permit = ImportPermit('account-a', 'lab', 'personal', prepared['packet_sha256'],
                          packet['reviewer_ref'], packet['consent_ref'], 200)
    importer = ReviewedImporter(access, authorize_import=lambda *args: permit, clock=lambda: 100)
    first = importer.apply('account-a', packet)
    key = first[0][0]
    assert importer.apply('account-a', packet) == [(key, 'unchanged')]
    assert len(access.history('account-a', 'lab', 'personal', key)) == 1
    value = access.get('account-a', 'lab', 'personal', key)
    assert artifact_sha in value and pointer in value and claim_text in value
    assert access.get('account-b', 'lab', 'personal', key) is None
    with pytest.raises(ImportInterrupted):
        importer.apply('account-b', packet)
    revoked.add('account-a')
    with pytest.raises(AccessDenied):
        access.get('account-a', 'lab', 'personal', key)
    with pytest.raises(ImportInterrupted):
        importer.apply('account-a', packet)
    revoked.clear()
    assert access.get('account-a', 'lab', 'personal', key) == value
    assert artifact['review_status'] == 'pending'


def test_generated_column_with_exact_base_column_names_is_rejected():
    image = image_of(extra_sql=[
        'ALTER TABLE documents RENAME TO original_documents',
        "CREATE TABLE documents(content_hash TEXT,body TEXT,media_type TEXT,"
        "created_at TEXT GENERATED ALWAYS AS ('2026-12-04T00:00:00Z') VIRTUAL)",
        'INSERT INTO documents(content_hash,body,media_type) '
        'SELECT content_hash,body,media_type FROM original_documents',
        'DROP TABLE original_documents',
    ])
    with pytest.raises((ValueError, sqlite3.Error)):
        export(image)


def test_canonical_json_expansion_is_bounded_independently_of_sqlite_image_size():
    rows = {table: [] for table in SCHEMA}
    for n in range(8):
        document = records('λ' * 199999 + chr(0x3b1 + n))
        rows['documents'].extend(document['documents'])
        rows['chunks'].extend(document['chunks'])
    image = image_of(rows)
    assert len(image) <= module.MAX_IMAGE_BYTES
    with pytest.raises(ValueError, match='aggregate'):
        export(image)
