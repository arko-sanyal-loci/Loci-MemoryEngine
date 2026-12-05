"""Disposable synthetic consistency/rollback probe; no live index/model access."""
import argparse,hashlib,json,pathlib,sys,tempfile,types
p=argparse.ArgumentParser();p.add_argument('--repo',required=True,type=pathlib.Path);a=p.parse_args();root=a.repo.resolve()/'loci_engine'
pkg=types.ModuleType('loci_engine');pkg.__path__=[str(root)];sys.modules['loci_engine']=pkg
from loci_engine.tenant_storage import Identity
from loci_engine.vector_manifest import VectorIndexManifest,IndexManifestMismatch
from loci_engine.vectors import VectorStore
from dataclasses import replace
spec=VectorIndexManifest(Identity('synthetic-recipient','synthetic-workspace','personal'),'fixture-encoder:unit','a'*64,3,'query: ','document: ','fixture-v1')
with tempfile.TemporaryDirectory(prefix='loci-index-fixture-') as folder:
 path=str(pathlib.Path(folder)/'index.sqlite');s=VectorStore(path,3,expected_index=spec)
 s.add(['one','two'],[[1,0,0],[0,1,0]],['Synthetic marker one.','Synthetic marker two.'],[{'source':'fixture-one'},{'source':'fixture-two'}])
 before=s.verify_index()
 try:s.add(['one','new'],[[0,0,1]],['changed','new'],[{},{}])
 except ValueError:rejected_invalid_batch=True
 else:raise AssertionError('invalid batch accepted')
 assert s.verify_index()==before;s.close()
 rejected={}
 for label,expected in [('foreign_owner',replace(spec,identity=Identity('other-recipient','synthetic-workspace','personal'))),('wrong_scheme',replace(spec,scheme='fixture-v2')),('legacy_without_manifest',None)]:
  try:VectorStore(path,3,expected_index=expected)
  except IndexManifestMismatch:rejected[label]=True
  else:raise AssertionError('mismatched open accepted')
 s=VectorStore(path,3,expected_index=spec);assert s.verify_index()==before;s.close()
 print(json.dumps({'fixture_only':True,'real_model_or_private_data_used':False,'verification':before,'invalid_batch_rejected':rejected_invalid_batch,'mismatches_rejected':rejected,'source_sha256':{name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in ['vector_manifest.py','vectors.py','db.py','tenant_storage.py','heat.py']},'limits':'Consistency only, not identity/consent proof or a live migration. Exact representation hash is not logical equality across a rebuild.'},indent=2))
