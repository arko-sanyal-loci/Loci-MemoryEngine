"""Synthetic derived-index consistency, not a substitute for real user consent."""
from dataclasses import replace
import sqlite3
import os
import stat
import pytest
from loci_engine.tenant_storage import Identity
from loci_engine.vector_manifest import VectorIndexManifest,IndexManifestMismatch
from loci_engine.vectors import VectorStore


def spec(**changes):
 s=VectorIndexManifest(Identity('user-A','project','personal'),'nomic-embed-text:v1.5','a'*64,3,'search_query: ','search_document: ','nomic-search-v1')
 return replace(s,**changes)
def add(s,ids=('one',),**kw):
 p=dict(ids=list(ids),embeddings=[[1.,0,0] for _ in ids],texts=['Marker.' for _ in ids],metadatas=[{'source':'synthetic'} for _ in ids]);p.update(kw);s.add(**p)
def snapshot(s):
 return {t:s._conn.execute('SELECT * FROM '+t).fetchall() for t in ['chunk_meta','vec_chunks','fts_chunks']}
def store(path,expected=None,dim=3):return VectorStore(str(path),dim,expected_index=expected)


def test_guarded_index_requires_exact_manifest_and_cannot_open_legacy(tmp_path):
 p=tmp_path/'index.sqlite';s=store(p,spec());add(s);s.close()
 with pytest.raises(IndexManifestMismatch):store(p)
 for changed in [spec(identity=Identity('user-B','project','personal')),spec(identity=Identity('user-A','other','personal')),spec(identity=Identity('user-A','project','work')),spec(digest='b'*64),spec(scheme='nomic-search-v2'),spec(query_prefix=''),spec(document_prefix='')]:
  with pytest.raises(IndexManifestMismatch):store(p,changed)
 reopened=store(p,spec());assert reopened.count()==1;assert reopened.query([1,0,0],top_k=1)[0]['id']=='one';reopened.close()


def test_populated_unversioned_index_refuses_relabelling_without_data_loss(tmp_path):
 p=tmp_path/'index.sqlite';s=store(p);os.chmod(p,0o600);add(s);before=snapshot(s)
 with pytest.raises(IndexManifestMismatch,match='auto-bound'):store(p,spec())
 assert snapshot(s)==before
 assert not s._conn.execute("SELECT 1 FROM sqlite_master WHERE name='vector_index_manifest'").fetchone();s.close()


def test_empty_index_can_bind_but_existing_legacy_handle_cannot_write(tmp_path):
 p=tmp_path/'index.sqlite';legacy=store(p);os.chmod(p,0o600);guarded=store(p,spec())
 with pytest.raises(IndexManifestMismatch):add(legacy)
 with pytest.raises(IndexManifestMismatch):legacy.count()
 assert guarded.count()==0;guarded.close();legacy.close()


def test_orphan_sparse_data_is_not_considered_empty(tmp_path):
 p=tmp_path/'index.sqlite';s=store(p);s._conn.execute("INSERT INTO fts_chunks VALUES('orphan','unknown text')");s._conn.commit();os.chmod(p,0o600)
 with pytest.raises(IndexManifestMismatch):store(p,spec())
 assert s._conn.execute('SELECT COUNT(*) FROM fts_chunks').fetchone()[0]==1;s.close()


def test_empty_wrong_dimension_index_cannot_acquire_false_manifest(tmp_path):
 p=tmp_path/'index.sqlite';s=store(p,dim=4);os.chmod(p,0o600)
 with pytest.raises(IndexManifestMismatch,match='schema'):store(p,spec())
 assert not s._conn.execute("SELECT 1 FROM sqlite_master WHERE name='vector_index_manifest'").fetchone();s.close()


@pytest.mark.parametrize('recursive',[0,1])
def test_manifest_rejects_sql_mutation_and_replace(tmp_path,recursive):
 s=store(tmp_path/'index.sqlite',spec());s._conn.execute(f'PRAGMA recursive_triggers={recursive}')
 before=s._conn.execute('SELECT * FROM vector_index_manifest').fetchall()
 for sql in ["UPDATE vector_index_manifest SET canonical_json='bad'","DELETE FROM vector_index_manifest","INSERT OR REPLACE INTO vector_index_manifest VALUES(1,'bad')"]+[f"INSERT OR REPLACE INTO vector_index_manifest({alias},canonical_json) VALUES(1,'bad')" for alias in ['rowid','_rowid_','oid']]:
  with pytest.raises(sqlite3.IntegrityError):s._conn.execute(sql)
  s._conn.rollback();assert s._conn.execute('SELECT * FROM vector_index_manifest').fetchall()==before
 s.close()


