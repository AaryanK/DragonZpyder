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
 return (exact(v,["panels"])||exact(v,["panels","columns"])&&Array.isArray(v.columns)&&v.columns.length>=1&&v.columns.length<=6&&v.columns.every(c=>Array.isArray(c)&&c.length>=1&&c.length<=6)&&Array.isArray(v.panels)&&v.columns.flat().length===v.panels.length&&new Set(v.columns.flat()).size===v.panels.length&&v.columns.flat().every(id=>v.panels.some(p=>p?.id===id)))&&Array.isArray(v.panels)&&v.panels.length>=2&&v.panels.length<=DESK_IDS.length&&v.panels.every(p=>exact(p,["id","size"])&&DESK_IDS.includes(p.id)&&Number.isInteger(p.size)&&p.size>=1&&p.size<=4)&&new Set(v.panels.map(p=>p.id)).size===v.panels.length&&v.panels.some(p=>p.id==="chat");
}
export function deskSnapshot(v){
 if(!exact(v,["revision","layout","previous_layout"])||!Number.isSafeInteger(v.revision)||v.revision<0||![v.layout,v.previous_layout].every(l=>l===null||validDeskLayout(l)))throw Error("Invalid project layout receipt.");
 return v;
}
export function editDesk(layout,id,operation,delta){
 if(!validDeskLayout(layout)||!DESK_IDS.includes(id)||![-1,1].includes(delta)||!["move","resize"].includes(operation))return layout;
 const panels=layout.panels.map(p=>({...p})),i=panels.findIndex(p=>p.id===id);
 if(i<0)return layout;
 if(operation==="resize")panels[i].size=Math.max(1,Math.min(4,panels[i].size+delta));
 else if(i+delta>=0&&i+delta<panels.length)[panels[i],panels[i+delta]]=[panels[i+delta],panels[i]];
 const columns=layout.columns?.map(c=>c.slice());
 if(columns&&operation==="move"&&i+delta>=0&&i+delta<layout.panels.length){const other=layout.panels[i+delta].id;return {panels,columns:columns.map(c=>c.map(x=>x===id?other:x===other?id:x))};}
 return columns?{panels,columns}:{panels};
}
export function moveDesk(layout,from,to){
 if(!validDeskLayout(layout)||from===to)return layout;
 const panels=layout.panels.map(p=>({...p})),i=panels.findIndex(p=>p.id===from),j=panels.findIndex(p=>p.id===to);
 if(i<0||j<0)return layout;
 const [panel]=panels.splice(i,1);panels.splice(j,0,panel);
 if(layout.columns){const columns=layout.columns.map(c=>c.filter(x=>x!==from));const dest=columns.find(c=>c.includes(to));dest.splice(dest.indexOf(to),0,from);return {panels,columns:columns.filter(c=>c.length)};}
 return {panels};
}
export function deskGrid(layout){
 const columns=layout.columns||layout.panels.map(p=>[p.id]);
 const rows=columns.reduce((n,c)=>n*c.length,1); // exact common subdivision, at most 12 for six panels
 const byId=Object.fromEntries(layout.panels.map(p=>[p.id,p]));
 const cells={};columns.forEach((col,i)=>col.forEach((id,j)=>{const step=rows/col.length;cells[id]={gridColumn:String(i+1),gridRow:String(2+j*step)+" / span "+step};}));
 return {columns:columns.map(c=>"minmax(0,"+Math.max(...c.map(id=>byId[id].size))+"fr)").join(" "),rows:"auto repeat("+rows+",minmax(0,1fr))",cells};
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
