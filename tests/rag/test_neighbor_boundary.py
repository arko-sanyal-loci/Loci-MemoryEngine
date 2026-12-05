"""New positional reads must preserve existing index guards and stored provenance."""
import pytest
from loci_engine.tenant_storage import Identity
from loci_engine.vector_manifest import VectorIndexManifest, IndexManifestMismatch
from loci_engine.vectors import VectorStore


def bound(path):
    spec=VectorIndexManifest(Identity('synthetic','project','personal'),
        'synthetic-fixture:v1','a'*64,3,'q: ','d: ','fixture-v1')
    return VectorStore(str(path),3,expected_index=spec)


def populate(s):
    s.add(['before','seed','after','foreign'],[[1.,0,0]]*4,
          ['before','seed','after','foreign'],
          [{'source':'own','page':1,'start_index':0},
           {'source':'own','page':1,'start_index':10},
           {'source':'own','page':1,'start_index':20},
           {'source':'different','page':1,'start_index':20}])


def test_seed_metadata_is_hydrated_instead_of_trusting_caller_and_heat_unchanged(tmp_path):
    s=bound(tmp_path/'index.sqlite');populate(s)
    before=s._conn.execute('SELECT * FROM chunk_meta').fetchall()
    rows=s.neighbors([{'id':'seed','metadata':{'source':'different','page':1,'start_index':0}}])
    assert [r['id'] for r in rows]==['before','after']
    assert all(r['metadata']['source']=='own' for r in rows)
    assert s._conn.execute('SELECT * FROM chunk_meta').fetchall()==before
    assert not s._conn.in_transaction
    assert s.neighbors([{'id':'not-in-this-index','metadata':{'source':'own','start_index':0}}])==[]
    s.close()


@pytest.mark.parametrize('window',[0,1])
def test_manifest_check_applies_even_to_empty_expansion(tmp_path,window):
    s=bound(tmp_path/'index.sqlite');populate(s)
    s._conn.execute('DROP TRIGGER vector_manifest_no_update')
    s._conn.execute("UPDATE vector_index_manifest SET canonical_json='damaged'");s._conn.commit()
    with pytest.raises(IndexManifestMismatch):s.neighbors([],window=window)
    assert not s._conn.in_transaction
    s.close()


def test_legacy_handle_cannot_use_neighbors_after_binding(tmp_path):
    path=tmp_path/'index.sqlite';legacy=VectorStore(str(path),3);path.chmod(0o600)
    s=bound(path);populate(s)
    with pytest.raises(IndexManifestMismatch):legacy.neighbors([{'id':'seed'}])
    legacy.close();s.close()


@pytest.mark.parametrize('window',[-1,9,True,1.5])
def test_window_is_bounded_and_typed(tmp_path,window):
    s=bound(tmp_path/'index.sqlite')
    with pytest.raises(ValueError):s.neighbors([],window=window)
    s.close()


@pytest.mark.parametrize('seeds',[[{'id':'a'}]*65,[{'id':''}],['seed'],[{'metadata':{}}]])
def test_seeds_are_bounded_and_typed(tmp_path,seeds):
    s=bound(tmp_path/'index.sqlite')
    with pytest.raises(ValueError):s.neighbors(seeds)
    s.close()


def test_invalid_position_metadata_does_not_become_a_neighbor(tmp_path):
    s=bound(tmp_path/'index.sqlite');populate(s)
    s.add(['bool-page','string-start'],[[1.,0,0]]*2,['not positional']*2,
          [{'source':'own','page':True,'start_index':11},
           {'source':'own','page':1,'start_index':'12'}])
    assert [r['id'] for r in s.neighbors([{'id':'seed'}],window=8)]==['before','after']
    s.close()


def test_out_of_sqlite_range_positions_are_not_coerced_or_bound(tmp_path):
    s=bound(tmp_path/'index.sqlite');populate(s)
    s.add(['huge-start','huge-page'],[[1.,0,0]]*2,['unsupported position']*2,
          [{'source':'own','page':1,'start_index':10**30},
           {'source':'own','page':10**30,'start_index':15}])
    assert s.neighbors([{'id':'huge-start'},{'id':'huge-page'}])==[]
    assert [r['id'] for r in s.neighbors([{'id':'seed'}],window=8)]==['before','after']
    s.close()
