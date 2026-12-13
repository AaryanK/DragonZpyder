import React from "react";
import {workspaceState} from "./runtime.jsx";

// Explicitly remembered values survive navigation in this authenticated browser
// session only. No localStorage, server write, free text, or execution receipt.
const MAX_ENTRIES=128;
let ownerSession=null;
const saved=new Map();
const uuid=v=>typeof v==="string"&&/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(v);
export function clearRememberedWidgets(){
  saved.clear();ownerSession=null;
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
export function useRememberedWidget({origin,path,data,initial,valid,enabled=true}){
  const schema=JSON.stringify(data);
  const key=enabled?keyFor(origin,path,schema):null;
  const session=origin?.session;
  const [value,setValue]=React.useState(()=>get(key,session,valid,initial));
  const [remembered,setRemembered]=React.useState(()=>Boolean(key&&ownerSession===session&&saved.has(key)));
  const [notice,setNotice]=React.useState("");
  React.useEffect(()=>{
    setValue(get(key,session,valid,initial));
    setRemembered(Boolean(key&&ownerSession===session&&saved.has(key)));
    setNotice("");
    // The serialized schema includes defaults and the validator's shape.
  },[key,session]);
  const remember=()=>{
    if(!enabled||!key||keyFor(origin,path,schema)!==key||!valid(value))return;
    if(ownerSession!==session){clearRememberedWidgets();ownerSession=session;}
    saved.delete(key);
    saved.set(key,{value:Array.isArray(value)?[...value]:value});
    while(saved.size>MAX_ENTRIES)saved.delete(saved.keys().next().value);
    setRemembered(true);setNotice("Values remembered for this signed-in tab session.");
  };
  const forget=()=>{
    if(!key||keyFor(origin,path,schema)!==key||ownerSession!==session)return;
    saved.delete(key);setRemembered(false);setNotice("Remembered values removed.");
  };
  return {value,setValue,available:Boolean(key),remembered,notice,remember,forget,canRemember:valid(value)};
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
