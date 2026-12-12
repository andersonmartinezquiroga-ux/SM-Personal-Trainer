"""Plans may select owner-supplied inputs, never invent or replace them."""
import json
import re
from data_report import parse as parse_csv
from research import validate as validate_research
from model_planner import validate
from workspace_diagnostic import validate_id
from probe_local import request


def bundle_inputs(csv, query, sources, diagnostic_check_id=None):
    if not isinstance(csv,str) or not isinstance(query,str) or not isinstance(sources,list):
        raise ValueError('invalid input types')
    bundle = {}
    if csv:
        parse_csv(csv)
        bundle['data_report'] = {'tool':'data_report','csv':csv}
    if query or sources:
        validate_research(query,sources)
        bundle['research'] = {'tool':'research','query':query,'sources':sources}
    if diagnostic_check_id is not None:
        validate_id(diagnostic_check_id)
        bundle['workspace_diagnostic'] = {'tool':'workspace_diagnostic','check_id':diagnostic_check_id}
    if not bundle:
        raise ValueError('supply CSV or query and sources')
    return bundle


def explicit_stage_count(text):
    words={'un':1,'una':1,'uno':1,'dos':2,'tres':3,'cuatro':4,'cinco':5,'seis':6,'siete':7,'ocho':8}
    matches=re.findall(r'\b(?:exactamente\s+)?(una|un|uno|dos|tres|cuatro|cinco|seis|siete|ocho|[1-8])\s+(?:sola\s+)?etapas?\b',text.casefold())
    counts={words[x] if x in words else int(x) for x in matches}
    return next(iter(counts)) if len(counts)==1 else None


def bind_plan(raw, bundle, count=None):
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
    if count is not None and len(obj['steps'])!=count:
        raise ValueError('explicit stage count mismatch')
    result=[]; used=set()
    for step in obj['steps']:
        if not isinstance(step,dict) or not isinstance(step.get('tool'),str):
            raise ValueError('invalid step')
        tool=step['tool']
        if tool in ('data_report','research','workspace_diagnostic'):
            if set(step)!={'tool'} or tool not in bundle or tool in used:
                raise ValueError('unbound or repeated input reference')
            result.append(bundle[tool]);used.add(tool)
        else:
            validate(json.dumps(step,ensure_ascii=False,sort_keys=True))
            result.append(step)
    if not used:
        raise ValueError('plan did not select any supplied input')
    return result


def requested_literals(text):
    """Conservative check of explicitly quoted Spanish title/description values."""
    fields = {'title':r'\btitulad[oa]\s+"([^"\r\n]+)"',
              'description':r'\bdescripci[oó]n\s+"([^"\r\n]+)"'}
    return [(key,value) for key,pattern in fields.items()
            for value in re.findall(pattern,text,re.I)]


def local_bound_proposer(model, *, send=request):
    if not isinstance(model,str) or not re.fullmatch(r'qwen[\w.-]*(?::[\w.-]+)?',model,re.I) or 'cloud' in model.lower():
        raise ValueError('local Qwen required')
    def propose(text, available):
        if not available or not set(available)<= {'data_report','research','workspace_diagnostic'}:
            raise ValueError('invalid available inputs')
        if model not in {m.get('name') for m in send('/api/tags')['models']}:
            raise RuntimeError('model not installed')
        # Only names of available inputs are sent; actual owner data never enter the prompt.
        def spec(tool,extra=None):
            props={'tool':{'type':'string','enum':[tool]},**(extra or {})}
            return {'type':'object','properties':props,'required':list(props),'additionalProperties':False}
        literals=requested_literals(text)
        page_fields={key:{'type':'string'} for key in ('title','description')}
        for key in page_fields:
            exact={value for field,value in literals if field==key}
            if len(exact)==1:
                page_fields[key]['enum']=[next(iter(exact))]
        choices=[spec(name) for name in sorted(available)]
        choices += [spec('calculator',{'operation':{'type':'string','enum':['sum','multiply']}}),spec('static_page',page_fields)]
        schema={'type':'object','properties':{'steps':{'type':'array','items':{'anyOf':choices},'maxItems':8}},'required':['steps'],'additionalProperties':False}
        count=explicit_stage_count(text)
        if count is not None:
            schema['properties']['steps'].update(minItems=count,maxItems=count)
        allowed=', '.join('{"tool":"'+name+'"}' for name in sorted(available))
        system='Return a JSON object with key steps. Choose exact tools for the requested task. Input tools: '+allowed+'. data_report means analyze supplied CSV; research means search only operator-supplied source text; workspace_diagnostic means perform a read-only diagnostic of this isolated WORK workspace. For these input tools, the ONLY field is tool. The server binds the supplied inputs. Other tools: calculator with operation sum or multiply; static_page with title and description. Unsupported tasks: {"steps":[]}. Copy quoted text exactly. Do not invent inputs or diagnostic IDs.'
        if count is not None:
            system+=f' Return exactly {count} steps. No additional steps.'
        formats=[schema,'json']
        for attempt,fmt in enumerate(formats):
            retry=' Previous output did not satisfy the plan schema. Return JSON only; check the exact stage count, order, allowed tools, and quoted text.' if attempt else ''
            result=send('/api/chat',{'model':model,'stream':False,'format':fmt,'think':False,'options':{'temperature':0,'num_predict':2048},'messages':[{'role':'system','content':system+retry},{'role':'user','content':text}]})
            if result.get('done') is not True or result.get('done_reason','stop')!='stop':
                raise RuntimeError('incomplete response')
            raw=result['message']['content']
            try:
                bound=bind_plan(raw,{name:{'tool':name} for name in available},count)
                if not all(any(step.get('tool')=='static_page' and step.get(key)==value
                               for step in bound) for key,value in literals):
                    raise ValueError('quoted text mismatch')
                return raw
            except (ValueError,TypeError):
                pass
        return '{"steps":[]}'
    return propose
