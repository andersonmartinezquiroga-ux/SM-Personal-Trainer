// Add a direct entry to the existing IA 360 sidebar without replacing the app.
export function addEcosystemMenu(html){
 if(typeof html!=="string"||!html.includes('id="sidebar"')||!html.includes('id="newChat"')||!html.includes('id="projects"'))throw Error("Existing IA 360 shell required");
 if(html.includes('id="ecosystem-center-link"'))return html;
 const anchor='<div class="mando-sjm-link">';
 if(html.split(anchor).length!==2)throw Error("Unexpected sidebar layout; review before deploying");
 const entry='<div class="mando-sjm-link"><a id="ecosystem-center-link" href="/ecosistema" style="display:block;padding:10px 12px;margin:5px 8px;border:1px solid #70869b;border-radius:10px;color:inherit;text-decoration:none;font-weight:750">Centro de sistemas IA 360</a></div>';
 return html.replace(anchor,entry+anchor);
}