def test_binding_is_checked_each_operation_before_heat_or_data_change(tmp_path):
 s=store(tmp_path/'index.sqlite',spec());add(s);before=snapshot(s)
 s._conn.execute('DROP TRIGGER vector_manifest_no_update');s._conn.execute("UPDATE vector_index_manifest SET canonical_json='damaged'");s._conn.commit()
 for operation in [lambda:s.query([1,0,0]),lambda:add(s,ids=('two',)),s.count]:
  with pytest.raises(IndexManifestMismatch):operation()
  assert snapshot(s)==before and not s._conn.in_transaction
 s.close()


@pytest.mark.parametrize('change',[
 {'embeddings':[]},{'ids':['one','one'],'embeddings':[[1,0,0]]*2,'texts':['a','b'],'metadatas':[{},{}]},
 {'embeddings':[[float('nan'),0,0]]},{'embeddings':[[1e300,0,0]]},{'embeddings':[[1,0]]},
 {'metadatas':[{'x':float('nan')}]},{'metadatas':[{'x':object()}]},{'texts':[None]}, {'ids':['']}
])
def test_batch_prevalidation_preserves_all_index_views(tmp_path,change):
 s=store(tmp_path/'index.sqlite',spec());add(s);before=snapshot(s)
 with pytest.raises((ValueError,TypeError)):add(s,**change)
 assert snapshot(s)==before and not s._conn.in_transaction;s.close()


def test_invalid_later_record_does_not_overwrite_first_existing_record(tmp_path):
 s=store(tmp_path/'index.sqlite',spec());add(s);before=snapshot(s)
 with pytest.raises(ValueError):
  s.add(['one','two'],[[0,1,0],[float('nan'),0,0]],['changed','new'],[{},{}])
 assert snapshot(s)==before;s.close()


def test_sql_failure_rolls_back_dense_sparse_metadata_and_updates(tmp_path):
 s=store(tmp_path/'index.sqlite',spec());add(s);before=snapshot(s)
 s._conn.execute("CREATE TRIGGER reject_fixture BEFORE INSERT ON chunk_meta WHEN NEW.chunk_id='two' BEGIN SELECT RAISE(ABORT,'fixture'); END")
 with pytest.raises(sqlite3.IntegrityError):s.add(['one','two'],[[0,1,0],[0,0,1]],['changed','new'],[{},{}])
 assert snapshot(s)==before and not s._conn.in_transaction;s.close()


def test_guarded_roundtrip_preserves_heat_and_legacy_upsert_contract(tmp_path):
 s=store(tmp_path/'index.sqlite',spec());add(s);r=s.query([1,0,0],top_k=1)[0];heat=r['heat']
 s.add(['one'],[[0,1,0]],['updated'],[{'source':'second'}])
 row=s._conn.execute("SELECT text,heat FROM chunk_meta WHERE chunk_id='one'").fetchone();assert row==('updated',heat);assert s.count()==1;s.close()


@pytest.mark.parametrize('change',[{'dimensions':True},{'dimensions':0},{'digest':'short'},{'model':'remote-cloud:latest'},{'scheme':''},{'query_prefix':'bad\n'}])
def test_invalid_manifest_fields(change):
 with pytest.raises(ValueError):spec(**change)


def test_failed_batch_cannot_be_committed_by_later_valid_write(tmp_path):
 s=store(tmp_path/'index.sqlite',spec());add(s);before=snapshot(s)
 s._conn.execute("CREATE TRIGGER reject_fixture BEFORE INSERT ON chunk_meta WHEN NEW.chunk_id='two' BEGIN SELECT RAISE(ABORT,'fixture'); END")
 with pytest.raises(sqlite3.IntegrityError):s.add(['one','two'],[[0,1,0],[0,0,1]],['changed','new'],[{},{}])
 assert snapshot(s)==before
 add(s,ids=('third',))
 row=s._conn.execute("SELECT text FROM chunk_meta WHERE chunk_id='one'").fetchone()
 assert row[0]=='Marker.' and s.count()==2
 assert not s._conn.execute("SELECT 1 FROM chunk_meta WHERE chunk_id='two'").fetchone()
 s.close()


