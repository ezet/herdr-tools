"""Resume only inside Core's replacement login, before Bash reads input."""
import fcntl
import json
import os
from pathlib import Path
import re
import select
import socket
import subprocess
import sys
import tempfile
import time

SID = re.compile(r'[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}')
ROOT = Path(os.getenv('CLAUDE_CONFIG_DIR') or Path.home() / '.claude')

STATE = Path(os.getenv('XDG_STATE_HOME') or Path.home() / '.local/state') / 'herdr-agent-recovery'
CODEX = Path(os.getenv('CODEX_HOME') or Path.home() / '.codex')
PROXY_PORT = os.getenv('HERDR_RECOVERY_PROXY_PORT')


def claude_session(pid):
    proc = Path(f'/proc/{pid}')
    doc = json.loads((ROOT / 'sessions' / f'{pid}.json').read_text())
    start = (proc / 'stat').read_text().rsplit(')', 1)[1].split()[19]
    if (doc.get('pid') == pid and str(doc.get('procStart')) == start
            and (proc / 'comm').read_text().strip() == 'claude'):
        return doc


def in_use(sid):
    for path in (ROOT / 'sessions').glob('[0-9]*.json'):
        try:
            doc = claude_session(int(path.stem))
        except (FileNotFoundError, ProcessLookupError, ValueError):
            continue
        if doc and doc.get('sessionId') == sid:
            return True
    return False


def terminal(shell):
    address = os.environ['HC_TERMINAL_ID']
    os.environ['HC_SOCKET'] = os.environ['HC_TERMINAL_SOCKET']
    if not re.fullmatch('t[a-z0-9]+', address):
        return None
    term = json.loads(subprocess.check_output(['hc', 'get', address, '--json'], timeout=10))
    if (term['address'] == address and term['pid'] == shell and term['keep']
            and term['state'] == 'live' and os.getsid(shell) == shell):
        return [os.getenv('HC_SESSION'), address, term['created_ms']]


def writer(pid):
    # Codex can make /proc/PID/environ and fd unreadable. Its exclusive
    # thread lock identifies the writer, unlike the newest rollout in a cwd.
    inodes = set()
    for line in Path('/proc/locks').read_text().splitlines():
        fields = line.split()
        if fields[1:5] == ['FLOCK', 'ADVISORY', 'WRITE', str(pid)]:
            inodes.add(int(fields[5].split(':')[-1]))
    if not inodes:
        return None
    matches = [p.stem for p in (CODEX / 'thread-writer-locks').glob('*.lock')
               if SID.fullmatch(p.stem) and p.stat().st_ino in inodes and locked(p)]
    return matches[0] if len(matches) == 1 else None


def locked(path):
    try:
        with path.open() as file:
            fcntl.flock(file, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except FileNotFoundError:
        return False
    except BlockingIOError:
        return True
    return False


def option(args, *names):
    for i, arg in enumerate(args):
        if arg in names and i + 1 < len(args):
            return args[i + 1]
        if arg.partition('=')[0] in names and '=' in arg:
            return arg.partition('=')[2]


def foreground(shell, kind):
    group = int(Path(f'/proc/{shell}/stat').read_text().rsplit(')', 1)[1].split()[5])
    if group <= 0 or group == shell or os.getsid(group) != shell:
        return None
    proc = Path(f'/proc/{group}')
    if (proc / 'comm').read_text().strip() != kind:
        return None
    args = os.fsdecode((proc / 'cmdline').read_bytes()).split('\0')[1:-1]
    if '--' in args:
        args = args[:args.index('--')]
    if kind == 'claude':
        doc = claude_session(group)
        if (not doc or doc.get('kind') != 'interactive' or not SID.fullmatch(doc.get('sessionId', ''))
                or {'-p', '--print'} & set(args)):
            return None
        env = dict(e.split(b'=', 1) for e in (proc / 'environ').read_bytes().split(b'\0') if b'=' in e)
        if (env.get(b'HC_SCOPE') != os.environb[b'HC_SCOPE']
                or env.get(b'HC_TERMINAL_ID') != os.environb[b'HC_TERMINAL_ID']
                or Path(os.fsdecode(env.get(b'CLAUDE_CONFIG_DIR') or os.fsencode(ROOT))) != ROOT):
            return None
        base = env.get(b'ANTHROPIC_BASE_URL')
        if base and (not PROXY_PORT or base != f'http://127.0.0.1:{PROXY_PORT}'.encode()):
            return None
        return dict(kind=kind, sid=doc['sessionId'], cwd=doc.get('cwd') or os.getcwd(), root=str(ROOT),
                    proxy_port=PROXY_PORT, direct=not base, model=option(args, '--model'),
                    effort=option(args, '--effort'))
    if kind == 'codex' and not {'exec', 'e', 'review', '--remote', '--cloud', '--oss'} & set(args):
        sid = writer(group)
        if sid:
            folder = Path(option(args, '-C', '--cd') or '.').resolve()
            effort = None
            for i, arg in enumerate(args):
                if arg in ('-c', '--config') and i + 1 < len(args):
                    key, _, value = args[i + 1].partition('=')
                    if key.strip() == 'model_reasoning_effort':
                        effort = value.strip(' "\'')
                    if key.strip() == 'model_provider':
                        return None
            return dict(kind=kind, sid=sid, cwd=str(folder), root=str(CODEX), profile=option(args, '-p', '--profile'),
                        model=option(args, '-m', '--model'), effort=effort)


def save(record):
    path = STATE / (record['sid'] + '.json')
    with tempfile.NamedTemporaryFile(dir=STATE, delete=False) as out:
        out.write(json.dumps(record).encode())
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name, path)
    return path


