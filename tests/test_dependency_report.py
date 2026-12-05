"""Static facts must not depend on a model's invented packages/versions."""
import copy,hashlib
import pytest
from loci_engine.dependency_evidence import dependency_report,check_dependency_rendering


def report(source='import canvas_io\n',project='[project]\ndependencies=["river-core==7.1"]',**kw):
 options=dict(target_distribution='canvas-parse',module_map={'canvas_io':'Canvas_Parse'})
 options.update(kw);return dependency_report(source,project,**options)


def test_target_mapping_and_unrelated_declared_version_are_not_confused():
 r=report()
 assert r['facts']['undeclared_distributions']==['canvas-parse']
 assert r['facts']['declared_exact_version'] is None and r['facts']['installed_version_known'] is False
 assert r['target_distribution']=='canvas-parse'

@pytest.mark.parametrize('requirement,expected',[
 ('canvas-parse==2.4','2.4'),('canvas-parse==0','0'),('canvas-parse>=2',None),
 ('canvas-parse==2.*',None),('canvas-parse===arbitrary',None),
 ('canvas-parse==2.4,!=2.5',None),('canvas-parse @ https://example.invalid/code.whl',None),
 ("canvas-parse==2.4; python_version >= '3.12'",None),
])
def test_declarations_not_installed_or_resolved_versions(requirement,expected):
 import json
 r=report(project='[project]\ndependencies=['+json.dumps(requirement)+']')
 assert r['facts']['declared_exact_version']==expected
 assert r['facts']['installed_version_known'] is False


def test_conflicting_or_repeated_pins_remain_unresolved():
 for values in ['"canvas-parse==1","canvas-parse==2"','"canvas-parse==1","canvas-parse==1"']:
  assert report(project='[project]\ndependencies=['+values+']')['facts']['declared_exact_version'] is None


def test_dynamic_declarations_and_unmapped_modules_are_different_unknowns():
 r=report(source='import canvas_io\nimport no_mapping\n',project='[project]\ndynamic=["dependencies"]')
 assert r['facts']['undeclared_distributions']==[]
 assert r['facts']['unknown_import_modules']==['no_mapping']


def test_relative_local_conditional_and_deferred_do_not_become_missing_installs():
 r=report(source='from .cache import item\nimport local_util\ntry:\n import canvas_io\nexcept ImportError:\n pass\ndef fn():\n import canvas_io\n',local_modules=['local_util'])
 assert r['facts']['undeclared_distributions']==[] and r['facts']['unknown_import_modules']==[]


def test_hash_citations_bind_each_input_and_assertion_without_source_text():
 source='import canvas_io\n';project='[project]\ndependencies=[]';r=report(source,project)
 assert r['sources']['source']=='python:'+hashlib.sha256(source.encode()).hexdigest()
 assert r['sources']['pyproject']=='pyproject:'+hashlib.sha256(project.encode()).hexdigest()
 changed=report(source,project,module_map={'canvas_io':'different-library'})
 assert r['sources']['assertions']!=changed['sources']['assertions']
 assert len(set(r['facts']['citations']))==3


def test_checked_rendering_can_reorder_arrays_but_not_add_claims_or_installed_evidence():
 r=report();candidate=copy.deepcopy(r['facts']);candidate['citations'].reverse()
 args=dict(target_distribution='canvas-parse',module_map={'canvas_io':'Canvas_Parse'})
 assert check_dependency_rendering('import canvas_io\n','[project]\ndependencies=["river-core==7.1"]',candidate,**args)['matches']
 for change in [dict(undeclared_distributions=['river-core']),dict(declared_exact_version='7.1'),dict(installed_version_known=True),dict(installed_version_known=0),dict(citations=[]),dict(extra='ignore me')]:
  altered=candidate|change
  checked=check_dependency_rendering('import canvas_io\n','[project]\ndependencies=["river-core==7.1"]',altered,**args)
  assert not checked['matches'] and checked['facts']==r['facts']
 assert candidate['citations']==list(reversed(r['facts']['citations']))

@pytest.mark.parametrize('change',[{'target_distribution':'kit>=2'},{'target_distribution':'kit;rm'},{'target_distribution':None},{'local_modules':'local_util'},{'module_map':{'canvas_io':'kit>=2'}}])
def test_invalid_targets_and_assertions_rejected(change):
 with pytest.raises(ValueError):report(**change)


def test_inspected_source_is_parsed_without_running_its_body():
 r=report(source="raise RuntimeError('must not execute')\nimport canvas_io\n")
 assert r['facts']['undeclared_distributions']==['canvas-parse']