def test_empty_cosine_index_is_not_relabelled_as_l2(tmp_path):
 import sqlite_vec
 p=tmp_path/'index.sqlite';conn=sqlite3.connect(p)
 conn.enable_load_extension(True);sqlite_vec.load(conn);conn.enable_load_extension(False)
 conn.execute('CREATE VIRTUAL TABLE vec_chunks USING vec0(embedding float[3] distance_metric=cosine)');conn.commit();conn.close();os.chmod(p,0o600)
 with pytest.raises(IndexManifestMismatch,match='schema'):store(p,spec())
 conn=sqlite3.connect(p)
 assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name='vector_index_manifest'").fetchone();conn.close()


def test_guarded_file_is_private_and_link_targets_are_preserved(tmp_path):
 p=tmp_path/'private.sqlite';s=store(p,spec());add(s);s.close()
 assert stat.S_IMODE(p.stat().st_mode)==0o600
 link=tmp_path/'linked.sqlite';link.symlink_to(p)
 with pytest.raises(IndexManifestMismatch):store(link,spec())
 hard=tmp_path/'hard.sqlite';os.link(p,hard)
 with pytest.raises(IndexManifestMismatch):store(hard,spec())
 hard.unlink()
 os.chmod(p,0o644)
 with pytest.raises(IndexManifestMismatch,match='0600'):store(p,spec())
 assert stat.S_IMODE(p.stat().st_mode)==0o644
 os.chmod(p,0o600);s=store(p,spec());assert s.count()==1;s.close()


def test_guarded_parent_symlink_and_relative_path_rejected(tmp_path):
 directory=tmp_path/'real';directory.mkdir();link=tmp_path/'alias';link.symlink_to(directory,target_is_directory=True)
 with pytest.raises(IndexManifestMismatch):store(link/'new.sqlite',spec())
 with pytest.raises(IndexManifestMismatch):store('relative-index.sqlite',spec())
 assert not (directory/'new.sqlite').exists()


def test_guarded_parent_mode_is_checked_without_changing_it(tmp_path):
 parent=tmp_path/'public';parent.mkdir(mode=0o755);os.chmod(parent,0o755)
 with pytest.raises(IndexManifestMismatch,match='0700'):store(parent/'new.sqlite',spec())
 assert stat.S_IMODE(parent.stat().st_mode)==0o755 and not (parent/'new.sqlite').exists()


def test_ordinary_table_cannot_impersonate_virtual_vector_schema(tmp_path):
 p=tmp_path/'ordinary.sqlite';conn=sqlite3.connect(p)
 conn.execute("CREATE TABLE vec_chunks(note TEXT DEFAULT 'embedding float[3]')");conn.commit();conn.close();os.chmod(p,0o600)
 with pytest.raises(IndexManifestMismatch,match='schema'):store(p,spec())
 conn=sqlite3.connect(p)
 assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name='vector_index_manifest'").fetchone();conn.close()


@pytest.mark.parametrize('populated',[False,True])
def test_unrelated_database_is_never_claimed_as_an_index(tmp_path,populated):
 p=tmp_path/'important.sqlite';conn=sqlite3.connect(p);conn.execute('CREATE TABLE important_data(id INTEGER PRIMARY KEY, value TEXT)')
 if populated:conn.execute("INSERT INTO important_data VALUES(1,'keep exactly')")
 conn.commit();before=conn.execute('SELECT * FROM important_data').fetchall();conn.close();os.chmod(p,0o600)
 with pytest.raises(IndexManifestMismatch,match='unrelated'):store(p,spec())
 conn=sqlite3.connect(p)
 assert conn.execute('SELECT * FROM important_data').fetchall()==before
 assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name='chunk_meta'").fetchone()
 assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name='vector_index_manifest'").fetchone();conn.close()


def test_unsafe_writable_ancestor_rejected_before_new_file(tmp_path):
 parent=tmp_path/'writable';parent.mkdir();os.chmod(parent,0o777)
 private=parent/'private';private.mkdir(mode=0o700)
 with pytest.raises(IndexManifestMismatch,match='ancestors'):store(private/'index.sqlite',spec())
 assert not (private/'index.sqlite').exists()


