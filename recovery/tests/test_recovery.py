"""Linux integration test. The Core and Bash are real; the two clients stay offline."""
import fcntl
import json
from pathlib import Path
import shutil
import sys
import subprocess
import tempfile
import time
import unittest
import uuid

INSTALL = Path(__file__).resolve().parents[1] / 'install.py'
CLAUDE = '3ee548fd-f737-4a77-b7cf-bce41027be66'
CODEX = '019a7670-cbc5-7c7e-b65e-c945419f0414'

CLIENT = '''#!/usr/bin/python3 -I
import fcntl, json, os, sys, time
from pathlib import Path
kind = Path(sys.argv[0]).name
Path('/proc/self/comm').write_text(kind)
root = Path.home() / ('.' + kind)
sid = os.environ[kind.upper() + '_FIXTURE']
if kind == 'claude':
    pid = os.getpid()
    doc = dict(pid=pid, procStart=Path('/proc/self/stat').read_text().split()[21],
               kind='interactive', sessionId=sid, cwd=os.getcwd())
    path = root / 'sessions' / f'{pid}.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc))
    transcript = root / 'projects/test' / (sid + '.jsonl')
    row = dict(type='user', sessionId=sid)
else:
    locks = root / 'thread-writer-locks'
    locks.mkdir(parents=True, exist_ok=True)
    lock = (locks / (sid + '.lock')).open('w')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    transcript = root / 'sessions/2026/01/01' / ('rollout-test-' + sid + '.jsonl')
    row = dict(type='turn_context', payload=dict(model='test-codex', effort='xhigh'))
transcript.parent.mkdir(parents=True, exist_ok=True)
transcript.write_text(json.dumps(row))
with (Path.home() / kind).open('a') as log:
    print(json.dumps([os.environ['HC_TERMINAL_ID'], os.getcwd(), sys.argv[1:]]), file=log)
if '--native' in sys.argv:
    import base64, hashlib
    args = [sys.argv[0], 'resume', sid]
    body = 'pid=%s:time=%s:argv=' % (os.getpid(), int(time.time())) + ','.join(base64.b64encode(os.fsencode(a)).decode() for a in args)
    mac = hashlib.sha256((body + ':' + os.environ['OSC7577_TOKEN']).encode()).hexdigest()
    print(chr(27) + ']7577;' + body + ':mac=' + mac + chr(7), flush=True)
while not (Path.home() / ('exit-' + kind)).exists():
    time.sleep(0.05)
'''


