"""Install into a personal Herdr App layout, without editing shipped files."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

base = Path(__file__).resolve().parent
home = Path(os.environ.get('HERDR_APP_HOME', Path.home() / '.config/herdr-app'))
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--layout', choices=['agent-rail', 'core-tools'], default='agent-rail')
name = parser.parse_args().layout
layout = home / 'layouts' / (name + '.json')
if not layout.exists():
    if name == 'core-tools':
        raise SystemExit('Install core-tools first or omit --layout core-tools')
    subprocess.run(['herdr-app', 'do', 'layout.clone', '--name', 'main', '--as', name], check=True)
original = layout.read_bytes()
profile = json.loads(original)
sidebar = next(n for n in profile['children'] if n['id'] == 'sidebar')
lists = next(n for n in sidebar['children'] if n['id'] == 'sidebar-lists')
agents = next(n for n in lists['children'] if n['id'] == 'agents')
if agents['content']['mod'] not in ('sheet-side', 'agent-rail'):
    raise SystemExit('Different agent mod already installed')
if agents['content']['mod'] == 'sheet-side':
    sidebar['size'] = {'px': 342}
    agents['size'] = {'weight': 1.75}
    agents['content'] = {'mod': 'agent-rail'}
backup = Path(tempfile.mkdtemp(prefix='rail-backup-', dir=home))
print('Backup:', backup)
(backup / layout.name).write_bytes(original)
mod = home / 'mods/agent-rail'
if mod.exists():
    shutil.copytree(mod, backup / 'agent-rail')
mod.mkdir(exist_ok=True)
for name in ['mod.json','rows.js','metrics.py','publish.bash','main.js']:
    tmp = mod / ('.' + name)
    shutil.copyfile(base / 'agent-rail' / name, tmp)
    tmp.replace(mod / name)
subprocess.run(['herdr-app','check',str(mod)], check=True)
if layout.read_bytes() != original:
    raise SystemExit('Concurrent layout edit. Re-run to merge.')
if profile != json.loads(original):
    tmp = backup / 'next.json'
    tmp.write_text(json.dumps(profile, indent=2) + '\n')
    tmp.replace(layout)
