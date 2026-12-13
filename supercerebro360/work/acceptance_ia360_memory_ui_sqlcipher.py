"""End-to-end IA360 page JavaScript -> real WORK loopback HTTP -> SQLCipher memory.

Synthetic-only. Reuses the actual IA360 page script and the actual make_server
HTTP handler, with a Node VM DOM fixture and deterministic model transport.
The random 32-byte SQLCipher key is delivered only to the server child stdin.
No Qwen, cloud inference, plaintext fallback, user device or production.
"""
import http.client
import json
import os
from pathlib import Path
import secrets
import stat
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from private_chat_memory_sqlcipher import SQLCipherPrivateChatMemory
from work_panel import create_sqlcipher_lab_memory, make_server
from local_chat import make_chat

MODEL = "qwen3:4b"
THREAD = "0123456789ab4cde8fab0123456789ab"
MARKER = "SJM-LAB-SQLCIPHER-UI-74"
QUESTION = "Guarda este marcador sintético: " + MARKER
NODE_TEST = HERE / "acceptance_ia360_memory_ui_sqlcipher.mjs"


def fixture_send(path, payload=None):
    """Deterministic transport that returns the exact context it receives."""
    if path == "/api/tags":
        return {"models": [{"name": MODEL}]}
    if path != "/api/chat" or not isinstance(payload, dict):
        raise AssertionError("unexpected model transport route")
    messages = payload.get("messages")
    if not isinstance(messages, list):
        raise AssertionError("model message contract missing")
    visible = [
        {"role": item.get("role"), "content": item.get("content")}
        for item in messages
        if isinstance(item, dict) and item.get("role") in ("user", "assistant")
    ]
    answer = json.dumps({"observed": visible}, ensure_ascii=False, sort_keys=True)
    return {
        "model": MODEL,
        "done": True,
        "done_reason": "stop",
        "message": {"content": json.dumps({"answer": answer}, ensure_ascii=False)},
    }


def serve_child(root):
    """Run the actual WORK HTTP handler with SQLCipher memory in a child process."""
    try:
        memory = create_sqlcipher_lab_memory(root, sys.stdin.buffer)
    except Exception:
        print("SERVER_KEY_REJECTED", flush=True)
        return 23
    token = os.environ.get("SJM_LAB_HTTP_TOKEN")
    if not isinstance(token, str) or len(token) < 32:
        print("SERVER_SESSION_TOKEN_MISSING", flush=True)
        return 24
    chat = make_chat(MODEL, send=fixture_send, memory=memory)
    with make_server(None, None, None, token, chat=chat, chat_memory=memory) as server:
        print(json.dumps({"port": server.server_port}), flush=True)
        server.serve_forever()
    return 0


