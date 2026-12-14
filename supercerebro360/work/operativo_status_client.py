"""Independent lab client for the existing read-only WORK JSON-RPC endpoint.
Not a full MCP SDK or a production authorization mechanism. Loopback only.
"""
import http.client
import json
import re

class WorkStatusClient:
    def __init__(self, port, token):
        if type(port) is not int or not 1<=port<=65535:
            raise ValueError("invalid port")
        if not isinstance(token,str) or not re.fullmatch(r"[A-Za-z0-9_-]{40,128}",token):
            raise ValueError("invalid token")
        self._port=port
        self._token=token
        self._seq=0
        self._ready=False

    def _call(self, method, params=None, notification=False):
        self._seq+=1
        msg={"jsonrpc":"2.0","method":method}
        if params is not None: msg["params"]=params
        if not notification: msg["id"]=self._seq
        conn=http.client.HTTPConnection("127.0.0.1",self._port,timeout=4)
        try:
            conn.request("POST","/api/v1/mcp",json.dumps(msg).encode(),
                         {"Authorization":"Bearer "+self._token,"Content-Type":"application/json"})
            res=conn.getresponse()
            raw=res.read(16385)
            if notification:
                if res.status!=202 or raw: raise RuntimeError("notification rejected")
                return
            if res.status!=200 or len(raw)>16384: raise RuntimeError("request rejected")
            value=json.loads(raw)
            if not isinstance(value,dict) or value.get("jsonrpc")!="2.0" or value.get("id")!=msg["id"] or set(value)!={"jsonrpc","id","result"}:
                raise RuntimeError("invalid response")
            return value["result"]
        finally:
            conn.close()

    def connect(self):
        info=self._call("initialize",{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"sjm-operativo-lab","version":"1"}})
        if info.get("protocolVersion")!="2025-03-26" or "tools" not in info.get("capabilities",{}):
            raise RuntimeError("unsupported contract")
        self._call("notifications/initialized",notification=True)
        tools=self._call("tools/list").get("tools")
        if not isinstance(tools,list) or len(tools)!=1 or tools[0].get("name")!="work_status":
            raise RuntimeError("unexpected tool catalogue")
        schema=tools[0].get("inputSchema")
        if schema!={"type":"object","additionalProperties":False,"required":["job"],"properties":{"job":{"type":"string","pattern":"^[a-f0-9]{64}$"}}}:
            raise RuntimeError("unexpected tool schema")
        self._ready=True

    def status(self,job):
        if not self._ready: raise RuntimeError("connect first")
        if not isinstance(job,str) or not re.fullmatch(r"[a-f0-9]{64}",job): raise ValueError("invalid job")
        result=self._call("tools/call",{"name":"work_status","arguments":{"job":job}})
        content=result.get("content")
        if not isinstance(content,list) or len(content)!=1 or set(content[0])!={"type","text"} or content[0]["type"]!="text" or content[0]["text"] not in {"unknown","queued","running","complete","paused","cancelled","failed"}:
            raise RuntimeError("unexpected status response")
        return content[0]["text"]
