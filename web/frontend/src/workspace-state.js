import React from "react";
import {workspaceState,requestJson} from "./runtime.jsx";

// Bounded shared working data; persistence is an explicit owner-scoped numeric
// save. Neither a file mutation nor a model/tool dispatch.
const sessions=new WeakMap();
const uuid=v=>typeof v==="string"&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(v);
const numeric=v=>typeof v==="string"&&v.length<=32&&/^[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$/.test(v)&&Number.isFinite(Number(v))&&Math.abs(Number(v))<=1e12;
const kindOf=data=>data.value_kind||"numeric";
const validValue=(data,v)=>kindOf(data)==="text"?typeof v==="string"&&v.length<=500&&!/[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(v):kindOf(data)==="toggle"?["0","1"].includes(v):kindOf(data)==="tasks"?["0","1","2"].includes(v):numeric(v);
function current(origin){
 const s=workspaceState;
 return Boolean(origin&&origin.session&&typeof origin.session==="object"&&s.firstParty&&s.session===origin.session&&s.conversationId===origin.conversationId&&s.selectionVersion===origin.selectionVersion&&!s.archiveSelected&&uuid(origin.conversationId)&&uuid(origin.requestId));
}
function entryFor(data,origin,path){
 if(!current(origin)||typeof path!=="string"||!/^(?:[0-9]|[1-5][0-9]|6[0-3])(?:\.[0-7]){0,3}$/.test(path))return null;
 const schema=JSON.stringify(data);
 if(schema.length>8192)return null;
 let store=sessions.get(origin.session);
 if(!store){store=new Map();sessions.set(origin.session,store);}
 const key=JSON.stringify([origin.conversationId,origin.requestId,path,schema]);
 if(!store.has(key)){
  if(store.size>=128){
   const old=[...store].find(([,e])=>e.listeners.size===0&&!e.state.dirty&&!e.busy);
   if(!old)return null;
   store.delete(old[0]);
  }
  const e={state:{values:data.items.map(i=>String(i.value)),revision:null,dirty:false,status:"Checking saved values…"},listeners:new Set(),busy:false,loaded:false};
  e.subscribe=fn=>{e.listeners.add(fn);return()=>e.listeners.delete(fn);};
  e.snapshot=()=>e.state;
  e.update=patch=>{e.state={...e.state,...patch};for(const notify of e.listeners)notify();};
  store.set(key,e);
 }
 return store.get(key);
}
const idle=()=>()=>{};
async function endpoint(data,origin,path){
 const bytes=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(JSON.stringify(data)));
 const hash=Array.from(new Uint8Array(bytes),x=>x.toString(16).padStart(2,"0")).join("");
 return "/dz/v2/personal/conversations/"+origin.conversationId+"/widgets/"+origin.requestId+"/"+path+"/"+hash;
}
function validReceipt(r,n,data,validateValues){
 return r&&Number.isSafeInteger(r.revision)&&r.revision>=0&&(r.revision===0?r.values===null:Array.isArray(r.values)&&r.values.length===n&&r.values.every(v=>validValue(data,v))&&(!validateValues||validateValues(r.values)));
}
export function useSharedWorksheet(data,origin,path,{validateValues}={}){
 const entry=entryFor(data,origin,path);
 const [local,setLocal]=React.useState(()=>({values:data.items.map(i=>String(i.value)),revision:null,dirty:false,status:"Local preview"}));
 const localSnapshot=()=>local;
 const state=React.useSyncExternalStore(entry?.subscribe||idle,entry?.snapshot||localSnapshot,entry?.snapshot||localSnapshot);
 async function load(force=false,background=false){
  if(!entry||!current(origin)||entry.busy||entry.loaded&&!force||background&&(entry.state.dirty||Date.now()-(entry.lastRefresh||0)<10000))return;
  entry.busy=true;entry.background=background;entry.lastRefresh=Date.now();
  if(!background)entry.update({status:"Checking saved values…"});
  try{
   const url=await endpoint(data,origin,path);
   if(!current(origin))return;
   const r=await requestJson(url);
   if(!current(origin))return;
   if(!validReceipt(r,data.items.length,data,validateValues))throw Error("Invalid workspace receipt");
   entry.loaded=true;
   if(background&&entry.state.dirty)return;
   if(background&&entry.state.revision!==null&&r.revision<entry.state.revision)return;
   if(background&&r.revision===entry.state.revision&&JSON.stringify(r.values)===JSON.stringify(entry.state.revision?entry.state.values:null))return;
   if(entry.state.dirty&&!force){entry.update({revision:r.revision===0?0:null,status:r.revision===0?"Unsaved changes":"Saved values already exist; reload to review before saving your draft"});return;}
   entry.update({revision:r.revision,values:r.values||data.items.map(i=>String(i.value)),dirty:false,status:r.revision?"Saved values restored":"Not saved"});
  }catch{if(current(origin)&&!background){entry.loaded=true;entry.update({status:"Saved values unavailable; local edits only"});}}
  finally{entry.busy=false;entry.background=false;entry.update({});}
 }
 React.useEffect(()=>{
  void load();
  if(!entry)return;
  const refresh=()=>{if(document.visibilityState==="visible")void load(true,true);};
  window.addEventListener("focus",refresh);
  document.addEventListener("visibilitychange",refresh);
  const timer=window.setInterval(refresh,30000);
  return()=>{window.removeEventListener("focus",refresh);document.removeEventListener("visibilitychange",refresh);window.clearInterval(timer);};
 },[entry,origin?.selectionVersion]);
 const setValues=next=>{
  if(!entry){if(!origin)setLocal(old=>({...old,values:typeof next==="function"?next(old.values):next}));return;}
  if(!current(origin)||entryFor(data,origin,path)!==entry||entry.busy&&!entry.background&&entry.state.revision!==null)return;
  const result=typeof next==="function"?next(entry.state.values):next;
  if(!Array.isArray(result)||result.length!==data.items.length||result.some(v=>typeof v!=="string"||v.length>(kindOf(data)==="text"?500:32))||validateValues&&!validateValues(result))return;
  entry.update({values:result.slice(),dirty:true,status:"Unsaved changes"});
 };
 async function save(){
  if(!entry||!current(origin)||entry.busy||entry.state.revision===null||!entry.state.dirty||!entry.state.values.every(v=>validValue(data,v))||validateValues&&!validateValues(entry.state.values))return;
  entry.busy=true;entry.update({status:"Saving…"});
  try{
   const url=await endpoint(data,origin,path);
   if(!current(origin))return;
   const r=await requestJson(url,{method:"PATCH",body:{expected_revision:entry.state.revision,values:entry.state.values,...(kindOf(data)!=="numeric"?{value_kind:kindOf(data)}:{})}});
   if(!current(origin))return;
   if(!validReceipt(r,data.items.length,data,validateValues)||JSON.stringify(r.values)!==JSON.stringify(entry.state.values))throw Error("Save not confirmed");
   entry.update({revision:r.revision,dirty:false,status:"Saved to this conversation"});
  }catch(e){if(current(origin))entry.update({status:e.status===409?"Conflict: saved values changed on another device. Reload saved values or keep your unsaved draft.":"Save not confirmed; draft retained",revision:e.status===409?null:entry.state.revision});}
  finally{entry.busy=false;entry.update({});}
 }
 return {values:state.values,setValues,status:state.status,canSave:!!entry&&state.revision!==null&&state.dirty&&state.values.every(v=>validValue(data,v))&&(!validateValues||validateValues(state.values))&&!entry.busy,save,canReload:!!entry&&!entry.busy,reload:()=>{if(!entry?.state.dirty||window.confirm("Discard unsaved values and reload the saved worksheet?"))void load(true);}};
}
