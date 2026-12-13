"""HTTP integration acceptance for SQLCipher in the actual IA360 WORK gateway.

Synthetic-only, no Qwen, no browser automation, no production database.
The encryption key is generated at runtime and delivered as 32 raw bytes over
the server child's stdin. It is never an argv value, environment variable,
repository constant, HTTP field, browser value, or log entry.
"""
import argparse
import http.client
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from local_chat import make_chat
from work_panel import create_sqlcipher_lab_memory, make_server

MODEL = "qwen3:4b"
THREAD_A = "a" * 32
THREAD_B = "b" * 32


def fixture_send(path, payload=None):
    """Deterministic model transport; it only echoes the messages it receives."""
    if path == "/api/tags":
        return {"models": [{"name": MODEL}]}
    messages = payload["messages"]
    visible = [
        {"role": item["role"], "content": item["content"]}
        for item in messages
        if item.get("role") in ("user", "assistant")
    ]
    answer = json.dumps({"observed": visible}, ensure_ascii=False, sort_keys=True)
    return {
        "model": MODEL,
        "done": True,
        "done_reason": "stop",
        "message": {"content": json.dumps({"answer": answer}, ensure_ascii=False)},
    }


def serve_child(root):
    """Run the real WORK HTTP handler with the real SQLCipher adapter."""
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
    server = make_server(None, None, None, token, chat=chat, chat_memory=memory)
    print(json.dumps({"port": server.server_port}), flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()
    return 0


def spawn_server(root, key, token):
    env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONDONTWRITEBYTECODE": "1",
        "SJM_LAB_HTTP_TOKEN": token,
    }
    command = [sys.executable, str(HERE / "acceptance_ia360_sqlcipher_gateway.py"),
               "--serve", "--root", str(root)]
    assert key.hex() not in " ".join(command)
    assert key.hex() not in json.dumps(env)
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
        raise AssertionError("gateway did not start: " + repr(out[-500:]) + repr(err[-500:]))
    try:
        port = json.loads(line)["port"]
    except Exception:
        proc.terminate()
        out, err = proc.communicate(timeout=10)
        raise AssertionError("gateway returned invalid startup record: " + repr(line) +
                             repr(out[-500:]) + repr(err[-500:]))
    return proc, port, line


def stop_server(proc, startup_line):
    if proc.poll() is None:
        proc.terminate()
    out, err = proc.communicate(timeout=10)
    return startup_line + out, err


