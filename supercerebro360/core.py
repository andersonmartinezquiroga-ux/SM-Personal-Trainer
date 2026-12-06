"""SJM 360 isolated prototype. No external requests unless adapters are provided."""
from dataclasses import dataclass
from typing import Callable
import re, unicodedata

ROLES = {
 'director': ('planificar','plan','coordinar','estrategia','prioridad'),
 'investigador': ('investiga','investigar','ciencia','fuentes','buscar','estudio'),
 'ingeniero': ('programa','programar','codigo','python','software','aplicacion','error'),
 'empresarial': ('empresa','negocio','administracion','emprendimiento'),
 'financiero': ('presupuesto','contabilidad','costos','finanzas','ingresos'),
 'creativo': ('imagen','video','animacion','diseno','creativo','audio'),
 'comercial': ('marketing','ventas','clientes','publicidad'),
 'operativo': ('automatiza','automatizar','ejecutar','seguimiento','dispositivo'),
 'comunicador': ('traduce','traducir','traduccion','idioma','voz','conversacion'),
 'auditor': ('audita','auditar','seguridad','verifica','privacidad','calidad'),
}

def normalize(s):
    return ''.join(c for c in unicodedata.normalize('NFD',s.lower()) if not unicodedata.combining(c))

def route(prompt):
    tokens=set(re.findall(r'\w+',normalize(prompt)))
    scores={r:len(tokens.intersection(words)) for r,words in ROLES.items()}
    ranked=sorted(scores,key=scores.get,reverse=True)
    return tuple(r for r in ranked if scores[r])[:3] or ('comunicador',)

@dataclass(frozen=True)
class Adapter:
    name: str
    invoke: Callable[[str,str],str]
    verified_free: bool = False
    external: bool = True

class Core:
    def __init__(self, adapters, max_calls=2):
        self.adapters=tuple(adapters)
        self.max_calls=max_calls
        self.daily_budget=0 # monetary cost ceiling; no paid adapters permitted
    def answer(self, prompt, app, *, allow_external=False, private=True):
        if app not in ('ia360','kairos360'): raise ValueError('Aplicación no reconocida')
        if not isinstance(prompt,str) or not prompt.strip(): raise ValueError('Solicitud vacía')
        roles=route(prompt)
        trace=[]
        calls=0
        for adapter in self.adapters:
            if calls>=self.max_calls: break
            if not adapter.verified_free or (adapter.external and (not allow_external or private)):
                trace.append((adapter.name,'blocked_policy')); continue
            calls+=1
            try:
                answer=adapter.invoke(', '.join(roles),prompt)
                if not isinstance(answer,str) or not answer.strip(): raise ValueError('empty response')
                trace.append((adapter.name,'ok'))
                return {'status':'ok','roles':roles,'text':answer,'trace':trace,'executed_actions':[]}
            except Exception:
                trace.append((adapter.name,'failed'))
        return {'status':'unavailable','roles':roles,'text':None,'trace':trace,'executed_actions':[]}