def spawn_server(root, key, token):
    env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": str(HERE.parent) + os.pathsep + os.environ.get("PYTHONPATH", ""),
        "PYTHONDONTWRITEBYTECODE": "1",
        "SJM_LAB_HTTP_TOKEN": token,
    }
    command = [
        sys.executable, str(HERE / "acceptance_ia360_memory_ui_sqlcipher.py"),
        "--serve", "--root", str(root),
    ]
    assert key.hex() not in " ".join(command)
    assert key.hex().encode("ascii") not in json.dumps(env).encode("utf-8")
    proc = subprocess.Popen(
        command, cwd=str(HERE), env=env, stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    proc.stdin.write(key)
    proc.stdin.close()
    proc.stdin = None
    line = proc.stdout.readline()
    if not line:
        out, err = proc.communicate(timeout=10)
        raise AssertionError("gateway did not start: " + repr(out[-2000:]) + repr(err[-2000:]))
    try:
        port = json.loads(line)["port"]
    except Exception:
        proc.terminate()
        out, err = proc.communicate(timeout=10)
        raise AssertionError("gateway returned invalid startup record: " + repr(line) +
                             repr(out[-2000:]) + repr(err[-2000:]))
    return proc, port, line


def stop_server(proc, startup_line):
    if proc.poll() is None:
        proc.terminate()
    out, err = proc.communicate(timeout=10)
    return startup_line + out, err


def get_page(port):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("GET", "/ia360/")
        response = connection.getresponse()
        raw = response.read()
        return response.status, raw
    finally:
        connection.close()


def run_ui(port, token, stage, thread=None):
    origin = "http://127.0.0.1:" + str(port)
    result = subprocess.run(
        ["node", str(NODE_TEST), origin, token, stage, thread or ""],
        cwd=str(HERE), capture_output=True, text=True, timeout=45, check=False,
    )
    if result.returncode != 0:
        raise AssertionError(
            "IA360 SQLCipher UI acceptance failed\nSTDOUT:\n" + result.stdout[-4000:] +
            "\nSTDERR:\n" + result.stderr[-4000:]
        )
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    if not lines:
        raise AssertionError("IA360 SQLCipher UI acceptance returned no result")
    return json.loads(lines[-1])


def assert_private_encrypted_files(root, key):
    encrypted_dir = root / ".sc360-private-chat-sqlcipher"
    encrypted_db = encrypted_dir / "memory.sqlite"
    plaintext_db = root / ".sc360-private-chat" / "memory.sqlite"
    assert encrypted_dir.is_dir()
    assert encrypted_db.is_file()
    assert not plaintext_db.exists(), "plaintext SQLite fallback or migration detected"
    assert encrypted_db.read_bytes()[:16] != b"SQLite format 3\x00"
    assert stat.S_IMODE(encrypted_dir.stat().st_mode) == 0o700
    assert stat.S_IMODE(encrypted_db.stat().st_mode) == 0o600
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        content = path.read_bytes()
        assert key not in content, "raw SQLCipher key found on disk"
        assert key.hex().encode("ascii") not in content, "hex SQLCipher key found on disk"
        assert MARKER.encode("utf-8") not in content, "synthetic plaintext marker found on disk"


def main():
    if not NODE_TEST.is_file():
        raise RuntimeError("Node UI acceptance script is missing")
    key = secrets.token_bytes(32)
    token = secrets.token_urlsafe(40)

    with tempfile.TemporaryDirectory(prefix="sc360-ia360-ui-sqlcipher-") as tmp:
        root = Path(tmp) / "isolated-work-root"
        root.mkdir(mode=0o700)

        # First process: actual IA360 page JavaScript, actual loopback HTTP and SQLCipher.
        first, port, first_line = spawn_server(root, key, token)
        try:
            status, page = get_page(port)
            assert status == 200
            assert b"SQLCipher" in page and b"cifrada" in page.lower()
            assert b"sin cifrado" not in page.lower()
            assert key not in page and key.hex().encode("ascii") not in page
            first_ui = run_ui(port, token, "first")
        finally:
            first_stdout, first_stderr = stop_server(first, first_line)
        assert key not in first_stdout + first_stderr
        assert key.hex().encode("ascii") not in first_stdout + first_stderr
        assert MARKER.encode() not in first_stdout + first_stderr

        assert_private_encrypted_files(root, key)
        stored = SQLCipherPrivateChatMemory(root, key).read(THREAD)
        assert len(stored) == 1, stored
        assert stored[0]["question"] == QUESTION, stored
        assert isinstance(stored[0]["answer"], str) and stored[0]["answer"].strip()

        # Second process: same encrypted file/key, actual IA360 UI recovery and confirmed forget.
        second, recovery_port, second_line = spawn_server(root, key, token)
        try:
            status, page = get_page(recovery_port)
            assert status == 200 and b"SQLCipher" in page
            recovered_ui = run_ui(recovery_port, token, "recover", THREAD)
        finally:
            second_stdout, second_stderr = stop_server(second, second_line)
        assert key not in second_stdout + second_stderr
        assert key.hex().encode("ascii") not in second_stdout + second_stderr
        assert MARKER.encode() not in second_stdout + second_stderr

        assert SQLCipherPrivateChatMemory(root, key).read(THREAD) == []
        assert_private_encrypted_files(root, key)

    print(json.dumps({
        "status": "PASS",
        "interface": "actual IA360_MEMORY_PAGE JavaScript served by work_panel",
        "dom": "Node VM fixture; no real browser or device",
        "http": "actual authenticated HTTP on 127.0.0.1 loopback",
        "storage": "SQLCipherPrivateChatMemory; encrypted SQLite pages",
        "key_delivery": "random 32 raw bytes over server child stdin only",
        "key_absent_from": ["argv", "environment", "HTTP", "HTML", "browser", "repository", "logs", "disk"],
        "restart": "server process stopped and restarted; same encrypted file recovered through UI",
        "voluntary_memory": "one-turn retain and recall controls exercised through actual UI script",
        "isolation": "different conversation ID did not receive the retained marker",
        "forget": "separate UI confirmation; stored row deleted; subsequent UI recall empty",
        "plaintext_fallback": False,
        "model_transport": "deterministic synthetic fixture; Qwen not invoked",
        "personal_data": False,
        "production": False,
        "device_tested": False,
        "first_stage": first_ui,
        "recovery_stage": recovered_ui,
    }, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--root")
    args = parser.parse_args()
    if args.serve:
        if not args.root:
            parser.error("--root required")
        sys.exit(serve_child(args.root))
    main()
