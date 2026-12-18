"""Offline bridge tests; no network and no database changes."""
from render_neon_bridge import run_one, inspect_exact_public_url
class Cursor:
    def __init__(self,db):self.db=db
    def __enter__(self):return self
    def __exit__(self,*a):return False
    def execute(self,sql,args):self.db.calls.append((sql,args))
    def fetchone(self):return self.db.rows.pop(0)
class DB:
    def __init__(self,rows):self.rows=list(rows);self.calls=[]
    def cursor(self):return Cursor(self)
    def commit(self):pass

def test():
    db=DB([("id","owner","intent","radar",False,"running",9),(True,)])
    called=[]
    result=run_one(db,"owner","worker",lambda *a:called.append(a))
    assert result["persisted"] and not result["external_call"] and not called
    assert result["submitted"] is False and result["receipt"] is None
    assert db.calls[1][1][3]==9
    result=inspect_exact_public_url(lambda path,data:{"submitted":False,"route":path},
                                    "https://example.org/job", {"https://example.org/job"})
    assert result["inspection"]["route"]=="/jobs/inspect"
    for url in ("http://example.org","https://localhost/","https://host.internal/","https://127.0.0.1/","https://[::1]/","https://192.0.2.1/","https://example.org:8443/job","https://example.org/job#fragment","https://foo.localhost/job"):
        try:inspect_exact_public_url(lambda *a:None,url, {"https://example.org/job"})
        except ValueError:pass
        else:raise AssertionError("unsafe URL allowed")
    try:inspect_exact_public_url(lambda *a:None,"https://example.org/other",{"https://example.org/job"})
    except ValueError:pass
    else:raise AssertionError("unreviewed URL allowed")
    attempted=[]
    try:inspect_exact_public_url(lambda *a:attempted.append(a),"https://example.org/other",{"https://example.org/job"})
    except ValueError:pass
    else:raise AssertionError("unreviewed URL allowed")
    assert not attempted, "unreviewed URL reached transport"
    return "Render bridge: PASS"

if __name__=="__main__":print(test())
