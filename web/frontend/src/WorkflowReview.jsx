import React from "react";
import {UiIcon} from "./UiIcon.jsx";
import {useWorkspaceState,workspaceState,setWorkspaceDraft} from "./runtime.jsx";
import {validWorkflowReview,workflowRelativeTiming,workflowPhaseTiming,workflowTimingLabel} from "./transcript-store.js";

// Layout from declared dependencies; serial plans retain recorded order rather than imply concurrency.
const graphLayout=(nodes,mode)=>{
  const byId=new Map(nodes.map(n=>[n.id,n])),depths=new Map(),visiting=new Set();
  let invalid=byId.size!==nodes.length;
  const depth=id=>{
    if(depths.has(id))return depths.get(id);
    if(visiting.has(id)||!byId.has(id)){invalid=true;return 0;}
    visiting.add(id);
    const deps=Array.isArray(byId.get(id).depends_on)?byId.get(id).depends_on:[];
    const level=deps.length?1+Math.max(...deps.map(depth)):0;
    visiting.delete(id);depths.set(id,level);return level;
  };
  nodes.forEach(n=>depth(n.id));
  const levels=[];
  nodes.forEach((n,i)=>{const level=mode==="serial"||invalid?i:depths.get(n.id);(levels[level]??=[]).push(n);});
  const width=Math.max(240,...levels.map(row=>row.length*224+16)),height=Math.max(120,levels.length*144+16);
  const positions=new Map();
  levels.forEach((row,i)=>row.forEach((node,j)=>positions.set(node.id,{x:(width-row.length*224)/2+j*224+8,y:8+i*144,level:i})));
  const edges=nodes.flatMap(n=>(Array.isArray(n.depends_on)?n.depends_on:[]).filter(id=>positions.has(id)&&positions.get(id).level<positions.get(n.id).level).map(id=>({from:id,to:n.id})));
  return {positions,width,height,edges,invalid};
};
export function WorkflowDependencyGraph({nodes,selected,onSelect,onReorder,mode="serial",states}){
  const uid=React.useId().replace(/[^a-zA-Z0-9_-]/g,""),[dragged,setDragged]=React.useState(null);
  const rows=nodes.slice(0,20),{positions,width,height,edges,invalid}=graphLayout(rows,mode);
  return <section className="fe15-dependency-graph" aria-label="Workflow dependency graph">
    {invalid&&<p role="alert">Some dependency references are missing or cyclic. Showing recorded order; graph is incomplete.</p>}
    <div className="fe15-graph-scroll" role="region" tabIndex={0} aria-label="Scrollable dependency diagram">
      <div className="fe15-graph-canvas" style={{width,height}}>
        <svg className="fe15-graph-edges" width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden="true"><defs><marker id={uid} markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto"><path d="M0 0L7 3.5L0 7Z" fill="currentColor"/></marker></defs>{edges.map(e=>{const from=positions.get(e.from),to=positions.get(e.to),mid=from.y+108+(to.y-from.y-108)/2;const path=to.level-from.level>1?`M${from.x+104} ${from.y+108} V${from.y+118} H4 V${to.y-12} H${to.x+104} V${to.y-2}`:`M${from.x+104} ${from.y+108} V${mid} H${to.x+104} V${to.y-2}`;return <path key={e.from+":"+e.to} data-from={e.from} data-to={e.to} data-node-state={states?.get(e.to)?.state||"unknown"} d={path} fill="none" stroke="var(--fe15-node-color, currentColor)" strokeWidth="1.5" markerEnd={`url(#${uid})`}/>;})}</svg>
        {rows.map((n,i)=>{const position=positions.get(n.id),state=states?.get(n.id);return <div key={n.id} className="fe15-graph-node" data-node-id={n.id} data-level={position.level} data-node-state={state?.state||"unknown"} data-selected={selected===n.id} style={{left:position.x,top:position.y}} draggable={Boolean(onReorder)} onDragStart={e=>{if(!onReorder)return;setDragged(n.id);e.dataTransfer.setData("text/plain",n.id);e.dataTransfer.effectAllowed="move";}} onDragEnd={()=>setDragged(null)} onDragOver={e=>{if(onReorder&&dragged){e.preventDefault();e.dataTransfer.dropEffect="move";}}} onDrop={e=>{if(!onReorder||!dragged)return;e.preventDefault();onReorder(dragged,n.id);setDragged(null);}}>
          {onSelect?<button type="button" aria-pressed={selected===n.id} aria-label={state?`${n.title||n.objective||n.id} · ${state.label}`:`Phase ${i+1} · ${n.id} · ${n.title||n.objective||"New phase"} · Edit phase`} onClick={()=>onSelect(n.id)}><small>Phase {i+1} · {n.id}</small><strong>{n.title||n.objective||"New phase"}</strong>{state&&<span className="fe15-node-status">{state.label}</span>}</button>:<div><small>Phase {i+1} · {n.id}</small><strong>{n.title||n.objective||"New phase"}</strong>{state&&<span className="fe15-node-status">{state.label}</span>}</div>}
          <small title={(n.depends_on||[]).join(", ")}>{(n.depends_on||[]).length?"After "+n.depends_on.join(", "):"No declared dependencies"}{n.run_if?" · Conditional":""}</small>
        </div>;})}
      </div>
    </div>
    <small>{mode==="dag_v1"?"Arrows are declared prerequisites; edge color reflects the destination node’s recorded status. Same-level nodes may be independently scheduled. Only recorded states establish execution.":"Serial execution order (top to bottom). Arrows are additional declared dependencies, not parallel execution."}</small>
  </section>;
}
// A graph is a local draft, never a change to a digest-bound server proposal.
export function WorkflowGraphDraft({record,origin,onClose,onPrepared}){
  const state=useWorkspaceState();
  const canRequestDag=record.plan.execution_mode==="dag_v1"||record.durable_dag_preview_enabled===true||state.nativeCapabilities.durable_dag_preview_enabled===true;
  const [mode,setMode]=React.useState(record.plan.execution_mode==="dag_v1"?"dag_v1":"serial");
  const [nodes,setNodes]=React.useState(()=>record.plan.phases.map((p,i)=>({id:typeof p.id==="string"?p.id:"phase_"+(i+1),objective:p.objective,depends_on:Array.isArray(p.depends_on)?p.depends_on:[],wait_after_previous_minutes:p.wait_after_previous_minutes||0,wait_after_previous_seconds:p.wait_after_previous_seconds||0,waitUnit:p.wait_after_previous_seconds>0?"seconds":"minutes",chainSource:p.tool_chain?JSON.stringify(p.tool_chain,null,2):"",required_artifact_names:Array.isArray(p.required_artifact_names)?p.required_artifact_names:[],expected_answer:typeof p.expected_answer==="string"?p.expected_answer:"",required_tool_steps:Array.isArray(p.required_tool_steps)?p.required_tool_steps:[],wait_after_dependencies_seconds:p.wait_after_dependencies_seconds||0,conditionSource:p.run_if?JSON.stringify(p.run_if,null,2):""})));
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
  const add=()=>{let i=1;while(nodes.some(n=>n.id==="phase_"+i))i++;const id="phase_"+i;setNodes(old=>[...old,{id,objective:"",depends_on:old.length?[old.at(-1).id]:[],wait_after_previous_minutes:0,wait_after_previous_seconds:0,waitUnit:"minutes",chainSource:"",required_artifact_names:[],expected_answer:"",required_tool_steps:[],wait_after_dependencies_seconds:0,conditionSource:""}]);setSelected(id);};
  const reorder=(from,to)=>{const i=nodes.findIndex(n=>n.id===from),j=nodes.findIndex(n=>n.id===to);if(i<0||j<0||i===j)return;const next=[...nodes];const [node]=next.splice(i,1);next.splice(j,0,node);if(next.some((n,k)=>n.depends_on.some(d=>!next.slice(0,k).some(p=>p.id===d)))){setError("Remove or change dependencies before reordering.");return;}setNodes(next);setError("");};
  const move=offset=>{const i=nodes.findIndex(n=>n.id===selected),j=i+offset;if(j>=0&&j<nodes.length)reorder(selected,nodes[j].id);};
  const parsedCondition=n=>{
    if(!n.conditionSource.trim())return null;
    const condition=JSON.parse(n.conditionSource);
    if(!condition||Object.keys(condition).sort().join(",")!=="equals,path,phase_id"||!n.depends_on.includes(condition.phase_id)||!Array.isArray(condition.path)||condition.path.length>12||!condition.path.every(k=>typeof k==="string"&&k.length>0||Number.isInteger(k)&&k>=0)||typeof condition.equals!=="boolean")throw Error("Condition must reference a declared parent, a JSON path, and true or false.");
    return condition;
  };
  const pureTools=new Set(["workflow_clock","workflow_value","workflow_compare","workflow_sum","workflow_assert","workflow_table","workflow_dataset"]);
  const chainFor=n=>{
    if(!n.chainSource.trim())return null;
    const chain=JSON.parse(n.chainSource);
    if(!chain||!Array.isArray(chain.steps)||chain.steps.length<1||chain.steps.length>12||!chain.steps.every(s=>s&&typeof s.id==="string"&&typeof s.tool==="string")||new Set(chain.steps.map(s=>s.id)).size!==chain.steps.length||!chain.result||typeof chain.result.source!=="string")throw Error("Invalid tool chain in "+n.id);
    if(mode==="dag_v1"&&(chain.monitor_condition!=null||chain.monitor_key!=null||!chain.steps.every(step=>pureTools.has(step.tool))))throw Error("DAG preview requires pure deterministic tools only.");
    if(!n.required_tool_steps.every(id=>chain.steps.some(s=>s.id===id)))throw Error("Required receipt step is not in the tool chain.");
    return chain;
  };
  function validAdvanced(n){
    try{
      const chain=chainFor(n);
      if(mode==="dag_v1"){parsedCondition(n);return Boolean(chain&&(n.expected_answer.trim()||n.required_tool_steps.length)&&!n.required_artifact_names.some(x=>x.trim())&&!n.wait_after_previous_minutes&&!n.wait_after_previous_seconds);}
      return !n.conditionSource.trim()&&!n.wait_after_dependencies_seconds;
    }catch{return false;}
  }
  const valid=Boolean(objective.trim()&&timing.trim()&&nodes.length>=1&&nodes.length<=6&&nodes.every((n,i)=>n.objective.trim()&&workflowPhaseTiming(n)!==null&&(i>0||workflowPhaseTiming(n).value===0)&&n.depends_on.length<=5&&new Set(n.depends_on).size===n.depends_on.length&&n.depends_on.every(d=>nodes.slice(0,i).some(p=>p.id===d))&&validAdvanced(n)&&(mode==="serial"||canRequestDag&&trigger==="once"&&Number.isInteger(n.wait_after_dependencies_seconds)&&n.wait_after_dependencies_seconds>=0&&n.wait_after_dependencies_seconds<=604800&&(!n.wait_after_dependencies_seconds||n.depends_on.length>0))));
  const prepare=()=>{
    if(!active||!valid||workspaceState.session!==scope.current||workspaceState.conversationId!==origin.conversationId)return;
    let phases;
    try{phases=nodes.map(({chainSource,expected_answer,waitUnit,conditionSource,wait_after_dependencies_seconds,...n})=>{const tool_chain=chainFor({...n,chainSource});return {...n,...(mode==="dag_v1"?{wait_after_previous_seconds:0,wait_after_previous_minutes:0,wait_after_dependencies_seconds,run_if:parsedCondition({...n,conditionSource})}:{}),required_artifact_names:n.required_artifact_names.map(x=>x.trim()).filter(Boolean),expected_answer:expected_answer.trim()||null,...(tool_chain?{tool_chain}:{})};});}catch(e){setError("Correct the deterministic chain or condition JSON: "+e.message);return;}
    const message="Prepare a NEW workflow proposal for review, without scheduling or modifying an existing proposal or registered workflow. Use this graph and trigger; re-evaluate all available tool contracts, bindings, output acceptance and current permissions. Do not assume previously authorized scope is reusable.\n"+JSON.stringify({objective,execution_mode:mode,trigger:{type:trigger,detail:timing},phases},null,2);
    if(message.length>12000){setError("Draft is too long for the composer. Shorten the phase instructions.");return;}
    if(workspaceState.draft?.trim()&&!window.confirm("Replace your current unsent chat draft?"))return;
    setWorkspaceDraft(message);if(onPrepared)onPrepared();else{document.getElementById("message-input")?.focus();onClose();}
  };
  return <section className="fe15-workflow-editor" aria-label="Workflow graph editor">
    <p>Draft changes only. Preparing a revision does not schedule work or alter the frozen proposal. The agent must validate the new graph and issue a fresh review.</p>
    <label>Workflow objective<textarea maxLength={4000} value={objective} onChange={e=>setObjective(e.target.value)}/></label>
    <label>Trigger type<select value={trigger} onChange={e=>setTrigger(e.target.value)}><option value="once">One time / delayed</option><option value="recurring">Recurring schedule</option><option value="event">Supported event trigger</option></select></label><label>Schedule or timing<input maxLength={200} value={timing} onChange={e=>setTiming(e.target.value)}/></label>
    <p>Drag phases to reorder, or use the keyboard-accessible move controls. Lines show declared dependencies. The server validates capability and scheduling support. Set the first phase timing using the schedule, not a wait after a previous phase.</p>
    <label>Execution mode<select value={mode} onChange={e=>setMode(e.target.value)}><option value="serial">Sequential phases</option>{canRequestDag&&<option value="dag_v1">Dependency-based deterministic preview</option>}</select></label>
    {mode==="dag_v1"&&<p role="note">Request a one-time dependency-based workflow using deterministic, pure tool chains only (workflow clock, value, compare, sum, assert, table and dataset). General agent, Computer, connector and recurring parallel execution are not supported by this preview. Server validation is required; no execution is implied.</p>}
    <WorkflowDependencyGraph mode={mode} nodes={nodes} selected={selected} onSelect={id=>{setSelected(id);setError("");}} onReorder={reorder}/>
    {selectedNode&&<fieldset><legend>Edit selected phase</legend><label>Phase instructions<textarea maxLength={2000} value={selectedNode.objective} onChange={e=>patch({objective:e.target.value})}/></label>{mode==="serial"?<><label>Wait after previous phase<input type="number" min="0" max={selectedNode.waitUnit==="seconds"?604800:10080} step="1" value={selectedNode.waitUnit==="seconds"?selectedNode.wait_after_previous_seconds:selectedNode.wait_after_previous_minutes} onChange={e=>{const value=e.target.value===""?0:Number(e.target.value);patch(selectedNode.waitUnit==="seconds"?{wait_after_previous_seconds:value,wait_after_previous_minutes:0}:{wait_after_previous_minutes:value,wait_after_previous_seconds:0});}}/></label><label>Wait unit<select value={selectedNode.waitUnit} onChange={e=>{const unit=e.target.value;const seconds=(selectedNode.wait_after_previous_seconds||0)+(selectedNode.wait_after_previous_minutes||0)*60;if(unit==="minutes"&&seconds%60!==0){setError("This delay cannot be represented as whole minutes. Keep seconds or edit the delay first.");return;}setError("");patch({waitUnit:unit,wait_after_previous_seconds:unit==="seconds"?seconds:0,wait_after_previous_minutes:unit==="minutes"?seconds/60:0});}}><option value="minutes">Minutes</option><option value="seconds">Seconds</option></select></label></>:<><label>Wait after prerequisites finish (seconds)<input type="number" min="0" max="604800" step="1" value={selectedNode.wait_after_dependencies_seconds} onChange={e=>patch({wait_after_dependencies_seconds:Number(e.target.value)})}/></label><label>Optional branch condition JSON<textarea spellCheck={false} maxLength={1000} placeholder={'{"phase_id":"phase_1","path":["matched"],"equals":true}'} value={selectedNode.conditionSource} onChange={e=>patch({conditionSource:e.target.value})}/></label><p>Use the ID of a declared dependency and a boolean result path. A false condition skips the branch; failed prerequisites block dependent work.</p></>}
    <label>Required output filenames (one per line)<textarea maxLength={1000} value={selectedNode.required_artifact_names.join("\n")} onChange={e=>patch({required_artifact_names:e.target.value.split("\n").slice(0,5)})}/></label><label>Expected answer<textarea maxLength={2000} value={selectedNode.expected_answer} onChange={e=>patch({expected_answer:e.target.value})}/></label><label>Required successful tool step IDs (one per line)<textarea maxLength={1000} value={selectedNode.required_tool_steps.join("\n")} onChange={e=>patch({required_tool_steps:e.target.value.split("\n").map(x=>x.trim()).filter(Boolean).slice(0,12)})}/></label><details open={mode==="dag_v1"||undefined}><summary>Advanced deterministic tool chain</summary><p>Optional exact tool, arguments, bindings, conditions and result references. The server reviews capabilities and permissions before scheduling.</p><label>Tool chain JSON<textarea spellCheck={false} maxLength={8000} value={selectedNode.chainSource} onChange={e=>patch({chainSource:e.target.value})}/></label></details><div>Dependencies {nodes.slice(0,nodes.findIndex(n=>n.id===selected)).map(n=><label key={n.id}><input type="checkbox" checked={selectedNode.depends_on.includes(n.id)} onChange={e=>patch({depends_on:e.target.checked?[...selectedNode.depends_on,n.id]:selectedNode.depends_on.filter(id=>id!==n.id)})}/> {n.id}</label>)}</div>
    <div className="dz-workflow-review-actions"><button type="button" onClick={()=>move(-1)} disabled={nodes[0].id===selected}>Move earlier</button><button type="button" onClick={()=>move(1)} disabled={nodes.at(-1).id===selected}>Move later</button><button type="button" onClick={remove} disabled={nodes.length===1}>Remove phase</button></div></fieldset>}
    <p>{!valid?"Complete instructions and valid dependencies before preparing. DAG preview requires pure tool chains, acceptance checks (expected answer or required successful steps), no files or serial waits; clear incompatible fields in the other mode before switching.":""}</p><div className="dz-workflow-review-actions"><button type="button" disabled={nodes.length>=6} onClick={add}>Add phase</button><button type="button" disabled={!active||!valid} onClick={prepare}>Prepare revised proposal in chat</button><button type="button" onClick={onClose}>Cancel edits</button></div>{error&&<p role="alert">{error}</p>}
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
    <p>Proposal only — nothing has been scheduled by this review.</p>{plan.execution_mode==="dag_v1"&&<p>Dependency-based deterministic preview. Only approved pure tool chains are eligible; execution is not yet recorded.</p>}
    <h3>{plan.objective}</h3>
    <dl><dt>Timing</dt><dd>{timing}</dd><dt>Review expires</dt><dd>{new Date(record.expires_at).toLocaleString()}</dd><dt>Delivery</dt><dd>This conversation</dd><dt>Scope</dt><dd>{plan.attachment_ids.length} selected attachments · {plan.mcp_connection_ids.length} selected app connections · Computer {plan.allow_computer?"allowed":"not requested"} · Metered media {plan.allow_media?"allowed":"not requested"}</dd></dl>
    {!editing&&<WorkflowDependencyGraph mode={plan.execution_mode==="dag_v1"?"dag_v1":"serial"} nodes={plan.phases}/>}
    <ol>{plan.phases.map((phase,i)=><li key={i}>{phase.objective}{workflowPhaseTiming(phase)?.value>0&&<small> · Wait {workflowTimingLabel(workflowPhaseTiming(phase))} after previous phase</small>}{plan.execution_mode==="dag_v1"&&phase.wait_after_dependencies_seconds>0&&<small> · Wait {phase.wait_after_dependencies_seconds} seconds after prerequisites</small>}{phase.run_if&&<small> · Conditional on {phase.run_if.phase_id}</small>}{phase.tool_chain?.steps?.filter(step=>step.tool==="appearance_update").map(step=><div key={step.id}><strong>Account appearance change</strong><pre>{JSON.stringify(step.arguments?.patch||{},null,2)}</pre></div>)}</li>)}</ol>
    {latest&&!expired&&!dismissed&&<button type="button" disabled={!eligible||editing} onClick={()=>setEditing(true)}>Edit workflow graph</button>}{editing&&<WorkflowGraphDraft record={record} origin={origin} onClose={()=>setEditing(false)}/>}
    <details><summary>Full frozen plan and permissions</summary><pre>{JSON.stringify({kind:record.kind,plan,cron:record.cron,expires_at:record.expires_at},null,2)}</pre></details>
    {error&&<p role="alert">{error}</p>}
    {dismissed?<p role="status">Review dismissed locally. No confirmation was sent.</p>:expired?<p role="status">This proposal expired. Ask for a new review.</p>:!latest?<p>Historical proposal. Check subsequent messages for its outcome.</p>:<div className="dz-workflow-review-actions"><button type="button" disabled={!eligible||editing} onClick={confirm}>Confirm schedule</button><button type="button" disabled={state.sending} onClick={()=>setDismissed(true)}>Dismiss review</button></div>}
  </section>;
}
