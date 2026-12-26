import React,{useCallback,useEffect,useRef,useState} from "react";
import {requestJson,useWorkspaceState,workspaceState,patchWorkspace} from "./runtime.jsx";

// Shared exact-action review for the native apps workspace and generated
// panels. All authority-bearing fields originate from the authenticated
// approval store, never the model's widget schema.
const ROUTE="/dz/internal/mcp/actions";
const uuid=v=>typeof v==="string"&&/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(v);
const digest=v=>typeof v==="string"&&/^[a-f0-9]{64}$/.test(v);
const object=v=>v!==null&&typeof v==="object"&&!Array.isArray(v);
const text=v=>typeof v==="string"&&v.length<=1024;
const escapeControls=v=>String(v).replace(/[\u007f-\u009f\u200b-\u200f\u202a-\u202e\u2060-\u206f]/g,ch=>"\\u"+ch.charCodeAt(0).toString(16).padStart(4,"0"));
const validQuestion=q=>{
  const schema=q?.schema,props=schema?.properties;
  if(!object(q)||!Number.isInteger(q.round)||q.round<1||q.round>3||!text(q.message)||!object(schema)||schema.type!=="object"||schema.additionalProperties!==false||!object(props)||!Array.isArray(schema.required))return false;
  const entries=Object.entries(props);
  if(!entries.length||entries.length>8||!schema.required.every(k=>typeof k==="string"&&Object.hasOwn(props,k)))return false;
  return entries.every(([name,v])=>/^[A-Za-z][A-Za-z0-9_.-]{0,63}$/.test(name)&&object(v)&&(!Object.hasOwn(v,"title")||text(v.title))&&(!Object.hasOwn(v,"description")||text(v.description))&&(
    v.type==="boolean"||v.type==="integer"&&Number.isInteger(v.minimum)&&Number.isInteger(v.maximum)&&v.minimum>=-1000000&&v.maximum<=1000000&&v.minimum<=v.maximum||
    v.type==="string"&&Array.isArray(v.enum)&&v.enum.length>=1&&v.enum.length<=20&&v.enum.every(text)&&new Set(v.enum).size===v.enum.length
  ));
};
function validAction(a){
  if(!object(a)||!uuid(a.action_id)||!digest(a.approval_digest)||!text(a.provider_id)||!text(a.tool_name)||!text(a.account_label)||!text(a.connection_id)||!text(a.state)||!Number.isFinite(Date.parse(a.expires_at))||!object(a.arguments)||!Array.isArray(a.required_scopes)||!a.required_scopes.every(text))return false;
  try{return JSON.stringify(a.arguments,null,2).length<=131072;}catch{return false;}
}
// Browser lock is supplementary; server claim/digest/owner/live grant checks
// are authoritative. No automatic replay of ambiguous external effects.
const inFlight=new Set();
const reviewedRead=a=>a?.provider_read===true;
const completedCopy=a=>reviewedRead(a)?"Provider read result received.":
  a?.provider_id==="googlegmail"&&a?.tool_name==="send_message"&&a?.receipt?.sent_readback?.status==="sent_metadata_verified"?
    "Gmail Sent metadata verified for the exact returned message. Body, attachment bytes and recipient delivery are not independently verified.":
    "Provider response received. External effect not independently verified.";

const receiptState=a=>reviewedRead(a)&&["rejected","uncertain","unconfirmed"].includes(a.state)?"Read failed":a.state;
function sameContext(ctx,s){
  return Boolean(ctx?.session&&s.firstParty&&s.session===ctx.session&&s.session.nativeChatEnabled!==false&&(!ctx.inline||uuid(ctx.conversationId)&&s.conversationId===ctx.conversationId&&s.selectionVersion===ctx.selectionVersion&&!s.archiveSelected));
}

