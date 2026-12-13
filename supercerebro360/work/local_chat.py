"""Local Qwen chat, stateless by default; optional explicit private lab memory."""
import re
import json
from probe_local import request

class ChatUnavailable(RuntimeError):
    pass


def make_chat(model, *, send=request, memory=None):
    if not isinstance(model,str) or not re.fullmatch(r'qwen[\w.-]*(?::[\w.-]+)?',model,re.I) or 'cloud' in model.lower():
        raise ValueError('local Qwen required')
    if memory is not None:
        from private_chat_memory import PrivateChatMemory
        if not isinstance(memory, PrivateChatMemory):
            raise TypeError('invalid local chat memory')
    def chat(text, *, conversation=None, use_memory=False, retain=False):
        if not isinstance(text,str) or not 1<=len(text.strip())<=3000 or len(text)>3000:
            raise ValueError('invalid question')
        if type(use_memory) is not bool or type(retain) is not bool:
            raise ValueError('explicit Boolean memory choices required')
        if use_memory or retain:
            if memory is None:
                raise ValueError('explicit local memory configuration required')
            memory.validate_thread(conversation)
        context = memory.bounded_context(conversation) if use_memory else []

        # Fail closed: the chosen local model must be present before inference.
        try:
            catalog = send('/api/tags')
        except OSError:
            raise ChatUnavailable('runtime_unavailable') from None
        models = catalog.get('models') if isinstance(catalog,dict) else None
        if not isinstance(models,list) or not all(
                isinstance(item,dict) and isinstance(item.get('name'),str)
                for item in models):
            raise ChatUnavailable('invalid_catalog')
        if model not in {item['name'] for item in models}:
            raise ChatUnavailable('model_not_installed')

        # The exact model is sent on every request; any server-side substitution is rejected.
        try:
            result=send('/api/chat',{'model':model,'stream':False,'think':False,
                'format':{'type':'object','properties':{'answer':{'type':'string'}},'required':['answer'],'additionalProperties':False},
                'options':{'temperature':0,'num_predict':768,'num_ctx':4096},
                'messages':[{'role':'system','content':'Devuelve un objeto JSON con un único campo answer que contiene tu respuesta textual. Responde en español salvo que el usuario solicite otro idioma. Eres una IA local sin acceso a herramientas ni internet en este chat. Sigue las instrucciones de formato del usuario. No afirmes haber ejecutado acciones externas. Si no sabes algo, dilo.'},*context,{'role':'user','content':text.strip()}]})
        except OSError:
            raise ChatUnavailable('runtime_unavailable') from None
        if not isinstance(result,dict) or result.get('model') != model:
            raise ChatUnavailable('model_mismatch')
        if result.get('done') is not True or result.get('done_reason')!='stop':
            raise ChatUnavailable('incomplete_response')
        raw=result.get('message',{}).get('content')
        if not isinstance(raw,str) or not raw.strip():raise ChatUnavailable('empty_response')
        try:
            def unique(pairs):
                obj={}
                for k,v in pairs:
                    if k in obj:raise ValueError('duplicate field')
                    obj[k]=v
                return obj
            value=json.loads(raw,object_pairs_hook=unique)
            if not isinstance(value,dict) or set(value)!={'answer'} or not isinstance(value['answer'],str):raise ValueError('bad answer')
            raw=value['answer']
        except (ValueError,TypeError):raise ChatUnavailable('invalid_format') from None
        answer=re.sub(r'<think>[\s\S]*?</think>','',raw,flags=re.I).strip()
        if not answer or len(answer)>12000 or re.search(r'</?think>',answer,re.I):
            raise ChatUnavailable('invalid_response')
        if retain:
            memory.remember(conversation,text.strip(),answer,consent=True)
        return {'answer':answer,'model':model,'scope':'local_chat_no_tools'}
    return chat
