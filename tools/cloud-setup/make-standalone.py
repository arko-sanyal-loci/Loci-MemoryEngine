"""Generate owner-private setup-field scripts without publishing private inventory."""
import argparse
import hashlib
import json
from pathlib import Path
import stat

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--manifest',required=True)
p.add_argument('--output',required=True)
p.add_argument('--mode',choices=['cloud','workstation','plan'],default='cloud')
a=p.parse_args()
module=Path(__file__).with_name('repo_installer.py').read_text()
manifest=json.loads(Path(a.manifest).read_text())
# Import only the generic installer's pure definitions; no installer main runs.
import importlib.util
spec=importlib.util.spec_from_file_location('reviewed_installer',Path(__file__).with_name('repo_installer.py'))
installer=importlib.util.module_from_spec(spec);spec.loader.exec_module(installer)
installer.validate_manifest(manifest)
trailer="if __name__=='__main__':\n    sys.exit(main())\n"
if not module.endswith(trailer):raise SystemExit('Installer entry point changed; inspect generator before use')
module=module[:-len(trailer)]+"if __name__=='__main__':\n    sys.exit(main(EMBEDDED_MANIFEST))\n"
header='#!/usr/bin/env bash\nset -euo pipefail\n'
if a.mode=='workstation':
 header+='''if [ "$(hostname)" != "arko-loci-workstation" ]; then
  echo "Run this installer on arko-loci-workstation; nothing was installed." >&2
  exit 2
fi
'''
flags='--apply --fetch-pins --root /workspace' if a.mode=='cloud' else '--apply --root "$HOME/LOCI-Workspace/repos" --state "$HOME/LOCI-Archive/development-setup" --clone-missing --fetch-pins' if a.mode=='workstation' else '--plan'
body=header+'# Generic installer SHA256: '+hashlib.sha256(module.encode()).hexdigest()+'\n'
body+='exec python3 - '+flags+' "$@" <<\'ARC_INSTALLER_PY\'\n'
body+='EMBEDDED_MANIFEST = '+repr(manifest)+'\n'+module+'ARC_INSTALLER_PY\n'
out=Path(a.output).expanduser()
if out.exists() or out.is_symlink():raise SystemExit('Output already exists; preserve it and choose a new filename')
with out.open('x',encoding='utf-8') as f:f.write(body)
out.chmod(stat.S_IRWXU)
print(str(out))
