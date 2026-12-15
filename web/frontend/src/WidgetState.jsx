import React from "react";
import {workspaceState} from "./runtime.jsx";
import {readRememberedWidget,saveRememberedWidget} from "./draft-storage.js";

// Explicit non-free-text values may survive reload in the same authenticated
// tab. Live-only controls remain ephemeral; nothing is sent to the server.
const MAX_ENTRIES=128;
let ownerSession=null;
const saved=new Map(),mounted=new Map();
const uuid=v=>typeof v==="string"&&/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(v);
export function clearRememberedWidgets(){
  saved.clear();mounted.clear();ownerSession=null;
}
function current(origin){
  const s=workspaceState;
  return Boolean(origin&&origin.session&&s.session===origin.session&&s.firstParty&&s.conversationId===origin.conversationId&&s.selectionVersion===origin.selectionVersion&&!s.archiveSelected&&uuid(origin.conversationId)&&uuid(origin.requestId));
}
function keyFor(origin,path,schema){
  if(!current(origin)||typeof path!=="string"||!/^(?:[0-9]|[1-5][0-9]|6[0-3])(?:\.[0-7]){0,3}$/.test(path)||typeof schema!=="string"||schema.length>8192)return null;
  return JSON.stringify([origin.conversationId,origin.requestId,path,schema]);
}
function liveEntry(key,session,valid,initial){
  if(!key)return null;
  if(ownerSession!==session){clearRememberedWidgets();ownerSession=session;}
  let entry=mounted.get(key);
  if(!entry){
    if(mounted.size>=MAX_ENTRIES){
      const old=[...mounted].find(([,x])=>x.listeners.size===0);
      if(!old)return null;
      mounted.delete(old[0]);
    }
    const item=saved.get(key),remembered=!!item&&valid(item.value);
    entry={state:{value:remembered?item.value:initial,remembered,ready:false,notice:""},listeners:new Set(),edited:false,digest:null,loading:false};
    entry.snapshot=()=>entry.state;
    entry.subscribe=fn=>{
      if(ownerSession===session&&!mounted.has(key))mounted.set(key,entry);
      entry.listeners.add(fn);
      return()=>{entry.listeners.delete(fn);if(!entry.listeners.size&&mounted.get(key)===entry)mounted.delete(key);};
    };
    entry.patch=patch=>{entry.state={...entry.state,...patch};for(const fn of entry.listeners)fn();};
    mounted.set(key,entry);
  }
  return entry;
}
const noSubscribe=()=>()=>{};
async function scopeDigest(key){
  const bytes=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(key));
  return Array.from(new Uint8Array(bytes),x=>x.toString(16).padStart(2,"0")).join("");
}
export function useRememberedWidget({origin,path,data,initial,valid,enabled=true,shareLive=enabled}){
  // Ineligible widgets can share mounted values but cannot load or store them.
  const schema=JSON.stringify(data),key=shareLive?keyFor(origin,path,schema):null,session=origin?.session;
  const accountId=session?.accountId;
  const entry=liveEntry(key,session,enabled?valid:()=>false,initial);
  const [local,setLocal]=React.useState(()=>({value:initial,remembered:false,ready:false,notice:""}));
  const localSnapshot=()=>local;
  const state=React.useSyncExternalStore(entry?.subscribe||noSubscribe,entry?.snapshot||localSnapshot,entry?.snapshot||localSnapshot);
  const active=()=>!!entry&&current(origin)&&ownerSession===session&&mounted.get(key)===entry;
  React.useEffect(()=>{setLocal({value:initial,remembered:false,ready:false,notice:""});},[key,session,enabled]);
  React.useEffect(()=>{
    if(!enabled||!active()||entry.state.ready||entry.loading)return;
    if(!accountId){entry.patch({ready:true});return;}
    entry.loading=true;
    void scopeDigest(key).then(digest=>{
      if(!active())return;
      entry.digest=digest;
      const stored=readRememberedWidget(accountId,digest),memory=saved.get(key)?.value;
      const value=valid(memory)?memory:stored;
      if(valid(value)){
        saved.delete(key);saved.set(key,{value});
        while(saved.size>MAX_ENTRIES)saved.delete(saved.keys().next().value);
        entry.patch({ready:true,remembered:true,...(!entry.edited?{value}:{})});
      }else entry.patch({ready:true});
    }).catch(()=>{if(active())entry.patch({ready:true});}).finally(()=>{
      entry.loading=false;
      // A selection change can abandon the digest while the same entry is
      // still mounted. Notify its current view to start its own fenced read.
      if(!entry.state.ready&&ownerSession===session&&mounted.get(key)===entry)entry.patch({loadEpoch:(entry.state.loadEpoch||0)+1});
    });
  },[entry,key,session,enabled,origin?.selectionVersion,state.loadEpoch]);
  const setValue=next=>{
    if(entry){if(active()){entry.edited=true;entry.patch({value:typeof next==="function"?next(entry.state.value):next});}}
    else setLocal(old=>({...old,value:typeof next==="function"?next(old.value):next}));
  };
  const remember=()=>{
    if(!enabled||!active()||!entry.state.ready||!valid(entry.state.value))return;
    const value=Array.isArray(entry.state.value)?[...entry.state.value]:entry.state.value;
    saved.delete(key);saved.set(key,{value});
    while(saved.size>MAX_ENTRIES)saved.delete(saved.keys().next().value);
    const persisted=!!entry.digest&&saveRememberedWidget(accountId,entry.digest,value);
    entry.patch({remembered:true,notice:persisted?"Values remembered for this signed-in tab, including reloads.":"Values remembered until this tab reloads; tab storage was unavailable."});
  };
  const forget=()=>{
    if(!enabled||!active()||!entry.state.ready)return;
    // Do not claim removal if a prior stored copy could not be removed.
    if(entry.digest&&!saveRememberedWidget(accountId,entry.digest,undefined)){
      entry.patch({notice:"Could not remove stored values. Try again or sign out."});return;
    }
    saved.delete(key);entry.patch({remembered:false,notice:"Remembered values removed."});
  };
  return {value:state.value,setValue,available:Boolean(enabled&&key&&entry),remembered:state.remembered,notice:state.notice,remember,forget,canRemember:enabled&&state.ready&&valid(state.value)};
}
export function RememberWidget({state}){
  if(!state.available)return null;
  return <div className="v4-generated-reply">
    <p className="v4-generated-caption">Optional: remember these values while navigating or reloading this signed-in tab. Signing out clears them. Values are never sent automatically.</p>
    <div className="v4-generated-live-actions">
      <button type="button" disabled={!state.canRemember} onClick={state.remember}>Remember values for this session</button>
      {state.remembered&&<button type="button" onClick={state.forget}>Forget remembered values</button>}
    </div>
    {state.notice&&<p role="status" className="v4-generated-caption">{state.notice}</p>}
  </div>;
}
