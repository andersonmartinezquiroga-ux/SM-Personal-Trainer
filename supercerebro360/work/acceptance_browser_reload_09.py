"""Reuse the existing HTTP fixture server and SQLite store; only the browser driver is new."""
import json
import subprocess
import tempfile
from pathlib import Path
from acceptance_ia360_memory_ui_sqlite import start_server, stop_server, read_trace, TOKEN, OWNER_KEY
from private_chat_memory import PrivateChatMemory

HERE = Path(__file__).resolve().parent
MARKER = 'SJM-LAB-RELOAD-1903-09'

def main():
    with tempfile.TemporaryDirectory(prefix='sc360-reload-09-') as tmp:
        root = Path(tmp) / 'work'
        root.mkdir(mode=0o700)
        trace = Path(tmp) / 'model.jsonl'
        proc, origin = start_server(root, trace)
        try:
            result = subprocess.run(
                ['node', str(HERE / 'acceptance_browser_reload_09.cjs'), origin, TOKEN],
                cwd=HERE, check=True, capture_output=True, text=True, timeout=90)
            report = json.loads(result.stdout.strip().splitlines()[-1])
        finally:
            stop_server(proc)
        assert report['status'] == 'PASS'
        messages = read_trace(trace)
        assert len(messages) == 3, len(messages)
        assert MARKER in messages[0][-1]['content']
        assert MARKER not in json.dumps(messages[1])
        assert any(m['role']=='user' and MARKER in m['content'] for m in messages[2][1:-1])
        stored = PrivateChatMemory(root, OWNER_KEY).read(report['thread'])
        assert len(stored) == 1, len(stored)
        assert stored[0]['question'] == 'Guarda marcador ' + MARKER
        report.update(storage='real SQLite', model='synthetic fixture, not Qwen inference',
                      http='real authenticated loopback', stored_turns=1,
                      model_calls=3, stateless_context_absent=True,
                      resumed_context_present=True, physical_device=False,
                      microphone=False)
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))

if __name__ == '__main__':
    main()
