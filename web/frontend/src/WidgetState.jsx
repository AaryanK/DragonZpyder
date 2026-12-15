import React from "react";
import {workspaceState} from "./runtime.jsx";

// Explicitly remembered values survive navigation in this authenticated browser
// session only. No localStorage, server write, free text, or execution receipt.
const MAX_ENTRIES=128;
let ownerSession=null;
const saved=new Map();
const mounted=new Map();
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
function get(key,session,valid,fallback){
  if(!key||ownerSession!==session)return fallback;
  const item=saved.get(key);
  if(!item||!valid(item.value))return fallback;
  return item.value;
}
// Same exact response and schema may be displayed in chat and in the native
// workspace concurrently. Share the live value without saving it implicitly.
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
  entry={value:get(key,session,valid,initial),listeners:new Set()};
  entry.snapshot=()=>entry.value;
  entry.subscribe=fn=>{
   if(ownerSession===session&&!mounted.has(key))mounted.set(key,entry);
   entry.listeners.add(fn);
   return()=>{entry.listeners.delete(fn);if(!entry.listeners.size&&mounted.get(key)===entry)mounted.delete(key);};
  };
  entry.update=next=>{entry.value=typeof next==="function"?next(entry.value):next;for(const fn of entry.listeners)fn();};
  mounted.set(key,entry);
 }
 return entry;
}
const noSubscribe=()=>()=>{};
export function useRememberedWidget({origin,path,data,initial,valid,enabled=true,shareLive=enabled}){
 // Text and view-only controls may share ephemeral mounted values without
 // being eligible for the explicit browser-session memory store.
 const schema=JSON.stringify(data),key=shareLive?keyFor(origin,path,schema):null,session=origin?.session;
 const entry=liveEntry(key,session,enabled?valid:()=>false,initial);
 const [local,setLocal]=React.useState(initial);
 const localSnapshot=()=>local;
 const value=React.useSyncExternalStore(entry?.subscribe||noSubscribe,entry?.snapshot||localSnapshot,entry?.snapshot||localSnapshot);
 const [remembered,setRemembered]=React.useState(()=>Boolean(enabled&&key&&ownerSession===session&&saved.has(key)));
 const [notice,setNotice]=React.useState("");
 React.useEffect(()=>{
   setLocal(initial);setRemembered(Boolean(enabled&&key&&ownerSession===session&&saved.has(key)));setNotice("");
 },[key,session,enabled]);
 const setValue=next=>{
   if(entry){if(keyFor(origin,path,schema)===key&&ownerSession===session&&mounted.get(key)===entry)entry.update(next);}
   else setLocal(next);
 };
 const remember=()=>{
   if(!enabled||!key||keyFor(origin,path,schema)!==key||ownerSession!==session||!valid(value))return;
   saved.delete(key);saved.set(key,{value:Array.isArray(value)?[...value]:value});
   while(saved.size>MAX_ENTRIES)saved.delete(saved.keys().next().value);
   setRemembered(true);setNotice("Values remembered for this signed-in tab session.");
 };
 const forget=()=>{
   if(!enabled||!key||keyFor(origin,path,schema)!==key||ownerSession!==session)return;
   saved.delete(key);setRemembered(false);setNotice("Remembered values removed.");
 };
 return {value,setValue,available:Boolean(enabled&&key&&entry),remembered,notice,remember,forget,canRemember:enabled&&valid(value)};
}
export function RememberWidget({state}){
  if(!state.available)return null;
  return <div className="v4-generated-reply">
    <p className="v4-generated-caption">Optional: remember these values while navigating this signed-in tab. Refreshing or signing out clears them. Values are never sent automatically.</p>
    <div className="v4-generated-live-actions">
      <button type="button" disabled={!state.canRemember} onClick={state.remember}>Remember values for this session</button>
      {state.remembered&&<button type="button" onClick={state.forget}>Forget remembered values</button>}
    </div>
    {state.notice&&<p role="status" className="v4-generated-caption">{state.notice}</p>}
  </div>;
}
