"""Synthetic-only C09/10/19. In-memory supervised concept embeddings.
Use a temporary Retrieval database. Caller binds authenticated owner and app.
Documents remain inert extractive evidence. No LLM calls, pickles or cloud.
"""
from contextlib import closing
import hashlib
import json
import sqlite3
from retrieval import tokens

import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

MODEL = 'sc360-concepts-tfidf-v1/sklearn-'+sklearn.__version__


def digest(obj):
    blob = json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(blob).hexdigest()


def key(text):
    if not isinstance(text,str) or not 1 <= len(text) <= 500 or not tokens(text):
        raise ValueError('invalid query')
    return tuple(tokens(text))


class Semantic:
    def __init__(self, store, owner, app):
        if not owner or app not in ('ia360','kairos360'):
            raise ValueError('scope')
        self.store, self.scope = store, (owner, app)
        self.rows = self._read()
        self._active = None
        self._history = []

    def _read(self):
        with closing(sqlite3.connect(self.store.path)) as db:
            rows = db.execute('SELECT source,part,body FROM documents WHERE owner=? '
                              'AND app=? ORDER BY source,part LIMIT 2001', self.scope).fetchall()
        if not 1 <= len(rows) <= 2000:
            raise ValueError('empty or too large')
        return rows

    def verify(self, citation):
        # Recompute against current scoped storage, not the cached index.
        row = (citation['source'], citation['part'], citation['text'])
        return row in self._read() and citation['sha256'] == digest((self.scope,row))

    def search(self, query):
        key(query)
        if self.rows != self._read():
            raise RuntimeError('stale corpus')
        if self._active is None:
            hits = self.store.retrieve(*self.scope, query)
        else:
            _, vocab, concepts, docs = self._active
            q = normalize(vocab.transform([query]) @ concepts.T)
            scores = (docs @ q.T).toarray().ravel()
            hits = [dict(source=s,part=p,text=t,score=float(score))
                    for (s,p,t), score in zip(self.rows, scores) if score >= .25]
            hits.sort(key=lambda r: -r['score'])
        for hit in hits[:3]:
            row = (hit['source'],hit['part'],hit['text'])
            hit['sha256'] = digest((self.scope,row))
        return hits[:3]

    def answer(self, query):
        hits = self.search(query)
        return {'abstain':not hits,'untrusted_quotes':hits,'external_verification':False}

    def rollback(self):
        if not self._history:
            raise ValueError('no previous model')
        self._active = self._history.pop()

    def learn(self, train, validation, test, *, consent=False):
        """Fit only on train and indexed chunks. Never fit on held-out queries."""
        if consent is not True:
            raise PermissionError('explicit synthetic training consent required')
        seen = set()
        labels = {s for s,_,_ in self.rows}
        groups = {s:[] for s in sorted(labels)}
        for split in (train,validation,test):
            if not 1 <= len(split) <= 2000:
                raise ValueError('split size')
            for query,label in split:
                k = key(query)
                if k in seen or label not in labels:
                    raise ValueError('split overlap or unknown label')
                seen.add(k)
        for q,s in train:
            groups[s].append(q)
        if not all(groups.values()):
            raise ValueError('untrained label')
        corpus = [t for _,_,t in self.rows]
        # Each dimension represents a source concept learned from labeled examples.
        vocab = TfidfVectorizer(analyzer=tokens, sublinear_tf=True)
        vocab.fit(corpus+[q for q,_ in train])
        concepts = vocab.transform([' '.join(examples+[t for s,_,t in self.rows if s==label])
                                    for label,examples in groups.items()])
        docs = normalize(vocab.transform(corpus) @ concepts.T)
        version = digest([MODEL,self.scope,self.rows,train])
        def recall(split):
            return sum(any(h['source']==s for h in self.search(q)) for q,s in split)/len(split)
        base_val = recall(validation)
        base_test = recall(test)
        old = self._active
        self._active = version,vocab,concepts,docs
        try:
            val = recall(validation)
            if val < max(.85,base_val):
                raise ValueError('validation rejected')
            heldout = recall(test)
            if heldout < max(.85,base_test):
                raise ValueError('test rejected')
        except Exception:
            self._active = old
            raise
        self._history.append(old)
        return dict(model=MODEL,version=version,dataset=digest([train,validation,test]),
                    base=base_test,validation=val,test=heldout,improvement=heldout-base_test)
