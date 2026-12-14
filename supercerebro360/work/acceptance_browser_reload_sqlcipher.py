"""Integrate Aux09 real Chromium reload with the already-approved SQLCipher HTTP fixture."""
import json
from pathlib import Path
import secrets
import subprocess
import tempfile
from acceptance_ia360_memory_ui_sqlcipher import spawn_server, stop_server
from private_chat_memory_sqlcipher import SQLCipherPrivateChatMemory

HERE = Path(__file__).resolve().parent
MARKER = b"SJM-LAB-ENCRYPTED-BROWSER-1213"

def main():
    key = secrets.token_bytes(32)
    token = secrets.token_urlsafe(40)
    with tempfile.TemporaryDirectory(prefix="sc360-browser-encrypted-") as temp:
        root = Path(temp) / "work"
        root.mkdir(mode=0o700)
        proc, port, startup = spawn_server(root, key, token)
        try:
            result = subprocess.run(
                ["node", str(HERE/"acceptance_browser_reload_sqlcipher.cjs"),
                 "http://127.0.0.1:"+str(port), token],
                cwd=HERE, capture_output=True, text=True, timeout=90)
            if result.returncode:
                raise AssertionError("browser acceptance failed: " + result.stderr[-2000:])
            report = json.loads(result.stdout.strip().splitlines()[-1])
            assert report["status"] == "PASS"
            assert report["stateless_context_absent"] and report["resumed_context_present"]
        finally:
            out, err = stop_server(proc,startup)
        for secret in (key,key.hex().encode(),MARKER,token.encode()):
            assert secret not in out + err, "sensitive data in server logs"
        db = root/".sc360-private-chat-sqlcipher"/"memory.sqlite"
        assert db.is_file() and db.read_bytes()[:16] != b"SQLite format 3\x00"
        assert not (root/".sc360-private-chat"/"memory.sqlite").exists()
        rows = SQLCipherPrivateChatMemory(root,key).read(report["thread"])
        assert len(rows)==1 and rows[0]["question"]=="Guarda marcador "+MARKER.decode()
        files = [p for p in root.rglob("*") if p.is_file()]
        for p in files:
            raw=p.read_bytes()
            for secret in (key,key.hex().encode(),MARKER,token.encode()):
                assert secret not in raw, "plaintext or key material on disk"
        report.update(storage="SQLCipher real", plaintext_fallback=False,
                      stored_turns=1, disk_files_checked=len(files),
                      logs_clear=True, model="synthetic fixture; no Qwen",
                      personal_data=False, physical_device=False)
        print(json.dumps(report,ensure_ascii=False,sort_keys=True))

if __name__=="__main__":
    main()
