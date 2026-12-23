"""The pages' JavaScript engines run by Node.js for the server (the Telegram bot): node/engines.mjs gets one task as
JSON on stdin and answers JSON on stdout, so the bot shows the same diagnosis, technical score, explain summary and
health report as the pages. BENCHMATE_NODE names the node binary (default: node on PATH). Nothing leaves
this computer."""
import json
import os
import shutil
import subprocess
from pathlib import Path

ENGINES = Path(__file__).resolve().parent / 'node' / 'engines.mjs'
TIMEOUT_S = 10


class EngineError(RuntimeError):
    pass


def node_path():
    return os.environ.get('BENCHMATE_NODE') or shutil.which('node')


def available():
    node = node_path()
    return bool(node) and Path(node).exists() and ENGINES.is_file()


def run(task, timeout=TIMEOUT_S, **payload):
    node = node_path()
    if not node:
        raise EngineError('Node.js is not installed: the diagnosis needs it')
    try:
        p = subprocess.run([node, str(ENGINES)], input=json.dumps({'task': task, **payload}, ensure_ascii=False),
                           capture_output=True, text=True, encoding='utf-8', timeout=timeout)
    except subprocess.TimeoutExpired:
        raise EngineError(f'the {task} engine took longer than {timeout} s') from None
    except OSError as e:
        raise EngineError(f'Node.js could not start: {e}') from None
    try:
        out = json.loads(p.stdout)
    except ValueError:
        raise EngineError(f'the {task} engine gave no answer: {(p.stderr or p.stdout).strip()[:300]}') from None
    if not out.get('ok'):
        raise EngineError(f"the {task} engine failed: {out.get('error')}")
    return out['result']


def diagnose(shot, profile=None):
    return run('diagnose', shot=shot, profile=profile)


def score(shot, profile=None):
    return run('score', shot=shot, profile=profile)['score']


def explain(shot, profile=None, bean=None):
    return run('explain', shot=shot, profile=profile, bean=bean)


def health(live, shots, profiles):
    return run('health', timeout=20, live=live, shots=shots, profiles=profiles)
