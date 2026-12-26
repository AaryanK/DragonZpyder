import {WorkflowDependencyGraph,WorkflowGraphDraft,workflowDependencyKind} from "./WorkflowReview.jsx";
import React,{useCallback,useEffect,useRef,useState} from "react";
import {UiIcon} from "./UiIcon.jsx";
import {NativeTriggers} from "./NativeTriggers.jsx";
import {requestJson,useWorkspaceState,workspaceState} from "./runtime.jsx";

// Owner-scoped readback and explicit cancellation. No guessed progress,
// client scheduling, legacy tool execution, or caller-selected user ID.
const validId=id=>typeof id==="string"&&/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(id);
async function requestGoal(id=null,cancel=false,signal) {
  if(id!==null&&!validId(id))throw Error("Invalid goal identifier.");
  try{return await requestJson("/dz/v2/personal/goals"+(id?"/"+id:"")+(cancel?"/cancel":""),{method:cancel?"POST":"GET",signal});}
  catch(e){if([404,503].includes(e.status))throw Error("Goal management is unavailable for this session.");throw e;}
}
const stamp=v=>typeof v==="string"&&Number.isFinite(Date.parse(v))?new Date(v).toLocaleString():"Time unavailable";
const label=v=>({uncertain:"Result not yet verified",outcome_unconfirmed:"Result not yet verified",inflight:"Running (last recorded)",active:"Scheduled",preparing:"Preparing",blocked:"Needs attention",completed:"Completed",cancelled:"Cancelled",failed:"Failed"})[v]||(typeof v==="string"&&v?v.replace(/_/g," "):"Unknown");
const meaningfulTitle=value=>typeof value==="string"&&value.trim()&&!/^(?:goal|workflow)\s+[a-f0-9-]{8,}$/i.test(value.trim())?value.trim():"";
const activityTitle=(item,kind)=>meaningfulTitle(item.objective)||meaningfulTitle(item.title)||(kind==="goal"&&meaningfulTitle(item.conversation_title)?`Scheduled goal · ${meaningfulTitle(item.conversation_title)}`:kind==="goal"?"Scheduled goal":"Untitled workflow");
// Short labels are display-only; the original objective remains searchable and inspectable.
const taskLabel=(item,kind)=>{const full=activityTitle(item,kind);const title=meaningfulTitle(item.title);const value=title&&title.length<=90?title:full;return value.length<=100?value:value.slice(0,97).trimEnd()+"…";};
async function requestWorkflow(id=null,signal,action=false){
  const stop=action===true,resume=action==="resume";
  if(id!==null&&!validId(id))throw Error("Invalid workflow identifier.");
  try{return await requestJson("/dz/v2/personal/workflows"+(id?"/"+id:"")+(stop?"/cancel":resume?"/resume":""),{method:stop||resume?"POST":"GET",signal});}
  catch(e){if(e.name==="AbortError")throw e;throw Error(stop?"Cancellation was not confirmed.":resume?"Resume was not confirmed. Check the recorded state.":"Native workflow status is unavailable.");}
}
async function connectorGrantRequest(goal,method="GET",body){
  if(!validId(goal)||!["GET","POST","DELETE"].includes(method))throw Error("Invalid workflow grant request.");
  const data=await requestJson("/dz/v2/personal/workflows/"+encodeURIComponent(goal)+"/connector-grant",{method,body});
  if(!data||data.goal_id!==goal)throw Error("Workflow connector grant request was not confirmed.");
  return data;
}
function ConnectorGrantPanel({detail,onChange,session}){
  const goal=detail.goal_id;
  const [review,setReview]=useState(null),[selected,setSelected]=useState({}),[hours,setHours]=useState("24"),
    [busy,setBusy]=useState(false),[error,setError]=useState("");
  const lock=useRef(false);
  const run=async work=>{if(lock.current||workspaceState.session!==session)return;lock.current=true;setBusy(true);setError("");
    try{await work();}catch(e){setError(e.message);}finally{lock.current=false;setBusy(false);}};
  const load=()=>run(async()=>{const p=await connectorGrantRequest(goal);
    if(!Array.isArray(p.accounts)||!p.accounts.length||!p.plan||!p.review_digest)throw Error("Invalid grant review.");
    setReview(p);setSelected({});});
  const toggle=(account,name,checked)=>setSelected(old=>({...old,[account]:checked?
    [...new Set([...(old[account]||[]),name])]:(old[account]||[]).filter(x=>x!==name)}));
  const approve=()=>run(async()=>{
    const expiry=Number(hours),selections=review.accounts.map(a=>({connection_id:a.connection_id,tool_names:selected[a.connection_id]||[]}));
    if(!Number.isInteger(expiry)||expiry<1||expiry>720||selections.some(s=>!s.tool_names.length))throw Error("Choose at least one exact read per account and an expiry from 1 to 720 hours.");
    if(!window.confirm("Allow this exact finite workflow to access these selected read tools without an open browser session until its expiry?"))return;
    await connectorGrantRequest(goal,"POST",{review_digest:review.review_digest,expiry_hours:expiry,selections});
    setReview(null);await onChange();
  });
  const revoke=()=>run(async()=>{
    if(!window.confirm("Revoke access and stop this workflow? Completed operations cannot be undone."))return;
    await connectorGrantRequest(goal,"DELETE");setReview(null);await onChange();
  });
  const grant=detail.connector_grant;
  if(!grant&&!detail.connector_grant_available)return null;
  return <section className="dz-center-stack" aria-label="Unattended connector permissions">
    <h4>Connector permissions</h4>
    {error&&<p role="alert">{error}</p>}
    {grant?<><p>Grant: {grant.state} · expires {stamp(grant.expires_at)}</p>
      {grant.accounts.map(a=><div key={a.connection_id}><strong>{a.label||a.connection_id}</strong><p>{a.tool_names.join(", ")}</p></div>)}
      {["active","inflight"].includes(detail.state)&&grant.state!=="revoked"&&<button disabled={busy} type="button" onClick={()=>void revoke()}>Revoke and stop workflow</button>}</>:
      <><p>By default, a workflow needs its original live session. You may separately grant this unstarted workflow selected read capabilities. No external writes or initial file access.</p>
      {!review&&<button type="button" disabled={busy} onClick={()=>void load()}>Review unattended connector access</button>}
      {review&&<><p>Review the full frozen workflow plan and select the exact allowed read tools. A selected tool can receive any valid read arguments within the provider's authorized scopes.</p>
        <pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{JSON.stringify(review.plan,null,2).replace(/[\u007f-\u009f\u200b-\u200f\u202a-\u202e\u2060-\u206f]/g,ch=>"\\u"+ch.charCodeAt(0).toString(16).padStart(4,"0"))}</pre>
        {review.accounts.map(a=><fieldset disabled={busy} key={a.connection_id}><legend>{a.label||a.provider_id} · {a.connection_id}</legend>
          <p>OAuth scopes: {a.granted_scopes.join(", ")}</p>{a.tool_names.map(name=><label key={name}><input type="checkbox" checked={(selected[a.connection_id]||[]).includes(name)} onChange={e=>toggle(a.connection_id,name,e.target.checked)}/> {name}</label>)}</fieldset>)}
        <label>Expires after (hours)<input type="number" min="1" max="720" step="1" value={hours} onChange={e=>setHours(e.target.value)}/></label>
        <div className="dz-center-row-actions"><button type="button" disabled={busy} onClick={()=>void approve()}>Approve exact workflow access</button><button type="button" disabled={busy} onClick={()=>setReview(null)}>Cancel review</button></div></>}</>}
  </section>;
}
// Receipt-first execution projection. Legacy cursor metadata is not a per-node running or failed receipt.
const nodeLabels={pending:"Queued",ready:"Ready",running:"Running",waiting:"Waiting",completed:"Completed",failed:"Failed",blocked:"Blocked",skipped:"Skipped",cancelled:"Cancelled",unknown:"Not recorded",verified:"Acceptance verified",recorded:"Receipt recorded",serial_current:"Current serial phase",serial_pending:"Not yet recorded"};
const validTime=value=>typeof value==="string"&&Number.isFinite(Date.parse(value));
// Python serializes UTC timestamps with up to microsecond precision. Preserve
// sub-millisecond evidence for pure chains; Date.parse alone rounds it away.
const micros=value=>{if(!validTime(value))return null;const fraction=value.match(/\.(\d{1,6})(?=Z$|[+-]\d{2}:\d{2}$)/)?.[1]||"";return Date.parse(value)*1000+Number(fraction.padEnd(6,"0").slice(3));};
const executionElapsed=(start,end)=>{const a=micros(start),b=micros(end);return a===null||b===null||b<a?"Not recorded":b-a<1000000?((b-a)/1000).toFixed(3)+" ms":elapsed(start,end);};
const exactStamp=value=>validTime(value)?value:"Time unavailable";
const elapsed=(start,end)=>{
  if(!validTime(start)||!validTime(end)||Date.parse(end)<Date.parse(start))return "Not recorded";
  const seconds=(Date.parse(end)-Date.parse(start))/1000;
  return seconds<60?seconds.toFixed(1)+" s":Math.floor(seconds/60)+"m "+Math.floor(seconds%60)+"s";
};
const terminalNodeStates=["completed","failed","blocked","skipped","cancelled"];
// Settled means terminal, not necessarily successful. A green bar requires
// an authoritative completed run and complete, consistent node evidence;
// intentional skips are not failures, and an all-skipped run is neutral.
const dagProgressState=(workflow,counts,total,settled)=>{
  if(["failed","blocked"].includes(workflow.state)||(counts?.failed||0)>0||(counts?.blocked||0)>0)return "failed";
  if(workflow.state==="cancelled"||(counts?.cancelled||0)>0)return "cancelled";
  if(workflow.state==="completed")return counts&&settled===total&&(counts.completed||0)+(counts.skipped||0)===total&&(counts.completed||0)>0?"completed":"unknown";
  if(workflow.cancel_requested)return "waiting";
  if((counts?.running||0)>0||workflow.state==="inflight")return "running";
  return workflow.state==="active"||workflow.state==="preparing"?"waiting":"unknown";
};
function WorkflowListProgress({workflow:x}){
  if(!Number.isInteger(x.completed_phases)||!Number.isInteger(x.total_phases)||x.total_phases<=0||x.completed_phases<0||x.completed_phases>x.total_phases)return null;
  if(x.execution_mode!=="dag_v1")return <><progress aria-label="Completed workflow phases" value={x.completed_phases} max={x.total_phases}/><small>{x.completed_phases} of {x.total_phases} phases recorded</small></>;
  const counts=x.node_status_counts;
  const valid=counts&&typeof counts==="object"&&!Array.isArray(counts)&&Object.entries(counts).every(([key,count])=>[...terminalNodeStates,"pending","running"].includes(key)&&Number.isSafeInteger(count)&&count>=0)&&Object.values(counts).reduce((n,count)=>n+count,0)===x.total_phases&&(counts.completed||0)===x.completed_phases;
  const settled=valid?terminalNodeStates.reduce((n,key)=>n+(counts[key]||0),0):null;
  if(settled===null||settled!==x.settled_nodes)return <><progress aria-label="Successful workflow steps" data-node-state={dagProgressState(x,null,x.total_phases,null)} value={x.completed_phases} max={x.total_phases}/><small>{x.completed_phases} of {x.total_phases} steps successful · open details for settled states</small></>;
  return <><progress aria-label="Settled workflow nodes" data-node-state={dagProgressState(x,counts,x.total_phases,settled)} value={settled} max={x.total_phases}/><small>{settled} of {x.total_phases} steps settled · {counts.completed||0} successful{terminalNodeStates.slice(1).filter(key=>counts[key]>0).map(key=>" · "+counts[key]+" "+key).join("")}</small></>;
}

