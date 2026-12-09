"""Read-only chat with the configured local Qwen; no tool dispatch or persistent history."""
import re
from probe_local import request

def make_chat(model, *, send=request):
    if not isinstance(model,str) or not re.fullmatch(r'qwen[\w.-]*(?::[\w.-]+)?',model,re.I) or 'cloud' in model.lower():
        raise ValueError('local Qwen required')
    def chat(text):
        if not isinstance(text,str) or not 1<=len(text.strip())<=3000 or len(text)>3000:
            raise ValueError('invalid question')
        if model not in {m.get('name') for m in send('/api/tags')['models']}:
            raise RuntimeError('model not installed')
        result=send('/api/chat',{'model':model,'stream':False,'think':False,
            'options':{'temperature':0,'num_predict':768,'num_ctx':4096},
            'messages':[{'role':'system','content':'Responde en español salvo que el usuario solicite otro idioma. Eres una IA local sin acceso a herramientas ni internet en este chat. Sigue las instrucciones de formato del usuario. No afirmes haber ejecutado acciones externas. Si no sabes algo, dilo.'},{'role':'user','content':text.strip()}]})
        if result.get('done') is not True or result.get('done_reason')!='stop':
            raise RuntimeError('incomplete response')
        raw=result['message']['content']
        if not isinstance(raw,str):raise RuntimeError('invalid response')
        answer=re.sub(r'<think>[\s\S]*?</think>','',raw,flags=re.I).strip()
        if not answer or len(answer)>12000 or re.search(r'</?think>',answer,re.I):
            raise RuntimeError('invalid response')
        return {'answer':answer,'model':model,'scope':'local_chat_no_tools'}
    return chat
