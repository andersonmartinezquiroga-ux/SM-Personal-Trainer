"""Experimental supervised Spanish request classifier, never grants tool permissions."""
import collections
import hashlib
import json
import math
import re
import unicodedata

VERSION="sjm-learning-067-v1"
LABELS=("calculator","research","static_page")

def tokens(text):
    if type(text) is not str or not 1<=len(text)<=1000:
        raise ValueError("invalid text")
    normalized=unicodedata.normalize("NFKD",text.lower()).encode("ascii","ignore").decode()
    return re.findall(r"[a-z]+",normalized)

def train(rows):
    if not 3<=len(rows)<=1000: raise ValueError("dataset size")
    counts={c:collections.Counter() for c in LABELS}
    examples=collections.Counter()
    seen=set()
    for text,label in rows:
        words=tokens(text)
        key=tuple(words)
        if not words or key in seen or label not in LABELS:
            raise ValueError("invalid or duplicate example")
        seen.add(key)
        examples[label]+=1
        counts[label].update(words)
    if set(examples)!=set(LABELS): raise ValueError("class missing")
    vocab=sorted(set().union(*counts.values()))
    return {"version":VERSION,"counts":{k:dict(v) for k,v in counts.items()},
            "examples":dict(examples),"vocab":vocab}

def predict(model,text):
    words=tokens(text)
    if model is None: return {"label":None,"reason":"disabled","advisory_only":True}
    known=[w for w in words if w in model["vocab"]]
    if not known: return {"label":None,"reason":"unknown","advisory_only":True}
    scores={}
    for label in LABELS:
        counter=model["counts"][label]
        denom=sum(counter.values())+len(model["vocab"])
        scores[label]=math.log(model["examples"][label]/sum(model["examples"].values()))+sum(math.log((counter.get(w,0)+1)/denom) for w in known)
    ordered=sorted(scores,key=scores.get,reverse=True)
    if scores[ordered[0]]-scores[ordered[1]]<0.25:
        return {"label":None,"reason":"ambiguous","advisory_only":True}
    return {"label":ordered[0],"reason":"suggestion","advisory_only":True}

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()

class AdvisoryRouter:
    def __init__(self): self._model=None
    def activate(self,model,expected_hash,*,approved):
        if approved is not True or digest(model)!=expected_hash:
            raise PermissionError("approval and integrity required")
        if model.get("version")!=VERSION: raise ValueError("model version")
        self._model=json.loads(json.dumps(model))
    def rollback(self): self._model=None
    def suggest(self,text): return predict(self._model,text)
