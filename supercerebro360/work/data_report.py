"""Bounded local CSV analysis of operator-supplied data; never evaluate formulas."""
import csv
import hashlib
import io
import json
import re
from decimal import Decimal, localcontext
from pathlib import Path


def parse(text):
    if not isinstance(text,str) or not 1 <= len(text.encode('utf-8')) <= 100000:
        raise ValueError('invalid CSV size')
    try:
        rows=list(csv.reader(io.StringIO(text,newline=''),strict=True))
    except csv.Error as exc:
        raise ValueError('invalid CSV syntax') from exc
    if not rows or not 1 <= len(rows[0]) <= 30 or len(rows)>2001:
        raise ValueError('invalid CSV dimensions')
    headers=[s.strip() for s in rows[0]]
    if any(not s or len(s)>100 for s in headers) or len(set(headers))!=len(headers):
        raise ValueError('invalid headers')
    if any(len(row)!=len(headers) or any(len(cell)>1000 for cell in row) for row in rows[1:]):
        raise ValueError('inconsistent rows')
    return headers,rows[1:]


def build_report(folder,text):
    headers,rows=parse(text)
    columns=[]
    with localcontext() as ctx:
        ctx.prec=50
        for i,name in enumerate(headers):
            cells=[row[i].strip() for row in rows]
            numeric=[Decimal(v) for v in cells if re.fullmatch(r'[+-]?[0-9]{1,18}(?:\.[0-9]{1,12})?',v)]
            missing=cells.count('')
            other=len(cells)-missing-len(numeric)
            col={'name':name,'missing':missing,'numeric':len(numeric),'other':other}
            if numeric and not other:
                total=sum(numeric,Decimal(0))
                col.update({'sum':str(total),'min':str(min(numeric)),'max':str(max(numeric)),'mean':str(total/len(numeric))})
            columns.append(col)
    report={'rows':len(rows),'columns':columns,'source_sha256':hashlib.sha256(text.encode()).hexdigest(),'method':'local_csv_decimal','external_verification':False}
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    target=folder/'data_report.json';raw=json.dumps(report,ensure_ascii=False,indent=2).encode()
    target.write_bytes(raw)
    if target.read_bytes()!=raw:raise RuntimeError('report integrity failure')
    return {'path':str(target),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'checks':['csv_shape','decimal_summary','readback'],'worker':'work01','engine':'deterministic_csv'}
