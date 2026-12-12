import {encodeHistory,decodeHistory,MAX_USER_MESSAGE_CHARS} from './chat-backup.mjs';
// Bounded ephemeral chat state. No storage, network, or automatic actions here.
export function cleanAnswer(raw) {
  if(typeof raw!=='string')throw Error('Respuesta inválida');
  const answer=raw.replace(/<think>[\s\S]*?<\/think>/g,'').trim();
  if(!answer||/<\/?think>/i.test(answer))throw Error('Respuesta incompleta');
  return answer;
}
export function createSession(){
  let history=[],busy=false,generator=null;
  return {
    get ready(){return !!generator},
    get busy(){return busy},
    get history(){return history.map(x=>({...x}))},
    attach(fn){if(busy||typeof fn!=='function')throw Error('Motor inválido');generator=fn},
    exportHistory(){if(busy)throw Error('Generación en curso');return encodeHistory(history)},
    restoreHistory(raw){if(busy)throw Error('Generación en curso');const next=decodeHistory(raw);history=next},
    clear(){if(busy)throw Error('Generación en curso');history=[]},
    async ask(value){
      if(busy)throw Error('Generación en curso');
      if(!generator)throw Error('Primero carga el motor');
      if(typeof value!=='string'||!value.trim()||value.length>MAX_USER_MESSAGE_CHARS)throw Error('El mensaje supera el límite de 10000 caracteres');
      const text=value.trim();
      busy=true;
      try{
        const messages=[{role:'system',content:'Responde en español con claridad. Eres un modelo local experimental. No afirmes acceso a internet ni acciones externas. Si no sabes, dilo.'},...history.slice(-4),{role:'user',content:text}];
        const answer=cleanAnswer(await generator(messages));
        if(answer.length>5000)throw Error('Respuesta demasiado extensa');
        history=[...history,{role:'user',content:text},{role:'assistant',content:answer}].slice(-6);
        return answer;
      }finally{busy=false}
    }
  }
}
