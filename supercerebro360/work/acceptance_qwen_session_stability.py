"""Real local Qwen 4B stability: three fresh sessions, outage diagnosis and exact-model recovery."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import time

from local_chat import ChatUnavailable, make_chat
from probe_local import readiness, request

MODEL = "qwen3:4b"
EXPECTED_DIGEST = "359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7"


def start_runtime(log_path):
    log = log_path.open("a", encoding="utf-8")
    proc = subprocess.Popen(
        ["ollama", "serve"],
        stdout=log,
        stderr=subprocess.STDOUT,
        env=os.environ.copy(),
        start_new_session=True,
    )
    deadline = time.monotonic() + 45
    try:
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise RuntimeError("ollama_server_exited_during_start")
            try:
                request("/api/tags")
                return proc, log
            except OSError:
                time.sleep(0.25)
        raise RuntimeError("ollama_server_start_timeout")
    except Exception:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait(timeout=5)
        log.close()
        raise


def stop_runtime(proc, log):
    if proc is not None and proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait(timeout=5)
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        try:
            request("/api/tags")
        except OSError:
            break
        time.sleep(0.2)
    else:
        raise RuntimeError("ollama_server_still_reachable_after_stop")
    if log is not None and not log.closed:
        log.flush()
        log.close()


def verify_catalog(model):
    catalog = request("/api/tags")
    models = catalog.get("models") if isinstance(catalog, dict) else None
    if not isinstance(models, list):
        raise RuntimeError("invalid_ollama_catalog")
    matches = [item for item in models if isinstance(item, dict) and item.get("name") == model]
    if len(matches) != 1:
        raise RuntimeError("explicit_qwen_model_not_unique")
    if len(models) != 1 or any(item.get("name") != model for item in models):
        raise RuntimeError("unexpected_model_in_ephemeral_catalog")
    digest = matches[0].get("digest")
    if digest != EXPECTED_DIGEST:
        raise RuntimeError("qwen_model_digest_mismatch")
    return digest


def run_session(session_id, prompt, expected, model):
    observed = []

    def observed_send(path, payload=None):
        entry = {"path": path}
        if payload is not None:
            entry["requested_model"] = payload.get("model")
        observed.append(entry)
        if path == "/api/chat" and payload.get("model") != model:
            raise RuntimeError("request_model_not_explicit")
        result = request(path, payload)
        if path == "/api/chat" and result.get("model") != model:
            raise RuntimeError("response_model_mismatch")
        return result

    started = time.monotonic()
    result = make_chat(model, send=observed_send)(prompt)
    elapsed_ms = round((time.monotonic() - started) * 1000)
    answer = result["answer"].strip().rstrip(".!")
    if result.get("model") != model or answer != expected:
        raise RuntimeError("session_answer_or_model_verification_failed")
    if observed != [
        {"path": "/api/tags"},
        {"path": "/api/chat", "requested_model": model},
    ]:
        raise RuntimeError("session_transport_sequence_unexpected")
    return {
        "session_id": session_id,
        "selected_model": model,
        "request_model": model,
        "response_model": model,
        "answer": answer,
        "expected_answer": expected,
        "elapsed_ms": elapsed_ms,
        "transport": "127.0.0.1:11434",
        "passed": True,
    }


def write_report(path, report):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    report["report_sha256"] = hashlib.sha256(raw).hexdigest()
    path.write_text(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
                    encoding="utf-8")


def acceptance(model, report_path):
    if model != MODEL:
        raise ValueError("This acceptance is pinned to qwen3:4b only")
    if os.environ.get("OLLAMA_NO_CLOUD") != "1":
        raise RuntimeError("OLLAMA_NO_CLOUD must be enabled")
    if os.environ.get("OLLAMA_HOST") != "127.0.0.1:11434":
        raise RuntimeError("Only the isolated loopback runtime is allowed")
    if os.environ.get("CUDA_VISIBLE_DEVICES") != "-1":
        raise RuntimeError("This acceptance is CPU-only")
    if not os.environ.get("OLLAMA_MODELS"):
        raise RuntimeError("An ephemeral model directory is required")

    report = {
        "status": "running",
        "model": model,
        "expected_model_digest": EXPECTED_DIGEST,
        "runtime": "official Ollama on ephemeral GitHub Actions ubuntu-24.04 CPU runner",
        "runtime_scope": "loopback only; no cloud inference; no user device",
        "ollama_no_cloud": True,
        "cpu_only": True,
        "simulated": False,
        "sessions": [],
        "outage": {},
        "recovery": {},
        "fallback_attempted": False,
        "personal_data_used": False,
        "production_touched": False,
        "deployment_performed": False,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    log_path = report_path.parent / "ollama.log"
    server = None
    log = None
    exit_code = 0
    try:
        server, log = start_runtime(log_path)
        pull = subprocess.run(
            ["ollama", "pull", model],
            stdout=log,
            stderr=subprocess.STDOUT,
            timeout=300,
            check=False,
            env=os.environ.copy(),
        )
        if pull.returncode != 0:
            raise RuntimeError("pinned_qwen_model_pull_failed")
        version = subprocess.run(
            ["ollama", "--version"], capture_output=True, text=True,
            timeout=10, check=True, env=os.environ.copy()
        ).stdout.strip()
        digest = verify_catalog(model)
        initial = readiness(model)
        if initial.get("state") != "model_listed" or initial.get("inference_verified") is not False:
            raise RuntimeError("initial_readiness_did_not_match_catalog_only_contract")
        report["ollama_version"] = version
        report["model_digest"] = digest
        report["initial_readiness"] = initial

        cases = [
            ("SJM-QWEN-SESSION-01", "¿Cuánto es 17 por 6? Responde solo con el número.", "102"),
            ("SJM-QWEN-SESSION-02", "¿Cuánto es 8 por 9? Responde solo con el número.", "72"),
            ("SJM-QWEN-SESSION-03", "¿Cuánto es 12 por 7? Responde solo con el número.", "84"),
        ]
        for session_id, prompt, expected in cases:
            report["sessions"].append(run_session(session_id, prompt, expected, model))
        if len(report["sessions"]) != 3 or not all(item["passed"] for item in report["sessions"]):
            raise RuntimeError("three_consecutive_sessions_not_verified")

        # A real process interruption of the local Ollama service, not an injected mock.
        stop_runtime(server, log)
        server, log = None, None
        down_readiness = readiness(model)
        if down_readiness.get("state") != "runtime_unavailable":
            raise RuntimeError("outage_diagnostic_failed_to_detect_stopped_runtime")

        outage_calls = []

        def down_send(path, payload=None):
            outage_calls.append(path)
            return request(path, payload)

        try:
            make_chat(model, send=down_send)("Responde exactamente NO-DEBE-HABER-FALLBACK.")
            raise RuntimeError("chat_succeeded_while_runtime_was_stopped")
        except ChatUnavailable as exc:
            outage_error = str(exc)
        if outage_error != "runtime_unavailable" or outage_calls != ["/api/tags"]:
            raise RuntimeError("outage_was_not_fail_closed_without_model_fallback")
        report["outage"] = {
            "server_process_stopped": True,
            "diagnostic": down_readiness,
            "chat_error": outage_error,
            "calls_while_down": outage_calls,
            "fallback_attempted": False,
            "passed": True,
        }

        # Restart the same runtime against the same ephemeral model store.
        server, log = start_runtime(log_path)
        recovery_readiness = readiness(model)
        recovered_digest = verify_catalog(model)
        if recovery_readiness.get("state") != "model_listed" or recovered_digest != digest:
            raise RuntimeError("recovery_did_not_restore_the_same_qwen_digest")
        recovered = run_session(
            "SJM-QWEN-RECOVERY-01",
            "Responde exactamente RECUPERADO.",
            "RECUPERADO",
            model,
        )
        report["recovery"] = {
            "server_restarted": True,
            "diagnostic": recovery_readiness,
            "model_digest": recovered_digest,
            "same_model_digest": recovered_digest == digest,
            "session": recovered,
            "fallback_attempted": False,
            "passed": True,
        }
        report["status"] = "passed"
    except Exception as exc:
        report["status"] = "failed"
        report["failure"] = {"type": type(exc).__name__, "reason": str(exc)}
        exit_code = 2
    finally:
        if server is not None:
            try:
                stop_runtime(server, log)
            except Exception as exc:
                report["cleanup_error"] = {"type": type(exc).__name__, "reason": str(exc)}
                report["status"] = "failed"
                exit_code = 2
        report["consecutive_sessions_passed"] = len(report["sessions"]) == 3 and all(
            item.get("passed") is True for item in report["sessions"]
        )
        report["overall_passed"] = (
            report["status"] == "passed"
            and report["consecutive_sessions_passed"]
            and report["outage"].get("passed") is True
            and report["recovery"].get("passed") is True
            and report["fallback_attempted"] is False
        )
        if not report["overall_passed"]:
            exit_code = 2
        write_report(report_path, report)
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return exit_code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--report", required=True)
    args = parser.parse_args()
    return acceptance(args.model, Path(args.report))


if __name__ == "__main__":
    raise SystemExit(main())
