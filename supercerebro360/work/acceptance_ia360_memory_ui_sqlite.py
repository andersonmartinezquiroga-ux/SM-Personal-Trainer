"""End-to-end IA360 UI -> real loopback WORK HTTP -> real SQLite memory acceptance.

Synthetic data only. The HTTP server is restarted in a separate process between
save and recovery. Model transport is a deterministic fixture by default; optional Qwen uses preinstalled loopback only.
The acceptance itself never pulls a model or calls cloud; no personal data, device or deployment.
Run from this directory:
    python3 acceptance_ia360_memory_ui_sqlite.py
"""
import json
import os
from pathlib import Path
import selectors
import secrets
import stat
import subprocess
import sys
import tempfile
import time

from private_chat_memory import PrivateChatMemory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
NODE_TEST = HERE / "acceptance_ia360_memory_ui_sqlite.mjs"
MODEL = "qwen3:4b"
TOKEN = "SJM-WORK056-SYNTHETIC-LOCAL-HTTP-KEY-ONLY-0001"
OWNER_KEY = bytes(range(32))
OTHER_OWNER_KEY = bytes(range(32, 64))
MARKER = "SJM-LAB-HELIO-74"
QUESTION = "Guarda este marcador sintético: " + MARKER
ANSWER = "Respuesta sintética persistida por el fixture."


