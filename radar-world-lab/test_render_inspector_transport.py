from render_inspector_transport import make_inspector_transport, _NoRedirect

class Response:
    status=200
    headers={"Content-Type":"application/json"}
    def __enter__(self):return self
    def __exit__(self,*args):return False
    def read(self,n):return b'{"submitted":false,"inspection_kind":"public"}'

def test():
    calls=[]
    def opener(req,timeout):
        calls.append((req.full_url,req.get_method(),timeout,req.get_header("Authorization")))
        return Response()
    client=make_inspector_transport("https://sjm-playwright-executor.onrender.com","synthetic-token",opener=opener)
    result=client("/jobs/inspect",{"url":"https://example.org/job"})
    assert result["submitted"] is False
    assert calls[0][0]=="https://sjm-playwright-executor.onrender.com/jobs/inspect"
    assert calls[0][1]=="POST" and calls[0][2]==15
    assert calls[0][3]=="Bearer synthetic-token"
    for route in ("/jobs/prepare","/jobs/submit-ypai-role"):
        try:client(route,{"url":"https://example.org/job"})
        except ValueError:pass
        else:raise AssertionError("unsafe route accepted")
    try:make_inspector_transport("http://example.org","token")
    except ValueError:pass
    else:raise AssertionError("non HTTPS accepted")
    assert _NoRedirect().redirect_request(None,None,302,"redirect",{},"https://evil.example/") is None
    return "Render inspector transport: PASS"

if __name__=="__main__":print(test())
