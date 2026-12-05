"""Opt-in bounded review export of a preserved corpus image, not a live importer.

Consumes bytes already acquired by a trusted preservation process; opens no paths,
creates no database files, follows no links and assigns no owners. The exact-image
review authorizer is separate from identity verification and scoped import permits.
Requires SQLite deserialize/setlimit support (Python 3.11+ in supported builds).
This is not a sandbox for arbitrary hostile SQLite implementations or OS code.
"""
from contextlib import closing
from dataclasses import dataclass
import hashlib
import math
import re
import sqlite3
import time

from .reviewed_import import canonical
from .tenant_access import AccessDenied

MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_EXPORT_BYTES = 16 * 1024 * 1024
MAX_BODY_BYTES = 1024 * 1024
MAX_TOTAL_ROWS = 2048
SCHEMA = {
    'documents': ('content_hash', 'body', 'media_type', 'created_at'),
    'sources': ('source_id', 'uri', 'content_hash', 'source_modified_at', 'imported_at', 'scope'),
    'chunks': ('chunk_id', 'content_hash', 'ordinal', 'body'),
    'logical_links': ('link_id', 'source_id', 'target_database_id', 'target_record_id', 'relation', 'verification'),
    'imports': ('run_id', 'imported_at', 'source_count', 'scope'),
}
ROW_LIMITS = {'documents': 128, 'sources': 512, 'chunks': 1024, 'logical_links': 256, 'imports': 128}
FTS_TABLES = {'chunks_fts', 'chunks_fts_data', 'chunks_fts_idx', 'chunks_fts_content',
              'chunks_fts_docsize', 'chunks_fts_config'}


@dataclass(frozen=True)
class ReviewExportPermit:
    snapshot_sha256: str
    reviewer_ref: str
    consent_ref: str
    expires_at: float
    revoked: bool = False


def _reference(value):
    return type(value) is str and re.fullmatch(r'[A-Za-z0-9_.:@-]{1,128}', value) is not None


