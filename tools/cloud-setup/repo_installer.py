"""Manifest-pinned dependency staging; never modifies existing checkouts.

Build hooks are not sandboxed. Only reviewed recipe hashes permit execution.
Successful environments are deliberately not reused without full validation.
"""
import argparse
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import zipfile

REVISION = '2026-12-05.v2.1'
SLUG = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z')
REPOSITORY = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*\Z')
DIGEST = re.compile(r'[0-9a-f]{64}\Z')


def checked_path(path):
    path = Path(path).expanduser()
    if '..' in path.parts:
        raise ValueError('parent traversal path refused')
    path = path.absolute()
    for part in (path, *path.parents):
        if part.is_symlink():
            raise ValueError('symlink path refused')
    return path


def protected(repo):
    return repo['protected'] or any(word in (repo['mount']+' '+repo['repository']).lower()
                                    for word in ('private', 'personal', 'backup'))


def relative_file(name):
    if type(name) is not str or not name or '\\' in name or any(ord(c)<32 for c in name):
        raise ValueError('invalid recipe file')
    p = Path(name)
    if p.is_absolute() or any(part in ('.', '..') for part in p.parts) or str(p) != name:
        raise ValueError('recipe files must be normalized relative paths')
    return p


def validate_manifest(manifest):
    if type(manifest) is not dict or set(manifest) != {'version','repos'} or type(manifest['version']) is not int or manifest['version'] != 1:
        raise ValueError('manifest version 1 required')
    repos = manifest['repos']
    if type(repos) is not list or not 1 <= len(repos) <= 128:
        raise ValueError('bounded repository list required')
    seen = set()
    for repo in repos:
        if type(repo) is not dict or not {'mount','repository','aliases','ref','protected'} <= set(repo) or set(repo)-{'mount','repository','aliases','ref','protected','python','node','commit','tree'}:
            raise ValueError('invalid repository record')
        if type(repo['mount']) is not str or not SLUG.fullmatch(repo['mount']) or repo['mount'].casefold() in seen:
            raise ValueError('unique safe mount required')
        seen.add(repo['mount'].casefold())
        if type(repo['repository']) is not str or not REPOSITORY.fullmatch(repo['repository']):
            raise ValueError('invalid canonical repository')
        if type(repo['aliases']) is not list or not all(type(x) is str and REPOSITORY.fullmatch(x) for x in repo['aliases']):
            raise ValueError('invalid audited aliases')
        if type(repo['protected']) is not bool:
            raise ValueError('explicit protection required')
        ref = repo['ref']
        if (type(ref) is not str or not 1 <= len(ref) <= 256 or ref.startswith('-')
                or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_./-]*', ref)
                or '..' in ref or '//' in ref or ref.endswith(('/', '.'))):
            raise ValueError('bounded safe branch reference required')
        if ('commit' in repo) != ('tree' in repo):
            raise ValueError('commit/tree pins required together')
        if 'commit' in repo and not all(type(repo[k]) is str and re.fullmatch(r'[0-9a-f]{40}',repo[k]) for k in ('commit','tree')):
            raise ValueError('exact commit/tree SHA1 pins required')
        if protected(repo):
            continue
        if ref not in ('main','master'):
            raise ValueError('unprotected recipes require main/master')
        for kind in ('python','node'):
            recipe = repo.get(kind)
            if recipe is None:
                continue
            if type(recipe) is not dict or type(recipe.get('manifest_sha256')) is not dict or not recipe['manifest_sha256']:
                raise ValueError('recipe hash map required')
            for name, digest in recipe['manifest_sha256'].items():
                relative_file(name)
                if type(digest) is not str or not DIGEST.fullmatch(digest):
                    raise ValueError('invalid recipe digest')
            if kind == 'python':
                if (not {'kind','files','extras','manifest_sha256'} <= set(recipe) or set(recipe)-{'kind','files','extras','manifest_sha256','provide_wheel','wheel_dependencies'}) or recipe['kind'] not in ('package','requirements','uv'):
                    raise ValueError('invalid Python recipe')
                if type(recipe['files']) is not list or type(recipe['extras']) is not list:
                    raise ValueError('explicit files/extras required')
                for name in recipe['files']:
                    relative_file(name)
                    if name not in recipe['manifest_sha256']:
                        raise ValueError('requirements file must be hashed')
                if not all(type(x) is str and SLUG.fullmatch(x) for x in recipe['extras']):
                    raise ValueError('invalid extra')
                required = {'pyproject.toml','uv.lock'} if recipe['kind']=='uv' else ({'pyproject.toml'} if recipe['kind']=='package' else set(recipe['files']))
                if not required or not required <= recipe['manifest_sha256'].keys():
                    raise ValueError('missing required recipe hashes')
                provide=recipe.get('provide_wheel')
                if provide is not None:
                    if (recipe['kind']!='package' or type(provide) is not dict or set(provide)!={'name','version'}
                            or not all(type(provide[k]) is str and SLUG.fullmatch(provide[k]) for k in provide)):
                        raise ValueError('invalid explicit wheel provider')
                dependencies=recipe.get('wheel_dependencies',[])
                if type(dependencies) is not list or len(dependencies)>16 or (dependencies and recipe['kind']!='requirements'):
                    raise ValueError('wheel dependencies require bounded requirements recipe')
                for dependency in dependencies:
                    if (type(dependency) is not dict or set(dependency)!={'mount','name','commit','tree'}
                            or not all(type(dependency[k]) is str and SLUG.fullmatch(dependency[k]) for k in ('mount','name'))
                            or not all(type(dependency[k]) is str and re.fullmatch('[0-9a-f]{40}',dependency[k]) for k in ('commit','tree'))):
                        raise ValueError('invalid pinned wheel dependency')
            elif (set(recipe) != {'version','npm','manifest_sha256'} or recipe['version']!='26.14.0' or recipe['npm']!='11.21.3'
                  or not {'package.json','package-lock.json'} <= recipe['manifest_sha256'].keys()):
                raise ValueError('exact supported Node toolchain and manifests required')
    return manifest


