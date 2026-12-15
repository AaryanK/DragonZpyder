import React from "react";
import {workspaceState,requestJson} from "./runtime.jsx";
import {readWorksheetDraft,saveWorksheetDraft} from "./draft-storage.js";
import {datasetHistoryChange,datasetHistoryMove,reconcileInitialDraftRevision,mergeDatasetDraft,confirmedDatasetWrite} from "./workspace-layout.js";

// Bounded shared working data. Only explicit saves commit to the server.
// Eligible unsaved numeric/task values may recover from verified-owner tab storage.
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
  const e={conversationId:origin.conversationId,state:{values:data.items.map(i=>String(i.value)),revision:null,dirty:false,status:"Checking saved values…"},listeners:new Set(),busy:false,loaded:false,history:{past:[],future:[]},baseline:data.items.map(i=>String(i.value))};
  e.subscribe=fn=>{e.listeners.add(fn);return()=>e.listeners.delete(fn);};
  e.snapshot=()=>e.state;
  e.update=patch=>{
   e.state={...e.state,...patch};
   // A receipt may settle after conversation navigation, but must never write
   // browser storage under a different or signed-out identity.
   if(e.draftKey&&workspaceState.session===origin.session&&workspaceState.firstParty&&!e.state.clockOwner&&
      ("values" in patch||"dirty" in patch||"clockOwner" in patch)){
    const draft=e.state.dirty?{baseline:e.baseline,values:e.state.values}:undefined;
    e.draftStored=saveWorksheetDraft(origin.session.accountId,e.draftKey,draft);
   }
   for(const notify of e.listeners)notify();
  };
  store.set(key,e);
 }
 return store.get(key);
}
export function hasUnsavedWorkspaceValues(session,cid){
 const store=session&&sessions.get(session);
 return !!store&&[...store.values()].some(e=>e.conversationId===cid&&(e.state.dirty||e.busy&&!e.background));
}
const idle=()=>()=>{};
async function digestText(text){
 const bytes=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(text));
 return Array.from(new Uint8Array(bytes),x=>x.toString(16).padStart(2,"0")).join("");
}
async function endpoint(data,origin,path){
 const hash=await digestText(JSON.stringify(data));
 return "/dz/v2/personal/conversations/"+origin.conversationId+"/widgets/"+origin.requestId+"/"+path+"/"+hash;
}
function validReceipt(r,n,data,validateValues){
 return r&&Number.isSafeInteger(r.revision)&&r.revision>=0&&(r.revision===0?r.values===null:Array.isArray(r.values)&&r.values.length===n&&r.values.every(v=>validValue(data,v))&&(!validateValues||validateValues(r.values)));
}

export async function saveWorkspaceBatch(states){
 const pending=states.filter(x=>x.needsSave);
 if(!pending.length||pending.some(x=>!x.canSave))return;
 if(pending.length===1){await pending[0].save();return;}
 const targets=pending.map(x=>x.batchTarget?.());
 if(targets.length>4||targets.some(x=>!x)||new Set(targets.map(x=>x.entry)).size!==targets.length)return;
 const origin=targets[0].origin;
 if(targets.some(x=>!current(x.origin)||x.origin.session!==origin.session||x.origin.conversationId!==origin.conversationId||x.entry.busy))return;
 // Lock all entries synchronously before hashing or dispatching.
 for(const {entry} of targets){entry.busy=true;entry.background=false;entry.update({status:"Saving together…"});}
 try{
  const datasets=await Promise.all(targets.map(async ({entry,data,origin,path})=>{
   const url=await endpoint(data,origin,path);
   return {request_id:origin.requestId,path,digest:url.split("/").at(-1),expected_revision:entry.state.revision,values:entry.state.values.slice(),value_kind:kindOf(data),schema_json:JSON.stringify(data)};
  }));
  if(!targets.every(x=>current(x.origin)))return;
  const response=await requestJson("/dz/v2/personal/conversations/"+origin.conversationId+"/workspace-values/batch",{method:"PATCH",body:{datasets}});
  const receipts=response?.datasets;
  if(!Array.isArray(receipts)||receipts.length!==targets.length||receipts.some((r,i)=>r.request_id!==datasets[i].request_id||r.path!==datasets[i].path||r.digest!==datasets[i].digest||!validReceipt(r,targets[i].data.items.length,targets[i].data)||!confirmedDatasetWrite(r,datasets[i].expected_revision,datasets[i].values)))throw Error("Batch save not confirmed");
  for(let i=0;i<targets.length;i++){
   const {entry}=targets[i],r=receipts[i];
   entry.baseline=r.values.slice();entry.loaded=true;
   entry.update({revision:r.revision,dirty:false,status:"Saved to this conversation"});
  }
 }catch(e){
  // A conflict rolls back the whole transaction; a transport failure may be
  // ambiguous. Keep drafts and require a readback before any retry.
  for(const {entry} of targets)entry.update({revision:null,status:e.status===409?"Batch conflict: nothing committed by this batch; reload to review.":"Batch outcome unconfirmed; reload saved values before retrying."});
 }finally{
  for(const {entry} of targets){entry.busy=false;if(entry.state.status==="Saving together…")entry.update({status:"Save stopped before dispatch"});else entry.update({});}
 }
}

