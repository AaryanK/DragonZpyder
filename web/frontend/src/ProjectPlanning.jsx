import React from "react";
import {requestJson,workspaceState} from "./runtime.jsx";

const priorities=["low","normal","high","critical"],states=["planned","active","paused","completed"];
const valid=(v,id)=>v?.project_id===id&&Number.isSafeInteger(v.revision)&&v.revision>=0&&
 typeof v.plan?.objective==="string"&&v.plan.objective.length<=2000&&priorities.includes(v.plan.priority)&&states.includes(v.plan.state)&&
 (v.plan.target_date===null||typeof v.plan.target_date==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(v.plan.target_date))&&
 Array.isArray(v.plan.dependencies)&&v.plan.dependencies.length<=20&&v.plan.dependencies.every(d=>typeof d==="string"&&/^[a-f0-9-]{36}$/i.test(d))&&Array.isArray(v.pending_dependencies);

export function ProjectPlanning({project,projects,session,onSaved}){
 const [snapshot,setSnapshot]=React.useState(null),[draft,setDraft]=React.useState(null),[notice,setNotice]=React.useState(""),[busy,setBusy]=React.useState(false);
 const controller=React.useRef(null),flight=React.useRef(false);
 const route="/dz/v2/personal/projects/"+encodeURIComponent(project.id)+"/planning";
 const live=c=>controller.current===c&&!c.signal.aborted&&workspaceState.firstParty&&workspaceState.session===session;
 async function load(c){
  if(!c||!live(c)||flight.current)return;flight.current=true;setBusy(true);
  try{const value=await requestJson(route,{signal:c.signal});if(!valid(value,project.id))throw Error("Invalid project plan");
   if(live(c)){setSnapshot(value);setDraft(value.plan);setNotice("");}
  }catch{if(live(c)){setSnapshot(null);setDraft(null);setNotice("Project planning unavailable. Refresh to retry.");}}
  finally{if(live(c)){flight.current=false;setBusy(false);}}
 }
 React.useEffect(()=>{const c=new AbortController();controller.current=c;flight.current=false;setSnapshot(null);setDraft(null);setNotice("");setBusy(false);void load(c);return()=>{c.abort();if(controller.current===c)controller.current=null;};},[project.id,session]);
 const same=(a,b)=>a.objective===b.objective&&a.priority===b.priority&&a.state===b.state&&a.target_date===b.target_date&&JSON.stringify(a.dependencies)===JSON.stringify(b.dependencies);
 async function save(e){
  e.preventDefault();const c=controller.current;if(!c||!live(c)||flight.current||!snapshot||!draft)return;
  flight.current=true;setBusy(true);setNotice("");
  try{
   const value=await requestJson(route,{method:"PUT",body:{expected_revision:snapshot.revision,...draft},signal:c.signal});
   if(!valid(value,project.id)||value.revision!==snapshot.revision+1||!same(value.plan,draft))throw Error("Unconfirmed plan");
   const readback=await requestJson(route,{signal:c.signal});
   if(!valid(readback,project.id)||readback.revision!==value.revision||!same(readback.plan,value.plan))throw Error("Plan changed");
   if(live(c)){setSnapshot(readback);setDraft(readback.plan);setNotice("Project plan saved and read back.");onSaved?.();}
  }catch{if(live(c)){setSnapshot(null);setDraft(null);setNotice("Plan save unconfirmed. Refresh before editing again.");}}
  finally{if(live(c)){flight.current=false;setBusy(false);}}
 }
 const patch=(key,value)=>setDraft(d=>({...d,[key]:value}));
 const options=projects.filter(p=>p.id!==project.id);
 return <section className="dz-center-stack" aria-label="Project planning"><h4>Project objective and priorities</h4>
 <p>Set a goal, priority and dependencies. These planning choices do not authorize tool actions or verify completion.</p>
 {snapshot&&draft?<form onSubmit={save}><fieldset disabled={busy} className="dz-center-stack"><legend>Plan</legend>
 <label>Long-term objective<textarea maxLength={2000} rows={4} value={draft.objective} onChange={e=>patch("objective",e.target.value)}/></label>
 <label>Priority<select value={draft.priority} onChange={e=>patch("priority",e.target.value)}>{priorities.map(p=><option key={p}>{p}</option>)}</select></label>
 <label>Planning status<select value={draft.state} onChange={e=>patch("state",e.target.value)}>{states.map(s=><option key={s}>{s}</option>)}</select></label>
 <label>Target date<input type="date" value={draft.target_date||""} onChange={e=>patch("target_date",e.target.value||null)}/></label>
 <fieldset><legend>Depends on projects (up to 20)</legend>{options.map(p=><label key={p.id}><input type="checkbox" checked={draft.dependencies.includes(p.id)} disabled={!draft.dependencies.includes(p.id)&&draft.dependencies.length>=20} onChange={e=>patch("dependencies",e.target.checked?[...draft.dependencies,p.id]:draft.dependencies.filter(id=>id!==p.id))}/>{p.name}</label>)}
 {draft.dependencies.filter(id=>!options.some(p=>p.id===id)).map(id=><button key={id} type="button" onClick={()=>patch("dependencies",draft.dependencies.filter(d=>d!==id))}>Remove unavailable dependency</button>)}</fieldset>
 {snapshot.pending_dependencies.length>0&&<p>Recorded pending dependencies: {snapshot.pending_dependencies.map(d=>d.name||"Unavailable project").join(", ")}</p>}
 <button type="submit" disabled={busy||same(draft,snapshot.plan)}>Save project plan</button>
 </fieldset></form>:<button type="button" disabled={busy} onClick={()=>void load(controller.current)}>Refresh project planning</button>}
 {notice&&<p role="status">{notice}</p>}</section>;
}
