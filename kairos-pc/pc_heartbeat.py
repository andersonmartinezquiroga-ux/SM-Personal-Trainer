"""KAIRÓS PC: opt-in, one-shot heartbeat. No remote execution or credential persistence."""
import argparse
from datetime import datetime
import getpass
import json
import os
from pathlib import Path
import sys
import uuid
from urllib.request import Request, build_opener, HTTPRedirectHandler

URL = "https://dfqjwlsgqetyxdrsuviy.supabase.co/functions/v1/sjm_device6_pc_heartbeat"

AUTH_URL = "https://dfqjwlsgqetyxdrsuviy.supabase.co/auth/v1/token?grant_type=password"
PUBLISHABLE_KEY = "sb_publishable_P2OnnQQ1JBHfDRRKut-trg_V-2isCjX"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def heartbeat(device_id, token, enroll, opener=None):
    parsed = uuid.UUID(device_id)
    if parsed.version != 4 or str(parsed) != device_id:
        raise ValueError("invalid_device_id")
    if not token or len(token)>8192 or any(c.isspace() for c in token):
        raise ValueError("invalid_credential")
    if type(enroll) is not bool:
        raise ValueError("invalid_consent")
    req = Request(URL, data=json.dumps({"device_id":device_id,"enroll":enroll}).encode(),
                  headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"},
                  method="POST")
    client = opener or build_opener(NoRedirect())
    with client.open(req,timeout=15) as response:
        if response.status != 200:
            raise ValueError("heartbeat_rejected")
        payload = json.loads(response.read(4096))
    if not isinstance(payload, dict):
        raise ValueError("invalid_receipt")
    if (payload.get("ok") is not True or payload.get("device_id")!=device_id
        or payload.get("scope")!="heartbeat_only" or payload.get("remote_execution") is not False
        or payload.get("hardware_verified") is not False or not isinstance(payload.get("last_seen_at"),str)):
        raise ValueError("invalid_receipt")
    try:
        timestamp=datetime.fromisoformat(payload["last_seen_at"].replace("Z","+00:00"))
        if timestamp.tzinfo is None:
            raise ValueError("timezone_required")
    except ValueError as exc:
        raise ValueError("invalid_receipt") from exc
    return {"connected":True,"device_id":device_id,"last_seen_at":payload["last_seen_at"],
            "scope":"heartbeat_only","hardware_verified":False,"remote_execution":False}

def sign_in(email, password, opener=None):
    """Obtain a short-lived owner session in memory; no storage or logging."""
    if not isinstance(email, str) or "@" not in email or len(email)>320:
        raise ValueError("invalid_email")
    if not isinstance(password, str) or not password or len(password)>4096:
        raise ValueError("invalid_password")
    req = Request(AUTH_URL, data=json.dumps({"email":email.strip(),"password":password}).encode(),
                  headers={"apikey":PUBLISHABLE_KEY,"Content-Type":"application/json"}, method="POST")
    client = opener or build_opener(NoRedirect())
    with client.open(req,timeout=15) as response:
        if response.status != 200:
            raise ValueError("login_rejected")
        raw = response.read(32769)
        if len(raw)>32768:
            raise ValueError("invalid_session")
        payload = json.loads(raw)
    if not isinstance(payload,dict):
        raise ValueError("invalid_session")
    token = payload.get("access_token")
    if (not isinstance(token,str) or not token or len(token)>8192
        or any(c.isspace() for c in token)
        or str(payload.get("token_type","")).lower()!="bearer"):
        raise ValueError("invalid_session")
    return token

def local_device_id(directory, enroll):
    """Persist only the random device identifier, never session credentials."""
    if type(enroll) is not bool:
        raise ValueError("invalid_consent")
    path = Path(directory) / "device-id.txt"
    if enroll:
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("x", encoding="ascii") as handle:
                handle.write(str(uuid.uuid4()))
        except FileExistsError:
            pass
    with path.open("r", encoding="ascii") as handle:
        value = handle.read(37)
    parsed = uuid.UUID(value)
    if parsed.version != 4 or str(parsed) != value:
        raise ValueError("invalid_local_device_id")
    return value

def main():
    parser=argparse.ArgumentParser(description="KAIRÓS PC: conexión inicial, sin control remoto")
    parser.add_argument("--device-id", help="Optional existing device UUID")
    parser.add_argument("--enroll",action="store_true")
    parser.add_argument("--consent",action="store_true")
    args=parser.parse_args()
    if sys.platform!="win32" or not args.consent:
        print("Conexión no iniciada: requiere Windows y autorización local expresa.")
        return 2
    try:
        device_id=args.device_id
        if device_id is None:
            local_dir=os.environ.get("LOCALAPPDATA")
            if not local_dir:
                raise ValueError("local_appdata_required")
            device_id=local_device_id(Path(local_dir) / "SJM" / "KairosPC", args.enroll)
        email=input("Correo del propietario: ").strip()
        password=getpass.getpass("Contraseña (solo en este PC): ")
        try:
            token=sign_in(email,password)
        finally:
            del password
        print(json.dumps(heartbeat(device_id,token,args.enroll),ensure_ascii=False))
        return 0
    except Exception:
        print("Conexión no confirmada. No se guardaron credenciales.")
        return 1

if __name__=="__main__":
    raise SystemExit(main())