export function useSharedWorksheet(data,origin,path,{validateValues}={}){
 const entry=entryFor(data,origin,path);
 const [local,setLocal]=React.useState(()=>({values:data.items.map(i=>String(i.value)),revision:null,dirty:false,status:"Local preview"}));
 const localSnapshot=()=>local;
 const state=React.useSyncExternalStore(entry?.subscribe||idle,entry?.snapshot||localSnapshot,entry?.snapshot||localSnapshot);
 // One transient animation clock per shared object, even with multiple mounted views.
 // Clock ownership is never part of a persisted dataset or an external action.
 const clockId=React.useId();
 const setClock=next=>{if(entry){if(current(origin)&&entryFor(data,origin,path)===entry)entry.update({clockOwner:next(entry.state.clockOwner)});}else if(!origin)setLocal(old=>({...old,clockOwner:next(old.clockOwner)}));};
 const toggleClock=()=>setClock(owner=>owner?null:clockId);
 const stopClock=()=>setClock(()=>null);
 React.useEffect(()=>()=>{if(entry?.state.clockOwner===clockId)entry.update({clockOwner:null});},[entry,clockId]);
 const clockActive=Boolean(state.clockOwner),clockOwned=state.clockOwner===clockId;
 async function load(force=false,background=false){
  if(!entry||!current(origin)||entry.busy||entry.loaded&&!force||background&&(entry.state.dirty||Date.now()-(entry.lastRefresh||0)<10000))return;
  const valuesAtReadStart=entry.state.values;
  entry.busy=true;entry.background=background;entry.lastRefresh=Date.now();
  if(!background)entry.update({status:"Checking saved values…"});
  try{
   const url=await endpoint(data,origin,path);
   if(!current(origin))return;
   if(!entry.draftChecked){
    if(kindOf(data)!=="text"&&origin.session.accountId){
     const digest=await digestText(url);
     if(!current(origin))return;
     entry.draftKey=digest;
     const draft=readWorksheetDraft(origin.session.accountId,digest);
     if(!entry.state.dirty&&draft&&draft.baseline.length===data.items.length&&
        draft.baseline.every(v=>validValue(data,v))&&(!validateValues||validateValues(draft.baseline)&&validateValues(draft.values))&&
        JSON.stringify(draft.values)!==JSON.stringify(draft.baseline)){
      entry.baseline=draft.baseline.slice();
      entry.update({values:draft.values.slice(),dirty:true,revision:null,status:"Tab draft restored; checking saved values…"});
     }else if(entry.state.dirty)entry.update({dirty:true});
    }
    entry.draftChecked=true;
   }
   const r=await requestJson(url);
   if(!current(origin))return;
   if(!validReceipt(r,data.items.length,data,validateValues))throw Error("Invalid workspace receipt");
   entry.loaded=true;
   if(background&&entry.state.dirty)return;
   if(background&&entry.state.revision!==null&&r.revision<entry.state.revision)return;
   if(background&&r.revision===entry.state.revision&&JSON.stringify(r.values)===JSON.stringify(entry.state.revision?entry.state.values:null))return;
   const restored=r.values||data.items.map(i=>String(i.value));
   if(entry.state.dirty&&(!force||entry.state.values!==valuesAtReadStart)&&JSON.stringify(entry.state.values)!==JSON.stringify(restored)){
    // A restored tab draft is not a receipt. Use only the current readback
    // to establish a revision, and never silently rebase onto changed values.
    const revision=JSON.stringify(entry.baseline)===JSON.stringify(restored)?reconcileInitialDraftRevision(entry.baseline,r):null;
    entry.update({revision,status:revision!==null?"Unsaved changes":"Saved values differ from your draft baseline; review before saving"});return;
   }
   entry.baseline=restored.slice();entry.history={past:[],future:[]};
   entry.update({revision:r.revision,values:restored,dirty:false,mergeReview:null,status:r.revision?"Saved values restored":"Not saved"});
  }catch{if(current(origin)&&!background){entry.loaded=true;entry.update({status:"Saved values unavailable; local edits only"});}}
  finally{
   entry.busy=false;entry.background=false;
   // An initial read abandoned by a navigation may settle after the same
   // conversation has remounted. Wake that view without reusing the stale
   // origin or silently accepting a response from the prior selection.
   if(!entry.loaded&&!current(origin))entry.update({readEpoch:(entry.state.readEpoch||0)+1});
   else entry.update({});
  }
 }
 React.useEffect(()=>{
  if(entry&&!entry.loaded&&!entry.busy)void load();
 },[entry,origin?.selectionVersion,state.readEpoch]);
 React.useEffect(()=>{
  if(!entry)return;
  const refresh=()=>{if(document.visibilityState==="visible")void load(true,true);};
  window.addEventListener("focus",refresh);
  document.addEventListener("visibilitychange",refresh);
  const timer=window.setInterval(refresh,30000);
  return()=>{window.removeEventListener("focus",refresh);document.removeEventListener("visibilitychange",refresh);window.clearInterval(timer);};
 },[entry,origin?.selectionVersion]);
 const setValues=next=>{
  if(!entry){if(!origin)setLocal(old=>{const values=typeof next==="function"?next(old.values):next;return !validateValues||validateValues(values)?{...old,values}:old;});return;}
  if(!current(origin)||entryFor(data,origin,path)!==entry||entry.busy&&!entry.background&&entry.state.revision!==null)return;
  const result=typeof next==="function"?next(entry.state.values):next;
  if(!Array.isArray(result)||result.length!==data.items.length||result.some(v=>typeof v!=="string"||v.length>(kindOf(data)==="text"?500:32))||validateValues&&!validateValues(result))return;
  if(JSON.stringify(result)===JSON.stringify(entry.state.values))return;
  entry.history=datasetHistoryChange(entry.history,entry.state.values,result);
  const dirty=JSON.stringify(result)!==JSON.stringify(entry.baseline);
  entry.update({values:result.slice(),dirty,mergeReview:null,status:dirty?"Unsaved changes":entry.state.revision?"Saved values restored":"Not saved"});
 };
 async function save(){
  if(!entry||!current(origin)||entry.busy||entry.state.revision===null||(!entry.state.dirty&&entry.state.revision!==0)||!entry.state.values.every(v=>validValue(data,v))||validateValues&&!validateValues(entry.state.values)||entry.state.clockOwner)return;
  const expectedRevision=entry.state.revision,submittedValues=entry.state.values.slice();
  entry.busy=true;entry.update({status:"Saving…"});
  try{
   const url=await endpoint(data,origin,path);
   if(!current(origin)){entry.update({status:"Save stopped before dispatch"});return;}
   const r=await requestJson(url,{method:"PATCH",body:{expected_revision:expectedRevision,values:submittedValues,...(data.type==="workspace_sheet"?{schema_json:JSON.stringify(data)}:{}),...(kindOf(data)!=="numeric"?{value_kind:kindOf(data)}:{})}});
   // The captured entry is scoped to the original session and conversation.
   // After dispatch, settle that entry even if the user navigates elsewhere.
   // Never dispatch a second request or publish the receipt to the new chat.
   if(!validReceipt(r,data.items.length,data,validateValues)||!confirmedDatasetWrite(r,expectedRevision,submittedValues))throw Error("Save not confirmed");
   entry.baseline=r.values.slice();
   entry.loaded=true;
   entry.update({revision:r.revision,dirty:false,status:"Saved to this conversation"});
  }catch(e){entry.update({status:e.status===409?"Conflict: saved values changed on another device. Review and merge your draft or reload.":"Save not confirmed; review saved values before retrying.",revision:null,mergeReview:null});}
  finally{entry.busy=false;entry.update({});}
 }
 function applyMerge(review,choice){
  if(!entry||!current(origin)||entry.state.clockOwner||!review||entry.state.revision!==null)return;
  const values=review.values.slice();
  if(choice==="remote")for(const field of review.conflicts)values[field.index]=field.remote;
  if(!values.every(v=>validValue(data,v))||validateValues&&!validateValues(values))return;
  entry.baseline=review.remote.slice();entry.history={past:[],future:[]};
  const dirty=JSON.stringify(values)!==JSON.stringify(review.remote);
  entry.update({values,revision:review.revision,dirty,mergeReview:null,status:dirty?"Merged draft; review and save explicitly":"Saved values restored"});
 }
 async function reconcile(){
  if(!entry||!current(origin)||entry.busy||!entry.state.dirty||entry.state.revision!==null||entry.state.clockOwner)return;
  entry.busy=true;entry.update({status:"Reading latest saved values…",mergeReview:null});
  const local=entry.state.values.slice(),baseline=entry.baseline.slice();
  try{
   const url=await endpoint(data,origin,path);
   if(!current(origin))return;
   const receipt=await requestJson(url);
   if(!current(origin))return;
   if(!validReceipt(receipt,data.items.length,data,validateValues))throw Error("Invalid workspace receipt");
   const remote=receipt.values||data.items.map(i=>String(i.value));
   const merged=mergeDatasetDraft(baseline,local,remote);
   if(!merged)throw Error("Draft cannot be reconciled");
   if(JSON.stringify(local)!==JSON.stringify(entry.state.values)){entry.update({status:"Draft changed during readback; review again."});return;}
   const review={...merged,remote:remote.slice(),revision:receipt.revision};
   if(merged.conflicts.length)entry.update({mergeReview:review,status:"Conflicting fields require your choice. No values have been saved."});
   else applyMerge(review,"local");
  }catch(e){if(current(origin))entry.update({status:"Saved values unavailable; draft retained."});}
  finally{entry.busy=false;entry.update({});}
 }
 function historyMove(direction){
  if(!entry||!current(origin)||entry.busy||entry.state.revision===null)return;
  const next=datasetHistoryMove(entry.history,entry.state.values,direction);if(!next)return;
  entry.history=next.history;
  const dirty=JSON.stringify(next.values)!==JSON.stringify(entry.baseline);
  entry.update({values:next.values,dirty,status:dirty?"Unsaved changes":entry.state.revision?"Saved values restored":"Not saved"});
 }
 return {values:state.values,setValues,status:state.status,draftStored:!!entry&&state.dirty&&entry.draftStored===true,clockActive,clockOwned,toggleClock,stopClock,canReconcile:!!entry&&state.dirty&&state.revision===null&&!entry.busy&&!clockActive,reconcile,mergeReview:state.mergeReview,resolveMerge:choice=>{if(!entry?.busy&&["local","remote"].includes(choice))applyMerge(state.mergeReview,choice);},needsSave:!!entry&&(state.dirty||state.revision===0),batchTarget:()=>entry&&current(origin)&&!entry.busy&&entry.state.revision!==null&&(entry.state.dirty||entry.state.revision===0)&&entry.state.values.every(v=>validValue(data,v))&&(!validateValues||validateValues(entry.state.values))&&!entry.state.clockOwner&&data.type==="workspace_sheet"?{entry,data,origin,path}:null,canUndo:!!entry&&!entry.busy&&state.revision!==null&&entry.history.past.length>0,canRedo:!!entry&&!entry.busy&&state.revision!==null&&entry.history.future.length>0,undo:()=>historyMove("undo"),redo:()=>historyMove("redo"),canSave:!!entry&&state.revision!==null&&(state.dirty||state.revision===0)&&state.values.every(v=>validValue(data,v))&&(!validateValues||validateValues(state.values))&&!entry.busy&&!clockActive,save,canReload:!!entry&&!entry.busy,reload:()=>{if(!entry?.state.dirty||window.confirm("Discard unsaved values and reload the saved worksheet?"))void load(true);}};
}
