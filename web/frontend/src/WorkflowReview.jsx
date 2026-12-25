import React from "react";
import {UiIcon} from "./UiIcon.jsx";
import {useWorkspaceState,workspaceState,setWorkspaceDraft} from "./runtime.jsx";
import {validWorkflowReview,workflowRelativeTiming,workflowPhaseTiming,workflowTimingLabel} from "./transcript-store.js";

// Render only declared dependency edges. Execution order is separately numbered.
export function WorkflowDependencyGraph({nodes,selected,onSelect,onReorder}){
  const uid=React.useId().replace(/[^a-zA-Z0-9_-]/g,""),[dragged,setDragged]=React.useState(null);
  const rows=nodes.slice(0,20),h=Math.max(100,rows.length*88+20);
  const positions=new Map(rows.map((n,i)=>[n.id,44+i*88]));
  const edges=rows.flatMap((n,i)=>(Array.isArray(n.depends_on)?n.depends_on:[]).filter(d=>positions.has(d)&&positions.get(d)<positions.get(n.id)).map((d,j)=>({key:n.id+":"+d,from:positions.get(d),to:positions.get(n.id),lane:12+((i+j)%5)*12})));
  return <div className="fe15-dependency-graph" aria-label="Workflow dependency graph">
    <svg className="fe15-graph-edges" width="88" height={h} viewBox={"0 0 88 "+h} aria-hidden="true"><defs><marker id={uid} markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto"><path d="M0 0L6 3L0 6Z" fill="currentColor"/></marker></defs>{edges.map(e=><path key={e.key} d={"M87 "+e.from+" H"+e.lane+" V"+e.to+" H86"} fill="none" stroke="currentColor" strokeWidth="1.5" markerEnd={"url(#"+uid+")"}/>)}</svg>
    <div className="fe15-graph-list">{rows.map((n,i)=><div key={n.id} className="fe15-graph-node" data-selected={selected===n.id} draggable={Boolean(onReorder)} onDragStart={e=>{if(!onReorder)return;setDragged(n.id);e.dataTransfer.setData("text/plain",n.id);e.dataTransfer.effectAllowed="move";}} onDragEnd={()=>setDragged(null)} onDragOver={e=>{if(onReorder&&dragged){e.preventDefault();e.dataTransfer.dropEffect="move";}}} onDrop={e=>{if(!onReorder||!dragged)return;e.preventDefault();onReorder(dragged,n.id);setDragged(null);}}>
      {onSelect?<button type="button" aria-pressed={selected===n.id} onClick={()=>onSelect(n.id)}><small>Phase {i+1} · {n.id}</small><strong>{n.objective||n.title||"New phase"}</strong></button>:<div><small>Phase {i+1} · {n.id}</small><strong>{n.objective||n.title}</strong></div>}
      <small>{(n.depends_on||[]).length?"Depends on "+n.depends_on.join(", "):"No declared dependencies"}{workflowPhaseTiming(n)?.value>0?" · Wait "+workflowTimingLabel(workflowPhaseTiming(n))+" after previous phase":""}</small>
    </div>)}</div>
  </div>;
}
// A graph is a local draft, never a change to a digest-bound server proposal.
export function WorkflowGraphDraft({record,origin,onClose,onPrepared}){
  const state=useWorkspaceState();
  const [nodes,setNodes]=React.useState(()=>record.plan.phases.map((p,i)=>({id:typeof p.id==="string"?p.id:"phase_"+(i+1),objective:p.objective,depends_on:Array.isArray(p.depends_on)?p.depends_on:[],wait_after_previous_minutes:p.wait_after_previous_minutes||0,wait_after_previous_seconds:p.wait_after_previous_seconds||0,waitUnit:p.wait_after_previous_seconds>0?"seconds":"minutes",chainSource:p.tool_chain?JSON.stringify(p.tool_chain,null,2):"",required_artifact_names:Array.isArray(p.required_artifact_names)?p.required_artifact_names:[],expected_answer:typeof p.expected_answer==="string"?p.expected_answer:""})));
  const [objective,setObjective]=React.useState(record.plan.objective);
  const [timing,setTiming]=React.useState(record.kind==="cron"?record.cron.expression_utc+" UTC; "+(record.cron.max_runs===null?"unlimited occurrences":record.cron.max_runs+" runs maximum")+(record.cron.days===null?" until cancelled or authority revoked":" in "+record.cron.days+" days"):record.plan.start_at||workflowTimingLabel(workflowRelativeTiming(record.plan))+" after confirmation");
  const [trigger,setTrigger]=React.useState(record.kind==="cron"?"recurring":record.kind==="event"?"event":"once");
  const [error,setError]=React.useState("");
  const [selected,setSelected]=React.useState(nodes[0]?.id);
  const scope=React.useRef(state.session);
  const selectedNode=nodes.find(n=>n.id===selected);
  const active=state.session===scope.current&&state.conversationId===origin.conversationId&&!state.archiveSelected&&!state.sending&&!state.meshBusy;
  const patch=fields=>setNodes(old=>old.map(n=>n.id===selected?{...n,...fields}:n));
  const remove=()=>{setNodes(old=>old.filter(n=>n.id!==selected).map(n=>({...n,depends_on:n.depends_on.filter(id=>id!==selected)})));setSelected(nodes.find(n=>n.id!==selected)?.id);};
  const add=()=>{let i=1;while(nodes.some(n=>n.id==="phase_"+i))i++;const id="phase_"+i;setNodes(old=>[...old,{id,objective:"",depends_on:old.length?[old.at(-1).id]:[],wait_after_previous_minutes:0,wait_after_previous_seconds:0,waitUnit:"minutes",chainSource:"",required_artifact_names:[],expected_answer:""}]);setSelected(id);};
  const reorder=(from,to)=>{const i=nodes.findIndex(n=>n.id===from),j=nodes.findIndex(n=>n.id===to);if(i<0||j<0||i===j)return;const next=[...nodes];const [node]=next.splice(i,1);next.splice(j,0,node);if(next.some((n,k)=>n.depends_on.some(d=>!next.slice(0,k).some(p=>p.id===d)))){setError("Remove or change dependencies before reordering.");return;}setNodes(next);setError("");};
  const move=offset=>{const i=nodes.findIndex(n=>n.id===selected),j=i+offset;if(j>=0&&j<nodes.length)reorder(selected,nodes[j].id);};
  const valid=objective.trim()&&timing.trim()&&nodes.length>=1&&nodes.length<=6&&nodes.every((n,i)=>n.objective.trim()&&workflowPhaseTiming(n)!==null&&(i>0||workflowPhaseTiming(n).value===0)&&n.depends_on.every(d=>nodes.slice(0,i).some(p=>p.id===d)));
  const prepare=()=>{
    if(!active||!valid||workspaceState.session!==scope.current||workspaceState.conversationId!==origin.conversationId)return;
    let phases;
    try{phases=nodes.map(({chainSource,expected_answer,waitUnit,...n})=>{let tool_chain=null;if(chainSource.trim()){tool_chain=JSON.parse(chainSource);if(!tool_chain||!Array.isArray(tool_chain.steps)||tool_chain.steps.length<1||tool_chain.steps.length>12||!tool_chain.steps.every(s=>s&&typeof s.id==="string"&&typeof s.tool==="string")||!tool_chain.result||typeof tool_chain.result.source!=="string")throw Error("Invalid tool chain in "+n.id);}return {...n,required_artifact_names:n.required_artifact_names.map(x=>x.trim()).filter(Boolean),expected_answer:expected_answer.trim()||null,...(tool_chain?{tool_chain}:{})};});}catch(e){setError("Correct the deterministic chain JSON: "+e.message);return;}
    const message="Prepare a NEW workflow proposal for review, without scheduling or modifying an existing proposal or registered workflow. Use this graph and trigger; re-evaluate all available tool contracts, bindings, output acceptance and current permissions. Do not assume previously authorized scope is reusable.\n"+JSON.stringify({objective,trigger:{type:trigger,detail:timing},phases},null,2);
    if(message.length>12000){setError("Draft is too long for the composer. Shorten the phase instructions.");return;}
    if(workspaceState.draft?.trim()&&!window.confirm("Replace your current unsent chat draft?"))return;
    setWorkspaceDraft(message);if(onPrepared)onPrepared();else{document.getElementById("message-input")?.focus();onClose();}
  };
  return <section className="fe15-workflow-editor" aria-label="Workflow graph editor">
    <p>Draft changes only. Preparing a revision does not schedule work or alter the frozen proposal. The agent must validate the new graph and issue a fresh review.</p>
    <label>Workflow objective<textarea maxLength={4000} value={objective} onChange={e=>setObjective(e.target.value)}/></label>
    <label>Trigger type<select value={trigger} onChange={e=>setTrigger(e.target.value)}><option value="once">One time / delayed</option><option value="recurring">Recurring schedule</option><option value="event">Supported event trigger</option></select></label><label>Schedule or timing<input maxLength={200} value={timing} onChange={e=>setTiming(e.target.value)}/></label>
    <p>Drag phases to reorder, or use the keyboard-accessible move controls. Lines show actual declared dependencies, not parallel-execution guarantees. Set the first phase timing using the schedule, not a wait after a previous phase.</p>
    <WorkflowDependencyGraph nodes={nodes} selected={selected} onSelect={id=>{setSelected(id);setError("");}} onReorder={reorder}/>
    {selectedNode&&<fieldset><legend>Edit selected phase</legend><label>Phase instructions<textarea maxLength={2000} value={selectedNode.objective} onChange={e=>patch({objective:e.target.value})}/></label><label>Wait after previous phase<input type="number" min="0" max={selectedNode.waitUnit==="seconds"?604800:10080} step="1" value={selectedNode.waitUnit==="seconds"?selectedNode.wait_after_previous_seconds:selectedNode.wait_after_previous_minutes} onChange={e=>{const value=e.target.value===""?0:Number(e.target.value);patch(selectedNode.waitUnit==="seconds"?{wait_after_previous_seconds:value,wait_after_previous_minutes:0}:{wait_after_previous_minutes:value,wait_after_previous_seconds:0});}}/></label><label>Wait unit<select value={selectedNode.waitUnit} onChange={e=>{const unit=e.target.value;const seconds=(selectedNode.wait_after_previous_seconds||0)+(selectedNode.wait_after_previous_minutes||0)*60;if(unit==="minutes"&&seconds%60!==0){setError("This delay cannot be represented as whole minutes. Keep seconds or edit the delay first.");return;}setError("");patch({waitUnit:unit,wait_after_previous_seconds:unit==="seconds"?seconds:0,wait_after_previous_minutes:unit==="minutes"?seconds/60:0});}}><option value="minutes">Minutes</option><option value="seconds">Seconds</option></select></label>
    <label>Required output filenames (one per line)<textarea maxLength={1000} value={selectedNode.required_artifact_names.join("\n")} onChange={e=>patch({required_artifact_names:e.target.value.split("\n").slice(0,5)})}/></label><label>Expected answer<textarea maxLength={2000} value={selectedNode.expected_answer} onChange={e=>patch({expected_answer:e.target.value})}/></label><details><summary>Advanced deterministic tool chain</summary><p>Optional exact tool, arguments, bindings, conditions and result references. The server reviews capabilities and permissions before scheduling.</p><label>Tool chain JSON<textarea spellCheck={false} maxLength={8000} value={selectedNode.chainSource} onChange={e=>patch({chainSource:e.target.value})}/></label></details><div>Dependencies {nodes.slice(0,nodes.findIndex(n=>n.id===selected)).map(n=><label key={n.id}><input type="checkbox" checked={selectedNode.depends_on.includes(n.id)} onChange={e=>patch({depends_on:e.target.checked?[...selectedNode.depends_on,n.id]:selectedNode.depends_on.filter(id=>id!==n.id)})}/> {n.id}</label>)}</div>
    <div className="dz-workflow-review-actions"><button type="button" onClick={()=>move(-1)} disabled={nodes[0].id===selected}>Move earlier</button><button type="button" onClick={()=>move(1)} disabled={nodes.at(-1).id===selected}>Move later</button><button type="button" onClick={remove} disabled={nodes.length===1}>Remove phase</button></div></fieldset>}
    <div className="dz-workflow-review-actions"><button type="button" disabled={nodes.length>=6} onClick={add}>Add phase</button><button type="button" disabled={!active||!valid} onClick={prepare}>Prepare revised proposal in chat</button><button type="button" onClick={onClose}>Cancel edits</button></div>{error&&<p role="alert">{error}</p>}
  </section>;
}
export function WorkflowReview({row,origin,latest}){
  const state=useWorkspaceState();
  const [dismissed,setDismissed]=React.useState(false),[editing,setEditing]=React.useState(false),[error,setError]=React.useState(""),[now,setNow]=React.useState(Date.now);
  const lock=React.useRef(false);
  React.useEffect(()=>{const timer=setInterval(()=>setNow(Date.now()),1000);return()=>clearInterval(timer);},[]);
  const record=row.workflowDraft;
  if(!origin||!validWorkflowReview(record,row.widgetRequestId,origin.conversationId))return null;
  const plan=record.plan,expired=Date.parse(record.expires_at)<=now;
  const eligible=latest&&!expired&&!dismissed&&!state.sending&&!state.meshBusy&&!state.runLimitReached&&!state.recoveryLocked&&state.nativeCapabilities.automatic_tools_enabled===true&&state.nativeCapabilities.request_ledger_enabled===true&&state.nativeCapabilities.agent_stream_enabled===true&&typeof state.confirmWorkflowReview==="function";
  const confirm=()=>{
    if(lock.current||!eligible)return;
    lock.current=true;
    const result=state.confirmWorkflowReview(row.id,origin);
    if(!result?.ok){lock.current=false;setError(result?.message||"Confirmation unavailable.");}
  };
  const timing=record.kind==="cron"?record.cron.expression_utc+" (UTC), "+(record.cron.max_runs===null?"unlimited occurrences":"up to "+record.cron.max_runs+" occurrences")+(record.cron.days===null?" until cancelled or authority revoked":" within "+record.cron.days+" days"):plan.start_at?new Date(plan.start_at).toLocaleString():workflowTimingLabel(workflowRelativeTiming(plan))+" after confirmation";
  return <section className="dz-workflow-review" aria-label="Review workflow proposal">
    <header><UiIcon name="tasks" size={20}/><strong>{record.kind==="cron"?"Review recurring task":"Review scheduled task"}</strong></header>
    <p>Proposal only — nothing has been scheduled by this review.</p>
    <h3>{plan.objective}</h3>
    <dl><dt>Timing</dt><dd>{timing}</dd><dt>Review expires</dt><dd>{new Date(record.expires_at).toLocaleString()}</dd><dt>Delivery</dt><dd>This conversation</dd><dt>Scope</dt><dd>{plan.attachment_ids.length} selected attachments · {plan.mcp_connection_ids.length} selected app connections · Computer {plan.allow_computer?"allowed":"not requested"} · Metered media {plan.allow_media?"allowed":"not requested"}</dd></dl>
    {!editing&&<WorkflowDependencyGraph nodes={plan.phases}/>}
    <ol>{plan.phases.map((phase,i)=><li key={i}>{phase.objective}{workflowPhaseTiming(phase)?.value>0&&<small> · Wait {workflowTimingLabel(workflowPhaseTiming(phase))} after previous phase</small>}{phase.tool_chain?.steps?.filter(step=>step.tool==="appearance_update").map(step=><div key={step.id}><strong>Account appearance change</strong><pre>{JSON.stringify(step.arguments?.patch||{},null,2)}</pre></div>)}</li>)}</ol>
    {latest&&!expired&&!dismissed&&<button type="button" disabled={!eligible||editing} onClick={()=>setEditing(true)}>Edit workflow graph</button>}{editing&&<WorkflowGraphDraft record={record} origin={origin} onClose={()=>setEditing(false)}/>}
    <details><summary>Full frozen plan and permissions</summary><pre>{JSON.stringify({kind:record.kind,plan,cron:record.cron,expires_at:record.expires_at},null,2)}</pre></details>
    {error&&<p role="alert">{error}</p>}
    {dismissed?<p role="status">Review dismissed locally. No confirmation was sent.</p>:expired?<p role="status">This proposal expired. Ask for a new review.</p>:!latest?<p>Historical proposal. Check subsequent messages for its outcome.</p>:<div className="dz-workflow-review-actions"><button type="button" disabled={!eligible||editing} onClick={confirm}>Confirm schedule</button><button type="button" disabled={state.sending} onClick={()=>setDismissed(true)}>Dismiss review</button></div>}
  </section>;
}