const nodeDiagnosticHelp={
  dag_branch_failed:"A branch failed. Inspect the failed node and its attempts.",
  dag_dependency_failed:"A prerequisite failed. Inspect that prerequisite before attempting another run.",
  dag_dependency_skipped:"A prerequisite was skipped; this branch did not execute.",
  dag_condition_false:"The recorded condition was false; skipping this node is expected.",
  dag_condition_invalid:"Review the frozen condition and referenced prerequisite result.",
  dag_retry_exhausted:"The attempt limit was reached. Review prior attempts and effects before deciding on a new run.",
  dag_lease_expired:"The scheduler lease expired. A lease is not proof the action finished; reconcile before repeating.",
  dag_node_timeout:"The execution exceeded its deadline. Inspect the attempt timing and reconcile uncertain effects.",
  dag_authority_unavailable:"The required authority was unavailable. Review the relevant permission before creating a new run.",
  dag_receipt_integrity_failure:"The persisted receipt did not pass its integrity check; do not infer successful execution.",
  dag_receipt_gap:"The required receipt is missing. Verify the execution outcome before retrying.",
  dag_effect_outcome_unconfirmed:"An external effect is unconfirmed. Reconcile it with the provider before repeating any write.",
  dag_pure_receipt_unconfirmed:"The node receipt was not confirmed; inspect its attempt and scheduler evidence.",
  dag_chain_failed:"The planned tool chain failed. Inspect the recorded attempt and tool-step receipt.",
  chain_step_failed:"A tool step failed. Review the attempt and recorded successful step IDs to locate the incomplete work.",
  dag_node_failed:"A node failed. Inspect the attempt and prerequisite record before trying again.",
};
const reviewedNodeCode=value=>typeof value==="string"&&/^(?:dag_|chain_|workflow_)[a-z0-9_]{1,72}$/.test(value)?value:null;
const relationLabel=kind=>kind==="value"?"Declared value reference":kind==="condition"?"Declared condition reference":"Order only";
function compactRecordedValue(report){
  if(!report||!Object.hasOwn(report,"chain_output"))return null;
  try{const json=JSON.stringify(report.chain_output);return typeof json==="string"&&json.length<=240?json:null;}catch{return null;}
}
function WorkflowExecutionInspector({detail}){
  const nodes=Array.isArray(detail.phase_plan)?detail.phase_plan:[];
  const dag=detail.execution_mode==="dag_v1",legacy=detail.execution_mode==null||detail.execution_mode==="serial";
  const [selected,setSelected]=useState(null),[nodeQuery,setNodeQuery]=useState(""),[nodeFilter,setNodeFilter]=useState("All");
  const receipts=Array.isArray(detail.phase_receipts)?detail.phase_receipts:[];
  const states=new Map(nodes.map((node,i)=>{
    const receipt=receipts.find(r=>r.phase_id===node.id);
    const observed=Array.isArray(detail.node_states)?detail.node_states.find(r=>r.phase_id===node.id):null;
    let state="unknown";
    if(dag)state=observed&&Object.hasOwn(nodeLabels,observed.state)&&!["verified","recorded","serial_current","serial_pending"].includes(observed.state)?observed.state:"unknown";
    else if(legacy)state=receipt?.report?.acceptance_verified===true?"verified":receipt?"recorded":detail.state==="inflight"&&i===detail.completed_phases?"serial_current":"serial_pending";
    // A recorded future due time explains a pending node without inventing
    // scheduler execution. Retain the canonical pending state for counts.
    const waiting=dag&&state==="pending"&&validTime(observed?.due_at)&&Date.parse(observed.due_at)>Date.now();
    return [node.id,{state,displayState:waiting?"waiting":state,label:waiting?"Waiting for scheduled time":nodeLabels[state],receipt,observed}];
  }));
  const chosen=nodes.find(n=>n.id===selected)||nodes.find(n=>states.get(n.id).state==="failed")||nodes.find(n=>states.get(n.id).state==="blocked")||nodes.find(n=>states.get(n.id).state==="running")||nodes.find(n=>states.get(n.id).receipt)||nodes[0];
  const current=chosen&&states.get(chosen.id);
  const counts=Object.create(null);
  states.forEach(s=>{counts[s.state]=(counts[s.state]||0)+1;});
  const settled=dag?["completed","failed","blocked","skipped","cancelled"].reduce((n,k)=>n+(counts[k]||0),0):Array.from(states.values()).filter(s=>s.receipt).length;
  const report=current?.receipt?.report;
  const query=nodeQuery.trim().toLowerCase(),matches=nodes.filter(node=>{const state=states.get(node.id);const group=nodeFilter==="All"||nodeFilter==="Issues"&&["failed","blocked"].includes(state.state)||nodeFilter==="Running"&&["running","serial_current"].includes(state.state)||nodeFilter==="Waiting"&&["waiting","approval_required","ready","pending","serial_pending"].includes(state.displayState)||nodeFilter==="Successful"&&["completed","verified"].includes(state.state)||nodeFilter==="Skipped"&&["skipped","cancelled"].includes(state.state)||nodeFilter==="Not recorded"&&["unknown","recorded"].includes(state.state);return group&&[node.title,node.objective,node.id,state.label,reviewedNodeCode(state.observed?.error_code)].some(v=>typeof v==="string"&&v.toLowerCase().includes(query));});
  const matchingIds=nodeFilter==="All"&&!query?null:new Set(matches.map(node=>node.id));
  const diagnostic=reviewedNodeCode(current?.observed?.error_code),compactValue=compactRecordedValue(report);
  // The parent lease's timestamps are not proof of actual execution. Only
  // bounded server attempt receipts include the measured chain interval.
  const attempts=dag&&Array.isArray(detail.node_attempts)?detail.node_attempts.slice(0,12).filter(a=>a&&typeof a.attempt_ref==="string"&&/^att_[a-f0-9]{32}$/.test(a.attempt_ref)&&Number.isInteger(a.attempt_number)&&a.attempt_number>=1&&a.attempt_number<=2):[];
  const chosenAttempts=attempts.filter(a=>a.phase_id===chosen?.id);
  const recordedIntervals=attempts.filter(a=>micros(a.execution_started_at)!==null&&micros(a.execution_finished_at)!==null&&micros(a.execution_finished_at)>=micros(a.execution_started_at));
  const overlap=recordedIntervals.some((a,i)=>recordedIntervals.slice(i+1).some(b=>a.phase_id!==b.phase_id&&Math.max(micros(a.execution_started_at),micros(b.execution_started_at))<Math.min(micros(a.execution_finished_at),micros(b.execution_finished_at))));
  if(!nodes.length)return <section className="fe15-execution-inspector" aria-label="Workflow execution analysis"><h4>No recorded phase plan</h4><p>No phase plan was returned. The scheduler status may still be available; refresh phase receipts for updated evidence.</p></section>;
  return <section className="fe15-execution-inspector" aria-label="Workflow execution analysis">
    <header className="fe15-run-heading"><div><strong>{dag?"Dependency-based workflow":legacy?"Sequential workflow":"Unrecognized workflow mode"}</strong><p>{dag?"Dependency-ready execution · last recorded node states":legacy?"Legacy serial cursor · receipt-based evidence":"No execution-mode evidence is available for this record"}</p></div><span className="fe15-run-disposition" data-node-state={detail.state==="failed"||detail.state==="blocked"?"failed":detail.state==="completed"?"completed":detail.state==="inflight"?"running":"pending"}>{label(detail.state)}</span></header>
    <div className="fe15-execution-progress" aria-live="polite">
      <label>Recorded progress <progress aria-label="Settled workflow nodes" data-node-state={dag?dagProgressState(detail,counts,nodes.length,settled):undefined} value={Math.min(settled,nodes.length)} max={nodes.length}/></label>
      <strong>{Math.min(settled,nodes.length)} / {nodes.length} {dag?"settled":"receipts"}</strong>{dag&&<span>{counts.completed||0} successful{counts.skipped? " · "+counts.skipped+" skipped":""}</span>}
      <ul aria-label="Recorded node status counts">{Object.entries(counts).map(([state,count])=><li key={state} data-node-state={state}><span aria-hidden="true" className="fe15-state-dot"/>{nodeLabels[state]}: {count}</li>)}</ul>
    </div>
    <div className="fe15-execution-workbench"><div className="fe15-run-diagram">
    <div className="fe15-inspector-filters"><label>Find a step<input type="search" value={nodeQuery} maxLength={120} onChange={e=>setNodeQuery(e.target.value)} placeholder="Name, state or error code"/></label><label>Step status<select value={nodeFilter} onChange={e=>setNodeFilter(e.target.value)}>{[["All","All steps"],["Issues","Failed / blocked"],["Running","Running"],["Waiting","Waiting / queued"],["Successful","Successful"],["Skipped","Skipped / cancelled"],["Not recorded","Not recorded"]].map(([value,name])=><option key={value} value={value}>{name}</option>)}</select></label>{matchingIds&&<button type="button" onClick={()=>{setNodeQuery("");setNodeFilter("All");}}>Clear filters</button>}</div>
    <WorkflowDependencyGraph mode={dag?"dag_v1":"serial"} nodes={nodes} states={states} selected={chosen?.id} onSelect={setSelected} matchingIds={matchingIds}/>
    {dag&&(counts.running||0)>1&&<p role="status">{counts.running} nodes reported running in the same recorded snapshot.</p>}
    {dag&&<p className="fe15-evidence-note">{overlap?"Recorded chain execution intervals overlap for distinct nodes (concurrent async execution, not CPU-core parallelism).":"No overlapping chain execution intervals recorded yet."} Lease claims alone are not proof of execution overlap.</p>}
    <div className="fe15-node-list" aria-label="Workflow node list">
      {matches.length?matches.map(n=><button key={n.id} type="button" aria-pressed={chosen?.id===n.id} onClick={()=>setSelected(n.id)}><span className="fe15-state-dot" data-node-state={states.get(n.id)?.displayState} aria-hidden="true"/>{n.title||n.id}<small>{states.get(n.id)?.label}</small></button>):<p role="status">No matching steps. The full dependency diagram remains visible.</p>}
    </div></div>
    {chosen&&<article className="fe15-node-detail" aria-label="Selected node details">
      <header className="fe15-node-detail-heading"><h4>{chosen.title||chosen.id}</h4><p data-node-state={current.displayState}><span className="fe15-state-dot" aria-hidden="true"/> {current.label}</p></header>
      {diagnostic&&<div className="fe15-node-diagnostic" data-node-state={current.displayState}><strong>{diagnostic}</strong><p>{nodeDiagnosticHelp[diagnostic]||"This is a recorded diagnostic. Review the node attempt and verified receipt; do not assume an unconfirmed effect can be retried safely."}</p></div>}
      {!diagnostic&&current.state==="blocked"&&<p className="fe15-node-diagnostic" data-node-state="blocked">Blocked; no exact diagnostic was returned. Inspect the prerequisites and attempt records.</p>}
      <div className="fe15-node-result-grid"><section><h5>Expected</h5><p>{typeof chosen.expected_answer==="string"&&chosen.expected_answer?chosen.expected_answer:"No explicit expected answer recorded."}</p></section><section><h5>Actual recorded result</h5><p>{typeof report?.answer==="string"&&report.answer?report.answer:report?"No answer returned":"No result returned for this node."}</p>{compactValue!==null&&<code>{compactValue}</code>}{report?.external_effect_verified===false&&<p>External effect not verified.</p>}</section></div>
      <dl>
        <dt>Node ID</dt><dd>{chosen.id}</dd><dt>Prerequisites</dt><dd>{Array.isArray(chosen.depends_on)&&chosen.depends_on.length?<ul className="fe15-node-prerequisites">{chosen.depends_on.map(id=><li key={id}><button type="button" onClick={()=>setSelected(id)} disabled={!states.has(id)}>{nodes.find(node=>node.id===id)?.title||id}</button><small>{relationLabel(workflowDependencyKind(chosen,id))} · {states.get(id)?.label||"Not recorded"}</small></li>)}</ul>:"None declared"}</dd>
        <dt>Lease claimed</dt><dd>{stamp(current.observed?.started_at)}</dd><dt>Node settled</dt><dd>{stamp(current.observed?.finished_at)}</dd>
        <dt>Lease elapsed (recorded)</dt><dd>{elapsed(current.observed?.started_at,current.observed?.finished_at)}</dd>
        <dt>Due</dt><dd>{stamp(current.observed?.due_at)}</dd><dt>Attempts</dt><dd>{Number.isInteger(current.observed?.attempts)?current.observed.attempts:"Not recorded"}</dd>
        <dt>Diagnostic</dt><dd>{diagnostic?"See recorded issue above":current.observed?.error_code?"Unclassified diagnostic":"No node diagnostic returned"}</dd>
        <dt>Phase receipt</dt><dd>{current.receipt?stamp(current.receipt.created_at):"Not returned"}</dd>
        <dt>Acceptance</dt><dd>{report?.acceptance_verified===true?"Verified":report?"Not verified":"Not recorded"}</dd>
      </dl>
      {dag&&<><h5>Recorded attempts and execution timing</h5>{chosenAttempts.length?chosenAttempts.map(a=><details key={a.attempt_ref} open><summary>Attempt {a.attempt_number} · {label(a.state)}</summary><dl><dt>Attempt reference</dt><dd>{a.attempt_ref}</dd><dt>Lease claimed</dt><dd>{stamp(a.claimed_at)}</dd><dt>Execution started</dt><dd>{exactStamp(a.execution_started_at)}</dd><dt>Execution finished</dt><dd>{exactStamp(a.execution_finished_at)}</dd><dt>Execution elapsed</dt><dd>{executionElapsed(a.execution_started_at,a.execution_finished_at)}</dd><dt>Attempt settled</dt><dd>{stamp(a.settled_at)}</dd><dt>Attempt diagnostic</dt><dd>{reviewedNodeCode(a.error_code)|| (a.error_code?"Unclassified diagnostic":"No diagnostic returned")}</dd></dl></details>):<p>No attempt receipt returned for this node.</p>}</>}
      <h5>Planned inputs and checks</h5><p>{chosen.objective||chosen.title||"No instructions returned"}</p>
      {chosen.run_if&&<p>Conditional on {chosen.run_if.phase_id} · path {JSON.stringify(chosen.run_if.path)} · equals {String(chosen.run_if.equals)}</p>}
      {chosen.wait_after_dependencies_seconds>0&&<p>Delay {chosen.wait_after_dependencies_seconds} seconds after prerequisites.</p>}
      {Array.isArray(chosen.required_artifact_names)&&chosen.required_artifact_names.length>0&&<p>Required files: {chosen.required_artifact_names.join(", ")}</p>}
      
      {Array.isArray(chosen.required_tool_steps)&&chosen.required_tool_steps.length>0&&<p>Required tool steps: {chosen.required_tool_steps.join(", ")}</p>}
      {chosen.tool_chain&&<details><summary>Frozen planned tool chain (not executed inputs)</summary><pre>{JSON.stringify(chosen.tool_chain,null,2)}</pre></details>}
      <h5>Recorded output and tool receipt</h5>
      {report?<>{Object.hasOwn(report,"chain_output")&&<details><summary>Deterministic output</summary><pre>{JSON.stringify(report.chain_output,null,2)}</pre></details>}
        <dl><dt>Tools</dt><dd>{Array.isArray(report.tool_names)&&report.tool_names.length?report.tool_names.join(", "):"Not returned"}</dd>
        <dt>Successful step IDs</dt><dd>{Array.isArray(report.successful_step_ids)&&report.successful_step_ids.length?report.successful_step_ids.join(", "):"Not returned"}</dd>
        <dt>Failed tool count</dt><dd>{Number.isInteger(report.failed_tool_count)?report.failed_tool_count:"Not returned"}</dd>
        <dt>Pending approvals</dt><dd>{Number.isInteger(report.pending_approval_count)?report.pending_approval_count:"No approval receipt returned for this node"}</dd></dl>
        {(Array.isArray(report.artifacts)?report.artifacts:[]).filter(a=>validId(a.id)&&typeof a.filename==="string").map(a=><a key={a.id} href={"/dz/v2/personal/files/"+encodeURIComponent(a.id)} download={a.filename}>{a.filename}</a>)}
      </>:<p>No output, tool or approval receipt returned for this node.</p>}
    </article>}</div>
  </section>;
}
function NativeWorkflowActivity({dashboard=false,filter="All",query="",requestedWorkflow=null,session,onClone,onDagPreviewChange}={}){
  const [items,setItems]=useState([]),[error,setError]=useState(""),[loading,setLoading]=useState(true),[detail,setDetail]=useState(null),[selected,setSelected]=useState(null),[stopTarget,setStopTarget]=useState(null),[busy,setBusy]=useState(false),[notice,setNotice]=useState("");
  const [listFresh,setListFresh]=useState(false),[detailError,setDetailError]=useState(""),[dagReason,setDagReason]=useState(null);
  const list=useRef(null),lookup=useRef(null),mounted=useRef(true),detailPanel=useRef(null),stopPanel=useRef(null),mutation=useRef(false);
  useEffect(()=>{if(selected)detailPanel.current?.scrollIntoView({block:"nearest"});},[selected]);
  useEffect(()=>{if(stopTarget)stopPanel.current?.scrollIntoView({block:"nearest"});},[stopTarget]);
  const refresh=useCallback(async()=>{
    if(list.current)return;
    const c=new AbortController();list.current=c;
    try{const r=await requestWorkflow(null,c.signal);if(!Array.isArray(r.workflows))throw Error("Invalid workflow response.");if(!c.signal.aborted){setItems(r.workflows.filter(x=>validId(x.goal_id)));setError("");setListFresh(true);onDagPreviewChange?.(r.durable_dag_preview_enabled===true);setDagReason(r.durable_dag_preview_enabled===true?null:r.durable_dag_preview_reason);}}
    catch(e){if(!c.signal.aborted){setError(e.message);setListFresh(false);onDagPreviewChange?.(false);setDagReason(null);}}
    finally{if(list.current===c)list.current=null;if(!c.signal.aborted)setLoading(false);}
  },[onDagPreviewChange]);
  useEffect(()=>{mounted.current=true;void refresh();const timer=setInterval(()=>{if(document.visibilityState==="visible")void refresh();},15000);return()=>{mounted.current=false;clearInterval(timer);list.current?.abort();list.current=null;lookup.current?.abort();};},[refresh]);
  const selectedRef=useRef(null);
  const fetchDetail=useCallback(async(id,{switchNode=false}={})=>{
    if(!validId(id)||workspaceState.session!==session)return;
    if(switchNode){selectedRef.current=id;setSelected(id);setDetail(null);setDetailError("");lookup.current?.abort();lookup.current=null;}
    else if(selectedRef.current!==id||lookup.current)return;
    const c=new AbortController();lookup.current=c;
    try{const r=await requestWorkflow(id,c.signal);if(r.goal_id!==id)throw Error("Workflow response mismatch.");if(!c.signal.aborted&&selectedRef.current===id&&workspaceState.session===session){setDetail(r);setDetailError("");}}
    catch(e){if(!c.signal.aborted&&selectedRef.current===id)setDetailError(e.message||"Phase receipts unavailable.");}
    finally{if(lookup.current===c)lookup.current=null;}
  },[session]);
  const inspect=id=>fetchDetail(id,{switchNode:selectedRef.current!==id});
  const closeDetail=()=>{selectedRef.current=null;lookup.current?.abort();lookup.current=null;setDetail(null);setSelected(null);setDetailError("");};
  useEffect(()=>{if(validId(requestedWorkflow?.id))void fetchDetail(requestedWorkflow.id,{switchNode:true});},[requestedWorkflow,fetchDetail]);
  useEffect(()=>{
    if(!selected)return;
    const update=()=>{if(document.visibilityState==="visible")void fetchDetail(selected);};
    const timer=setInterval(update,5000);
    document.addEventListener("visibilitychange",update);
    return()=>{clearInterval(timer);document.removeEventListener("visibilitychange",update);};
  },[selected,fetchDetail]);
  async function stop(){
    if(!validId(stopTarget)||busy||mutation.current||!listFresh||workspaceState.session!==session)return;
    mutation.current=true;setBusy(true);setNotice("");
    try{
      const r=await requestWorkflow(stopTarget,undefined,true);
      if(r.goal_id!==stopTarget||(!r.cancel_requested&&r.state!=="cancelled"))throw Error("Cancellation was not confirmed.");
      if(mounted.current){setNotice(r.state==="cancelled"?"Cancellation confirmed.":"Stop requested; awaiting execution settlement.");setStopTarget(null);await refresh();if(selected===r.goal_id)await inspect(r.goal_id);}
    }catch(e){if(mounted.current){setListFresh(false);setStopTarget(null);setNotice("Stop outcome not confirmed. Refresh before acting again.");}}
    finally{mutation.current=false;if(mounted.current)setBusy(false);}
  }
  async function resumeWorkflow(id){
    if(busy||mutation.current||!listFresh||workspaceState.session!==session||!validId(id)||!window.confirm("Request another scheduler wake? Only the server can determine if the existing workflow may safely resume."))return;
    mutation.current=true;setBusy(true);setNotice("");
    try{const r=await requestWorkflow(id,undefined,"resume");if(r.goal_id!==id||r.state!=="resume_dispatched")throw Error("Resume was not confirmed.");if(mounted.current){setNotice("Resume dispatched; waiting for recorded execution.");await refresh();if(selected===id)await inspect(id);}}
    catch(e){if(mounted.current){setListFresh(false);setNotice("Resume outcome not confirmed. Refresh before acting again.");}}finally{mutation.current=false;if(mounted.current)setBusy(false);}
  }
  const stateName=x=>x.cancel_requested&&["active","inflight","preparing"].includes(x.state)?"Stop requested":({active:"Scheduled / between phases",inflight:"Running (last recorded)",uncertain:"Result not yet verified",preparing:"Preparing",blocked:"Needs attention",completed:"Completed",cancelled:"Cancelled",failed:"Failed"}[x.state]||"Unknown");
  const shown=items.filter(x=>(filter==="All"||filter==="Active"&&["active","inflight","preparing"].includes(x.state)||filter==="Completed"&&x.state==="completed"||filter==="Needs attention"&&["blocked","failed","uncertain"].includes(x.state))&&activityTitle(x,"workflow").toLowerCase().includes(query.toLowerCase()));
  return <section className="dz-center-stack" aria-label="Native workflows">
    <div className="dz-center-section-header"><h3>Workflows</h3><button type="button" onClick={()=>void refresh()}>Refresh workflows</button></div>
    {loading&&<p role="status">Loading workflows…</p>}
    {error&&<p className="dz-center-error" role="alert">{error}{items.length?" Last recorded results shown.":""}</p>}
    {notice&&<p role="status">{notice}</p>}
    {dagReason&&<details><summary>Dependency-based workflow availability</summary><p>{({
      dag_preview_disabled:"The deterministic dependency-based preview is disabled on this deployment; sequential workflows remain available.",
      dag_durable_configuration_unavailable:"The native durable scheduler configuration is incomplete.",
      dag_budget_configuration_unavailable:"The required workflow budget configuration is unavailable.",
      dag_worker_auth_unavailable:"The workflow worker connection is not configured.",
      dag_ledger_missing:"The dependency ledger needs its reviewed schema migration.",
      dag_attempt_intervals_missing:"The dependency ledger needs its execution timing migration.",
      dag_ledger_schema_invalid:"The dependency ledger schema is incomplete.",
      dag_ledger_permissions_missing:"The dependency ledger permissions are unavailable.",
      dag_ledger_probe_failed:"The dependency ledger readiness check failed."
    })[dagReason]||"The dependency-based preview is unavailable."}</p></details>}
    {!loading&&!error&&!items.length&&<p className="dz-center-fineprint">No native workflows yet. Ask DragonZpyder to schedule work in chat.</p>}
    {dashboard&&!loading&&!error&&<div className="v4-stat-grid"><article><small>Scheduled / active</small><strong>{items.filter(x=>x.state==="active").length}</strong><span>Recorded workflows</span></article><article><small>Running</small><strong>{items.filter(x=>x.state==="inflight").length}</strong><span>Last recorded state</span></article><article><small>Completed</small><strong>{items.filter(x=>x.state==="completed").length}</strong><span>Returned workflows</span></article></div>}
    {dashboard&&items.length>0&&!shown.length&&<p>No matching workflows.</p>}
    {shown.length>0&&<div className={"dz-center-list"+(dashboard?" v4-product-grid":"")}>{shown.map(x=><article className={"dz-center-row dz-workflow-row"+(dashboard?" v4-task-card":"")} data-state={x.state} key={x.goal_id}><span className="dz-center-provider"><UiIcon name="tasks"/></span><div className="dz-center-row-body"><strong title={activityTitle(x,"workflow")}>{taskLabel(x,"workflow")}</strong>{taskLabel(x,"workflow")!==activityTitle(x,"workflow")&&<details className="fe15-task-objective"><summary>Full request</summary><p>{activityTitle(x,"workflow")}</p></details>}{dashboard?<><span className="v4-task-status">{stateName(x)}</span><small>Updated {stamp(x.updated_at)}</small></>:<small>{stateName(x)} · Updated {stamp(x.updated_at)}</small>}{x.scheduled_wake_at&&<small>Scheduled target: {stamp(x.scheduled_wake_at)}</small>}<WorkflowListProgress workflow={x}/>{x.blocked_reason&&<p>{label(x.blocked_reason)}</p>}</div><div className="dz-center-row-actions"><button type="button" aria-expanded={selected===x.goal_id} onClick={()=>void inspect(x.goal_id)}>Workflow details</button>{["active","inflight"].includes(x.state)&&!x.cancel_requested&&<button type="button" disabled={busy||!listFresh} onClick={()=>void resumeWorkflow(x.goal_id)}>Request resume</button>}{["active","inflight","preparing"].includes(x.state)&&!x.cancel_requested&&<button type="button" disabled={busy||!listFresh} onClick={()=>setStopTarget(x.goal_id)}>Stop workflow</button>}</div></article>)}</div>}
    {stopTarget&&<div ref={stopPanel} className="dz-center-info"><strong>Stop this workflow?</strong><p>Completed actions and files are not undone.</p><button type="button" disabled={busy} onClick={()=>setStopTarget(null)}>Keep workflow</button><button type="button" disabled={busy||!listFresh} onClick={()=>void stop()}>Confirm stop</button></div>}
    {selected&&<div ref={detailPanel} className="dz-center-detail" aria-label="Workflow execution details">
      <div className="dz-center-section-header"><h3>Workflow run</h3><div className="dz-center-row-actions"><button type="button" onClick={()=>void inspect(selected)}>Refresh phase receipts</button><button type="button" onClick={closeDetail}>Close workflow details</button></div></div>
      {detailError&&<p role="alert">{detailError}{detail?" Last recorded phase receipts shown.":""}</p>}
      {detail?<><p>{stateName(detail)} · {detail.acceptance_verified===true?"Phase acceptance checks passed":"Phase acceptance not confirmed"} · {detail.objective_verified===true?"Objective verified":"Objective not independently verified"}</p>
        <small>Server record updated: {stamp(detail.updated_at)} · auto-refresh every 5 seconds while visible</small>
        <WorkflowExecutionInspector key={detail.goal_id} detail={detail}/>
        {!detailError&&<ConnectorGrantPanel key={detail.goal_id} detail={detail} onChange={()=>inspect(detail.goal_id)} session={session}/>}
        {onClone&&!detailError&&Array.isArray(detail.phase_plan)&&detail.phase_plan.length>0&&<button type="button" onClick={()=>onClone({kind:"finite",durable_dag_preview_enabled:detail.durable_dag_preview_enabled===true,plan:{objective:detail.objective||items.find(x=>x.goal_id===detail.goal_id)?.objective||"Revise workflow",execution_mode:detail.execution_mode==="dag_v1"?"dag_v1":"serial",start_after_minutes:1,phases:detail.phase_plan.map(p=>({...p,objective:p.objective||p.title||p.id}))}})}>Create revised workflow</button>}
      </>:!detailError&&<p role="status">Loading phase receipts…</p>}
    </div>}
    <p className="dz-center-fineprint">Status refreshes while this view is open. Wake targets are shown only when recorded by the scheduler; older workflows may have no recorded time.</p>
  </section>;
}
const taskSessionKeys=new WeakMap();let taskSessionSequence=0;
export function NativeGoals(props={}){
  const {session,firstParty}=useWorkspaceState();
  if(!firstParty||!session)return <p>Sign in to read your task records.</p>;
  if(!taskSessionKeys.has(session))taskSessionKeys.set(session,++taskSessionSequence);
  return <GoalSession key={taskSessionKeys.get(session)} {...props} session={session}/>;
}
function GoalSession({dashboard=false,activityOnly=false,onNewTask,session}){
  const [dagPreview,setDagPreview]=useState(false);
  const [filter,setFilter]=useState("All"),[query,setQuery]=useState(""),[requestedWorkflow,setRequestedWorkflow]=useState(null),[graphDraft,setGraphDraft]=useState(null);
  useEffect(()=>{if(graphDraft)document.querySelector(".fe15-workflow-editor")?.scrollIntoView({block:"nearest"});},[graphDraft]);
  const openGraph=record=>setGraphDraft({record,origin:{session:workspaceState.session,conversationId:workspaceState.conversationId,selectionVersion:workspaceState.selectionVersion}});
  const [goals,setGoals]=useState([]),[detail,setDetail]=useState(null),[selected,setSelected]=useState(null),[loading,setLoading]=useState(true),[error,setError]=useState(""),[cancelTarget,setCancelTarget]=useState(null),[busy,setBusy]=useState(false),[notice,setNotice]=useState("");
  const list=useRef(null),lookup=useRef(null),mounted=useRef(true);
  const refresh=useCallback(async()=>{
    list.current?.abort();const c=new AbortController();list.current=c;
    setLoading(true);setError("");
    try{const r=await requestGoal(null,false,c.signal);if(!Array.isArray(r.goals))throw Error("Invalid goal list.");if(!c.signal.aborted)setGoals(r.goals.filter(g=>validId(g.goal_id)));}
    catch(err){if(!c.signal.aborted)setError(err.message);}
    finally{if(!c.signal.aborted)setLoading(false);}
  },[]);
  useEffect(()=>{mounted.current=true;void refresh();const timer=setInterval(()=>{if(document.visibilityState==="visible")void refresh();},15000);return()=>{mounted.current=false;clearInterval(timer);list.current?.abort();lookup.current?.abort();};},[refresh]);
  async function inspect(id){
    lookup.current?.abort();const c=new AbortController();lookup.current=c;
    setSelected(id);setDetail(null);setError("");
    try{const r=await requestGoal(id,false,c.signal);if(r.goal_id!==id)throw Error("Goal detail did not match request.");if(!c.signal.aborted)setDetail(r);}
    catch(err){if(!c.signal.aborted)setError(err.message);}
  }
  async function cancel(){
    const id=cancelTarget;if(!validId(id)||busy||workspaceState.session!==session)return;
    setBusy(true);setError("");setNotice("");
    try{const r=await requestGoal(id,true);if(r.goal_id!==id||r.state!=="cancelled")throw Error("Cancellation was not confirmed.");if(!mounted.current)return;setCancelTarget(null);setNotice("Cancellation confirmed by DragonZpyder.");await refresh();if(mounted.current&&selected===id)await inspect(id);}
    catch(err){if(mounted.current)setError(err.message);}
    finally{if(mounted.current)setBusy(false);}
  }
  const progress=g=>Number.isInteger(g.completed_wakes)&&Number.isInteger(g.total_wakes)&&g.total_wakes>0&&g.completed_wakes>=0&&g.completed_wakes<=g.total_wakes;
  return <div className="dz-center-stack">
    <div className="dz-center-intro v4-task-heading"><div><h2>{dashboard&&!activityOnly?"Tasks":"Activity"}</h2><p>{dashboard&&!activityOnly?"Schedule work in chat and manage recorded task executions.":"Track recorded workflow phases and scheduled goal executions."}</p></div>{dashboard&&!activityOnly&&onNewTask&&<button type="button" className="v4-new-task" onClick={onNewTask}><UiIcon name="plus" size={16}/> New task in chat</button>}{dashboard&&!activityOnly&&onNewTask&&<button type="button" onClick={()=>openGraph({kind:"finite",durable_dag_preview_enabled:dagPreview,plan:{objective:"",start_after_minutes:1,phases:[{id:"phase_1",objective:"",depends_on:[]}]}})}>Build workflow</button>}</div>
    {graphDraft&&<WorkflowGraphDraft record={graphDraft.record} origin={graphDraft.origin} onClose={()=>setGraphDraft(null)} onPrepared={()=>{setGraphDraft(null);onNewTask();}}/>}
    {dashboard&&<div className="v4-filter-row"><div role="group" aria-label="Task status">{["All","Active","Completed","Needs attention"].map(v=><button key={v} type="button" aria-pressed={filter===v} onClick={()=>setFilter(v)}>{v}</button>)}</div><input type="search" aria-label="Find tasks" placeholder="Find a task" value={query} onChange={e=>setQuery(e.target.value)}/></div>}
    <NativeWorkflowActivity dashboard={dashboard} filter={filter} query={query} requestedWorkflow={requestedWorkflow} session={session} onDagPreviewChange={setDagPreview} onClone={dashboard&&!activityOnly&&onNewTask?openGraph:undefined}/>
    {!activityOnly&&<NativeTriggers dashboard={dashboard} filter={filter} query={query} onOpenWorkflow={id=>{if(validId(id))setRequestedWorkflow({id});}}/>}
    <div className="dz-center-section-header"><h3>Scheduled goals</h3><button type="button" disabled={loading||busy} onClick={()=>void refresh()}>Refresh</button></div>
    {loading&&<p role="status">Loading goals…</p>}{error&&<div className="dz-center-error" role="alert">{error}</div>}{notice&&<p className="dz-center-info" role="status">{notice}</p>}
    {!loading&&!error&&!goals.length&&<div className="dz-center-empty"><strong>No goals found</strong><p>No persistent goals were returned for your Personal account.</p></div>}
    {goals.length>0&&<div className={"dz-center-list"+(dashboard?" v4-product-grid":"")}>{goals.filter(g=>(filter==="All"||filter==="Active"&&["active","inflight","preparing"].includes(g.state)||filter==="Completed"&&g.state==="completed"||filter==="Needs attention"&&["blocked","failed","uncertain"].includes(g.state))&&activityTitle(g,"goal").toLowerCase().includes(query.toLowerCase())).map(g=><article className={"dz-center-row"+(dashboard?" v4-task-card":"")} data-state={g.state} key={g.goal_id}><span className="dz-center-provider"><UiIcon name="tasks"/></span><div className="dz-center-row-body"><strong title={activityTitle(g,"goal")}>{taskLabel(g,"goal")}</strong>{taskLabel(g,"goal")!==activityTitle(g,"goal")&&<details className="fe15-task-objective"><summary>Full request</summary><p>{activityTitle(g,"goal")}</p></details>}{dashboard?<><span className="v4-task-status">{label(g.state)}</span><small>Updated {stamp(g.updated_at)}</small></>:<small>{label(g.state)} · Updated {stamp(g.updated_at)}</small>}{g.next_scheduled_wake&&<small>Next scheduled run: {stamp(g.next_scheduled_wake)}</small>}
    {progress(g)&&<><progress aria-label="Completed scheduled wakes" value={g.completed_wakes} max={g.total_wakes}/><small>{g.completed_wakes} of {g.total_wakes} scheduled wakes</small></>}{g.state==="blocked"&&g.blocked_reason&&<p>{g.blocked_reason}</p>}</div>
    <div className="dz-center-row-actions"><button type="button" onClick={()=>void inspect(g.goal_id)}>Details</button>{["preparing","active"].includes(g.state)&&<button type="button" disabled={busy} onClick={()=>setCancelTarget(g.goal_id)}>Cancel goal</button>}</div></article>)}</div>}
    {cancelTarget&&<section ref={node=>{if(node&&!node.dataset.revealed){node.dataset.revealed="true";node.scrollIntoView({block:"nearest"});}}} className="dz-center-info" aria-label="Confirm goal cancellation"><strong>Cancel this goal?</strong><p>This requests cancellation of future goal wakes. Completed actions are not undone.</p><div className="dz-center-row-actions"><button type="button" disabled={busy} onClick={()=>setCancelTarget(null)}>Keep goal</button><button type="button" disabled={busy} onClick={()=>void cancel()}>Confirm cancellation</button></div></section>}
    {selected&&<section ref={node=>{if(node&&!node.dataset.revealed){node.dataset.revealed="true";node.scrollIntoView({block:"nearest"});}}} className="dz-center-detail" aria-label="Goal execution details"><div className="dz-center-section-header"><h3>Execution receipts</h3><button type="button" onClick={()=>{lookup.current?.abort();setSelected(null);setDetail(null);}}>Close details</button></div>{detail?<><p>{label(detail.state)}</p>{Array.isArray(detail.receipts)&&detail.receipts.length?detail.receipts.map((r,i)=><div className="dz-center-row" key={i}><div className="dz-center-row-body"><strong>Wake {r.sequence} · {label(r.status)}</strong><small>{stamp(r.at)}</small>{Array.isArray(r.tool_names)&&<p>{r.tool_names.join(", ")}</p>}</div></div>):<p>No execution receipts returned.</p>}</>:!error&&<p role="status">Loading execution details…</p>}</section>}
    <p className="dz-center-fineprint">Scheduled wake counts reflect recorded executions.</p>
  </div>;
}