class KeptShell(unittest.TestCase):
    def setUp(self):
        base = Path.home() / '.cache/agent-work'
        base.mkdir(parents=True, exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir=base, prefix='hc-')
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.home = root / 'home'
        self.cwd = root / "two words ' $(false)"
        self.cwd.mkdir()
        self.env = dict(HOME=str(self.home), SHELL='/bin/bash', MISE_QUIET='1',
                        PATH=f'{root}/bin:/usr/bin', HC_SESSION='fixture-' + uuid.uuid4().hex[:8],
                        HERDR_APP_HOME=str(root / 'app'), CLAUDE_FIXTURE=CLAUDE, CODEX_FIXTURE=CODEX)
        for name in ('RUNTIME', 'CONFIG', 'STATE', 'CACHE', 'DATA'):
            self.env['XDG_' + name + ('_DIR' if name == 'RUNTIME' else '_HOME')] = str(root / name)
        for key, value in self.env.items():
            if key in ('HOME', 'HERDR_APP_HOME') or key.startswith('XDG_'):
                Path(value).mkdir(mode=0o700)
        self.state = root / 'STATE/herdr-agent-recovery'
        (root / 'bin').mkdir()
        for kind in ('claude', 'codex'):
            client = root / 'bin' / kind
            client.write_text(CLIENT)
            client.chmod(0o700)
        self.binary = shutil.which('hc')
        (root / 'bin/hc').symlink_to(self.binary)
        self.rc = self.home / '.bashrc'
        self.original = b'export PATH="$HOME/../bin:/usr/bin"\ncodex() { command codex "$@"; }\n'
        self.rc.write_bytes(self.original)
        self.install()
        self.hc('server', 'start')
        self.addCleanup(self.hc, 'server', 'stop')

    def install(self, *args):
        subprocess.check_output([sys.executable, '-I', INSTALL, *args], env=self.env)

    def test_reinstall_and_uninstall_preserve_existing_bashrc(self):
        self.install()
        self.assertEqual(self.rc.read_bytes().count(b'source '), 1)
        self.install('--uninstall')
        self.assertEqual(self.rc.read_bytes(), self.original)
        self.assertFalse((self.home / '.local/share/herdr-tools/recovery/recovery.bash').exists())

    def hc(self, *args):
        return json.loads(subprocess.check_output([self.binary, *args], env=self.env, timeout=15))

    def start(self, command):
        return self.hc('run', '--bg', '--keep', '--label', 'herdr.tab=split', '--cwd', self.cwd,
                       '--', 'bash', '-ic', command + '; exec bash -i')['address']

    def launches(self, kind):
        log = self.home / kind
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def wait_for(self, predicate):
        deadline = time.monotonic() + 15
        while not predicate() and time.monotonic() < deadline:
            time.sleep(0.1)

    def test_native_resume_return_does_not_relaunch_codex(self):
        self.start('codex --no-daemon --native')
        marker = self.state / (CODEX + '.json')
        self.wait_for(marker.exists)
        self.hc('server', 'stop')
        self.hc('server', 'start')
        self.wait_for(lambda: len(self.launches('codex')) >= 2)
        self.assertEqual(self.launches('codex')[1][2], ['resume', CODEX])
        (self.home / 'exit-codex').touch()
        self.wait_for(lambda: not marker.exists() or len(self.launches('codex')) > 2)
        self.assertEqual(len(self.launches('codex')), 2)
        self.assertFalse(marker.exists())

    def test_cold_start_leaves_a_shell_if_another_writer_has_the_thread(self):
        address = self.start('codex --no-daemon')
        marker = self.state / (CODEX + '.json')
        self.wait_for(marker.exists)
        self.assertTrue(marker.exists())
        self.hc('server', 'stop')
        lock = self.home / '.codex/thread-writer-locks' / (CODEX + '.lock')
        with lock.open() as other:
            fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.hc('server', 'start')
            self.wait_for(lambda: 'foreground' in self.hc('get', address))
            screen = subprocess.check_output([self.binary, 'read', address], env=self.env, text=True)
            self.assertIn('already running; leaving a shell', screen)
            self.assertEqual(len(self.launches('codex')), 1)

    def test_cold_start_reuses_terminals_and_only_resumes_unfinished_clients(self):
        a = self.start('claude --model opus --effort high "do not replay"')
        b = self.start('codex --no-daemon "do not replay"')
        self.wait_for(lambda: len(list(self.state.glob('*.json'))) == 2)
        self.hc('server', 'stop')
        self.hc('server', 'start')
        self.wait_for(lambda: all(len(self.launches(k)) == 2 for k in ('claude', 'codex')))
        self.assertEqual(self.launches('claude')[1:], [[a, str(self.cwd), [
            '--resume', CLAUDE, '--model', 'opus', '--effort', 'high']]])
        self.assertEqual(self.launches('codex')[1:], [[b, str(self.cwd), [
            '--no-daemon', 'resume', CODEX, '--model', 'test-codex', '-c', 'model_reasoning_effort="xhigh"']]])
        for address in (a, b):
            self.assertEqual(self.hc('get', address)['labels'], {'herdr.tab': 'split'})
        (self.home / 'exit-claude').touch()
        marker = self.state / (CLAUDE + '.json')
        self.wait_for(lambda: not marker.exists())
        self.assertFalse(marker.exists())
        self.hc('server', 'stop')
        self.hc('server', 'start')
        self.wait_for(lambda: len(self.launches('codex')) == 3 and 'foreground' in self.hc('get', a))
        self.assertEqual([len(self.launches(k)) for k in ('claude', 'codex')], [2, 3])
        self.assertEqual(self.hc('get', a)['foreground']['name'], 'bash')


if __name__ == '__main__':
    unittest.main()
