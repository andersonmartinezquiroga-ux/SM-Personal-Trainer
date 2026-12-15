/* IA360: panel de Radar Mundial, sin dependencias ni credenciales.
 * Montaje: <sjm-radar-panel></sjm-radar-panel>
 * El host autenticado entrega el objeto de radar_mundial_snapshot.sql mediante panel.snapshot = snapshot.
 * El botón actualizar emite radar-refresh; el host implementa la lectura autorizada.
 * No inicia misiones ni afirma que un radar esté activo por estar habilitado.
 */
class SjmRadarPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode:'open'});
    this._snapshot = null;
    this._error = '';
    this._loading = false;
  }
  connectedCallback() { this.render(); }
  set snapshot(value) {
    this._snapshot = value && typeof value === 'object' && !Array.isArray(value) ? value : null;
    this._error = '';
    this._loading = false;
    this.render();
  }
  set loading(value) {
    this._loading = value === true;
    if (this._loading) { this._snapshot = null; this._error = ''; }
    this.render();
  }
  set error(value) {
    this._error = String(value || '');
    if (this._error) { this._snapshot = null; this._loading = false; }
    this.render();
  }
  render() {
    const root = this.shadowRoot;
    const open = new Set(Array.from(root.querySelectorAll('details[open]')).map(x=>x.dataset.key));
    root.replaceChildren();
    const node=(tag, value, parent=root)=>{
      const e=document.createElement(tag);
      if(value!==undefined) e.textContent=String(value);
      parent.append(e); return e;
    };
    node('style', `:host{display:block;color:inherit;font:inherit;--border:rgba(128,128,128,.35)}
    section{border:1px solid var(--border);border-radius:18px;padding:16px}
    h2{font-size:22px;margin:0 0 12px} p{font-size:18px;overflow-wrap:anywhere}
    button,summary{font:inherit;font-size:18px;min-height:44px;cursor:pointer}
    button{border:1px solid var(--border);border-radius:12px;padding:8px 16px;background:transparent;color:inherit}
    button:focus-visible,summary:focus-visible{outline:2px solid #888;outline-offset:3px}
    details{border-top:1px solid var(--border);padding:8px 0}
    summary{display:list-item;align-content:center}
    ul{padding-inline-start:24px}li{padding:8px 0;overflow-wrap:anywhere}
    small{display:block;opacity:.8;font-size:14px} .stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px}
    .stat{border:1px solid var(--border);border-radius:12px;padding:12px} strong{display:block;font-size:24px}
    @media(prefers-reduced-motion:no-preference){button{transition:transform .12s}button:active{transform:scale(.97)}}`);
    const section=node('section'); section.setAttribute('aria-busy',String(this._loading)); node('h2','Radar Mundial',section);
    const refresh=node('button','Actualizar estado',section); refresh.type='button'; refresh.disabled=this._loading;
    refresh.addEventListener('click',()=>this.dispatchEvent(new CustomEvent('radar-refresh',{bubbles:true,composed:true})));
    if(this._loading) { const e=node('p','Consultando estado. Aún no hay datos confirmados.',section);e.setAttribute('role','status'); return; }
    if(this._error) { const e=node('p',this._error,section);e.setAttribute('role','alert'); return; }
    const s=this._snapshot;
    if(!s){ const e=node('p','Sin datos confirmados. Conecte la lectura autorizada del servidor.',section); e.setAttribute('role','status'); return; }
    const directory=Array.isArray(s.directory)?s.directory:[];
    const extra=Array.isArray(s.additional)?s.additional:[];
    const val=x=>x===null||x===undefined?'Sin dato':String(x);
    node('small','Corte de datos: '+val(s.snapshot_at),section);
    const stats=node('div',undefined,section); stats.className='stats';
    for(const [label,v] of [['Directorio',Array.isArray(s.directory)?directory.length:'Sin dato'],['Catálogo adicional',s.counts?.registered],['Trabajos finalizados',s.jobs?.finished],['Estaciones auxiliares',s.factory?.stations]]){
      const c=node('div',undefined,stats); c.className='stat';node('strong',val(v),c);node('span',label,c);
    }
    node('p','Los catálogos pueden solaparse. Registro, habilitación y trabajo finalizado no certifican agentes activos.',section);
    const details=(key,title)=>{
      const d=node('details',undefined,section);d.dataset.key=key;d.open=open.has(key);node('summary',title,d);return d;
    };
    const rows=(d,items,format)=>{
      if(!items.length){node('p','Sin registros disponibles',d);return;}
      const list=node('ul',undefined,d); for(const item of items){if(item&&typeof item==='object')node('li',format(item),list);}
    };
    const supervision=details('supervision','Supervisión operativa');
    const sup=s.supervision;
    if(!sup || typeof sup!=='object'){
      node('p','Sin datos de supervisión confirmados.',supervision);
    } else {
      node('p','Trabajos sin finalizar: '+val(sup.unfinished_jobs),supervision);
      node('p',sup.individual_radar_heartbeat_verified===true?'Señales individuales verificadas en el servidor.':'Actividad individual no verificada: no confundir registros ni trabajos históricos con radares en ejecución.',supervision);
      rows(supervision,Array.isArray(sup.component_heartbeats)?sup.component_heartbeats:[],x=>val(x.component)+' · Última señal: '+val(x.last_seen)+' · Antigüedad al corte: '+val(x.age_seconds)+' segundos');
      node('p','Última señal de auxiliares: '+val(sup.factory_last_tick),supervision);
    }
    rows(details('dir','Radares del directorio'),directory,x=>val(x.id)+' · '+val(x.scope)+' · Estado registrado: '+val(x.state)+' · Actividad en vivo no certificada');
    rows(details('extra','Radares adicionales'),extra,x=>val(x.slot)+' · '+val(x.region)+' · '+val(x.category)+' · '+(x.enabled===true?'Habilitado':x.enabled===false?'Deshabilitado':'Sin dato')+' · Último resultado: '+val(x.state)+' · Inicio: '+val(x.created_at)+' · Fin: '+val(x.finished_at)+' · Actividad en vivo no certificada');
    const aux=details('aux','Auxiliares y estaciones');node('p','Registros de worker: '+val(s.factory?.worker_records),aux);node('p','Último pulso: '+val(s.factory?.last_tick),aux);
    const jobs=details('jobs','Historial de trabajos');node('p','Trabajos totales: '+val(s.jobs?.total),jobs);node('p','Último finalizado: '+val(s.jobs?.last_finished),jobs);
  }
}
if(!customElements.get('sjm-radar-panel')) customElements.define('sjm-radar-panel',SjmRadarPanel);
