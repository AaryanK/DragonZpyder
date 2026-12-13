import React from "react";
import {workspaceState} from "./runtime.jsx";

// Explicit, bounded session-local working data. Never a server action or a file
// revision. A refresh clears this store. No localStorage or cross-account cache.
const sessions=new WeakMap();
const uuid=v=>typeof v==="string"&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(v);
function current(origin){
 const s=workspaceState;
 return Boolean(origin&&origin.session&&typeof origin.session==="object"&&s.firstParty&&s.session===origin.session&&s.conversationId===origin.conversationId&&s.selectionVersion===origin.selectionVersion&&!s.archiveSelected&&uuid(origin.conversationId)&&uuid(origin.requestId));
}
function entryFor(data,origin,path){
 if(!current(origin)||typeof path!=="string"||!/^\d{1,2}(?:\.[0-7]){0,3}$/.test(path))return null;
 const schema=JSON.stringify(data);
 if(schema.length>8192)return null;
 let store=sessions.get(origin.session);
 if(!store){store=new Map();sessions.set(origin.session,store);}
 const key=JSON.stringify([origin.conversationId,origin.requestId,path,schema]);
 if(!store.has(key)){
  if(store.size>=128){
   const old=[...store].find(([,e])=>e.listeners.size===0);
   if(!old)return null;
   store.delete(old[0]);
  }
  const e={values:data.items.map(i=>String(i.value)),listeners:new Set()};
  e.subscribe=fn=>{e.listeners.add(fn);return()=>e.listeners.delete(fn);};
  e.snapshot=()=>e.values;
  store.set(key,e);
 }
 return store.get(key);
}
const idle=()=>()=>{};
export function useSharedWorksheet(data,origin,path){
 const entry=entryFor(data,origin,path);
 const [local,setLocal]=React.useState(()=>data.items.map(i=>String(i.value)));
 const localSnapshot=()=>local;
 const values=React.useSyncExternalStore(entry?.subscribe||idle,entry?.snapshot||localSnapshot,entry?.snapshot||localSnapshot);
 const setValues=next=>{
  if(!entry){if(!origin)setLocal(next);return;}
  if(!current(origin)||entryFor(data,origin,path)!==entry)return;
  const result=typeof next==="function"?next(entry.values):next;
  if(!Array.isArray(result)||result.length!==data.items.length||result.some(v=>typeof v!=="string"||v.length>32))return;
  entry.values=result.slice();
  for(const notify of entry.listeners)notify();
 };
 return {values,setValues};
}