@pytest.mark.parametrize('table_sql',[
 "CREATE TABLE chunk_meta(note TEXT)",
 "CREATE TABLE fts_chunks(chunk_id TEXT,text TEXT)",
 "CREATE TABLE chunk_meta(chunk_id TEXT PRIMARY KEY,rowid_map INTEGER,text TEXT NOT NULL,metadata TEXT NOT NULL)",
])
def test_incompatible_empty_index_tables_cannot_acquire_manifest(tmp_path,table_sql):
 p=tmp_path/'unknown.sqlite';conn=sqlite3.connect(p);conn.execute(table_sql);conn.commit();before=conn.execute('SELECT name,sql FROM sqlite_master ORDER BY name').fetchall();conn.close();os.chmod(p,0o600)
 with pytest.raises(IndexManifestMismatch,match='schema'):store(p,spec())
 conn=sqlite3.connect(p);assert conn.execute('SELECT name,sql FROM sqlite_master ORDER BY name').fetchall()==before;conn.close()



def test_verification_is_read_only_and_roundtrip_stable(tmp_path):
 p=tmp_path/'index.sqlite';s=store(p,spec());add(s,ids=('one','two'));before=snapshot(s)
 first=s.verify_index();second=s.verify_index()
 assert first==second and first['valid'] and first['complete'] and first['bound']
 assert first['counts']=={'metadata':2,'dense':2,'sparse':2} and snapshot(s)==before
 s.close();reopened=store(p,spec());assert reopened.verify_index()==first;reopened.close()


@pytest.mark.parametrize('sql,error',[
 ("DELETE FROM vec_chunks WHERE rowid=1",'missing_dense'),
 ("INSERT INTO fts_chunks VALUES('orphan','unknown')",'orphan_sparse'),
 ("UPDATE fts_chunks SET text='changed' WHERE chunk_id='one'",'sparse_text_mismatch'),
 ("UPDATE chunk_meta SET metadata='[]' WHERE chunk_id='one'",'invalid_metadata'),
 ("UPDATE chunk_meta SET metadata='{\"number\":1e999}' WHERE chunk_id='one'",'invalid_metadata'),
])
def test_verification_detects_damaged_views_without_repairing_them(tmp_path,sql,error):
 s=store(tmp_path/'index.sqlite',spec());add(s);s._conn.execute(sql);s._conn.commit();before=snapshot(s)
 receipt=s.verify_index();assert not receipt['valid'] and receipt['errors'][error]>0
 assert snapshot(s)==before;s.close()


def test_verification_row_limit_is_incomplete_not_a_pass(tmp_path):
 s=store(tmp_path/'index.sqlite',spec());add(s,ids=('one','two'))
 result=s.verify_index(max_rows=1)
 assert not result['valid'] and not result['complete'] and 'content_sha256' not in result
 s.close()


def test_verification_rejects_blob_text_even_if_dense_sparse_parity_matches(tmp_path):
 s=store(tmp_path/'index.sqlite',spec());add(s)
 s._conn.execute("UPDATE chunk_meta SET text=CAST(text AS BLOB) WHERE chunk_id='one'")
 s._conn.execute("UPDATE fts_chunks SET text=CAST(text AS BLOB) WHERE chunk_id='one'");s._conn.commit()
 result=s.verify_index();assert not result['valid'] and result['errors']['invalid_rows']==1;s.close()


def test_legacy_duplicate_dense_mapping_cannot_pass_verification(tmp_path):
 p=tmp_path/'damaged-legacy.sqlite';conn=sqlite3.connect(p)
 conn.execute('CREATE TABLE chunk_meta(chunk_id TEXT PRIMARY KEY,rowid_map INTEGER,text TEXT NOT NULL,metadata TEXT NOT NULL,heat REAL,last_used REAL)');conn.commit();conn.close()
 s=store(p)
 s._conn.executemany("INSERT INTO chunk_meta VALUES(?,1,'same','{}',.3,0)",[('one',),('two',)])
 s._conn.execute('INSERT INTO vec_chunks(rowid,embedding) VALUES(1,?)',(s._embedding_blob([1,0,0]),))
 s._conn.executemany("INSERT INTO fts_chunks VALUES(?,'same')",[('one',),('two',)]);s._conn.commit()
 result=s.verify_index();assert not result['valid'] and not result['bound']
 assert result['counts']=={'metadata':2,'dense':1,'sparse':2}
 assert result['errors']['count_mismatch']==1 and result['errors']['duplicate_dense_mapping']==1;s.close()
