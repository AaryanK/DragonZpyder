// Shared bounded presentation contract. Never accepts CSS, URLs or authority.
export const DESK_COMPONENTS=Object.freeze({
 chat:Object.freeze({title:"Chat",source:"conversation",kind:"native"}),
 work:Object.freeze({title:"Work Area",source:"response_table",kind:"genui"}),
 sources:Object.freeze({title:"Sources",source:"recorded_retrieval",kind:"native"}),
 files:Object.freeze({title:"Files",source:"conversation_artifacts",kind:"native"}),
 activity:Object.freeze({title:"Activity",source:"execution_receipts",kind:"native"}),
 apps:Object.freeze({title:"Interactive apps",source:"reviewed_mcp_views",kind:"mcp"})
});
export const DESK_IDS=Object.freeze(Object.keys(DESK_COMPONENTS));
export const DEFAULT_DESK=Object.freeze({panels:Object.freeze([{id:"chat",size:2},{id:"work",size:3},{id:"sources",size:1}].map(Object.freeze))});
export const DESK_PRESETS=Object.freeze({
 research:DEFAULT_DESK,
 documents:Object.freeze({panels:Object.freeze([{id:"chat",size:2},{id:"files",size:3},{id:"work",size:2}].map(Object.freeze))}),
 development:Object.freeze({panels:Object.freeze([{id:"chat",size:2},{id:"files",size:3},{id:"activity",size:2}].map(Object.freeze))}),
 apps:Object.freeze({panels:Object.freeze([{id:"chat",size:2},{id:"apps",size:3},{id:"activity",size:1}].map(Object.freeze))})
});
const exact=(v,keys)=>v!==null&&typeof v==="object"&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
export function validDeskLayout(v){
 return exact(v,["panels"])&&Array.isArray(v.panels)&&v.panels.length>=2&&v.panels.length<=DESK_IDS.length&&v.panels.every(p=>exact(p,["id","size"])&&DESK_IDS.includes(p.id)&&Number.isInteger(p.size)&&p.size>=1&&p.size<=4)&&new Set(v.panels.map(p=>p.id)).size===v.panels.length&&v.panels.some(p=>p.id==="chat");
}
export function deskSnapshot(v){
 if(!exact(v,["revision","layout","previous_layout"])||!Number.isSafeInteger(v.revision)||v.revision<0||![v.layout,v.previous_layout].every(l=>l===null||validDeskLayout(l)))throw Error("Invalid project layout receipt.");
 return v;
}
export function editDesk(layout,id,operation,delta){
 if(!validDeskLayout(layout)||!DESK_IDS.includes(id)||![-1,1].includes(delta)||!["move","resize"].includes(operation))return layout;
 const panels=layout.panels.map(p=>({...p})),i=panels.findIndex(p=>p.id===id);
 if(operation==="resize")panels[i].size=Math.max(1,Math.min(4,panels[i].size+delta));
 else if(i+delta>=0&&i+delta<panels.length)[panels[i],panels[i+delta]]=[panels[i+delta],panels[i]];
 return {panels};
}
export function moveDesk(layout,from,to){
 if(!validDeskLayout(layout)||from===to)return layout;
 const panels=layout.panels.map(p=>({...p})),i=panels.findIndex(p=>p.id===from),j=panels.findIndex(p=>p.id===to);
 if(i<0||j<0)return layout;
 const [panel]=panels.splice(i,1);panels.splice(j,0,panel);
 return {panels};
}
export async function verifyRecordedLinks(list,sourceHashes){
 if(!sourceHashes||typeof sourceHashes!=="object"||!globalThis.crypto?.subtle)return [];
 const links=await Promise.all(list.slice(0,20).map(async link=>{
   for(const value of new Set([link.raw,link.url])){
     const bytes=new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(value)));
     const digest=Array.from(bytes,b=>b.toString(16).padStart(2,"0")).join("");
     const kind=sourceHashes[digest];
     if(kind==="direct_read"||kind==="search_result")return {...link,evidence:kind};
   }
   return null;
 }));
 return links.filter(Boolean);
}