def pending(identity):
    for path in STATE.glob('*.json'):
        try:
            record = json.loads(path.read_text())
        except (FileNotFoundError, ValueError):
            continue
        if (isinstance(record, dict) and record.get('terminal') == identity
                and record.get('sid') == path.stem and SID.fullmatch(path.stem)):
            yield path, record


def disarm(path):
    if path and path.exists() and json.loads(path.read_text())['scope'] == os.environ['HC_SCOPE']:
        path.unlink()


def watch(shell, kind):
    identity = terminal(shell)
    if not identity:
        sys.stdin.readline()
        return
    scope = os.environ['HC_SCOPE']
    last = None
    path = next((p for p, r in pending(identity) if r['scope'] == scope), None)
    while not select.select([sys.stdin], [], [], 0.8 if last else 0.3)[0]:
        try:
            current = foreground(shell, kind)
        except (OSError, ValueError):
            continue
        if current and current != last:
            if path and path.stem != current['sid']:
                disarm(path)
            path = save(dict(current, terminal=identity, scope=scope))
            last = current
    if sys.stdin.readline() == 'returned\n':
        disarm(path)


def launch(record):
    sid, cwd, kind = record['sid'], record['cwd'], record['kind']
    if not SID.fullmatch(sid) or not Path(cwd).is_absolute() or not Path(cwd).is_dir():
        return None
    model, effort = record['model'], record['effort']
    if kind == 'claude' and record['root'] == str(ROOT):
        if (in_use(sid) or record['proxy_port'] != PROXY_PORT
                or (not PROXY_PORT and (not record['direct'] or os.getenv('ANTHROPIC_BASE_URL')))):
            return None
        path, = (ROOT / 'projects').glob(f'*/{sid}.jsonl')
        args = ['claude']
        if PROXY_PORT:
            args.append('--direct' if record['direct'] else '--via-proxy')
        args.extend(['--resume', sid])
    elif kind == 'codex' and record['root'] == str(CODEX):
        if locked(CODEX / 'thread-writer-locks' / (sid + '.lock')):
            return None
        path, = (CODEX / 'sessions').glob(f'*/*/*/rollout-*-{sid}.jsonl')
        args = ['codex', '--no-daemon', 'resume', sid]
        if record.get('profile'):
            args.extend(['--profile', record['profile']])
    else:
        return None
    if not path.stat().st_size or '\0' in cwd:
        return None
    if not model or not effort:
        with path.open() as file:
            for line in file:
                if 'turn_context' not in line and 'api-request' not in line:
                    continue
                row = json.loads(line)
                if kind == 'codex' and row.get('type') == 'turn_context':
                    ctx = row['payload']
                    model = record['model'] or ctx.get('model')
                    effort = record['effort'] or ctx.get('effort')
                if kind == 'claude' and row.get('type') == 'api-request':
                    params = row.get('params') or row.get('message') or {}
                    model = model or params.get('model')
                    effort = effort or (params.get('output_config') or {}).get('effort')
                    break
    for value in (model, effort, record.get('profile')):
        if value and not re.fullmatch(r'[\w][\w./:+@\[\]-]{0,199}', value):
            return None
    if model:
        args.extend(['--model', model])
    if effort:
        args.extend(['--effort', effort] if kind == 'claude' else ['-c', 'model_reasoning_effort=' + json.dumps(effort)])
    return [cwd, *args]


def recover(shell):
    identity = terminal(shell)
    if not identity:
        return
    matches = list(pending(identity))
    if len(matches) != 1:
        return
    path, record = matches[0]
    if record['scope'] == os.environ['HC_SCOPE']:
        return
    if os.getenv('HERDR_NATIVE_SCOPE') == os.environ['HC_SCOPE']:
        if json.loads(path.read_text()) == record:
            path.unlink()
        return
    if record.get('kind') == 'claude' and record.get('direct') is False:
        if not PROXY_PORT or record.get('proxy_port') != PROXY_PORT:
            raise RuntimeError('Claude proxy configuration changed; leaving a shell')
        for _ in range(60):
            try:
                with socket.create_connection(('127.0.0.1', int(PROXY_PORT)), timeout=1):
                    break
            except OSError:
                time.sleep(1)
        else:
            raise RuntimeError('Claude proxy not ready; not falling back to direct')
    # Another terminal may have taken this session while the proxy started.
    if json.loads(path.read_text()) != record:
        return
    args = launch(record)
    if not args:
        path.unlink()
        print('Core: session unavailable or already running; leaving a shell.', file=sys.stderr)
        return
    # Cover another loss before the client publishes its registry entry or writer lock.
    save(dict(record, scope=os.environ['HC_SCOPE']))
    sys.stdout.buffer.write(b''.join(os.fsencode(arg) + b'\0' for arg in args))


if __name__ == '__main__':
    try:
        STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
        if sys.argv[1] == 'watch':
            watch(int(sys.argv[2]), sys.argv[3])
        else:
            recover(int(sys.argv[2]))
    except (OSError, KeyError, TypeError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f'Core recovery: {exc}', file=sys.stderr)
        if sys.argv[1] == 'watch':
            sys.stdin.readline()
