"""WORK060: reconstructed joint candidate, real Qwen, encrypted recall, useful WORK deliverable."""
import hashlib
import io
import json
import secrets
import tempfile
from pathlib import Path
from acceptance_integral_lab import serving, post, until
from integral_lab import Worker, gateway
from acceptance_qwen_session_stability import MODEL, verify_catalog
from document_tool import render_document

TITLE = "SJM360 - Lista de comprobacion antes del cierre"

def main():
    assert __debug__
    with tempfile.TemporaryDirectory(prefix="sc360-work060-") as tmp:
        root=Path(tmp)
        key=secrets.token_bytes(32)
        thread=secrets.token_hex(16)
        code=str(secrets.randbelow(900000)+100000)
        # Synthetic reference, no credentials or personal data in model inputs.
        token=secrets.token_urlsafe(40)
        with serving(gateway(root,io.BytesIO(key),token)) as port:
            request=dict(conversation=thread,question="El codigo de control es "+code+". Responde solo con ese codigo.",use_memory=False,retain=True)
            status,body=post(port,token,request,"/api/chat-memory")
            assert status==200 and body["model"]==MODEL and body["answer"].strip().rstrip(".")==code
        token=secrets.token_urlsafe(40)
        with serving(gateway(root,io.BytesIO(key),token)) as port:
            request=dict(conversation=thread,question="Repite solamente el codigo de control anterior.",use_memory=True,retain=False)
            status,body=post(port,token,request,"/api/chat-memory")
            assert status==200 and body["model"]==MODEL and body["answer"].strip().rstrip(".")==code
            request=dict(question="Escribe cinco comprobaciones pendientes para una IA local. Una frase corta por punto: motor, memoria cifrada, recuperacion, costo cero y Android. Maximo 35 palabras. No declares pruebas realizadas.",conversation=thread,use_memory=False,retain=False)
            status,body=post(port,token,{"question":request["question"]},"/api/chat")
            assert status==200 and body["model"]==MODEL, (status,body.get("error"))
        model_text=body["answer"].strip()
        assert 45<=len(model_text)<=1000 and code not in model_text
        assert all(word in model_text.lower() for word in ("motor","memoria","android"))
        db=(root/".sc360-private-chat-sqlcipher"/"memory.sqlite").read_bytes()
        assert db and not db.startswith(b"SQLite format") and code.encode() not in db
        assert not (root/".sc360-private-chat"/"memory.sqlite").exists()
        # WORK must produce a real readable file, not merely a chat response.
        worker=Worker(root/"queue")
        job=worker.submit_document(TITLE,model_text)
        assert worker.run_once(role="06")==job
        result=worker.status(job)
        assert result["status"]=="complete" and result["attempts"]==1
        target=worker.root/result["evidence"]["path"]
        raw=target.read_bytes()
        assert raw==render_document(TITLE,model_text)
        digest=hashlib.sha256(raw).hexdigest()
        assert digest==result["evidence"]["sha256"]
        # Restart the queue owner, then prove completed submission is idempotent.
        reopened=Worker(worker.root)
        assert reopened.submit_document(TITLE,model_text)==job
        assert reopened.run_once(role="06") is None
        assert reopened.status(job)==result and target.read_bytes()==raw
        assert len(list((worker.root/"deliverables"/job).iterdir()))==1
        print("WORK060_RESULT "+json.dumps({"status":"PASS","model":MODEL,"model_digest":verify_catalog(MODEL),"memory_recall":True,"encrypted":True,"job_id":job,"sha256":digest,"bytes":len(raw),"duplicate":False,"document":raw.decode("utf-8")},ensure_ascii=False),flush=True)

if __name__=="__main__":
    main()