function ElicitationForm({action,busy,onApprove,onCancel}){
  const [answers,setAnswers]=useState({});
  const schema=action.question?.schema;
  if(!validQuestion(action.question))return <><p role="alert">Unsupported question. Reject this action.</p><button type="button" disabled={busy} onClick={onCancel}>Stop continuation</button></>;
  const props=Object.entries(schema.properties);
  const choice=props.length===1&&props[0][0]==="approval_choice"&&props[0][1].type==="string"?props[0][1]:null;
  if(choice&&Array.isArray(choice.enumNames)&&choice.enumNames.length===choice.enum.length&&choice.enumNames.every(text)){
    return <section className="dz-center-stack" aria-label="Provider approval">
      <strong>{escapeControls(action.provider_id)} · {escapeControls(action.tool_name)}</strong>
      <p style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{escapeControls(action.question.message)}</p>
      <b>{escapeControls(choice.title||"Choose a provider approval option")}</b>
      <div className="dz-center-row-actions">{choice.enum.map((value,index)=><button key={value} type="button" disabled={busy||Date.parse(action.expires_at)<=Date.now()} onClick={()=>onApprove({approval_choice:value})}>{escapeControls(choice.enumNames[index])}</button>)}</div>
      <small>Choices are provided by the connected service. Always-allow options can change future approval behavior.</small>
    </section>;
  }
  const ready=(schema.required||[]).every(name=>Object.hasOwn(answers,name))&&props.every(([name,spec])=>{
    if(!Object.hasOwn(answers,name))return true;
    const value=answers[name];
    return spec.type==="boolean"?typeof value==="boolean":spec.type==="integer"?Number.isInteger(value)&&value>=spec.minimum&&value<=spec.maximum:spec.type==="string"&&spec.enum.includes(value);
  });
  const update=(name,value)=>setAnswers(old=>{const next={...old};if(value===undefined)delete next[name];else next[name]=value;return next;});
  return <section className="dz-center-stack" aria-label="Provider question">
    <strong>External provider question · Round {action.question.round}</strong>
    <p>{action.question.message}</p>
    <p>Review this question and the original action. Your selections will be sent to the connected provider. Never enter credentials or verification codes.</p>
    {props.map(([name,spec])=><label key={name}>{spec.title||name}{(schema.required||[]).includes(name)?" (required)":""}
      {spec.description&&<small>{spec.description}</small>}
      {spec.type==="integer"?<input type="number" min={spec.minimum} max={spec.maximum} step="1" disabled={busy} value={answers[name]??""} onChange={e=>update(name,e.target.value===""?undefined:Number(e.target.value))}/>:
       <select disabled={busy} value={!Object.hasOwn(answers,name)?"":spec.type==="boolean"?String(answers[name]):String(spec.enum.indexOf(answers[name]))}
         onChange={e=>update(name,e.target.value===""?undefined:spec.type==="boolean"?e.target.value==="true":spec.enum[Number(e.target.value)])}>
         <option value="">Choose…</option>{spec.type==="boolean"?<><option value="true">Yes</option><option value="false">No</option></>:spec.enum.map((value,i)=><option key={i} value={String(i)}>{value}</option>)}
       </select>}
    </label>)}
    <div className="dz-center-row-actions"><button type="button" disabled={busy||!ready||Date.parse(action.expires_at)<=Date.now()} onClick={()=>onApprove(answers)}>Submit answers and continue once</button>
      <button type="button" disabled={busy} onClick={onCancel}>Stop continuation</button></div>
  </section>;
}

