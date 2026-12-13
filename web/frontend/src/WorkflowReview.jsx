import React from "react";
import {UiIcon} from "./UiIcon.jsx";
import {useWorkspaceState} from "./runtime.jsx";
import {validWorkflowReview} from "./transcript-store.js";

export function WorkflowReview({row,origin,latest}){
  const state=useWorkspaceState();
  const [dismissed,setDismissed]=React.useState(false),[error,setError]=React.useState(""),[now,setNow]=React.useState(Date.now);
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
  const timing=record.kind==="cron"?record.cron.expression_utc+" (UTC), up to "+record.cron.max_runs+" occurrences within "+record.cron.days+" days":plan.start_at?new Date(plan.start_at).toLocaleString():plan.start_after_minutes+" minutes after confirmation";
  return <section className="dz-workflow-review" aria-label="Review workflow proposal">
    <header><UiIcon name="tasks" size={20}/><strong>{record.kind==="cron"?"Review recurring task":"Review scheduled task"}</strong></header>
    <p>Proposal only — nothing has been scheduled by this review.</p>
    <h3>{plan.objective}</h3>
    <dl><dt>Timing</dt><dd>{timing}</dd><dt>Review expires</dt><dd>{new Date(record.expires_at).toLocaleString()}</dd><dt>Delivery</dt><dd>This conversation</dd><dt>Scope</dt><dd>{plan.attachment_ids.length} selected attachments · {plan.mcp_connection_ids.length} selected app connections · Computer {plan.allow_computer?"allowed":"not requested"} · Metered media {plan.allow_media?"allowed":"not requested"}</dd></dl>
    <ol>{plan.phases.map((phase,i)=><li key={i}>{phase.objective}{phase.wait_after_previous_minutes>0&&<small> · Wait {phase.wait_after_previous_minutes} minutes after previous phase</small>}{phase.tool_chain?.steps?.filter(step=>step.tool==="appearance_update").map(step=><div key={step.id}><strong>Account appearance change</strong><pre>{JSON.stringify(step.arguments?.patch||{},null,2)}</pre></div>)}</li>)}</ol>
    <details><summary>Full frozen plan and permissions</summary><pre>{JSON.stringify({kind:record.kind,plan,cron:record.cron,expires_at:record.expires_at},null,2)}</pre></details>
    {error&&<p role="alert">{error}</p>}
    {dismissed?<p role="status">Review dismissed locally. No confirmation was sent.</p>:expired?<p role="status">This proposal expired. Ask for a new review.</p>:!latest?<p>Historical proposal. Check subsequent messages for its outcome.</p>:<div className="dz-workflow-review-actions"><button type="button" disabled={!eligible} onClick={confirm}>Confirm schedule</button><button type="button" disabled={state.sending} onClick={()=>setDismissed(true)}>Dismiss review</button></div>}
  </section>;
}
