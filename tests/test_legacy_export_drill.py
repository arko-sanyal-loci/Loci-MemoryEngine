"""Synthetic legacy-schema drill, not a raw export parser or live migrator."""
import hashlib
import json
import sqlite3

import pytest

from loci_engine.reviewed_import import ReviewedImporter, ImportPermit, ImportInterrupted, canonical, plan
from loci_engine.tenant_access import TenantAccess, VerifiedSession, AccessPolicy, Grant, AccessDenied
from loci_engine.tenant_storage import Identity, TenantStore


def snapshot(source, target):
    # Test helper only: fixed fixture paths, no service/CLI or automatic discovery.
    with sqlite3.connect(f'file:{source}?mode=ro', uri=True) as read:
        with sqlite3.connect(target) as write:
            read.backup(write)
    target.chmod(0o600)


def test_wal_snapshot_contains_committed_rows_not_just_base_file(tmp_path):
    source=tmp_path/'legacy.sqlite';target=tmp_path/'snapshot.sqlite'
    live=sqlite3.connect(source)
    try:
        live.execute('PRAGMA journal_mode=WAL')
        live.execute('CREATE TABLE memory_item(id TEXT PRIMARY KEY, canonical_text TEXT)')
        live.commit();live.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        live.execute("INSERT INTO memory_item VALUES('fixture','Committed in WAL')");live.commit()
        with sqlite3.connect(f'file:{source}?mode=ro&immutable=1',uri=True) as base:
            assert base.execute('SELECT count(*) FROM memory_item').fetchone()[0]==0
        snapshot(source,target)
        with sqlite3.connect(target) as restored:
            assert restored.execute('PRAGMA quick_check').fetchone()[0]=='ok'
            assert restored.execute('SELECT * FROM memory_item').fetchall()==[('fixture','Committed in WAL')]
        assert live.execute('SELECT count(*) FROM memory_item').fetchone()[0]==1
    finally:
        live.close()


def test_reviewed_export_scope_replay_and_restore(tmp_path):
    legacy=tmp_path/'legacy.sqlite';saved=tmp_path/'snapshot.sqlite'
    with sqlite3.connect(legacy) as source:
        # Minimal representative subset, not a schema compatibility validator.
        source.execute('CREATE TABLE memory_item(id TEXT PRIMARY KEY, canonical_text TEXT)')
        source.execute('CREATE TABLE goal_state(goal_id TEXT, objective TEXT)')
        source.executemany('INSERT INTO memory_item VALUES(?,?)',
            [('a','Synthetic A fact.'),('b','Synthetic B fact.'),('unknown','Unattributed fixture.')])
        source.execute("INSERT INTO goal_state VALUES('g','Workflow state, not a private claim')")
    snapshot(legacy,saved)
    with sqlite3.connect(f'file:{saved}?mode=ro',uri=True) as db:
        rows=[{'id':k,'canonical_text':v} for k,v in db.execute('SELECT id,canonical_text FROM memory_item ORDER BY id')]
    exported=canonical({'format':'synthetic-memory-item-export-v1','rows':rows}).encode()
    export_hash=hashlib.sha256(exported).hexdigest()
    snapshot_hash=hashlib.sha256(saved.read_bytes()).hexdigest()
    # Separate explicit fixture review decisions: never inferred from names/text.
    approved={'a':'account-a','b':'account-b'}
    quarantined=[r['id'] for r in rows if r['id'] not in approved]
    assert quarantined==['unknown']
    packets={}
    for index,row in enumerate(rows):
        if row['id'] not in approved:continue
        owner=approved[row['id']]
        packets[owner]=dict(owner=owner,workspace='lab',scope='personal',review_status='approved',
            reviewer_ref='synthetic-review',consent_ref='synthetic-consent-'+owner,
            claims=[dict(source_sha256=export_hash,json_pointer=f'/rows/{index}/canonical_text',
                text=row['canonical_text'],event_time=None,observed_time='2026-12-04T00:00:00Z',expected_parent=None)])
    revoked=set();permits={}
    def verify(credential):return VerifiedSession('fixture-issuer',credential,1000)
    def policy(issuer,subject,workspace):
        return AccessPolicy(issuer,subject,subject,workspace,True,1000,False,
            tuple(Grant(subject,workspace,'personal',op,1000) for op in ('get','put','history','import'))
            if subject not in revoked else ())
    root=tmp_path/'canonical'
    access=TenantAccess(root,verify=verify,policy=policy,clock=lambda:100)
    def authorize(identity,digest):return permits.get((identity.principal,digest))
    importer=ReviewedImporter(access,authorize_import=authorize,clock=lambda:100)
    # A valid account/grants alone cannot import a reviewed-looking packet.
    with pytest.raises(ImportInterrupted):importer.apply('account-a',packets['account-a'])
    assert not root.exists()
    receipts={}
    for owner,packet in packets.items():
        digest=plan(packet)['packet_sha256']
        permits[owner,digest]=ImportPermit(owner,'lab','personal',digest,'synthetic-review',packet['consent_ref'],1000)
        receipts[owner]=importer.apply(owner,packet)
        assert importer.apply(owner,packet)[0][1]=='unchanged'
        key=receipts[owner][0][0]
        record=access.get_record(owner,'lab','personal',key)
        envelope=json.loads(record['value'])
        assert envelope['text']==packet['claims'][0]['text']
        assert envelope['source_sha256']==export_hash
        assert len(access.history(owner,'lab','personal',key))==1
        other='account-b' if owner=='account-a' else 'account-a'
        assert access.get(other,'lab','personal',key) is None
    # Restore a consistent SQLite backup into only the same bound scope.
    identity=Identity('account-a','lab','personal');store=TenantStore(root,identity)
    restored_root=tmp_path/'restored';restored_dir=restored_root/identity.key
    restored_dir.mkdir(parents=True,mode=0o700);restored_root.chmod(0o700)
    snapshot(store.path,restored_dir/store.path.name)
    restored=TenantAccess(restored_root,verify=verify,policy=policy,clock=lambda:100)
    key=receipts['account-a'][0][0]
    assert restored.get_record('account-a','lab','personal',key)==access.get_record('account-a','lab','personal',key)
    revoked.add('account-a')
    with pytest.raises(AccessDenied):restored.get('account-a','lab','personal',key)
    with pytest.raises(ImportInterrupted):importer.apply('account-a',packets['account-a'])
    assert hashlib.sha256(saved.read_bytes()).hexdigest()==snapshot_hash
    # Workflow state and unattributed records stay in the preserved source.
    with sqlite3.connect(f'file:{saved}?mode=ro',uri=True) as db:
        assert db.execute('SELECT count(*) FROM memory_item').fetchone()[0]==3
        assert db.execute('SELECT count(*) FROM goal_state').fetchone()[0]==1
