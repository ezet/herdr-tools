import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

MOD = Path(__file__).with_name('agent-rail')
SID = '00000000-1111-2222-3333-444444444444'


class StatusLine(unittest.TestCase):
    def test_status_line_bridge(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            data = {'session_id': SID, 'cwd': temp, 'other': 'not for display',
                    'model': {'display_name': 'Opus'}, 'effort': {'level': 'high'},
                    'context_window': {'context_window_size': 1000000, 'current_usage': {
                        'input_tokens': 400, 'cache_creation_input_tokens': 6200, 'cache_read_input_tokens': 600}}}
            env = dict(HOME=temp, PATH=os.environ['PATH'], XDG_RUNTIME_DIR=temp, input=json.dumps(data))
            cmd = ['bash', '-c', 'set -eu; source "$1"; printf unchanged', 'test', str(MOD / 'publish.bash')]
            self.assertEqual(subprocess.check_output(cmd, env=env), b'unchanged')
            self.assertFalse((folder / 'herdr-agent-rail').exists())
            env['HC_TERMINAL_ID'] = 't4'
            self.assertEqual(subprocess.check_output(cmd, env=env), b'unchanged')
            result = folder / 'herdr-agent-rail' / f'{SID}.json'
            self.assertEqual(json.loads(result.read_text()), dict(terminal='t4',repo=folder.name,
                             model='Opus',effort='high',used=7200,max=1000000))
            self.assertEqual(result.stat().st_mode & 0o077, 0)
            subprocess.run(cmd, env=dict(env, ctx_used='9123'), check=True, capture_output=True)
            self.assertEqual(json.loads(result.read_text())['used'], '9123')

    def test_bundled_detector(self):
        import runpy
        detect = runpy.run_path(str(MOD / 'metrics.py'))['running_tasks']
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            proc = root / 'proc/10'
            thread = proc / 'task/11'
            thread.mkdir(parents=True)
            (thread / 'children').write_text('20 21 22 23 24')
            original = 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'
            tasks = root / 'claude-1000/slug' / original / 'tasks'
            for pid, output in [(20, 'socket:[7]'), (21, tasks / 'fg.output'),
                                (22, tasks / 'bg.output'), (23, 'socket:[8]')]:
                child = proc.parent / str(pid)
                (child / 'fd').mkdir(parents=True)
                (child / 'cmdline').write_text('bash /shell-snapshots/tool' if pid != 23 else 'server')
                (child / 'fd/1').symlink_to(output)
            self.assertEqual(detect(proc, root, SID), 1)
            subs = root / 'projects/slug' / SID / 'subagents'
            subs.mkdir(parents=True)
            record = subs / 'agent.jsonl'
            record.write_text('{"backgroundTaskId":"bg"}')
            self.assertEqual(detect(proc, root, SID), 1)
            record.write_text('{"backgroundTaskId":"bg"}\n')
            self.assertEqual(detect(proc, root, SID), 2)
            (thread / 'children').write_text('21 23')
            self.assertEqual(detect(proc, root, SID), 0)

    def test_interrupted_question_disappears_after_a_reply(self):
        import runpy
        pending = runpy.run_path(str(MOD / 'metrics.py'))['pending_question']
        with tempfile.TemporaryDirectory() as folder:
            transcript = Path(folder) / 'session.jsonl'
            ask = {'type':'tool_use','name':'AskUserQuestion','input':{'questions':[{'question':'Blue or green?'}]}}
            transcript.write_text(json.dumps({'type':'assistant','message':{'content':[ask]}}) + '\n')
            self.assertEqual(pending(transcript), 'Blue or green?')
            with transcript.open('a') as out:
                out.write(json.dumps({'type':'user','message':{'content':'Green'}}) + '\n')
            self.assertEqual(pending(transcript), '')

    def test_ignore_remote_addresses(self):
        self.assertEqual(json.loads(subprocess.check_output(['python3','-I',str(MOD / 'metrics.py'),
                                                          'box/t4','--help',''])), {})


if __name__ == '__main__':
    unittest.main()
