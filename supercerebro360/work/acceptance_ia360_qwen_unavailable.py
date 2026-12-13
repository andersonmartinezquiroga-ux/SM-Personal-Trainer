"""Verify IA360 honestly reports an absent local Qwen without fabricating an answer.

Synthetic request only. Uses the real WORK HTTP server and the actual default
IA360_LOCAL_PAGE script. The model catalogue fixture is empty; no model inference
or memory access is attempted. No external network, device, or deployment.
Run from this directory: python3 acceptance_ia360_qwen_unavailable.py
"""
import json
import os
from pathlib import Path
import selectors
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
NODE_TEST = HERE / "acceptance_ia360_qwen_unavailable.mjs"
TOKEN = "SJM-WORK056-QWEN-UNAVAILABLE-LOCAL-HTTP-KEY-0001"


def serve(trace_path):
    from local_chat import make_chat
    from work_panel import make_server

    def send(path, payload=None):
        with open(trace_path, "a", encoding="utf-8") as stream:
            stream.write(json.dumps({"path": path, "payload": payload}, ensure_ascii=False) + "\n")
        if path == "/api/tags":
            return {"models": []}
        raise AssertionError("inference must not be attempted when Qwen is absent")

    chat = make_chat("qwen3:4b", send=send)
    with make_server(None, None, None, TOKEN, port=0, chat=chat) as server:
        print("READY:" + str(server.server_port), flush=True)
        server.serve_forever()


def start_server(trace_path):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(HERE.parent) + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), "--serve", "--trace", str(trace_path)],
        cwd=str(HERE), env=env, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True, bufsize=1,
    )
    selector = selectors.DefaultSelector()
    selector.register(proc.stdout, selectors.EVENT_READ)
    try:
        ready = selector.select(timeout=15)
        if not ready:
            proc.terminate()
            raise RuntimeError("WORK loopback server did not start")
        line = proc.stdout.readline().strip()
        if not line.startswith("READY:"):
            raise RuntimeError("WORK loopback server failed: " + line[:500])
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


def main():
    if not NODE_TEST.is_file():
        raise RuntimeError("Node UI acceptance script is missing")
    with tempfile.TemporaryDirectory(prefix="sc360-qwen-unavailable-") as tmp:
        trace_path = Path(tmp) / "model-calls.jsonl"
        proc, origin = start_server(trace_path)
        try:
            result = subprocess.run(
                ["node", str(NODE_TEST), origin, TOKEN],
                cwd=str(HERE), capture_output=True, text=True,
                timeout=30, check=False,
            )
            if result.returncode != 0:
                raise RuntimeError(
                    "IA360 unavailable UI acceptance failed\nSTDOUT:\n" + result.stdout[-4000:]
                    + "\nSTDERR:\n" + result.stderr[-4000:]
                )
            lines = [line for line in result.stdout.splitlines() if line.strip()]
            if not lines:
                raise RuntimeError("Node UI acceptance returned no JSON")
            ui = json.loads(lines[-1])
        finally:
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
            if proc.stdout:
                proc.stdout.close()

        model_calls = [
            json.loads(line) for line in trace_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ] if trace_path.exists() else []
        assert model_calls == [{"path": "/api/tags", "payload": None}], model_calls
        assert ui["http_status"] == 503, ui
        assert ui["api_error"] == "model_not_installed", ui
        assert ui["visible_status"] == "El motor local no está disponible.", ui
        assert ui["answer_text"] == "", ui
        assert ui["rendered_answer"] is False, ui

        print(json.dumps({
            "status": "PASS",
            "contract": "SJM-SC40-QWEN-UNAVAILABLE/1",
            "interface": "actual default IA360_LOCAL_PAGE JavaScript served by WORK",
            "http": "actual authenticated WORK HTTP on 127.0.0.1",
            "model_catalogue": "empty; qwen3:4b absent",
            "api_status": 503,
            "api_error": "model_not_installed",
            "visible_status": ui["visible_status"],
            "fabricated_answer": False,
            "answer_rendered": False,
            "model_catalogue_checks": 1,
            "inference_calls": 0,
            "memory_access": False,
            "external_inference_calls": 0,
            "personal_data": False,
            "production": False,
            "device_tested": False,
        }, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--trace")
    args = parser.parse_args()
    if args.serve:
        if not args.trace:
            parser.error("--trace is required in server mode")
        serve(args.trace)
    else:
        main()