def request(port, path, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["Authorization"] = "Bearer " + token
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        if body is None:
            connection.request("GET", path, headers=headers)
        else:
            payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
            connection.request("POST", path, body=payload, headers=headers)
        response = connection.getresponse()
        raw = response.read()
        try:
            data = json.loads(raw)
        except (ValueError, UnicodeError):
            data = raw.decode("utf-8", "replace")
        return response.status, data
    finally:
        connection.close()


def files_snapshot(root):
    return {
        str(path.relative_to(root)): path.read_bytes()
        for path in root.rglob("*") if path.is_file()
    }


def assert_no_secrets_or_plaintext(root, keys, markers):
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        content = path.read_bytes()
        for key in keys:
            assert key not in content, "key bytes found in disk artifact"
            assert key.hex().encode("ascii") not in content, "key hex found in disk artifact"
        for marker in markers:
            assert marker.encode("utf-8") not in content, "synthetic phrase found in disk artifact"


def observed_messages(response):
    assert isinstance(response, dict) and isinstance(response.get("answer"), str), response
    parsed = json.loads(response["answer"])
    assert isinstance(parsed, dict) and isinstance(parsed.get("observed"), list), parsed
    return json.dumps(parsed["observed"], ensure_ascii=False)


def start_no_memory_gateway(token):
    chat = make_chat(MODEL, send=fixture_send)
    server = make_server(None, None, None, token, chat=chat, chat_memory=None)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def main():
    token = secrets.token_urlsafe(40)
    key = secrets.token_bytes(32)
    wrong_key = secrets.token_bytes(32)
    while wrong_key == key:
        wrong_key = secrets.token_bytes(32)
    marker_a = "SJM360-SYNTHETIC-SPACE-A-" + secrets.token_hex(12)
    marker_b = "SJM360-SYNTHETIC-SPACE-B-" + secrets.token_hex(12)
    marker_wrong_write = "SJM360-SYNTHETIC-WRONG-KEY-WRITE-" + secrets.token_hex(8)

    with tempfile.TemporaryDirectory(prefix="sc360-ia360-sqlcipher-gateway-") as temporary:
        root = Path(temporary) / "gateway-root"
        root.mkdir(mode=0o700)

        # Phase 1: real gateway HTTP routes write two voluntary, separate spaces.
        first, port, first_line = spawn_server(root, key, token)
        status, page = request(port, "/ia360/")
        assert status == 200
        assert 'id="ia-memory"' in page
        assert key not in page.encode("utf-8") and key.hex() not in page
        status_a, response_a = request(port, "/api/chat-memory", {
            "question": marker_a, "conversation": THREAD_A,
            "use_memory": False, "retain": True,
        }, token)
        status_b, response_b = request(port, "/api/chat-memory", {
            "question": marker_b, "conversation": THREAD_B,
            "use_memory": False, "retain": True,
        }, token)
        assert status_a == 200, (status_a, response_a)
        assert status_b == 200, (status_b, response_b)
        first_stdout, first_stderr = stop_server(first, first_line)
        assert key not in first_stdout + first_stderr
        assert key.hex().encode("ascii") not in first_stdout + first_stderr
        assert marker_a.encode() not in first_stdout + first_stderr
        assert marker_b.encode() not in first_stdout + first_stderr

        encrypted_dir = root / ".sc360-private-chat-sqlcipher"
        encrypted_db = encrypted_dir / "memory.sqlite"
        plaintext_db = root / ".sc360-private-chat" / "memory.sqlite"
        assert encrypted_db.is_file()
        assert not plaintext_db.exists()
        assert encrypted_db.read_bytes()[:16] != b"SQLite format 3\x00"
        assert_no_secrets_or_plaintext(root, [key], [marker_a, marker_b, marker_wrong_write])
        before_wrong_key = files_snapshot(root)

        # Phase 2: restart the server process, then read both spaces over HTTP.
        second, recovery_port, second_line = spawn_server(root, key, token)
        status, recovered_page = request(recovery_port, "/ia360/")
        assert status == 200 and key.hex() not in recovered_page
        status_a, recovered_a = request(recovery_port, "/api/chat-memory", {
            "question": "continuación sintética del espacio A",
            "conversation": THREAD_A, "use_memory": True, "retain": False,
        }, token)
        status_b, recovered_b = request(recovery_port, "/api/chat-memory", {
            "question": "continuación sintética del espacio B",
            "conversation": THREAD_B, "use_memory": True, "retain": False,
        }, token)
        assert status_a == 200, (status_a, recovered_a)
        assert status_b == 200, (status_b, recovered_b)
        context_a = observed_messages(recovered_a)
        context_b = observed_messages(recovered_b)
        assert marker_a in context_a and marker_b not in context_a, context_a
        assert marker_b in context_b and marker_a not in context_b, context_b
        second_stdout, second_stderr = stop_server(second, second_line)
        assert key not in second_stdout + second_stderr
        assert key.hex().encode("ascii") not in second_stdout + second_stderr
        assert marker_a.encode() not in second_stdout + second_stderr
        assert marker_b.encode() not in second_stdout + second_stderr
        assert_no_secrets_or_plaintext(root, [key], [marker_a, marker_b, marker_wrong_write])

        # Phase 3: wrong key must fail closed for both read and write over HTTP.
        wrong, wrong_port, wrong_line = spawn_server(root, wrong_key, token)
        status_read, response_read = request(wrong_port, "/api/chat-memory", {
            "question": "lectura con clave incorrecta",
            "conversation": THREAD_A, "use_memory": True, "retain": False,
        }, token)
        status_write, response_write = request(wrong_port, "/api/chat-memory", {
            "question": marker_wrong_write,
            "conversation": THREAD_A, "use_memory": False, "retain": True,
        }, token)
        assert status_read == 503, (status_read, response_read)
        assert status_write == 503, (status_write, response_write)
        wrong_stdout, wrong_stderr = stop_server(wrong, wrong_line)
        assert wrong_key not in wrong_stdout + wrong_stderr
        assert wrong_key.hex().encode("ascii") not in wrong_stdout + wrong_stderr
        assert key not in wrong_stdout + wrong_stderr
        assert marker_wrong_write.encode() not in wrong_stdout + wrong_stderr
        assert files_snapshot(root) == before_wrong_key, "wrong key changed encrypted store or sidecars"
        assert not plaintext_db.exists()
        assert_no_secrets_or_plaintext(root, [key, wrong_key],
                                       [marker_a, marker_b, marker_wrong_write])

        # Phase 4: absent key refuses server-side adapter creation, without fallback.
        missing_root = Path(temporary) / "missing-key-root"
        missing_root.mkdir(mode=0o700)
        missing_env = {
            "PATH": os.environ.get("PATH", ""),
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        missing = subprocess.Popen(
            [sys.executable, str(HERE / "acceptance_ia360_sqlcipher_gateway.py"),
             "--serve", "--root", str(missing_root)],
            cwd=str(HERE), env=missing_env, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        missing.stdin.close()
        missing.stdin = None
        missing_stdout, missing_stderr = missing.communicate(timeout=10)
        assert missing.returncode == 23
        assert b"SERVER_KEY_REJECTED" in missing_stdout
        assert b"key" not in missing_stderr.lower()
        assert not (missing_root / ".sc360-private-chat" / "memory.sqlite").exists()
        assert not (missing_root / ".sc360-private-chat-sqlcipher" / "memory.sqlite").exists()

        # Without an injected key, the real gateway does not expose memory routes.
        no_memory_token = secrets.token_urlsafe(40)
        no_memory, no_memory_thread = start_no_memory_gateway(no_memory_token)
        try:
            status, _ = request(no_memory.server_port, "/api/chat-memory", {
                "question": "no debe guardarse", "conversation": THREAD_A,
                "use_memory": False, "retain": True,
            }, no_memory_token)
            assert status == 404
            page_status, no_memory_page = request(no_memory.server_port, "/ia360/")
            assert page_status == 200 and 'id="ia-memory"' not in no_memory_page
        finally:
            no_memory.shutdown()
            no_memory_thread.join(timeout=5)
            no_memory.server_close()
        assert not (missing_root / ".sc360-private-chat" / "memory.sqlite").exists()

    print(json.dumps({
        "status": "PASS",
        "gateway": "actual work_panel.make_server routes: GET /ia360/, POST /api/chat-memory",
        "adapter": "SQLCipherPrivateChatMemory via create_sqlcipher_lab_memory",
        "key_delivery": "32 raw bytes via server child stdin only; not argv, env, HTTP, browser, repository or logs",
        "http": "127.0.0.1 loopback; authenticated requests",
        "model": "deterministic synthetic transport; Qwen not invoked",
        "restart": "server process stopped and restarted; same encrypted SQLite file recovered",
        "spaces": "two conversation IDs recovered only their own synthetic markers",
        "wrong_key": "HTTP read and write both rejected with 503; encrypted files and sidecars byte-identical",
        "missing_key": "server adapter startup rejected; memory routes absent; no SQLite file created",
        "plaintext_fallback": False,
        "personal_data": False,
        "production": False,
        "devices": False,
        "qwen_additional": False,
    }, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--root")
    args = parser.parse_args()
    if args.serve:
        if not args.root:
            parser.error("--root required")
        sys.exit(serve_child(args.root))
    main()
