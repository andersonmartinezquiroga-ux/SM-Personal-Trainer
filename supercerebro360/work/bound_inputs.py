"""Plans may select owner-supplied inputs, never invent or replace them."""
import json
import re
from data_report import parse as parse_csv
from research import validate as validate_research
from model_planner import validate
from probe_local import request


def bundle_inputs(csv, query, sources):
    if not isinstance(csv,str) or not isinstance(query,str) or not isinstance(sources,list):
        raise ValueError('invalid input types')
    bundle = {}
    if csv:
        parse_csv(csv)
        bundle['data_report'] = {'tool':'data_report','csv':csv}
    if query or sources:
        validate_research(query,sources)
        bundle['research'] = {'tool':'research','query':query,'sources':sources}
    if not bundle:
        raise ValueError('supply CSV or query and sources')
    return bundle


def bind_plan(raw, bundle):
    if not isinstance(raw,str) or len(raw)>16000:
        raise ValueError('invalid response')
    def unique(pairs):
        obj={}
        for k,v in pairs:
            if k in obj: raise ValueError('duplicate field')
            obj[k]=v
        return obj
    obj=json.loads(raw,object_pairs_hook=unique)
    if not isinstance(obj,dict) or set(obj)!={'steps'} or not isinstance(obj['steps'],list) or not 1<=len(obj['steps'])<=8:
        raise ValueError('invalid plan')
    result=[]; used=set()
    for step in obj['steps']:
        if not isinstance(step,dict) or not isinstance(step.get('tool'),str):
            raise ValueError('invalid step')
        tool=step['tool']
        if tool in ('data_report','research'):
            if set(step)!={'tool'} or tool not in bundle or tool in used:
                raise ValueError('unbound or repeated input reference')
            result.append(bundle[tool]);used.add(tool)
        else:
            validate(json.dumps(step,ensure_ascii=False,sort_keys=True))
            result.append(step)
    if not used:
        raise ValueError('plan did not select any supplied input')
    return result


def local_bound_proposer(model, *, send=request):
    if not isinstance(model,str) or not re.fullmatch(r'qwen[\w.-]*(?::[\w.-]+)?',model,re.I) or 'cloud' in model.lower():
        raise ValueError('local Qwen required')
    def propose(text, available):
        if not available or not set(available)<= {'data_report','research'}:
            raise ValueError('invalid available inputs')
        if model not in {m.get('name') for m in send('/api/tags')['models']}:
            raise RuntimeError('model not installed')
        # Only names of available inputs are sent; actual owner data never enter the prompt.
        allowed=', '.join('{"tool":"'+name+'"}' for name in sorted(available))
        system='Return JSON {"steps":[...]} only. Select 1-8 steps, using at least one available input. Available input tools (no other keys allowed): '+allowed+'. Other allowed tools: {"tool":"calculator","operation":"sum" or "multiply"}, {"tool":"static_page","title":"...","description":"..."}. data_report analyzes the owner supplied CSV; research searches owner supplied texts for the owner supplied query. Never invent data, sources or queries. Unsupported requests: {"steps":[]}. Copy quoted titles and descriptions exactly. Never execute commands.'
        result=send('/api/chat',{'model':model,'stream':False,'format':'json','think':False,'options':{'temperature':0,'num_predict':2048},'messages':[{'role':'system','content':system},{'role':'user','content':text}]})
        if result.get('done') is not True or result.get('done_reason','stop')!='stop':
            raise RuntimeError('incomplete response')
        return result['message']['content']
    return propose
