// node build.mjs [base release JSON] [output directory] — only two preview overrides.
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
const [input=new URL('../vercel_ia360_empleo_release_20261219.json',import.meta.url),out='radar-preview']=process.argv.slice(2);
const files=JSON.parse(readFileSync(input,'utf8')).files;
function before(source,anchor,insert){
 if(source.split(anchor).length!==2)throw Error('Revisar base: '+anchor);
 return source.replace(anchor,()=>insert+anchor);
}
const html=before(files['index.html'],'<button id="newChat"',`
<button id="openRadar" class="primary" type="button" aria-haspopup="dialog">Radar Mundial · /radar</button>
`);
const page=before(html,'</body>',`
<dialog id="privateRadar" aria-labelledby="radarHeading" style="box-sizing:border-box;width:min(92vw,440px);max-height:85dvh;overflow:auto;background:#102b44;color:#f0f7ff;border:1px solid #91b6d7;border-radius:18px;padding:20px;font:18px/1.5 system-ui">
<button type="button" id="closeRadar" style="float:right;padding:12px;color:#102b44;background:#d5eaff;border-radius:12px">Cerrar</button>
<h2 id="radarHeading" style="margin-top:0;font-size:22px">Radar Mundial</h2>
<output aria-live="polite" style="display:block;white-space:pre-line;overflow-wrap:anywhere"></output>
<p>Solo lectura. Los totales no verifican acuses individuales.</p>
<button type="button" id="reloadRadar" style="padding:13px;background:#c1e1ff;color:#102b44;border-radius:12px">Volver a consultar</button>
</dialog>
`).replace('/ia360-app.js?v=mobile-retry-1712','/ia360-app.js?v=radar-chat-1912');
const app=before(files['ia360-app.js'],'async function send(explicitLocalRetry=false){',readFileSync(new URL('radar.js',import.meta.url),'utf8')+'\n');
const js=before(app,'const candidate=retryTurn',`
 if(q.trim().toLowerCase()==='/radar'){
   openPrivateRadar();
   return;
 }
 `);
mkdirSync(out,{recursive:true});
writeFileSync(join(out,'index.html'),page);
writeFileSync(join(out,'ia360-app.js'),js);
