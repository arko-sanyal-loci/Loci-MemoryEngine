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
