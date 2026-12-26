"""Kairós synthetic public reasoning handoff, local Qwen only; no private input or external submissions."""
import json, os, http.client, urllib.request, urllib.parse, urllib.error
MODEL="qwen3.5:9b-q4_K_M"
DIGEST="56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90"
ID="df8e6290-61ba-4d58-8e88-19ed7a81b47a"
TASK="kairos_public_reasoning_proof_v2"
ENDPOINT="https://br-long-poetry-aw1aojd0-radarreceiptbridge.compute.c-12.us-east-1.aws.neon.tech/qwen-proof"
PROMPT="""Organiza un trabajo ficticio: A tarda 8 minutos, B tarda 5 y depende de A; C tarda 7 y depende de B; D tarda 4 y no tiene dependencias, se puede ejecutar en paralelo. Hay dos trabajadores desde las 09:00. No existe autorización de envío. Devuelve JSON con order (lista de IDs en la cadena de dependencias principal), critical_minutes (entero, duración total mínima), independent (ID independiente), ready_for_submission (booleano). No ejecutes nada externo. Usa los datos y dependencias tal como aparecen; calcula la duración mínima con dos trabajadores y devuelve únicamente los campos pedidos. No incluyas D en la cadena principal si es independiente."""
SCHEMA={"type":"object","properties":{"order":{"type":"array","items":{"type":"string"},"minItems":3,"maxItems":3},"critical_minutes":{"type":"integer"},"independent":{"type":"string"},"ready_for_submission":{"type":"boolean"}},"required":["order","critical_minutes","independent","ready_for_submission"],"additionalProperties":False}
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs): raise RuntimeError("redirect_rejected")
opener=urllib.request.build_opener(NoRedirect())
def oidc():
 raw=os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"];u=urllib.parse.urlsplit(raw)
 if u.scheme!="https" or not u.hostname: raise RuntimeError("invalid_oidc_origin")
 url=raw+"&audience=sjm-kairos-qwen-proof-v1"
 req=urllib.request.Request(url,headers={"Authorization":"Bearer "+os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]})
 with opener.open(req,timeout=20) as r:
  token=json.loads(r.read(16384))["value"]
  if not isinstance(token,str) or len(token)>8500: raise RuntimeError("oidc_invalid")
  return token
def proof(token,payload,status):
 req=urllib.request.Request(ENDPOINT,method="POST",data=json.dumps(payload).encode(),headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
 try:
  with opener.open(req,timeout=20) as r:
   if r.status!=status: raise RuntimeError("proof_status_unexpected")
   data=json.loads(r.read(8192))
 except urllib.error.HTTPError as ex: raise RuntimeError("proof_http_"+str(ex.code)) from None
 if data.get("ok") is not True or data.get("id")!=ID: raise RuntimeError("proof_unverified")
 return data
def rpc(path,payload=None):
 c=http.client.HTTPConnection("127.0.0.1",11434,timeout=210)
 try:
  c.request("GET" if payload is None else "POST",path,body=None if payload is None else json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
  r=c.getresponse()
  if r.status!=200: raise RuntimeError("model_http_"+str(r.status))
  data=r.read(65537)
  if len(data)>65536: raise RuntimeError("model_response_oversized")
  return json.loads(data)
 finally: c.close()
def generate_result():
 # The 9B CPU runner exhausted its 210s HTTP deadline with think=True
 # and 768 generated tokens. The task needs four tiny JSON fields, not an
 # exposed thought trace. Bound generation; keep exact model/digest policy.
 response=rpc("/api/generate",{"model":MODEL,"prompt":PROMPT,"stream":False,"think":False,"format":SCHEMA,"options":{"temperature":0,"num_predict":128,"num_ctx":2048}})
 if response.get("model")!=MODEL or response.get("done") is not True or type(response.get("eval_count")) is not int or not 0<response["eval_count"]<=128:
  raise RuntimeError("model_execution_unverified")
 result=json.loads(response["response"])
 if (not isinstance(result,dict) or set(result)!=set(SCHEMA["required"])
     or type(result["critical_minutes"]) is not int
     or type(result["ready_for_submission"]) is not bool
     or result!={"order":["A","B","C"],"critical_minutes":20,"independent":"D","ready_for_submission":False}):
  raise RuntimeError("reasoning_result_invalid")
 return result,response["eval_count"]

def main():
 entries=[m for m in rpc("/api/tags").get("models",[]) if m.get("name")==MODEL]
 if len(entries)!=1 or entries[0].get("digest")!=DIGEST: raise RuntimeError("exact_model_digest_required")
 token=oidc(); claimed=proof(token,{"action":"claim"},201)
 if claimed.get("task")!=TASK: raise RuntimeError("wrong_claim")
 result,eval_count=generate_result()
 done=proof(token,{"action":"finish","id":ID,"model":MODEL,"digest":DIGEST,"eval_count":eval_count,"result":result},200)
 if done.get("externalActions")!=0 or done.get("reused") is not False or len(done.get("receipt_hash",""))!=64: raise RuntimeError("receipt_unverified")
 print("KAIROS_QWEN_NATIVE",json.dumps({"verified":True,"scope":"public_synthetic","model":MODEL,"receipt_hash":done["receipt_hash"],"model_calls":1,"externalActions":0}))
if __name__=="__main__": main()
