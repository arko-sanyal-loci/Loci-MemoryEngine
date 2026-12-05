"""Disposable local Git + fake package tools; never remote Git or package installation."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).with_name('repo_installer.py')
SPEC = importlib.util.spec_from_file_location('reviewed_repo_installer', SCRIPT)
installer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(installer)
REAL_GIT = shutil.which('git')


class RepoInstallerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='arc-installer-fixture-')
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.root, self.state = self.base/'checkouts', self.base/'private-state'
        self.root.mkdir(mode=0o700)
        self.tools = self.base/'fake-tools'
        self.tools.mkdir(mode=0o700)
        self.gitlog, self.buildlog = self.base/'git-calls.jsonl', self.base/'build-calls.jsonl'
        self.gitenvlog, self.fetch_source = self.base/'git-env.jsonl', self.base/'local-fetch-source.txt'
        self.env = dict(os.environ, PATH=str(self.tools)+os.pathsep+os.environ.get('PATH', ''),
                        GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null',
                        PYTHONDONTWRITEBYTECODE='1', OPENAI_API_KEY='synthetic-not-forwarded',
                        GITHUB_TOKEN='synthetic-not-forwarded', id_rsa='synthetic-not-forwarded',
                        SSH_AUTH_SOCK='/synthetic/no-agent', PYTHONPATH='/synthetic/no-pythonpath',
                        HTTPS_PROXY='http://synthetic.proxy.invalid:8000',
                        SSL_CERT_FILE='/synthetic/ca.pem')
        self.write_tool('git', f'''
import json, os, sys
from pathlib import Path
with Path({str(self.gitlog)!r}).open('a') as stream: stream.write(json.dumps(sys.argv[1:])+'\\n')
with Path({str(self.gitenvlog)!r}).open('a') as stream:
    stream.write(json.dumps({{'argv':sys.argv[1:],'cwd':str(Path.cwd()),'env_keys':sorted(os.environ)}})+'\\n')
arguments=sys.argv[1:]
if 'fetch' in arguments:
    local=Path({str(self.fetch_source)!r})
    if not local.is_file(): raise SystemExit(97)
    if 'https://github.com/synthetic/canonical.git' not in arguments: raise SystemExit(97)
    arguments=[local.read_text() if x=='https://github.com/synthetic/canonical.git' else x for x in arguments]
if any(x in arguments for x in ('clone','pull','push','ls-remote')) or any(x.startswith(('http://','https://','ssh://')) for x in arguments):
    raise SystemExit(97)  # Every network-looking operation is blocked or redirected to a disposable LOCAL fixture.
os.execv({REAL_GIT!r}, [{REAL_GIT!r}, *arguments])
''')
        self.write_tool('uv', f'''
import json, os, sys
from pathlib import Path
with Path({str(self.buildlog)!r}).open('a') as stream:
    stream.write(json.dumps({{'tool':'uv','argv':sys.argv[1:],'cwd':str(Path.cwd()),'env_keys':sorted(os.environ),
        'HOME':os.environ.get('HOME'),'HTTPS_PROXY':os.environ.get('HTTPS_PROXY'),'SSL_CERT_FILE':os.environ.get('SSL_CERT_FILE')}})+'\\n')
if 'failpkg' in Path.cwd().parts: raise SystemExit(23)
if sys.argv[1:2]==['venv']:
    target=Path(sys.argv[-1]);(target/'bin').mkdir(parents=True)
    (target/'bin/python').write_text('synthetic interpreter placeholder')
if sys.argv[1:3]==['pip','freeze']: print('synthetic-fixture==1.0')
''')
        for tool, version in (('node', 'v26.14.0'), ('npm', '11.21.3')):
            self.write_tool(tool, f'''
import json, os, sys
from pathlib import Path
with Path({str(self.buildlog)!r}).open('a') as stream:
    stream.write(json.dumps({{'tool':{tool!r},'argv':sys.argv[1:],'cwd':str(Path.cwd()),'env_keys':sorted(os.environ),
        'HOME':os.environ.get('HOME'),'HTTPS_PROXY':os.environ.get('HTTPS_PROXY'),'SSL_CERT_FILE':os.environ.get('SSL_CERT_FILE')}})+'\\n')
if sys.argv[1:]==['--version']: print({version!r})
''')

    def write_tool(self, name, body):
        target = self.tools/name
        target.write_text('#!'+sys.executable+'\n'+body)
        target.chmod(0o700)

    def git(self, folder, *arguments):
        return subprocess.run([REAL_GIT, '-c', 'core.hooksPath=/dev/null',
            '-c', 'user.name=Synthetic Fixture', '-c', 'user.email=fixture@example.invalid',
            *map(str, arguments)], cwd=folder, env=self.env, check=True,
            capture_output=True, text=True).stdout.strip()

    def checkout(self, name='example', *, origin='https://github.com/synthetic/canonical.git', python=False, node=False):
        folder = self.root/name
        folder.mkdir(mode=0o700)
        self.git(folder, 'init', '--template=', '--initial-branch=main')
        (folder/'source.txt').write_text('committed source\n')
        (folder/'.gitignore').write_text('.venv/\n*.db\nuntracked.txt\n')
        record = {'mount': name, 'repository': 'synthetic/canonical',
                  'aliases': ['synthetic/old-name'], 'ref': 'main', 'protected': False}
        if python:
            data = b'[project]\nname="synthetic-fixture"\nversion="1.0"\n'
            (folder/'pyproject.toml').write_bytes(data)
            record['python'] = {'kind': 'package', 'files': [], 'extras': [],
                                'manifest_sha256': {'pyproject.toml': hashlib.sha256(data).hexdigest()}}
        if node:
            manifests = {'package.json': b'{"name":"synthetic-fixture","version":"1.0.0"}',
                         'package-lock.json': b'{"lockfileVersion":3}'}
            for path, data in manifests.items():
                (folder/path).write_bytes(data)
            record['node'] = {'version': '26.14.0', 'npm': '11.21.3',
                              'manifest_sha256': {p:hashlib.sha256(d).hexdigest() for p,d in manifests.items()}}
        self.git(folder, 'add', '.')
        self.git(folder, 'commit', '-m', 'Synthetic committed fixture')
        self.git(folder, 'remote', 'add', 'origin', origin)
        return folder, record

    def invoke(self, records, *arguments):
        path = self.base/'manifest.json'
        path.write_text(json.dumps({'version': 1, 'repos': records}))
        return subprocess.run([sys.executable, '-B', str(SCRIPT), '--manifest', str(path),
             '--root', str(self.root), '--state', str(self.state), *arguments], env=self.env,
             cwd=self.base, capture_output=True, text=True, timeout=20)

    def report(self):
        paths = list(self.state.glob('runs/*/report.json'))
        self.assertEqual(len(paths), 1)
        return json.loads(paths[0].read_bytes()), paths[0].parent

    def calls(self, path):
        return [] if not path.exists() else [json.loads(line) for line in path.read_text().splitlines()]

    def test_dirty_checkout_database_and_live_environment_remain_untouched(self):
        folder, record = self.checkout(python=True)
        head = self.git(folder, 'rev-parse', 'HEAD')
        (folder/'source.txt').write_text('important uncommitted changes\n')
        (folder/'untracked.txt').write_text('important untracked source\n')
        (folder/'live.db').write_bytes(b'synthetic opaque DB sentinel')
        (folder/'.venv').mkdir()
        (folder/'.venv/marker').write_text('existing live environment')
        originals = {name:(folder/name).read_bytes() for name in
                     ('source.txt','untracked.txt','live.db','.venv/marker')}
        result = self.invoke([record], '--apply')
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        report, _ = self.report()
        row = report['repositories'][0]
        self.assertTrue(row['working_tree_dirty'])
        self.assertEqual(row['commit'], head)
        snapshot = Path(row['source'])
        self.assertEqual((snapshot/'source.txt').read_text(), 'committed source\n')
        self.assertFalse((snapshot/'live.db').exists())
        self.assertFalse((snapshot/'.venv').exists())
        self.assertEqual(self.git(folder, 'rev-parse', 'HEAD'), head)
        for name, value in originals.items():
            self.assertEqual((folder/name).read_bytes(), value)
        self.assertTrue(all(Path(c['cwd']) == snapshot for c in self.calls(self.buildlog)))

    def test_old_alias_origin_is_accepted(self):
        _, record = self.checkout(origin='git@github.com:synthetic/old-name.git')
        result = self.invoke([record], '--apply')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.report()[0]['repositories'][0]['status'], 'source-ready')

    def test_unrelated_origin_is_refused_before_archive_or_hooks(self):
        _, record = self.checkout(origin='https://github.com/unrelated/elsewhere.git', python=True)
        result = self.invoke([record], '--apply')
        self.assertEqual(result.returncode, 1)
        row = self.report()[0]['repositories'][0]
        self.assertEqual(row['status'], 'failed')
        self.assertIn('origin', row['reason'])
        self.assertFalse(any('archive' in call for call in self.calls(self.gitlog)))
        self.assertEqual(self.calls(self.buildlog), [])

    def test_protected_name_or_flag_never_runs_git_even_clone_missing(self):
        rows = [{'mount': name, 'repository':'synthetic/'+name, 'aliases':[], 'ref':'main',
                 'protected':name == 'explicitly-guarded'}
                for name in ('private-vault','personal-notes','backup-copies','explicitly-guarded')]
        rows.append({'mount':'neutral-mount', 'repository':'synthetic/personal-vault',
                     'aliases':[], 'ref':'main', 'protected':False})
        rows[-2]['ref'] = 'codex/rag-appendix-journal-2026-11-21'
        result = self.invoke(rows, '--apply', '--clone-missing')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([r['status'] for r in self.report()[0]['repositories']], ['preserved']*5)
        self.assertEqual(self.calls(self.gitlog), [])
        self.assertEqual(self.calls(self.buildlog), [])
        self.assertFalse(any((self.root/r['mount']).exists() for r in rows))

    def test_missing_source_without_clone_flag_is_reported_blocked(self):
        record = {'mount':'missing', 'repository':'synthetic/canonical', 'aliases':[],
                  'ref':'main', 'protected':False}
        result = self.invoke([record], '--apply')
        self.assertEqual(result.returncode, 1)
        row = self.report()[0]['repositories'][0]
        self.assertEqual(row['status'], 'failed')
        self.assertIn('cloning not enabled', row['reason'])
        self.assertEqual(self.calls(self.gitlog), [])
        self.assertFalse((self.root/'missing').exists())

    def test_failure_does_not_prevent_next_repository(self):
        _, failed = self.checkout(name='failpkg', python=True)
        _, good = self.checkout(name='goodpkg', python=True)
        result = self.invoke([failed, good], '--apply')
        self.assertEqual(result.returncode, 1)
        report, _ = self.report()
        self.assertEqual([r['status'] for r in report['repositories']], ['failed','installed'])
        self.assertTrue(any('goodpkg' in call['cwd'] for call in self.calls(self.buildlog)))

    def test_plan_has_no_checkout_state_tool_or_clone_side_effects(self):
        folder, record = self.checkout(python=True)
        original = (folder/'source.txt').read_bytes()
        missing = dict(record, mount='missing')
        for flags in ([], ['--plan', '--clone-missing'], ['--apply', '--plan']):
            with self.subTest(flags=flags):
                result = self.invoke([record, missing], *flags)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertFalse(self.state.exists())
                self.assertFalse((self.root/'missing').exists())
                self.assertEqual((folder/'source.txt').read_bytes(), original)
                self.assertEqual(self.calls(self.gitlog), [])
                self.assertEqual(self.calls(self.buildlog), [])

    def test_new_state_artifacts_have_owner_only_modes(self):
        _, record = self.checkout(python=True)
        result = self.invoke([record], '--apply')
        self.assertEqual(result.returncode, 0, result.stderr)
        for path in [self.state, *self.state.rglob('*')]:
            if not path.is_symlink():
                with self.subTest(path=str(path.relative_to(self.state))):
                    self.assertEqual(stat.S_IMODE(path.stat().st_mode) & 0o077, 0)

    def test_symlink_source_and_state_are_refused_without_touching_target(self):
        folder, record = self.checkout()
        alias = self.root/'linked'
        alias.symlink_to(folder, target_is_directory=True)
        result = self.invoke([dict(record, mount='linked')], '--apply')
        self.assertEqual(result.returncode, 1)
        self.assertIn('symlink', self.report()[0]['repositories'][0]['reason'])
        self.assertEqual((folder/'source.txt').read_text(), 'committed source\n')

    def test_symlink_state_rejected_before_any_application_effect(self):
        _, record = self.checkout()
        target = self.base/'unrelated-directory';target.mkdir()
        self.state.symlink_to(target, target_is_directory=True)
        result = self.invoke([record], '--apply')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(list(target.iterdir()), [])
        self.assertEqual(self.calls(self.gitlog), [])

    def test_dotdot_state_cannot_alias_source_and_create_artifacts_in_checkout(self):
        folder, record = self.checkout()
        alias = self.root/'innocent-alias'
        alias.mkdir(mode=0o700)
        self.state = alias/'..'/folder.name
        result = self.invoke([record], '--apply')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((folder/'runs').exists())
        self.assertFalse((folder/'setup.lock').exists())
        self.assertEqual(self.calls(self.gitlog), [])

    def test_symlink_ancestor_source_override_is_refused(self):
        folder, record = self.checkout()
        linked = self.base/'linked-parent'
        linked.symlink_to(self.root, target_is_directory=True)
        result = self.invoke([record], '--apply', '--source', f"example={linked}/example")
        self.assertEqual(result.returncode, 1)
        self.assertIn('symlink', self.report()[0]['repositories'][0]['reason'])
        self.assertFalse(any('archive' in call for call in self.calls(self.gitlog)))
        self.assertEqual((folder/'source.txt').read_text(), 'committed source\n')

    def test_snapshot_exec_owner_bit_preserved_without_chmod_of_original(self):
        folder, record = self.checkout()
        executable = folder/'committed-run.sh'
        executable.write_text('#!/bin/sh\nexit 0\n')
        executable.chmod(0o755)
        self.git(folder, 'add', 'committed-run.sh')
        self.git(folder, 'commit', '-m', 'Synthetic executable fixture')
        result = self.invoke([record], '--apply')
        self.assertEqual(result.returncode, 0, result.stderr)
        snapshot = Path(self.report()[0]['repositories'][0]['source'])
        self.assertEqual(stat.S_IMODE((snapshot/'committed-run.sh').stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(executable.stat().st_mode), 0o755)

    def test_recipe_hash_mismatch_blocks_package_commands(self):
        _, record = self.checkout(python=True, node=True)
        record['node']['manifest_sha256']['package.json'] = '0'*64
        result = self.invoke([record], '--apply')
        self.assertEqual(result.returncode, 1)
        self.assertIn('manifest mismatch', self.report()[0]['repositories'][0]['reason'])
        self.assertEqual(self.calls(self.buildlog), [])

    def test_unknown_mount_and_override_rejected_before_state_creation(self):
        _, record = self.checkout()
        for extra in (['--only','unknown'], ['--source','unknown=/synthetic/path']):
            with self.subTest(extra=extra):
                result = self.invoke([record], '--apply', *extra)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(self.state.exists())
                self.assertEqual(self.calls(self.gitlog), [])

    def test_build_env_filters_keys_and_retains_home_proxy_ca_and_staged_data(self):
        _, record = self.checkout(python=True, node=True)
        result = self.invoke([record], '--apply')
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        calls = self.calls(self.buildlog)
        self.assertTrue(any(c['tool']=='uv' for c in calls))
        self.assertTrue(any(c['tool']=='npm' and c['argv'][:1]==['ci'] for c in calls))
        for call in calls:
            with self.subTest(tool=call['tool'], argv=call['argv']):
                keys = set(call['env_keys'])
                self.assertFalse(keys & {'OPENAI_API_KEY','GITHUB_TOKEN','id_rsa','SSH_AUTH_SOCK','PYTHONPATH'})
                self.assertEqual(call['HOME'], os.environ.get('HOME'))
                self.assertEqual(call['HTTPS_PROXY'], self.env['HTTPS_PROXY'])
                self.assertEqual(call['SSL_CERT_FILE'], self.env['SSL_CERT_FILE'])
        npm_ci = next(c for c in calls if c['tool']=='npm' and c['argv'][:1]==['ci'])
        self.assertIn('--ignore-scripts', npm_ci['argv'])
        self.assertFalse(any(c['tool']=='npm' and c['argv'][:1]==['install'] for c in calls))

    def test_local_historical_pin_stages_exact_tree_without_changing_dirty_head(self):
        folder, record = self.checkout(python=True)
        pinned = self.git(folder, 'rev-parse', 'HEAD')
        tree = self.git(folder, 'rev-parse', 'HEAD^{tree}')
        (folder/'source.txt').write_text('newer committed B\n')
        self.git(folder, 'add', 'source.txt')
        self.git(folder, 'commit', '-m', 'Synthetic newer B')
        head_b = self.git(folder, 'rev-parse', 'HEAD')
        (folder/'source.txt').write_text('important dirty B work\n')
        (folder/'live.db').write_bytes(b'synthetic DB sentinel')
        (folder/'.venv').mkdir()
        (folder/'.venv/live-marker').write_text('untouched live environment')
        original_git = {str(p.relative_to(folder)):p.read_bytes() for p in (folder/'.git').rglob('*') if p.is_file()}
        record.update(commit=pinned, tree=tree)
        result = self.invoke([record], '--apply')
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        row = self.report()[0]['repositories'][0]
        self.assertEqual((row['commit'], row['tree'], row['checkout_commit']), (pinned, tree, head_b))
        self.assertEqual((Path(row['source'])/'source.txt').read_text(), 'committed source\n')
        self.assertEqual((folder/'source.txt').read_text(), 'important dirty B work\n')
        self.assertEqual((folder/'live.db').read_bytes(), b'synthetic DB sentinel')
        self.assertEqual((folder/'.venv/live-marker').read_text(), 'untouched live environment')
        self.assertEqual(self.git(folder, 'rev-parse', 'HEAD'), head_b)
        self.assertEqual({str(p.relative_to(folder)):p.read_bytes() for p in (folder/'.git').rglob('*') if p.is_file()}, original_git)
        self.assertFalse(any('fetch' in call for call in self.calls(self.gitlog)))

    def test_pin_wrong_tree_is_refused_before_archive_or_package_commands(self):
        folder, record = self.checkout(python=True)
        record.update(commit=self.git(folder,'rev-parse','HEAD'), tree='0'*40)
        result = self.invoke([record], '--apply')
        self.assertEqual(result.returncode, 1)
        self.assertIn('pinned commit/tree mismatch', self.report()[0]['repositories'][0]['reason'])
        self.assertFalse(any('archive' in call for call in self.calls(self.gitlog)))
        self.assertEqual(self.calls(self.buildlog), [])

    def test_missing_pin_without_fetch_flag_does_not_fetch_or_execute_hooks(self):
        _, record = self.checkout(python=True)
        record.update(commit='1'*40, tree='2'*40)
        result = self.invoke([record], '--apply')
        self.assertEqual(result.returncode, 1)
        self.assertIn('--fetch-pins required', self.report()[0]['repositories'][0]['reason'])
        self.assertFalse(any('fetch' in call or 'clone' in call for call in self.calls(self.gitlog)))
        self.assertEqual(self.calls(self.buildlog), [])

    def test_protected_pin_with_all_fetch_flags_performs_no_git(self):
        record = {'mount':'private-vault','repository':'synthetic/canonical','aliases':[],
                  'ref':'codex/protected-review','protected':True,'commit':'1'*40,'tree':'2'*40}
        result = self.invoke([record], '--apply', '--clone-missing', '--fetch-pins')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.report()[0]['repositories'][0]['status'], 'preserved')
        self.assertEqual(self.calls(self.gitlog), [])
        self.assertEqual(self.calls(self.buildlog), [])

    def test_commit_tree_pair_validation_precedes_all_application_effects(self):
        _, base = self.checkout()
        for change in ({'commit':'1'*40}, {'tree':'2'*40}, {'commit':True,'tree':'2'*40},
                       {'commit':'1'*64,'tree':'2'*40}, {'commit':'A'*40,'tree':'2'*40}):
            with self.subTest(keys=list(change)):
                result = self.invoke([base | change], '--apply', '--fetch-pins')
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(self.state.exists())
                self.assertEqual(self.calls(self.gitlog), [])

    def test_explicit_missing_pin_fetches_into_new_bare_fixture_only(self):
        folder, record = self.checkout(python=True)
        remote, _ = self.checkout(name='local-remote', python=True)
        (remote/'source.txt').write_text('new exact pinned fixture object\n')
        self.git(remote, 'add', 'source.txt')
        self.git(remote, 'commit', '-m', 'Unique synthetic remote object')
        pinned, tree = self.git(remote, 'rev-parse', 'HEAD'), self.git(remote, 'rev-parse', 'HEAD^{tree}')
        original_git = {str(p.relative_to(folder)):p.read_bytes() for p in (folder/'.git').rglob('*') if p.is_file()}
        self.fetch_source.write_text(str(remote))
        record.update(commit=pinned, tree=tree)
        result = self.invoke([record], '--apply', '--fetch-pins')
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        report, run = self.report()
        row = report['repositories'][0]
        self.assertEqual(row['commit'], pinned)
        self.assertEqual(row['tree'], tree)
        self.assertEqual((Path(row['source'])/'source.txt').read_text(), 'new exact pinned fixture object\n')
        bare = run/record['mount']/'pinned.git'
        self.assertTrue(bare.is_dir())
        fetched = [call for call in self.calls(self.gitenvlog) if 'fetch' in call['argv']]
        self.assertEqual(len(fetched), 1)
        self.assertEqual(Path(fetched[0]['cwd']), bare)
        self.assertIn(pinned, fetched[0]['argv'])
        self.assertEqual({str(p.relative_to(folder)):p.read_bytes() for p in (folder/'.git').rglob('*') if p.is_file()}, original_git)
        self.assertFalse((folder/'.git/FETCH_HEAD').exists())
        for path in [bare,*bare.rglob('*')]:
            if not path.is_symlink():
                self.assertEqual(stat.S_IMODE(path.stat().st_mode) & 0o077, 0)

    def test_local_git_metadata_excludes_secrets_and_disables_fsmonitor(self):
        folder, record = self.checkout()
        marker = self.base/'unexpected-fsmonitor-hook'
        hook = self.base/'fsmonitor-hook.sh'
        hook.write_text('#!/bin/sh\nprintf called > '+str(marker)+'\nprintf "token\\0"\n')
        hook.chmod(0o700)
        self.git(folder, 'config', 'core.fsmonitor', str(hook))
        result = self.invoke([record], '--apply')
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertFalse(marker.exists())
        metadata = [call for call in self.calls(self.gitenvlog) if 'fetch' not in call['argv'] and 'clone' not in call['argv']]
        self.assertTrue(metadata)
        for call in metadata:
            self.assertFalse(set(call['env_keys']) & {'OPENAI_API_KEY','GITHUB_TOKEN','id_rsa','SSH_AUTH_SOCK','PYTHONPATH'})
            self.assertIn('core.fsmonitor=false', call['argv'])

    def test_node_package_ca_configuration_survives_filter_without_exec_or_tls_bypass(self):
        cas = {'NODE_EXTRA_CA_CERTS':'/synthetic/extra-ca.pem', 'NODE_USE_SYSTEM_CA':'1',
               'NPM_CONFIG_CAFILE':'/synthetic/npm-upper-ca.pem',
               'npm_config_cafile':'/synthetic/npm-lower-ca.pem',
               'PIP_CERT':'/synthetic/pip-ca.pem', 'UV_NATIVE_TLS':'true', 'UV_SYSTEM_CERTS':'true'}
        dangerous = {'NODE_OPTIONS':'--require /synthetic/must-not-execute.js',
                     'NODE_TLS_REJECT_UNAUTHORIZED':'0', 'NPM_CONFIG_STRICT_SSL':'false',
                     'npm_config_strict_ssl':'false', 'OPENAI_API_KEY':'synthetic-secret',
                     'SSH_AUTH_SOCK':'/synthetic/no-agent', 'id_rsa':'synthetic-key'}
        self.env.update(cas | dangerous)
        filtered = installer.build_environment(self.env)
        for key, value in cas.items():
            with self.subTest(ca=key):
                self.assertEqual(filtered[key], value)
        self.assertFalse(set(filtered) & set(dangerous))
        self.assertEqual(filtered['HOME'], os.environ.get('HOME'))
        self.assertEqual(filtered['HTTPS_PROXY'], self.env['HTTPS_PROXY'])
        self.assertEqual(filtered['SSL_CERT_FILE'], self.env['SSL_CERT_FILE'])
        _, record = self.checkout(python=True, node=True)
        result = self.invoke([record], '--apply')
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        calls = self.calls(self.buildlog)
        self.assertTrue(calls)
        for call in calls:
            with self.subTest(tool=call['tool'], argv=call['argv']):
                self.assertTrue(set(cas) <= set(call['env_keys']))
                self.assertFalse(set(call['env_keys']) & set(dangerous))
        # All commands above are fixture tools; no network/certificate validation
        # occurred and this does not claim that a real npm install succeeded.

    def wheel_pair(self, *, requirement_commit=None, alias=False):
        provider, record = self.checkout('provider', python=True)
        commit = self.git(provider, 'rev-parse', 'HEAD')
        tree = self.git(provider, 'rev-parse', 'HEAD^{tree}')
        record.update(commit=commit, tree=tree)
        record['python']['provide_wheel'] = {'name':'synthetic-fixture', 'version':'1.0'}
        consumer, dependent = self.checkout('consumer')
        origin = 'synthetic/old-name' if alias else 'synthetic/canonical'
        requirement = ('synthetic-fixture @ git+https://github.com/'+origin+'.git@'
                       +(requirement_commit or commit)+'\n').encode()
        (consumer/'requirements.txt').write_bytes(requirement)
        self.git(consumer, 'add', 'requirements.txt')
        self.git(consumer, 'commit', '-m', 'Synthetic pinned dependency')
        dependent['python'] = {'kind':'requirements','files':['requirements.txt'],'extras':[],
            'manifest_sha256':{'requirements.txt':hashlib.sha256(requirement).hexdigest()},
            'wheel_dependencies':[{'mount':'provider','name':'synthetic-fixture','commit':commit,'tree':tree}]}
        tool = self.tools/'uv'
        tool.write_text(tool.read_text()+'''
if sys.argv[1:2]==['build']:
    import zipfile
    destination=Path(sys.argv[sys.argv.index('--out-dir')+1])
    (destination/'.gitignore').write_bytes(b'*')
    with zipfile.ZipFile(destination/'synthetic_fixture-1.0-py3-none-any.whl','w') as archive:
        archive.writestr('synthetic_fixture-1.0.dist-info/METADATA',
                         'Metadata-Version: 2.1\\nName: synthetic-fixture\\nVersion: 1.0\\n')
''')
        return provider, record, consumer, dependent

    def test_wheel_bridge_success_uses_hash_override_and_preserves_sources(self):
        provider, record, consumer, dependent = self.wheel_pair(alias=True)
        (provider/'source.txt').write_text('uncommitted provider change')
        (consumer/'live.db').write_bytes(b'opaque synthetic database')
        originals = {str(p):p.read_bytes() for root in (provider,consumer)
                     for p in root.rglob('*') if p.is_file()}
        result = self.invoke([record,dependent], '--apply')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        report, _ = self.report()
        first, second = report['repositories']
        self.assertEqual([first['status'],second['status']],['installed','installed'])
        receipt=first['provided_wheel']; wheel=Path(receipt['path'])
        self.assertEqual(hashlib.sha256(wheel.read_bytes()).hexdigest(),receipt['sha256'])
        self.assertEqual(wheel.stat().st_mode & 0o777,0o600)
        self.assertEqual((wheel.parent/'.gitignore').read_bytes(),b'*')
        self.assertEqual((wheel.parent/'.gitignore').stat().st_mode & 0o777,0o600)
        self.assertEqual(second['substituted_dependencies'],[receipt])
        calls=[c for c in self.calls(self.buildlog) if c['cwd']==second['source'] and '--overrides' in c['argv']]
        self.assertEqual(len(calls),1)
        override=Path(calls[0]['argv'][calls[0]['argv'].index('--overrides')+1]).read_text()
        self.assertEqual(override,'synthetic-fixture @ '+wheel.as_uri()+'#sha256='+receipt['sha256']+'\n')
        for path,contents in originals.items():self.assertEqual(Path(path).read_bytes(),contents)

    def test_wheel_unexpected_output_file_denies_provider(self):
        _, record, _, _=self.wheel_pair()
        tool=self.tools/'uv'
        tool.write_text(tool.read_text()+"\nif sys.argv[1:2]==['build']: (destination/'unexpected.txt').write_text('unexpected')\n")
        result=self.invoke([record],'--apply')
        self.assertNotEqual(result.returncode,0)
        report,_=self.report()
        self.assertIn('exactly one wheel required',report['repositories'][0]['reason'])
        self.assertNotIn('provided_wheel',report['repositories'][0])

    def test_wheel_marker_must_have_exact_uv_content(self):
        _, record, _, _=self.wheel_pair()
        tool=self.tools/'uv'
        tool.write_text(tool.read_text().replace("write_bytes(b'*')", "write_bytes(b'not-reviewed')"))
        result=self.invoke([record],'--apply')
        self.assertNotEqual(result.returncode,0)
        report,_=self.report()
        self.assertIn('unexpected wheel directory marker',report['repositories'][0]['reason'])
        self.assertNotIn('provided_wheel',report['repositories'][0])

    def test_wheel_marker_symlink_is_refused_without_reading_target(self):
        _, record, _, _=self.wheel_pair()
        target=self.base/'important-marker-target'
        target.write_bytes(b'important target preserved')
        tool=self.tools/'uv'
        tool.write_text(tool.read_text().replace("(destination/'.gitignore').write_bytes(b'*')",
                         "(destination/'.gitignore').symlink_to("+repr(str(target))+")"))
        result=self.invoke([record],'--apply')
        self.assertNotEqual(result.returncode,0)
        report,_=self.report()
        self.assertIn('symlink',report['repositories'][0]['reason'].lower())
        self.assertNotIn('provided_wheel',report['repositories'][0])
        self.assertEqual(target.read_bytes(),b'important target preserved')

    def test_wheel_missing_earlier_provider_denies_before_consumer_hooks(self):
        _, _, _, dependent=self.wheel_pair()
        result=self.invoke([dependent],'--apply')
        self.assertNotEqual(result.returncode,0)
        report,_=self.report()
        self.assertIn('earlier same-run wheel provider',report['repositories'][0]['reason'])
        self.assertEqual(self.calls(self.buildlog),[])

    def test_wheel_provider_static_identity_mismatch_denies_before_hooks(self):
        _, record, _, _=self.wheel_pair()
        record['python']['provide_wheel']['version']='2.0'
        result=self.invoke([record],'--apply')
        self.assertNotEqual(result.returncode,0)
        report,_=self.report()
        self.assertIn('static project identity',report['repositories'][0]['reason'])
        self.assertEqual(self.calls(self.buildlog),[])

    def test_wheel_embedded_metadata_mismatch_cannot_become_provider(self):
        _, record, _, dependent=self.wheel_pair()
        tool=self.tools/'uv'
        tool.write_text(tool.read_text().replace('Version: 1.0', 'Version: 9.0'))
        result=self.invoke([record,dependent],'--apply')
        self.assertNotEqual(result.returncode,0)
        report,_=self.report(); first,second=report['repositories']
        self.assertIn('wheel metadata identity mismatch',first['reason'])
        self.assertNotIn('provided_wheel',first)
        self.assertIn('earlier same-run wheel provider',second['reason'])
        self.assertFalse(any(c['cwd']==second['source'] for c in self.calls(self.buildlog)))

    def test_wheel_dependency_pin_mismatch_denies_before_consumer_hooks(self):
        _, record, _, dependent=self.wheel_pair()
        dependent['python']['wheel_dependencies'][0]['tree']='f'*40
        result=self.invoke([record,dependent],'--apply')
        self.assertNotEqual(result.returncode,0)
        report,_=self.report(); first,second=report['repositories']
        self.assertEqual(first['status'],'installed')
        self.assertIn('earlier same-run wheel provider',second['reason'])
        self.assertFalse(any(c['cwd']==second['source'] for c in self.calls(self.buildlog)))

    def test_wheel_original_vcs_pin_mismatch_denies_before_consumer_hooks(self):
        _, record, _, dependent=self.wheel_pair(requirement_commit='f'*40)
        result=self.invoke([record,dependent],'--apply')
        self.assertNotEqual(result.returncode,0)
        report,_=self.report(); first,second=report['repositories']
        self.assertEqual(first['status'],'installed')
        self.assertIn('original VCS requirement differs',second['reason'])
        self.assertFalse(any(c['cwd']==second['source'] for c in self.calls(self.buildlog)))

    def test_wheel_tampering_after_provider_receipt_denies_before_consumer_hooks(self):
        _, record, consumer, dependent=self.wheel_pair()
        tool=self.tools/'git'
        body=tool.read_text()
        needle='arguments=sys.argv[1:]'
        injection=needle+'''
if Path.cwd()==Path(CONSUMER):
    for wheel in Path(STATE).glob('runs/*/**/wheels/*.whl'):
        wheel.write_bytes(wheel.read_bytes()+b'tampered')
'''
        injection=injection.replace('CONSUMER',repr(str(consumer))).replace('STATE',repr(str(self.state)))
        tool.write_text(body.replace(needle,injection))
        result=self.invoke([record,dependent],'--apply')
        self.assertNotEqual(result.returncode,0)
        report,_=self.report(); first,second=report['repositories']
        self.assertEqual(first['status'],'installed')
        self.assertIn('wheel provenance or permission mismatch',second['reason'])
        self.assertFalse(any(c['cwd']==second['source'] for c in self.calls(self.buildlog)))

    def test_origin_helper_recognizes_canonical_alias_forms_and_refuses_foreign_hosts(self):
        for origin in ('https://github.com/Synthetic/Canonical.git',
                       'git@github.com:synthetic/canonical.git',
                       'ssh://git@github.com/synthetic/canonical'):
            self.assertEqual(installer.origin_repository(origin), 'synthetic/canonical')
        for origin in ('https://evil.example/synthetic/canonical.git',
                       'https://github.com.evil.example/synthetic/canonical',
                       '/local/repository', 'https://token@github.com/synthetic/canonical'):
            self.assertIsNone(installer.origin_repository(origin))


if __name__ == '__main__':
    unittest.main()