def origin_repository(origin):
    match = re.fullmatch(r'(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)([\w.-]+/[\w.-]+?)(?:\.git)?/?', origin, re.I)
    return match.group(1).casefold() if match else None


def build_environment(environ=None):
    source = os.environ if environ is None else environ
    allowed = {'PATH','HOME','USER','LOGNAME','LANG','LC_ALL','TZ','TMPDIR',
               'HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','NO_PROXY','http_proxy','https_proxy','all_proxy','no_proxy',
               'SSL_CERT_FILE','SSL_CERT_DIR','REQUESTS_CA_BUNDLE','CURL_CA_BUNDLE',
               'NODE_EXTRA_CA_CERTS','NODE_USE_SYSTEM_CA','NPM_CONFIG_CAFILE','npm_config_cafile',
               'PIP_CERT','UV_NATIVE_TLS','UV_SYSTEM_CERTS',
               'PIP_INDEX_URL','PIP_EXTRA_INDEX_URL','PIP_TRUSTED_HOST','UV_INDEX_URL','UV_EXTRA_INDEX_URL'}
    env = {k:v for k,v in source.items() if k in allowed}
    env.update(UV_CONCURRENT_BUILDS='1',UV_CONCURRENT_INSTALLS='2',MAKEFLAGS='-j2',
               CMAKE_BUILD_PARALLEL_LEVEL='2',OMP_NUM_THREADS='2',HUSKY='0',
               PIP_DISABLE_PIP_VERSION_CHECK='1',PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD='1',
               PUPPETEER_SKIP_DOWNLOAD='true',npm_config_engine_strict='true',
               npm_config_ignore_scripts='true')
    return env


