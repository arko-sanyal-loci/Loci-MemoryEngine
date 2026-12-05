"""Temporary source-only planner fixtures; never contact hosts or change services."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import yaml

ROOT=Path(__file__).parents[1]


class DeploymentPlanTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        (self.root/'scripts').mkdir();(self.root/'config').mkdir();(self.root/'bin').mkdir()
        shutil.copyfile(ROOT/'scripts/deploy.sh',self.root/'scripts/deploy.sh')
        self.marker=self.root/'UNEXPECTED_EFFECT'
        (self.root/'config/nodes.env').write_text('touch "'+str(self.marker)+'"\n')
        for command in ('git','ssh','rsync','systemctl','docker','pip','find','sha256sum'):
            p=self.root/'bin'/command;p.write_text('#!/bin/sh\ntouch "'+str(self.marker)+'"\nexit 99\n');p.chmod(0o755)
        (self.root/'bin/python3').symlink_to(sys.executable)
        self.env=dict(os.environ,PATH=str(self.root/'bin')+os.pathsep+os.environ['PATH'])

    def run_plan(self,*args):
        r=subprocess.run(['bash',str(self.root/'scripts/deploy.sh'),*args],env=self.env,text=True,capture_output=True,timeout=5)
        self.assertFalse(self.marker.exists());self.assertFalse((self.root/'.manifest.sha256').exists())
        self.assertEqual(sorted(x.name for x in self.root.iterdir()),['bin','config','scripts'])
        return r

    def test_dry_run_all_targets_is_nonmutating_and_never_sources_config(self):
        for target in ('vps','workstation','laptop'):
            with self.subTest(target=target):
                r=self.run_plan('--target',target,'--dry-run');self.assertEqual(r.returncode,0,r.stderr)
                p=json.loads(r.stdout);self.assertEqual(p['target'],target)
                for flag in ('deployment_admitted','targets_contacted','files_changed','services_changed','models_started','source_pushed'):self.assertFalse(p[flag])

    def test_live_path_and_bypass_options_fail_before_any_effect(self):
        self.assertEqual(self.run_plan('--target','vps').returncode,78)
        for args in (('--target',),('--target','bad','--dry-run'),('--target','vps','--dry-run','--skip-tests'),('--target','vps','--dry-run','--branch','$(touch broken)')):
            with self.subTest(args=args):self.assertEqual(self.run_plan(*args).returncode,2)

    def test_examples_default_to_no_services_and_no_public_listener(self):
        data=yaml.safe_load((ROOT/'docker-compose.yml').read_text())
        for service in data['services'].values():
            self.assertTrue(service.get('profiles'))
            for mapping in service.get('ports',[]):self.assertTrue(mapping.startswith('127.0.0.1:'))
        self.assertIn('LOCI_API_KEY=', '\n'.join(data['services']['loci-proxy']['environment']))
        self.assertNotIn('loci_engine.mcp_server',' '.join(data['services']['loci-mcp']['command']))
        self.assertEqual(data['services']['loci-mcp']['restart'],'no')

    def test_container_entrypoint_and_network_match_actual_source(self):
        self.assertTrue((ROOT/'loci_proxy/proxy.py').is_file())
        self.assertIn('uvicorn loci_proxy.proxy:app',(ROOT/'loci_proxy/Dockerfile').read_text())
        nginx=(ROOT/'config/nginx/loci.conf').read_text()
        self.assertIn('server loci-proxy:9443;',nginx);self.assertIn('location /mcp/ { return 503; }',nginx)
        self.assertNotIn('User=%i',(ROOT/'systemd/loci-ollama-vesica.service').read_text())
