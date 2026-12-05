"""Local, explicit sign-in for the owner's existing Supabase account."""
import json
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from pc_config import BASE_URL, PUBLISHABLE_KEY

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def sign_in(email, password, opener=None):
    if not isinstance(email,str) or not 3<=len(email)<=254 or "@" not in email or any(c.isspace() for c in email):
        raise ValueError("invalid_email")
    if not isinstance(password,str) or not 1<=len(password)<=1024:
        raise ValueError("invalid_password")
    req=Request(BASE_URL+"/auth/v1/token?grant_type=password",
                data=json.dumps({"email":email,"password":password}).encode("utf-8"),
                headers={"apikey":PUBLISHABLE_KEY,"Content-Type":"application/json"},
                method="POST")
    client=opener or build_opener(ProxyHandler({}),NoRedirect())
    with client.open(req,timeout=20) as response:
        if response.status!=200:
            raise ValueError("sign_in_rejected")
        raw=response.read(65537)
    if len(raw)>65536:
        raise ValueError("invalid_session")
    payload=json.loads(raw)
    token=payload.get("access_token") if isinstance(payload,dict) else None
    if not isinstance(token,str) or not 20<=len(token)<=8192 or token.count(".")!=2 or any(c.isspace() for c in token):
        raise ValueError("invalid_session")
    return token
