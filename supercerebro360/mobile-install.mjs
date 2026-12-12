// PWA install affordance and static-shell cache. No prompt or permission is requested on load.
export function bindInstall(win,doc){
  const button=doc.getElementById('install-app');
  const status=doc.getElementById('install-status');
  if(!button)return;
  let deferred=null;
  const say=value=>{if(status)status.textContent=value};
  button.hidden=true;
  win.addEventListener('beforeinstallprompt',event=>{
    event.preventDefault();
    deferred=event;
    button.hidden=false;
    say('Instalación disponible. Pulsa Instalar SJM 360 cuando quieras.');
  });
  button.addEventListener('click',async()=>{
    if(!deferred){
      say('No hay una solicitud de instalación disponible. Usa el menú del navegador → Añadir a pantalla de inicio.');
      return;
    }
    const prompt=deferred;deferred=null;button.disabled=true;
    try{
      await prompt.prompt();
      const choice=await prompt.userChoice;
      say(choice?.outcome==='accepted'?'Instalación aceptada por el navegador.':'Instalación no aceptada; puedes seguir usando la página.');
    }catch{
      say('El navegador no pudo completar la instalación. Usa su menú Añadir a pantalla de inicio.');
    }finally{
      button.hidden=true;button.disabled=false;
    }
  });
  win.addEventListener('appinstalled',()=>{
    deferred=null;button.hidden=true;say('SJM 360 quedó instalada por decisión tuya.');
  });
  if(win.isSecureContext&&win.navigator?.serviceWorker){
    win.navigator.serviceWorker.register('./service-worker.js',{scope:'./'})
      .then(()=>say('Interfaz preparada para instalación. El caché guarda solo archivos estáticos de esta aplicación.'))
      .catch(()=>say('Instalación desde el menú del navegador. El modo sin conexión no está disponible en este origen.'));
  }else{
    say('Si el navegador permite instalarla, aparecerá aquí. Usa HTTPS y el menú Añadir a pantalla de inicio.');
  }
}
if(typeof window!=='undefined'&&typeof document!=='undefined')bindInstall(window,document);
