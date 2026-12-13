// Shared bounded presentation contract. Never accepts CSS, URLs or authority.
export const DESK_IDS=Object.freeze(["chat","work","sources"]);
export const DEFAULT_DESK=Object.freeze({panels:Object.freeze([{id:"chat",size:2},{id:"work",size:3},{id:"sources",size:1}].map(Object.freeze))});
const exact=(v,keys)=>v!==null&&typeof v==="object"&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
export function validDeskLayout(v){
 return exact(v,["panels"])&&Array.isArray(v.panels)&&v.panels.length===3&&v.panels.every(p=>exact(p,["id","size"])&&DESK_IDS.includes(p.id)&&Number.isInteger(p.size)&&p.size>=1&&p.size<=4)&&new Set(v.panels.map(p=>p.id)).size===3;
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