export function McpActionReview({inline=false,origin,targetActionId=null,inbox=false,continueTask=false,embeddedApp=false,onDecision,resumeParent,resumeId}){
  const s=useWorkspaceState();
  const ctx=inline?origin?{...origin,inline:true}:null:{session:s.session,inline:false};
  const available=sameContext(ctx,s)&&(targetActionId===null||uuid(targetActionId));
  const latest=useRef(null);latest.current=available?ctx:null;
  const generation=useRef(0),read=useRef(null);
  const [snapshot,setSnapshot]=useState(null),[error,setError]=useState(""),[busy,setBusy]=useState(false),[loading,setLoading]=useState(false);
  const current=()=>sameContext(latest.current,workspaceState);
  const refresh=useCallback(async()=>{
    const start=latest.current;
    if(!sameContext(start,workspaceState)||read.current)return;
    const g=generation.current,c=new AbortController();read.current=c;
    setLoading(true);setError("");setSnapshot(null);
    try{
      const data=await requestJson(ROUTE,{signal:c.signal});
      if(typeof data?.enabled!=="boolean"||!Array.isArray(data.actions)||data.actions.length>25||!data.actions.every(validAction)||new Set(data.actions.map(a=>a.action_id)).size!==data.actions.length)throw Error("Invalid approval response");
      if(!c.signal.aborted&&g===generation.current&&sameContext(start,workspaceState)){
        setSnapshot({session:start.session,conversationId:start.conversationId,selectionVersion:start.selectionVersion,enabled:data.enabled,actions:data.actions});
        patchWorkspace({nativeApprovalSummary:{session:start.session,status:data.enabled?"current":"unavailable",pending:data.actions.filter(a=>a.state==="pending").length,checkedAt:new Date().toISOString()}});
      }
    }catch{
      if(!c.signal.aborted&&g===generation.current&&sameContext(start,workspaceState)){
        setError("Action approvals unavailable. Refresh to check the recorded state.");
        patchWorkspace({nativeApprovalSummary:{session:start.session,status:"unavailable",pending:null}});
      }
    }finally{if(read.current===c){read.current=null;setLoading(false);}}
  },[]);
  useEffect(()=>{
    generation.current++;setSnapshot(null);setError("");setBusy(false);setLoading(false);
    if(available&&(!inline||embeddedApp))void refresh();
    return()=>{generation.current++;read.current?.abort();read.current=null;};
  },[available,s.session,origin?.conversationId,origin?.selectionVersion,inline,targetActionId,embeddedApp,refresh]);
  const view=available&&snapshot&&snapshot.session===s.session&&(!inline||snapshot.conversationId===s.conversationId&&snapshot.selectionVersion===s.selectionVersion)?snapshot:null;
  const visibleActions=view?.actions.filter(a=>targetActionId===null||a.action_id===targetActionId)||[];
  const pending=visibleActions.filter(a=>a.state==="pending");
  const recent=visibleActions.filter(a=>a.state!=="pending");
  const grouped=!inline&&targetActionId===null;
  const decide=async(action,decision,answers)=>{
    const start=latest.current,g=generation.current;
    if(!sameContext(start,workspaceState)||!view?.enabled||busy||loading||inFlight.has(action.action_id)||!["approve","cancel"].includes(decision)||!visibleActions.includes(action)||action.state!=="pending"||!validAction(action))return;
    if(decision==="approve"){
      if(Date.parse(action.expires_at)<=Date.now()||action.question&&!validQuestion(action.question)||Boolean(action.question)!==(answers!==undefined))return;
      if(!embeddedApp&&!(action.question?.schema?.properties?.approval_choice&&answers?.approval_choice!==undefined)&&!window.confirm(action.question?"Send these exact answers and continue the original external action once?":continueTask?"Execute this exact reviewed action once and continue the current task?":"Execute this exact reviewed external action once?"))return;
    }
    if(!current()||g!==generation.current||inFlight.has(action.action_id))return;
    inFlight.add(action.action_id);setBusy(true);setError("");
    patchWorkspace({nativeApprovalSummary:{session:start.session,status:"stale",pending:null}});
    try{
      const result=await requestJson(ROUTE+"/"+encodeURIComponent(action.action_id)+"/"+decision,{method:"POST",body:decision==="approve"?{approval_digest:action.approval_digest,...(answers===undefined?{}:{answers})}:undefined});
      if(!validAction(result)||result.action_id!==action.action_id)throw Error("Invalid action receipt");
      if(g===generation.current&&sameContext(start,workspaceState)){
        setSnapshot(old=>old?{...old,actions:old.actions.map(a=>a.action_id===result.action_id?result:a)}:old);
        if(embeddedApp&&targetActionId===result.action_id)onDecision?.(result);
        await refresh();
        if(continueTask&&inline&&targetActionId===result.action_id&&decision==="approve"&&result.state==="completed"&&sameContext(start,workspaceState)&&!workspaceState.sending&&!workspaceState.recoveryLocked&&!workspaceState.runLimitReached&&typeof workspaceState.resumeConnection==="function"){
          if(!workspaceState.resumeConnection(resumeParent,resumeId,start))setError("Action completed. The original request cannot be resumed here; send an explicit follow-up if needed.");
        }
      }
    }catch{
      if(g===generation.current&&sameContext(start,workspaceState)){
        setError(reviewedRead(action)?"Read result unavailable. Refresh to check the recorded result; do not repeat an approval response.":"Action outcome unconfirmed. Refresh before making another request; inspect the provider if needed.");
        setSnapshot(old=>old?{...old,actions:old.actions.map(a=>a.action_id===action.action_id?{...a,state:"unconfirmed"}:a)}:old);
      }
    }finally{inFlight.delete(action.action_id);if(g===generation.current)setBusy(false);}
  };
  if(!inbox&&!inline&&!view?.enabled&&!error&&!loading)return null;
  return <section className="dz-center-stack" aria-label="External action approvals">
    <div className="dz-center-section-header"><h3>{grouped?"Pending actions"+(view?.enabled?" ("+pending.length+")":""):"Action review"}</h3>{available&&<button type="button" disabled={busy||loading} onClick={()=>void refresh()}>{inline&&!view&&!error?"Load action reviews":"Refresh actions"}</button>}</div>
    {inline&&<p className="v4-generated-caption">{targetActionId?"Review the exact action referenced by the recorded conversation receipt.":"Account-wide external action review. Only real recorded approvals can be executed. Review every argument; this panel is not limited to the current conversation."}</p>}
    {inbox&&<p>Review each exact provider operation. Up to 25 recent account records are returned; this is not an exhaustive historical list.</p>}
    {!available&&<p role="status">Action review is unavailable in this view.</p>}
    {loading&&<p role="status">Reading action approval records…</p>}
    {error&&<p role="alert">{error}</p>}
    {view&&!view.enabled&&<p>External action approvals are unavailable.</p>}
    {view?.enabled&&!visibleActions.length&&<p>{targetActionId?"The exact action was not returned. Check the Approvals workspace.":"No external action requests returned."}</p>}
    {view?.enabled&&grouped&&pending.length===0&&<p>No pending approvals.</p>}
    {view?.enabled&&(grouped?pending:visibleActions).map(action=><section className="dz-center-row" key={action.action_id}>
      <div className="dz-center-row-body">
        <strong>{escapeControls(action.provider_id)} · {escapeControls(action.tool_name)}</strong>
        <small>{escapeControls(action.account_label)} · {escapeControls(action.connection_id)} · {receiptState(action)} · expires {new Date(action.expires_at).toLocaleString()}</small>
        {action.state==="pending"&&<p>Review every argument before approving. Approval applies to this exact operation only.</p>}
        <pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{escapeControls(JSON.stringify(action.arguments,null,2))}</pre>
        <small>Required scopes: {action.required_scopes.map(escapeControls).join(", ")}</small>
        {action.state==="completed"&&<p>{completedCopy(action)}</p>}
        {reviewedRead(action)&&["rejected","uncertain","unconfirmed"].includes(action.state)&&<p>No read result was confirmed. This was a read, not a mutation. Do not repeat an approval response.</p>}{!reviewedRead(action)&&["uncertain","unconfirmed"].includes(action.state)&&<p>Outcome uncertain. Inspect the provider before requesting another action.</p>}
        {action.state==="pending"&&action.question&&<ElicitationForm key={action.approval_digest} action={action} busy={busy||loading} onApprove={answers=>void decide(action,"approve",answers)} onCancel={()=>void decide(action,"cancel")}/>}
        {action.state==="pending"&&!action.question&&<div className="dz-center-row-actions">
          <button type="button" disabled={busy||loading||Date.parse(action.expires_at)<=Date.now()} onClick={()=>void decide(action,"approve")}>{continueTask?"Approve and continue task":"Approve once"}</button>
          <button type="button" disabled={busy||loading} onClick={()=>void decide(action,"cancel")}>Reject</button>
        </div>}
      </div>
    </section>)}
    {view?.enabled&&grouped&&recent.length>0&&<details className="dz-action-history"><summary>Recent action history ({recent.length})</summary>{recent.map(action=><details key={action.action_id}><summary>{escapeControls(action.provider_id)} · {escapeControls(action.tool_name)} <small>{receiptState(action)} · expires {new Date(action.expires_at).toLocaleString()}</small></summary><small>{escapeControls(action.account_label)}</small>{action.state==="completed"&&<p>{completedCopy(action)}</p>}{reviewedRead(action)&&["rejected","uncertain","unconfirmed"].includes(action.state)&&<p>No read result was confirmed. This was a read, not a mutation. Do not repeat an approval response.</p>}{!reviewedRead(action)&&["uncertain","unconfirmed"].includes(action.state)&&<p>Outcome uncertain. Inspect the provider before requesting another action.</p>}<pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{escapeControls(JSON.stringify(action.arguments,null,2))}</pre></details>)}</details>}
  </section>;
}
