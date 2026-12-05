"""Conservative source evidence, never an installer or an authorization decision.

Accepts caller-supplied source text, explicit import mappings and local-module
names. Does not import inspected code, resolve markers, query packages or read
lockfiles. Python 3.11+ is required for TOML; install the `evidence` extra.
"""
import ast
import hashlib
import platform
import re
import sys
import tomllib
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name


def inspect_dependencies(source, pyproject, *, module_map, local_modules=(),
                         stdlib_runtime=None):
    """Return evidence for one source file, not an entire repository inventory.

    stdlib_runtime=(major, minor) explicitly opts into this interpreter's stdlib
    catalog. A different target is rejected, not approximated. Module maps and
    local-module names are caller assertions, not discovered installation facts.
    """
    if type(source) is not str or type(pyproject) is not str:
        raise ValueError('source and TOML text required')
    if type(module_map) is not dict or any(
            type(k) is not str or not k.isidentifier() or type(v) is not str
            or not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?',v)
            for k,v in module_map.items()):
        raise ValueError('explicit top-level module to distribution mapping required')
    local=set(local_modules)
    if any(type(k) is not str or not k.isidentifier() for k in local) or local.intersection(module_map):
        raise ValueError('local modules must be explicit and not also mapped')
    runtime=tuple(sys.version_info[:2])
    if stdlib_runtime is not None and (type(stdlib_runtime) is not tuple or stdlib_runtime!=runtime):
        raise ValueError('stdlib catalog only supports explicitly selected current runtime')
    stdlib=sys.stdlib_module_names if stdlib_runtime is not None else frozenset()
    if stdlib.intersection(module_map) or stdlib.intersection(local):
        raise ValueError('ambiguous stdlib/local/mapping classification')
    tree=ast.parse(source)
    project=tomllib.loads(pyproject).get('project',{})
    if type(project) is not dict:raise ValueError('project table required')
    dynamic=project.get('dynamic',[])
    if type(dynamic) is not list:raise ValueError('invalid dynamic declarations')
    declarations=project.get('dependencies',[])
    if type(declarations) is not list or any(type(x) is not str for x in declarations):
        raise ValueError('dependencies must be an array of PEP508 strings')
    declared={}
    for item in declarations:
        r=Requirement(item);name=canonicalize_name(r.name)
        declared.setdefault(name,[]).append({'requirement':item,'specifier':str(r.specifier),
            'conditional':r.marker is not None,'direct_reference':r.url is not None})
    imports=[];unknowns=[]
    def visit(node,conditional=False,deferred=False):
        if isinstance(node,(ast.Import,ast.ImportFrom)):
            relative=isinstance(node,ast.ImportFrom) and node.level>0
            names=[a.name.split('.')[0] for a in node.names] if isinstance(node,ast.Import) else [node.module.split('.')[0] if node.module else '']
            for module in names:
                entry={'module':module,'line':node.lineno,'conditional':conditional,'deferred':deferred}
                if relative:status='relative_local'
                elif module in local:status='asserted_local'
                elif module in stdlib:status='runtime_stdlib'
                elif module not in module_map:status='unmapped'
                else:
                    dist=canonicalize_name(module_map[module]);entry['distribution']=dist
                    rows=declared.get(dist,[])
                    if not rows:status='declaration_unknown' if 'dependencies' in dynamic else 'undeclared'
                    elif all(r['conditional'] for r in rows):status='conditional_declaration'
                    else:status='declared'
                entry['status']=status;imports.append(entry)
                if status in ('unmapped','declaration_unknown','conditional_declaration') or conditional or deferred:
                    unknowns.append(dict(entry))
            return
        deferred=deferred or isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda))
        conditional=conditional or isinstance(node,(ast.If,ast.Try,ast.For,ast.AsyncFor,ast.While,ast.With,ast.AsyncWith,ast.Match,getattr(ast,'TryStar',ast.Try)))
        for child in ast.iter_child_nodes(node):visit(child,conditional,deferred)
    visit(tree)
    observed={r['distribution'] for r in imports if 'distribution' in r}
    return {'source_sha256':hashlib.sha256(source.encode()).hexdigest(),
        'pyproject_sha256':hashlib.sha256(pyproject.encode()).hexdigest(),
        'runtime':{'python':platform.python_version(),'platform':sys.platform,'stdlib_catalog_enabled':stdlib_runtime is not None},
        'caller_assertions':{'module_map':dict(sorted(module_map.items())), 'local_modules':sorted(local)},
        'imports':imports,'declarations':declared,'unknowns':unknowns,
        'unconditional_undeclared':sorted({r['distribution'] for r in imports if r['status']=='undeclared' and not r['conditional'] and not r['deferred']}),
        'declared_not_observed_in_this_file':sorted(set(declared)-observed),
        'limitations':['No installed or resolved version evidence; specifiers are declarations only.',
            'Lockfiles, conflicting pins, build-system dependencies and extras are not evaluated.',
            'Dynamic imports, import path shadowing and whole-repository coverage are unsupported.',
            'Conditional/deferred imports and environment markers are not resolved.']}


