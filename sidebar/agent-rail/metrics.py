"""Read local Core agent metadata without sending prompts or touching focus."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HOME = Path.home()
RUNTIME = Path(os.environ.get('XDG_RUNTIME_DIR') or HOME / '.cache') / 'herdr-agent-rail'
SESSION = re.compile(r'[a-fA-F0-9-]{36}')
TASK_OUTPUT = re.compile(r'.*/claude-\d+/([^/]+)/([a-fA-F0-9-]{36})/tasks/([a-zA-Z0-9_-]+)\.output')
BACKGROUND = re.compile(rb'"backgroundTaskId"\s*:\s*"([a-zA-Z0-9_-]+)"')


def read_json(path):
    try:
        value = json.loads(path.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def task_ids(path):
    try:
        with path.open('rb') as stream:
            for line in stream:
                if line.endswith(b'\n'):
                    yield from (task.decode() for task in BACKGROUND.findall(line))
    except OSError:
        return


def running_tasks(proc, root, sid):
    """Match live tool shells, not old task output files or foreground Bash calls."""
    children = set()
    for thread in proc.glob('task/*/children'):
        try:
            children.update(thread.read_text().split())
        except OSError:
            continue
    monitors = 0
    candidates = {}
    for pid in children:
        child = proc.parent / pid
        try:
            if b'/shell-snapshots/' not in (child / 'cmdline').read_bytes():
                continue
            stdout = os.readlink(child / 'fd/1')
        except OSError:
            continue
        if stdout.startswith('socket:'):
            monitors += 1
        elif match := TASK_OUTPUT.fullmatch(stdout):
            slug, original, task = match.groups()
            if slug in ('.', '..'):
                continue
            # A resumed session can keep its original task directory. Subagents
            # share the process but write their own background task records.
            project = root / 'projects' / slug
            for session in {sid, original}:
                candidates.setdefault(project / (session + '.jsonl'), set()).add(task)
                for path in (project / session / 'subagents').glob('*.jsonl'):
                    candidates.setdefault(path, set()).add(task)
    found = set()
    for path, tasks in candidates.items():
        if tasks <= found:
            continue
        for task in task_ids(path):
            if task in tasks:
                found.add(task)
                if tasks <= found:
                    break
    return monitors + len(found)


def pending_question(path):
    try:
        with path.open('rb') as stream:
            stream.seek(max(0, stream.seek(0, 2) - 65536))
            lines = stream.read().splitlines()
        for line in reversed(lines):
            row = json.loads(line)
            if row.get('type') not in ('user', 'assistant'):
                continue
            if row['type'] == 'assistant':
                for block in row['message']['content']:
                    if block.get('type') == 'tool_use' and block.get('name') == 'AskUserQuestion':
                        text = block['input']['questions'][0]['question']
                        return text[:300] if isinstance(text, str) else ''
            break
    except (OSError, ValueError, AttributeError, TypeError, KeyError, IndexError):
        pass
    return ''


def metrics(address, fg):
    pid = fg.get('pid')
    if not isinstance(pid, int) or fg.get('name') != 'claude':
        return {}
    proc = Path('/proc') / str(pid)
    try:
        env = (proc / 'environ').read_bytes().split(b'\0')
        if b'HC_TERMINAL_ID=' + address.encode() not in env:
            return {}
        root = next((Path(os.fsdecode(e.split(b'=', 1)[1])) for e in env if e.startswith(b'CLAUDE_CONFIG_DIR=')), HOME / '.claude')
    except OSError:
        return {}
    doc = read_json(root / 'sessions' / f'{pid}.json')
    sid = doc.get('sessionId')
    if doc.get('pid') != pid or not isinstance(sid, str) or not SESSION.fullmatch(sid):
        return {}
    data = read_json(RUNTIME / f'{sid}.json')
    if data.get('terminal') != address:
        data = {}
    argv = fg.get('argv') or []
    if any(pair == ('--resume', sid) for pair in zip(argv, argv[1:])):
        path = next((root / 'projects').glob(f'*/{sid}.jsonl'), None)
        if path:
            data['interrupted'] = pending_question(path)
    data['tasks'] = running_tasks(proc, root, sid)
    return data


def collect(addresses):
    result = {}
    for address in addresses:
        if not re.fullmatch('t[a-z0-9]+', address):
            continue
        try:
            term = json.loads(subprocess.check_output(['hc', 'get', address, '--json'],
                                                      timeout=2, stderr=subprocess.DEVNULL))
        except (OSError, ValueError, subprocess.SubprocessError):
            continue
        result[address] = metrics(address, term.get('foreground') or {})
    return result


if __name__ == '__main__':
    print(json.dumps(collect(sys.argv[1:])))