def main(embedded_manifest=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.set_defaults(apply=False)
    parser.add_argument('--apply',dest='apply',action='store_true')
    parser.add_argument('--plan',dest='apply',action='store_false')
    parser.add_argument('--manifest')
    parser.add_argument('--root',default='/workspace')
    parser.add_argument('--state',default=str(Path.home()/'.local/share/arc-repo-setup-v2'))
    parser.add_argument('--only',action='append',default=[])
    parser.add_argument('--source',action='append',default=[])
    parser.add_argument('--clone-missing',action='store_true')
    parser.add_argument('--fetch-pins',action='store_true')
    parser.add_argument('--python',default='3.12')
    parser.add_argument('--timeout',type=int,default=1200)
    args=parser.parse_args()
    if sys.version_info < (3,12):
        parser.error('Python 3.12+ required for safe archive extraction')
    if not 30 <= args.timeout <= 7200 or not re.fullmatch(r'3\.\d+(?:\.\d+)?',args.python):
        parser.error('bounded timeout and numeric Python version required')
    try:
        manifest=validate_manifest(json.loads(Path(args.manifest).read_text()) if args.manifest else embedded_manifest)
        root,state=checked_path(args.root),checked_path(args.state)
        names={r['mount'] for r in manifest['repos']}
        if set(args.only)-names: raise ValueError('unknown repository selection')
        overrides={}
        for value in args.source:
            mount,sep,path=value.partition('=')
            if not sep or mount not in names or mount in overrides or not path: raise ValueError('invalid source override')
            overrides[mount]=path
        selected=[r for r in manifest['repos'] if not args.only or r['mount'] in args.only]
        sources={r['mount']:Path(overrides.get(r['mount'],str(root/r['mount']))).expanduser().absolute() for r in selected}
        if any('..' in path.parts for path in sources.values()):
            raise ValueError('parent traversal source refused')
        if state==root or state in root.parents: raise ValueError('state cannot contain checkout root')
        for path in sources.values():
            if state==path or state in path.parents or path in state.parents: raise ValueError('state and source must not overlap')
    except (ValueError,TypeError,OSError) as exc:
        parser.error(str(exc))
    if not args.apply:
        for repo in selected:
            if protected(repo):
                action='preserve entirely'
            elif 'commit' in repo:
                action=f"snapshot pinned commit {repo['commit']} tree {repo['tree']}; execute only hash-verified recipes"
            else:
                action='snapshot committed HEAD; execute only hash-verified recipes'
            print(repo['mount']+': '+action)
        return 0
    os.umask(0o077)
    root.mkdir(parents=True,exist_ok=True);state.mkdir(parents=True,exist_ok=True)
    for directory in (state,state/'runs'):
        checked_path(directory);directory.mkdir(exist_ok=True)
        if directory.stat().st_uid!=os.getuid() or directory.stat().st_mode & 0o077:
            parser.error('state/runs must be owner-owned mode700; permissions unchanged')
    lockpath=checked_path(state/'setup.lock')
    with lockpath.open('a') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: parser.error('another setup is running')
        run=Path(tempfile.mkdtemp(prefix=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ-'),dir=state/'runs'))
        report={'revision':REVISION,'manifest_sha256':hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest(),'repositories':[]}
        git_env=dict(os.environ,GIT_TERMINAL_PROMPT='0',GIT_LFS_SKIP_SMUDGE='1')
        clean=build_environment()
        wheels={}
        def save():
            target=run/'report.tmp';target.write_text(json.dumps(report,indent=2)+'\n');target.replace(run/'report.json')
        for repo in selected:
            row={'mount':repo['mount'],'repository':repo['repository']};report['repositories'].append(row)
            if protected(repo):
                row['status']='preserved';save();continue
            work=run/repo['mount'];work.mkdir();logpath=work/'install.log'
            try:
                with logpath.open('wb') as log:
                    def command(argv,cwd,env=None,capture=False):
                        log.write(('COMMAND '+shlex.join(map(str,argv))+'\n').encode());log.flush()
                        proc=subprocess.Popen(list(map(str,argv)),cwd=cwd,env=clean if env is None else env,
                                              stdout=subprocess.PIPE if capture else log,stderr=log,start_new_session=True)
                        try: output,_=proc.communicate(timeout=args.timeout)
                        except BaseException:
                            try:os.killpg(proc.pid,signal.SIGKILL)
                            except ProcessLookupError:pass
                            proc.communicate();raise
                        if proc.returncode:raise RuntimeError('command failed; inspect owner-private log')
                        return output
                    def git(*options,cwd,remote=False):
                        return command(['git','-c','core.hooksPath=/dev/null','-c','core.fsmonitor=false',*options],cwd,git_env if remote else dict(clean,GIT_OPTIONAL_LOCKS='0'),True)
                    checkout=checked_path(sources[repo['mount']])
                    if not checkout.exists():
                        if not args.clone_missing:raise RuntimeError('source missing; cloning not enabled')
                        staging=work/'clone'
                        git('clone','--depth=1','--branch',repo['ref'],f"https://github.com/{repo['repository']}.git",staging,cwd=root,remote=True)
                        checked_path(checkout.parent)
                        if not checkout.parent.is_dir() or checkout.exists():raise RuntimeError('clone destination unavailable; staging preserved')
                        staging.rename(checkout)
                    if not (checkout/'.git').exists():raise RuntimeError('source is not a Git checkout')
                    origin=git('remote','get-url','origin',cwd=checkout).decode().strip()
                    if origin_repository(origin) not in {x.casefold() for x in [repo['repository'],*repo['aliases']]}:
                        raise RuntimeError('origin does not match audited aliases')
                    sha=git('rev-parse','HEAD',cwd=checkout).decode().strip()
                    if not re.fullmatch('[0-9a-f]{40,64}',sha):raise RuntimeError('invalid committed revision')
                    row.update(checkout_commit=sha,working_tree_dirty=bool(git('status','--porcelain',cwd=checkout).strip()))
                    archive_repo=checkout
                    if 'commit' in repo:
                        sha=repo['commit']
                        try:
                            found=git('rev-parse','--verify',sha+'^{commit}',cwd=checkout).decode().strip()
                        except RuntimeError:
                            if not args.fetch_pins:
                                raise RuntimeError('pinned commit unavailable locally; explicit --fetch-pins required') from None
                            archive_repo=work/'pinned.git'
                            git('init','--bare',archive_repo,cwd=work)
                            git('fetch','--depth=1','--no-tags',f"https://github.com/{repo['repository']}.git",sha,cwd=archive_repo,remote=True)
                            found=git('rev-parse','--verify',sha+'^{commit}',cwd=archive_repo).decode().strip()
                        tree=git('rev-parse',sha+'^{tree}',cwd=archive_repo).decode().strip()
                        if found!=sha or tree!=repo['tree']:
                            raise RuntimeError('pinned commit/tree mismatch')
                        row['tree']=tree
                    row['commit']=sha
                    snapshot=work/'source';snapshot.mkdir();archive=work/'source.tar'
                    git('archive','--format=tar',f'--output={archive}',sha,cwd=archive_repo)
                    with tarfile.open(archive) as tf:tf.extractall(snapshot,filter='data')
                    archive.unlink();row['source']=str(snapshot)
                    # Archive modes bypass umask; restrict only the NEW snapshot.
                    for member in snapshot.rglob('*'):
                        if member.is_symlink():
                            continue
                        if member.is_dir():
                            member.chmod(0o700)
                        elif member.is_file():
                            member.chmod(0o600 | (member.stat().st_mode & 0o100))
                    for kind in ('python','node'):
                        for name,digest in repo.get(kind,{}).get('manifest_sha256',{}).items():
                            file=checked_path(snapshot/relative_file(name))
                            if not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest()!=digest:
                                raise RuntimeError('reviewed recipe manifest mismatch')
                    tree={str(f.relative_to(snapshot)):hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(snapshot.rglob('*')) if f.is_file() and not f.is_symlink()}
                    (work/'source-hashes.json').write_text(json.dumps(tree,sort_keys=True))
                    data=work/'data';data.mkdir()
                    env=dict(clean,LOCI_DB_PATH=str(data/'context.sqlite3'),LOCI_GLASSBOX_PATH=str(data/'glassbox.jsonl'),LOCI_AGENT_REGISTRY=str(data/'agents.json'),LOCI_FEEDBACK_PATH=str(data/'feedback.jsonl'))
                    (work/'development.env').write_text('\n'.join('export '+k+'='+shlex.quote(v) for k,v in env.items() if k.startswith('LOCI_'))+'\n')
                    overrides=[]
                    recipe=repo.get('python',{})
                    for dependency in recipe.get('wheel_dependencies',[]):
                        supplied=wheels.get(dependency['mount'])
                        if (not supplied or any(supplied[k]!=dependency[k] for k in ('name','commit','tree'))):
                            raise RuntimeError('verified earlier same-run wheel provider required')
                        wheel=checked_path(supplied['path'])
                        st=wheel.stat()
                        if (not wheel.is_relative_to(run) or not wheel.is_file() or st.st_uid!=os.getuid()
                                or st.st_nlink!=1 or st.st_mode & 0o077
                                or hashlib.sha256(wheel.read_bytes()).hexdigest()!=supplied['sha256']):
                            raise RuntimeError('wheel provenance or permission mismatch')
                        lines=[line.strip() for file in recipe['files'] for line in (snapshot/file).read_text().splitlines()
                               if line.strip() and not line.lstrip().startswith('#')]
                        matching=[line for line in lines if re.match(r'^'+re.escape(dependency['name'])+r'\s*@\s*git\+https://',line,re.I)]
                        if len(matching)!=1:
                            raise RuntimeError('exact direct VCS requirement required for wheel substitution')
                        actual_url=matching[0].split('@',1)[1].strip()
                        accepted={('git+https://github.com/'+origin+suffix+dependency['commit']).casefold()
                                  for origin in supplied['audited_repositories'] for suffix in ('.git@','@')}
                        if actual_url.casefold() not in accepted:
                            raise RuntimeError('original VCS requirement differs from reviewed wheel source')
                        overrides.append(dependency['name']+' @ '+wheel.as_uri()+'#sha256='+supplied['sha256'])
                        row.setdefault('substituted_dependencies',[]).append(dict(supplied))
                    override_file=None
                    if overrides:
                        override_file=work/'overrides.txt';override_file.write_text('\n'.join(overrides)+'\n')
                    provide=recipe.get('provide_wheel')
                    if provide:
                        project=tomllib.loads((snapshot/'pyproject.toml').read_text()).get('project',{})
                        if project.get('name')!=provide['name'] or project.get('version')!=provide['version']:
                            raise RuntimeError('static project identity differs from wheel declaration')
                    installed=[]
                    recipe=repo.get('python')
                    if recipe:
                        venv=work/'venv';env.update(UV_PROJECT_ENVIRONMENT=str(venv),VIRTUAL_ENV=str(venv))
                        command(['uv','venv','--python',args.python,venv],snapshot,env)
                        if recipe['kind']=='uv':
                            argv=['uv','sync','--frozen','--no-default-groups','--python',args.python]
                            for extra in recipe['extras']:argv+=['--extra',extra]
                        else:
                            argv=['uv','pip','install','--python',venv/'bin/python']
                            if recipe['kind']=='package':argv+=['-e','.'+('['+','.join(recipe['extras'])+']' if recipe['extras'] else '')]
                            else:
                                for file in recipe['files']:argv+=['-r',file]
                        if override_file:argv+=['--overrides',override_file]
                        command(argv,snapshot,env)
                        command(['uv','pip','check','--python',venv/'bin/python'],snapshot,env)
                        frozen=command(['uv','pip','freeze','--python',venv/'bin/python'],snapshot,env,True)
                        (work/'resolved-requirements.txt').write_bytes(frozen)
                        row.update(python=str(venv/'bin/python'),freeze_sha256=hashlib.sha256(frozen).hexdigest());installed.append('python')
                        if provide:
                            destination=work/'wheels';destination.mkdir()
                            command(['uv','build','--wheel','--out-dir',destination],snapshot,env)
                            produced=[]
                            for artifact in destination.iterdir():
                                checked_path(artifact)
                                if artifact.name=='.gitignore':
                                    st=artifact.stat()
                                    if (not artifact.is_file() or st.st_uid!=os.getuid() or st.st_nlink!=1
                                            or st.st_mode & 0o077 or artifact.read_bytes()!=b'*'):
                                        raise RuntimeError('unexpected wheel directory marker')
                                else:
                                    produced.append(artifact)
                            if len(produced)!=1 or produced[0].suffix!='.whl':
                                raise RuntimeError('exactly one wheel required')
                            wheel=checked_path(produced[0])
                            if not wheel.is_file() or wheel.stat().st_nlink!=1 or wheel.stat().st_uid!=os.getuid():
                                raise RuntimeError('wheel must be owner-owned regular unlinked artifact')
                            wheel.chmod(0o600)
                            normalize=lambda value: re.sub(r'[-_.]+','-',value).lower()
                            parts=wheel.name[:-4].split('-')
                            if len(parts) not in (5,6) or normalize(parts[0])!=normalize(provide['name']) or parts[1]!=provide['version']:
                                raise RuntimeError('wheel filename identity mismatch')
                            with zipfile.ZipFile(wheel) as archive:
                                metadata=[n for n in archive.namelist() if n.endswith('.dist-info/METADATA')]
                                if len(metadata)!=1:raise RuntimeError('single wheel metadata required')
                                from email.parser import BytesParser
                                headers=BytesParser().parsebytes(archive.read(metadata[0]))
                                if headers.get_all('Name')!=[provide['name']] or headers.get_all('Version')!=[provide['version']]:
                                    raise RuntimeError('wheel metadata identity mismatch')
                            supplied=dict(name=provide['name'],version=provide['version'],path=str(wheel),
                                sha256=hashlib.sha256(wheel.read_bytes()).hexdigest(),repository=repo['repository'],
                                commit=sha,tree=git('rev-parse',sha+'^{tree}',cwd=archive_repo).decode().strip(),
                                audited_repositories=[repo['repository'],*repo['aliases']])
                            row['provided_wheel']=supplied
                    if repo.get('node'):
                        # npm's exact node package uses an install hook to acquire
                        # its binary; application/dependency scripts remain disabled.
                        exact_toolchain=False
                        try:
                            exact_toolchain=(command(['node','--version'],work,env,True).decode().strip()=='v26.14.0'
                                and command(['npm','--version'],work,env,True).decode().strip()=='11.21.3')
                        except (OSError,RuntimeError):
                            pass
                        if not exact_toolchain:
                            tools=work/'node-toolchain';tools.mkdir()
                            toolenv=dict(env,npm_config_ignore_scripts='false')
                            command(['npm','install','--prefix',tools,'--no-audit','--no-fund','--save-exact','node@26.14.0','npm@11.21.3'],work,toolenv)
                            env['PATH']=str(tools/'node_modules/.bin')+os.pathsep+env.get('PATH','/usr/bin:/bin')
                            if command(['node','--version'],snapshot,env,True).decode().strip()!='v26.14.0' or command(['npm','--version'],snapshot,env,True).decode().strip()!='11.21.3':
                                raise RuntimeError('toolchain version mismatch')
                        row['node_toolchain']='existing exact versions' if exact_toolchain else 'new run-local exact versions'
                        command(['npm','ci','--ignore-scripts','--no-audit','--no-fund'],snapshot,env);installed.append('node-dependencies-only')
                    row.update(status='installed' if installed else 'source-ready',installed=installed,reuse='disabled; fresh snapshot/environment',limitations='No app build, tests, service, model, GPU driver, database migration or deployment performed.')
                    if 'provided_wheel' in row:wheels[repo['mount']]=row['provided_wheel']
            except Exception as exc:
                row.update(status='failed',reason=type(exc).__name__+': '+str(exc)[:240])
            finally:
                save()
            print(repo['mount']+': '+row['status'],flush=True)
        print('Owner-private report: '+str(run/'report.json'))
        return int(any(r['status']=='failed' for r in report['repositories']))


if __name__=='__main__':
    sys.exit(main())