def dependency_report(source, pyproject, *, target_distribution, module_map,
                      local_modules=(), stdlib_runtime=None):
    """Mechanically render one-file dependency evidence; no model/installer.

    Exact pins are declarations, never proof of installed versions. Target
    syntax, input hashes, caller assertions and limitations remain explicit.
    Authorization/source ownership must be established by the caller first.
    """
    from packaging.specifiers import SpecifierSet
    import json

    if (type(target_distribution) is not str or not re.fullmatch(
            r'[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?',target_distribution)):
        raise ValueError('explicit distribution target required')
    if not isinstance(local_modules,(tuple,list)):
        raise ValueError('local modules must be an explicit sequence')
    evidence=inspect_dependencies(source,pyproject,module_map=module_map,
                                  local_modules=tuple(local_modules),
                                  stdlib_runtime=stdlib_runtime)
    target=canonicalize_name(target_distribution)
    rows=evidence['declarations'].get(target,[])
    exact=None
    if len(rows)==1 and not rows[0]['conditional'] and not rows[0]['direct_reference']:
        specifiers=list(SpecifierSet(rows[0]['specifier']))
        if len(specifiers)==1 and specifiers[0].operator=='==' and '*' not in specifiers[0].version:
            exact=specifiers[0].version
    assertions={**evidence['caller_assertions'],'stdlib_runtime':stdlib_runtime}
    assertion_hash=hashlib.sha256(json.dumps(assertions,sort_keys=True,
        separators=(',',':'),ensure_ascii=True).encode()).hexdigest()
    sources={'source':'python:'+evidence['source_sha256'],
             'pyproject':'pyproject:'+evidence['pyproject_sha256'],
             'assertions':'assertions:'+assertion_hash}
    facts={
        'undeclared_distributions':evidence['unconditional_undeclared'],
        'unknown_import_modules':sorted({r['module'] for r in evidence['imports'] if r['status']=='unmapped'}),
        'declared_exact_version':exact,
        'installed_version_known':False,
        'citations':sorted(sources.values()),
    }
    return {'kind':'one_file_static_dependency_report_v1','target_distribution':target,
            'facts':facts,'sources':sources,'evidence':evidence,
            'version_status':'declared_exact' if exact is not None else 'not_exact_or_unavailable',
            'limitations':evidence['limitations']+[
                'Caller mappings/local names are assertions, not observed installation facts.',
                'Exact declaration requires one unconditional non-URL singleton == pin; no resolution is performed.',
                'No source ownership, user consent or execution authority is established.']}


def check_dependency_rendering(source, pyproject, candidate, **report_options):
    """Compare critical fields with a recomputed report, never approve prose.

    Returns authoritative facts even when rendering differs. The caller should
    display those facts or abstain, not retry a model until it guesses them.
    This does not validate arbitrary explanation text or grant install rights.
    """
    report=dependency_report(source,pyproject,**report_options)
    expected=report['facts']
    normalized={}
    valid=type(candidate) is dict and set(candidate)==set(expected)
    if valid:
        for key in ('undeclared_distributions','unknown_import_modules','citations'):
            value=candidate[key]
            if type(value) is not list or any(type(item) is not str for item in value):
                valid=False
                break
            normalized[key]=sorted(value)
        version=candidate['declared_exact_version']
        if version is not None and type(version) is not str:
            valid=False
        if type(candidate['installed_version_known']) is not bool:
            valid=False
        normalized.update(declared_exact_version=version,
                          installed_version_known=candidate['installed_version_known'])
    matches=valid and normalized==expected
    return {'matches':matches,'facts':expected,'report':report,
            'mismatched_fields':sorted(k for k,v in expected.items() if not valid or normalized.get(k)!=v)}