def _digest(value):
    return type(value) is str and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def _finite(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def export_snapshot(image, expected_sha256, *, authorize_review, clock=time.time):
    """Return deterministic, unapproved review JSON; no partial result on failure.

    A trusted callback must approve review/export of the ENTIRE exact snapshot,
    accounting for all affected owners and actual consent. A valid hash, admin
    role, note get grant or caller-provided reference cannot create this authority.
    Authorization is rechecked before parsing, per table, and before return.
    Revocation cannot undo bytes already read or stop already admitted CPU work.
    Callers must retain canonical(artifact).encode() and hash those exact bytes
    for JSON-pointer import provenance; the SQLite image digest is a different
    source anchor and does not hash the resulting JSON artifact.
    """
    if not callable(authorize_review) or not callable(clock):
        raise TypeError('trusted review authorizer and clock required')
    if not _digest(expected_sha256):
        raise ValueError('exact snapshot digest required')
    started = time.monotonic()
    permit_refs = None

    def deadline():
        if time.monotonic() - started > 5:
            raise ValueError('bounded review work deadline exceeded')

    def admission():
        nonlocal permit_refs
        permit = authorize_review(expected_sha256)
        now = clock()
        if (type(permit) is not ReviewExportPermit or permit.snapshot_sha256 != expected_sha256
                or permit.revoked is not False or not _reference(permit.reviewer_ref)
                or not _reference(permit.consent_ref)
                or not _finite(now) or not _finite(permit.expires_at)
                or permit.expires_at <= now):
            raise AccessDenied('current exact whole-snapshot review permit required')
        refs = (permit.reviewer_ref, permit.consent_ref)
        if permit_refs is not None and refs != permit_refs:
            raise AccessDenied('review authority changed during export')
        permit_refs = refs
        deadline()

    admission()
    if (type(image) is not bytes or not 100 <= len(image) <= MAX_IMAGE_BYTES
            or image[:16] != b'SQLite format 3\x00'
            or image[18:20] != b'\x01\x01'):
        raise ValueError('bounded standalone rollback-journal SQLite image required')
    page_size = int.from_bytes(image[16:18], 'big')
    page_size = 65536 if page_size == 1 else page_size
    if (page_size < 512 or page_size > 65536 or page_size & (page_size - 1)
            or len(image) % page_size
            or int.from_bytes(image[28:32], 'big') != len(image) // page_size):
        raise ValueError('unsupported or incomplete SQLite image header')
    if hashlib.sha256(image).hexdigest() != expected_sha256:
        raise ValueError('snapshot digest mismatch')
    if not hasattr(sqlite3.Connection, 'deserialize') or not hasattr(sqlite3.Connection, 'setlimit'):
        raise ValueError('SQLite deserialize/setlimit support required')
    deadline()
    tables = {}
    with closing(sqlite3.connect(':memory:')) as db:
        if hasattr(db, 'enable_load_extension'):
            db.enable_load_extension(False)
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_BODY_BYTES + 16384)
        db.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 32)
        db.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 8192)
        db.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 32)
        db.set_progress_handler(lambda: int(time.monotonic() - started > 5), 1000)
        db.deserialize(image)
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA temp_store=MEMORY')

        def schema_authorizer(action, first, second, database, trigger):
            if action == sqlite3.SQLITE_SELECT:
                return sqlite3.SQLITE_OK
            if action == sqlite3.SQLITE_READ and first in ('sqlite_master', 'sqlite_schema'):
                return sqlite3.SQLITE_OK
            # SQLite initializes/checks the known derived FTS5 group internally.
            # These reads are not exported or used for semantic retrieval.
            if (action == sqlite3.SQLITE_READ and database == 'main'
                    and first in FTS_TABLES):
                return sqlite3.SQLITE_OK
            if action == sqlite3.SQLITE_PRAGMA and first in ('table_xinfo', 'quick_check', 'data_version'):
                return sqlite3.SQLITE_OK
            # FTS5's built-in quick_check uses count() on its shadow tables.
            if action == sqlite3.SQLITE_FUNCTION and second == 'count':
                return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY

        db.set_authorizer(schema_authorizer)
        schema = db.execute('SELECT type,name,rootpage,sql FROM sqlite_schema LIMIT 65').fetchall()
        if len(schema) > 64 or any(row[0] not in ('table', 'index') for row in schema):
            raise ValueError('bounded tables/automatic indexes only')
        if any(kind == 'index' and sql is not None for kind, _, _, sql in schema):
            raise ValueError('unsupported explicit schema objects')
        names = {name for kind, name, _, _ in schema if kind == 'table'}
        extras = names - set(SCHEMA)
        if not set(SCHEMA) <= names or extras not in (set(), FTS_TABLES):
            raise ValueError('unsupported corpus schema')
        if extras:
            fts = [(root, sql) for kind, name, root, sql in schema
                   if kind == 'table' and name == 'chunks_fts']
            pattern = r'CREATE\s+VIRTUAL\s+TABLE\s+"?chunks_fts"?\s+USING\s+fts5\s*\(.*\)'
            if (len(fts) != 1 or fts[0][0] != 0 or type(fts[0][1]) is not str
                    or not re.fullmatch(pattern, fts[0][1], flags=re.IGNORECASE | re.DOTALL)):
                raise ValueError('only the known FTS5 derived group is supported')
        for table, columns in SCHEMA.items():
            if not any(kind == 'table' and name == table and root > 0 for kind, name, root, _ in schema):
                raise ValueError('regular corpus table required')
            actual = db.execute('PRAGMA table_xinfo("'+table+'")').fetchall()
            if (len(actual) != len(columns) or {row[1] for row in actual} != set(columns)
                    or any(row[6] != 0 for row in actual)):
                raise ValueError('exact corpus columns required')
        # Checks structural consistency, not truth, consent or recall quality.
        if db.execute('PRAGMA quick_check(1)').fetchall() != [('ok',)]:
            raise ValueError('SQLite quick check failed')

        def extraction_authorizer(action, first, second, database, trigger):
            if action == sqlite3.SQLITE_SELECT:
                return sqlite3.SQLITE_OK
            if (action == sqlite3.SQLITE_READ and database == 'main'
                    and first in SCHEMA and second in SCHEMA[first] and trigger is None):
                return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY

        db.set_authorizer(extraction_authorizer)
        total = 0
        encoded_rows_bytes = 0
        for table, columns in SCHEMA.items():
            admission()
            query = ('SELECT '+','.join('"'+name+'"' for name in columns)
                     +' FROM "'+table+'" ORDER BY "'+columns[0]+'" COLLATE BINARY LIMIT ?')
            rows = db.execute(query, (ROW_LIMITS[table]+1,))
            output, seen = [], set()
            for values in rows:
                deadline()
                total += 1
                if len(output) >= ROW_LIMITS[table] or total > MAX_TOTAL_ROWS:
                    raise ValueError('corpus row limit exceeded')
                row = dict(zip(columns, values))
                for name, value in row.items():
                    if name in ('ordinal', 'source_count'):
                        if type(value) is not int or not 0 <= value <= 1000000:
                            raise ValueError('bounded integer corpus field required')
                    elif name == 'source_modified_at' and value is None:
                        continue
                    elif (type(value) is not str or len(value.encode('utf-8')) >
                          (MAX_BODY_BYTES if name == 'body' else 8192)):
                        raise ValueError('bounded text corpus field required')
                identifier = values[0]
                if not identifier or len(identifier) > 512 or identifier in seen:
                    raise ValueError('unique bounded source identifier required')
                encoded_rows_bytes += len(canonical(row).encode())
                if encoded_rows_bytes > MAX_EXPORT_BYTES:
                    raise ValueError('aggregate review rows too large')
                seen.add(identifier)
                output.append(row)
            tables[table] = output
    documents = {row['content_hash']: row for row in tables['documents']}
    chunks = {}
    for row in tables['documents']:
        deadline()
        if not _digest(row['content_hash']) or hashlib.sha256(row['body'].encode()).hexdigest() != row['content_hash']:
            raise ValueError('document content digest mismatch')
    uris, source_ids = set(), set()
    for row in tables['sources']:
        deadline()
        if (row['content_hash'] not in documents or row['uri'] in uris
                or hashlib.sha256(row['uri'].encode()).hexdigest() != row['source_id']):
            raise ValueError('source binding mismatch')
        uris.add(row['uri'])
        source_ids.add(row['source_id'])
    for row in tables['chunks']:
        deadline()
        key = (row['content_hash'], row['ordinal'])
        expected_id = hashlib.sha256((row['content_hash']+':'+str(row['ordinal'])).encode()).hexdigest()
        if row['content_hash'] not in documents or key in chunks or row['chunk_id'] != expected_id:
            raise ValueError('chunk binding mismatch')
        chunks[key] = row['body']
    expected_chunks = set()
    for key, document in documents.items():
        for ordinal, start in enumerate(range(0, len(document['body']), 1800)):
            deadline()
            coordinate = (key, ordinal)
            expected_chunks.add(coordinate)
            if chunks.get(coordinate) != document['body'][start:start+1800]:
                raise ValueError('missing or divergent source chunk')
    if set(chunks) != expected_chunks:
        raise ValueError('extra source chunks')
    if any(row['source_id'] not in source_ids for row in tables['logical_links']):
        raise ValueError('orphan logical link')
    artifact = {'format': 'loci.corpus-review-export.v1', 'source_snapshot_sha256': expected_sha256,
                'reviewer_ref': permit_refs[0], 'consent_ref': permit_refs[1],
                'review_status': 'pending', 'tables': tables}
    serialized = canonical(artifact).encode()
    if len(serialized) > MAX_EXPORT_BYTES:
        raise ValueError('aggregate review export too large')
    admission()
    return artifact