def serve_child(root, owner_key_hex, token, trace_path, real_qwen=False):
    """Child process: real WORK HTTP and PrivateChatMemory SQLite, fake model only."""
    from local_chat import make_chat
    from work_panel import make_server

    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    memory = PrivateChatMemory(root, bytes.fromhex(owner_key_hex))

    def trace(messages):
        if not isinstance(messages, list):
            raise AssertionError("model message contract missing")
        raw = (json.dumps(messages, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
        fd = os.open(trace_path, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
        try:
            os.write(fd, raw)
        finally:
            os.close(fd)

    if real_qwen:
        # This adapter calls only probe_local.request -> http://127.0.0.1:11434.
        # OLLAMA_NO_CLOUD=1 is set by the workflow; no prompt goes to a provider.
        from probe_local import request
        def send(path, payload=None):
            if path == "/api/chat":
                trace(payload.get("messages") if isinstance(payload, dict) else None)
            return request(path, payload)
    else:
        def send(path, payload=None):
            if path == "/api/tags":
                return {"models": [{"name": MODEL}]}
            if path != "/api/chat" or not isinstance(payload, dict):
                raise AssertionError("unexpected model transport route")
            trace(payload.get("messages"))
            return {
                "model": MODEL,
                "done": True,
                "done_reason": "stop",
                "message": {"content": json.dumps({"answer": ANSWER}, ensure_ascii=False)},
            }

    chat = make_chat(MODEL, send=send, memory=memory)
    with make_server(None, None, None, token, port=0, chat=chat, chat_memory=memory) as server:
        print("READY:" + str(server.server_port), flush=True)
        server.serve_forever()


def start_server(root, trace_path, real_qwen=False):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(HERE.parent) + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.Popen(
        [
            sys.executable, str(Path(__file__).resolve()), "--serve",
            "--root", str(root), "--owner-key-hex", OWNER_KEY.hex(),
            "--token", TOKEN, "--trace", str(trace_path),
            *(["--real-qwen"] if real_qwen else []),
        ],
        cwd=str(HERE),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    selector = selectors.DefaultSelector()
    selector.register(proc.stdout, selectors.EVENT_READ)
    try:
        ready = selector.select(timeout=15)
        if not ready:
            proc.terminate()
            raise RuntimeError("local fixture server did not start within 15 seconds")
        line = proc.stdout.readline().strip()
        if not line.startswith("READY:"):
            raise RuntimeError("local fixture server failed: " + line[:500])
        return proc, "http://127.0.0.1:" + line.split(":", 1)[1]
    except Exception:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        raise
    finally:
        selector.close()


def stop_server(proc):
    if proc.poll() is None:
        proc.terminate()
    try:
        proc.wait(timeout=8)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)
    if proc.stdout:
        proc.stdout.close()


def run_ui(origin, stage, thread_id=None, real_qwen=False):
    result = subprocess.run(
        ["node", str(NODE_TEST), origin, TOKEN, stage, thread_id or "",
         "real-qwen" if real_qwen else "fixture"],
        cwd=str(HERE),
        capture_output=True,
        text=True,
        timeout=45,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            "IA360 UI acceptance failed\nSTDOUT:\n" + result.stdout[-4000:]
            + "\nSTDERR:\n" + result.stderr[-4000:]
        )
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    if not lines:
        raise RuntimeError("IA360 UI acceptance returned no result")
    return json.loads(lines[-1])


def read_trace(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main(real_qwen=False):
    if not NODE_TEST.is_file():
        raise RuntimeError("Node UI acceptance script is missing")
    with tempfile.TemporaryDirectory(prefix="sc360-ia360-ui-sqlite-") as tmp:
        root = Path(tmp) / "isolated-work-root"
        root.mkdir(mode=0o700)
        trace_first = Path(tmp) / "model-first.jsonl"
        trace_recovery = Path(tmp) / "model-recovery.jsonl"

        # Stage 1: actual IA360 page/script, real loopback HTTP, real SQLite.
        if real_qwen:
            from probe_local import request
            catalog = request("/api/tags")
            if MODEL not in {item.get("name") for item in catalog.get("models", [])}:
                raise RuntimeError("qwen3:4b is not already installed on the loopback Ollama runtime")
        proc, origin = start_server(root, trace_first, real_qwen=real_qwen)
        try:
            first = run_ui(origin, "first", real_qwen=real_qwen)
        finally:
            stop_server(proc)

        thread_id = first["thread"]
        memory_after_restart = PrivateChatMemory(root, OWNER_KEY)
        stored = memory_after_restart.read(thread_id)
        assert len(stored) == 1 and stored[0]["question"] == QUESTION, stored
        assert isinstance(stored[0]["answer"], str) and stored[0]["answer"].strip(), stored
        assert stat.S_IMODE(memory_after_restart.directory.stat().st_mode) == 0o700
        assert stat.S_IMODE(memory_after_restart.path.stat().st_mode) == 0o600
        assert OWNER_KEY not in memory_after_restart.path.read_bytes()
        assert PrivateChatMemory(root, OTHER_OWNER_KEY).read(thread_id) == []

        first_trace = read_trace(trace_first)
        assert len(first_trace) == 5, len(first_trace)
        # No-consent turns are stateless. Only the explicitly retained turn is persisted.
        assert MARKER not in json.dumps(first_trace[0], ensure_ascii=False)
        assert MARKER not in json.dumps(first_trace[2], ensure_ascii=False)
        same_thread_context = first_trace[3]
        assert any(m.get("role") == "user" and MARKER in m.get("content", "")
                   for m in same_thread_context), same_thread_context
        stored_answer = stored[0]["answer"]
        assert any(m.get("role") == "assistant" and stored_answer in m.get("content", "")
                   for m in same_thread_context), same_thread_context
        other_thread_context = first_trace[4]
        assert MARKER not in json.dumps(other_thread_context, ensure_ascii=False)

        # Stage 2: terminate the server process and start a fresh process on the same SQLite file.
        proc, origin = start_server(root, trace_recovery, real_qwen=real_qwen)
        try:
            recovered = run_ui(origin, "recover", thread_id, real_qwen=real_qwen)
        finally:
            stop_server(proc)

        recovery_trace = read_trace(trace_recovery)
        assert len(recovery_trace) == 2, len(recovery_trace)
        assert any(MARKER in m.get("content", "") for m in recovery_trace[0]), recovery_trace[0]
        assert any(stored_answer in m.get("content", "") for m in recovery_trace[0]), recovery_trace[0]
        assert not any(MARKER in m.get("content", "") for m in recovery_trace[1]), recovery_trace[1]
        assert PrivateChatMemory(root, OWNER_KEY).read(thread_id) == []

        print(json.dumps({
            "status": "PASS",
            "contract": "SJM-WORK056-IA360-UI-SQLITE/1",
            "interface": "actual IA360_MEMORY_PAGE JavaScript served by work_panel",
            "http": "actual authenticated HTTP on 127.0.0.1 loopback",
            "storage": "real SQLite private_chat_memory.py",
            "restart": "server subprocess stopped and restarted; same SQLite file reopened",
            "model_transport": ("real Qwen3:4b via local Ollama loopback" if real_qwen
                                else "deterministic synthetic fixture; NOT real Qwen"),
            "real_qwen": ("actual local Ollama; cloud disabled; synthetic prompts only" if real_qwen
                          else "not used in this fixture run"),
            "verified": [
                "no-consent turn uses stateless /api/chat and creates no memory",
                "retain checkbox persists exactly one turn",
                "use-memory checkbox reads only on that turn",
                "UI consent checkboxes and session key reset after each turn",
                "different conversation ID receives no prior marker",
                "different owner key receives no prior marker",
                "real SQLite directory/file modes are 0700/0600",
                "server process restart recovers exact retained turn",
                "UI-confirmed forget deletes stored turn",
                "post-delete recall has no prior marker",
                "all UI fetch requests are same-origin loopback; no external transport",
            ],
            "thread_id": thread_id,
            "stored_rows_after_first_process": len(stored),
            "stored_rows_after_forget": 0,
            "first_stage": first,
            "recovery_stage": recovered,
            "personal_data": False,
            "inference_external_network_calls": 0,
            "production": False,
            "device_tested": False,
        }, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--root")
    parser.add_argument("--owner-key-hex")
    parser.add_argument("--token")
    parser.add_argument("--trace")
    parser.add_argument("--real-qwen", action="store_true",
                        help="Use an already-installed local qwen3:4b; never pull or call cloud")
    args = parser.parse_args()
    if args.serve:
        if not all((args.root, args.owner_key_hex, args.token, args.trace)):
            parser.error("server mode requires root, owner key, token and trace")
        serve_child(args.root, args.owner_key_hex, args.token, args.trace, real_qwen=args.real_qwen)
    else:
        main(real_qwen=args.real_qwen)
