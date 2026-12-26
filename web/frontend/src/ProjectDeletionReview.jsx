import React from "react";
import {requestJson,workspaceState} from "./runtime.jsx";

const hash=/^[a-f0-9]{64}$/;
const uuid=/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i;
const count=v=>Number.isSafeInteger(v)&&v>=0&&v<=1000;
export function validProjectDeletionPreview(v,id){
 return v&&v.id===id&&uuid.test(id)&&typeof v.name==="string"&&v.name.length<=80&&hash.test(v.preview_digest)
 &&typeof v.can_delete==="boolean"&&count(v.detached_membership_count)&&count(v.preserved_conversation_count)
 &&v.preserved_conversation_count<=v.detached_membership_count&&typeof v.removed_layout==="boolean"&&typeof v.removed_plan==="boolean"
 &&Array.isArray(v.dependent_projects)&&v.dependent_projects.length<=100&&v.dependent_projects.every(p=>typeof p.name==="string"&&p.name.length<=80&&uuid.test(p.id))
 &&v.can_delete===(v.dependent_projects.length===0);
}
export function verifiedProjectDeletion(v,preview){
 return validProjectDeletionPreview(v,preview.id)&&v.deleted===true&&v.conversations_preserved===true&&v.preview_digest===preview.preview_digest
 &&v.name===preview.name&&v.detached_membership_count===preview.detached_membership_count&&v.preserved_conversation_count===preview.preserved_conversation_count
 &&v.removed_plan===preview.removed_plan&&v.removed_layout===preview.removed_layout&&v.can_delete===true;
}

/** Explicit owner-bound review. Never infer deletion from silence or retry an uncertain mutation. */
export function ProjectDeletionReview({project,session,onCancel,onDeleted,origin}){
 const [preview,setPreview]=React.useState(null),[busy,setBusy]=React.useState(true),[error,setError]=React.useState(""),[refreshKey,setRefreshKey]=React.useState(0),[uncertain,setUncertain]=React.useState(false);
 const active=React.useRef(null),flight=React.useRef(false),heading=React.useRef(null);
 const valid=c=>active.current===c&&!c.signal.aborted&&workspaceState.session===session&&workspaceState.firstParty&&(!origin||(workspaceState.conversationId===origin.conversationId&&workspaceState.selectionVersion===origin.selectionVersion&&!workspaceState.archiveSelected));
 const path="/dz/v2/personal/projects/"+encodeURIComponent(project.id);
 React.useEffect(()=>{
  heading.current?.focus();
  const c=new AbortController();active.current=c;flight.current=false;
  setBusy(true);setPreview(null);setError("");setUncertain(false);
  requestJson(path+"/deletion-preview",{signal:c.signal}).then(r=>{
   if(!valid(c))return;
   if(!validProjectDeletionPreview(r,project.id))throw Error("Invalid preview");
   setPreview(r);
  }).catch(()=>{if(valid(c))setError("Deletion impact unavailable. Nothing has been deleted by this review.");}).finally(()=>{if(valid(c))setBusy(false);});
  return()=>{c.abort();if(active.current===c)active.current=null;};
 },[project.id,session,refreshKey]);
 React.useEffect(()=>{
  const key=e=>{if(e.key==="Escape"&&!busy){e.stopPropagation();onCancel();}};
  window.addEventListener("keydown",key,true);return()=>window.removeEventListener("keydown",key,true);
 },[busy,onCancel]);
 async function confirm(){
  const c=active.current;if(!c||!valid(c)||busy||flight.current||!preview?.can_delete)return;
  flight.current=true;setBusy(true);setError("");
  const reviewed=preview;
  try{
   const result=await requestJson(path,{method:"DELETE",body:{confirm:true,expected_digest:reviewed.preview_digest},signal:c.signal});
   if(!valid(c))return;
   if(!verifiedProjectDeletion(result,reviewed))throw Error("Unconfirmed receipt");
   onDeleted(result);
  }catch(e){
   if(valid(c)){
    setPreview(null);setUncertain(e.status!==409);
    setError(e.status===409?"Project changed or another folder depends on it. Review the latest impact before confirming.":"Deletion result unconfirmed. Return to the project list and refresh before another action.");
   }
  }finally{flight.current=false;if(valid(c))setBusy(false);}
 }
 return <section className="v4-product-card dz-project-delete-review" aria-label="Delete project review">
 <h3 ref={heading} tabIndex={-1}>Review deletion: {preview?.name||project.name}</h3>
 <p>Only the folder and its disclosed organization data will be removed. Conversations, their files, and recorded work are not deleted. Scheduled tasks and triggers are not cancelled; review them separately.</p>
 {busy&&!preview&&<p role="status">Checking deletion impact…</p>}
 {error&&<p role="alert">{error}</p>}
 {preview&&<><dl className="dz-delete-impact"><dt>Conversations kept</dt><dd>{preview.preserved_conversation_count}</dd><dt>Folder assignments detached</dt><dd>{preview.detached_membership_count}</dd><dt>Saved project layout</dt><dd>{preview.removed_layout?"Removed":"None"}</dd><dt>Saved project plan</dt><dd>{preview.removed_plan?"Removed":"None"}</dd></dl>
 {!preview.can_delete&&<div role="alert" className="dz-project-dependency-block"><strong>Deletion is blocked</strong><p>These projects still depend on this folder. Edit their plans first; no dependencies will be removed automatically.</p><ul>{preview.dependent_projects.map(p=><li key={p.id}>{p.name}</li>)}</ul></div>}</>}
 <div className="dz-project-actions"><button type="button" onClick={onCancel} disabled={busy}>{uncertain?"Back to project list":"Cancel deletion"}</button>
 {error&&!uncertain&&<button type="button" disabled={busy} onClick={()=>setRefreshKey(n=>n+1)}>Review again</button>}
 <button type="button" className="dz-danger-button" disabled={busy||!preview?.can_delete} onClick={()=>void confirm()}>Confirm delete folder</button></div>
 </section>;
}
