"""Authenticated, bounded HTTP client for EXISTING Render inspector endpoint.

Only exact /jobs/inspect route, exact HTTPS service base, reviewed public URL.
No submission routes. Secret passed by caller; never logged or persisted.
"""
import json
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import urlsplit

class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def make_inspector_transport(service_url, inspector_token, timeout=15, opener=None):
    parsed=urlsplit(service_url)
    if parsed.scheme!="https" or not parsed.hostname or parsed.path not in ("","/") or parsed.query or parsed.fragment:
        raise ValueError("invalid_render_service_url")
    if not inspector_token or not isinstance(inspector_token,str):
        raise ValueError("missing_existing_inspector_token")
    if not 1 <= timeout <= 30:
        raise ValueError("timeout_out_of_bounds")
    if opener is None:
        opener = build_opener(_NoRedirect).open
    def transport(route, payload):
        if route!="/jobs/inspect" or set(payload)!={"url"}:
            raise ValueError("inspection_only")
        body=json.dumps(payload,separators=(",",":")).encode()
        req=Request(service_url.rstrip("/") + route,data=body,method="POST",headers={
            "Authorization":"Bearer "+inspector_token,
            "Content-Type":"application/json",
            "Accept":"application/json"})
        with opener(req,timeout=timeout) as response:
            if response.status!=200:
                raise ValueError("inspector_not_successful")
            if "application/json" not in response.headers.get("Content-Type",""):
                raise ValueError("invalid_inspector_content_type")
            raw=response.read(65537)
            if len(raw)>65536:
                raise ValueError("inspector_response_too_large")
            result=json.loads(raw)
            if not isinstance(result,dict) or result.get("submitted") is True:
                raise ValueError("invalid_inspector_response")
            return result
    return transport
