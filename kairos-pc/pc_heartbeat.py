"""KAIRÓS PC: opt-in, one-shot heartbeat. No remote execution or credential persistence."""
import argparse
from datetime import datetime
import getpass
import json
import sys
import uuid
from urllib.request import Request, build_opener, HTTPRedirectHandler

URL = "https://dfqjwlsgqetyxdrsuviy.supabase.co/functions/v1/sjm_device6_pc_heartbeat"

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

def main():
    parser=argparse.ArgumentParser(description="KAIRÓS PC: conexión inicial, sin control remoto")
    parser.add_argument("--device-id",required=True)
    parser.add_argument("--enroll",action="store_true")
    parser.add_argument("--consent",action="store_true")
    args=parser.parse_args()
    if sys.platform!="win32" or not args.consent:
        print("Conexión no iniciada: requiere Windows y autorización local expresa.")
        return 2
    try:
        # Future local sign-in UI provides a short-lived owner session; never ask for this in chat.
        token=getpass.getpass("Sesión temporal del propietario (solo local): ")
        print(json.dumps(heartbeat(args.device_id,token,args.enroll),ensure_ascii=False))
        return 0
    except Exception:
        print("Conexión no confirmada. No se guardaron credenciales.")
        return 1

if __name__=="__main__":
    raise SystemExit(main())
