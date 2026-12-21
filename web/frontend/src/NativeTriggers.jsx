import React,{useCallback,useEffect,useRef,useState} from "react";
import {requestJson,useWorkspaceState,workspaceState} from "./runtime.jsx";
import {UiIcon} from "./UiIcon.jsx";

// Manage only the existing owner-scoped trigger records. Scheduling plans are
// prepared in chat; no browser timers create work and no local status is proof
// of provider execution. Mutations require an explicit review of a fresh record.
const UUID=/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i;
const validId=v=>typeof v==="string"&&UUID.test(v);
const stamp=v=>typeof v==="string"&&Number.isFinite(Date.parse(v))?new Date(v).toLocaleString():"Not reported";
const object=v=>v!==null&&typeof v==="object"&&!Array.isArray(v);
const text=(v,max)=>typeof v==="string"&&v.trim()!==""&&v.length<=max;
const count=v=>Number.isSafeInteger(v)&&v>=0;
const SPECS=Object.freeze({
  cron:{name:"Recurring schedules",key:"crons",id:"cron_id",route:"/dz/v2/personal/crons",capability:"native_cron_enabled"},
  event:{name:"Event subscriptions",key:"subscriptions",id:"subscription_id",route:"/dz/v2/personal/event-subscriptions",capability:"native_events_enabled"}
});
const stateLabel=state=>({draft:"Draft · not active",active:"Active (recorded)",preparing:"Preparing",claimed:"Trigger claimed",scheduled:"Workflow scheduled",uncertain:"Outcome unconfirmed",cancelled:"Cancelled",expired:"Expired",revoked:"Revoked",exhausted:"Run limit reached",completed:"Completed"})[state]||"Unknown state";
const validLimit=row=>(row.max_runs===null||(count(row.max_runs)&&row.max_runs>0))&&count(row.claimed_runs)&&(row.max_runs===null||row.claimed_runs<=row.max_runs);
function validRecord(spec,row){
  if(!object(row)||!validId(row[spec.id])||!text(row.state,80)||!(row.expires_at===null||(text(row.expires_at,100)&&Number.isFinite(Date.parse(row.expires_at)))))return false;
  if(spec===SPECS.cron)return text(row.expression_utc,200)&&validLimit(row)&&(row.last_goal_id==null||validId(row.last_goal_id));
  return text(row.event_type,160)&&text(row.objective,4000)&&Array.isArray(row.filters)&&row.filters.every(object)&&Array.isArray(row.phases)&&row.phases.length>=1&&row.phases.length<=32&&row.phases.every(p=>object(p)&&text(p.id,80)&&text(p.objective,2000))&&typeof row.include_event_file==="boolean"&&text(row.authorization,120)&&(row.goal_id==null||validId(row.goal_id))&&JSON.stringify(row.phases).length<=131072&&JSON.stringify(row.filters).length<=8192;
}
const canCancel=(spec,row)=>spec===SPECS.cron?["active","preparing","uncertain"].includes(row.state):["draft","active","claimed","scheduled","uncertain"].includes(row.state);
const eventGrant=row=>row.authorization==="one_run_original_session"&&(row.max_runs===undefined||row.max_runs===1)||
  validLimit(row)&&(row.authorization==="bounded_runs_original_session"||row.authorization==="persistent_trigger_grant"&&row.duration_days===null);
const runLimit=row=>row.max_runs===null?"unlimited":row.max_runs??1;
const canConfirm=(spec,row)=>spec===SPECS.event&&row.state==="draft"&&eventGrant(row);
const canRun=(spec,row)=>spec===SPECS.cron&&row.state==="active"&&text(row.objective,4000)&&Array.isArray(row.phases)&&row.phases.length>0;
const canAct=(spec,row,action)=>action==="cancel"?canCancel(spec,row):action==="run-now"?canRun(spec,row):canConfirm(spec,row);
function inFilter(row,filter){
  if(filter==="All")return true;
  if(filter==="Active")return ["active","draft","preparing","claimed"].includes(row.state);
  if(filter==="Completed")return row.state==="completed";
  if(filter==="Needs attention")return ["uncertain","expired","revoked"].includes(row.state);
  return true;
}
function TriggerFacts({spec,row,review=false,onOpenWorkflow}){
  const cron=spec===SPECS.cron,goal=cron?row.last_goal_id:row.goal_id;
  return <>
    <small className="v4-task-status">{stateLabel(row.state)}</small>
    {cron?<><p>UTC cron expression: <code>{row.expression_utc}</code></p><small>{row.claimed_runs} of {runLimit(row)} permitted occurrences claimed (not completed runs)</small><small>Next run is not returned by the current scheduler contract.</small>{row.objective&&<p>{row.objective}</p>}{review&&Array.isArray(row.phases)&&<pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{JSON.stringify(row.phases,null,2)}</pre>}</>:<>
      <small>Event: {row.event_type}</small>
      <p>{row.objective}</p>
      <small>{eventGrant(row)?`${row.claimed_runs??0} of ${runLimit(row)} permitted events claimed under the original authorization`:"Authorization mode not recognized"}</small>
      <small>{row.include_event_file?"Includes access to the single matching event file.":"No event file access granted."}</small>
      <details open={review||undefined}><summary>Exact trigger filters and phase plan</summary><p>Filters</p><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{JSON.stringify(row.filters,null,2)}</pre><p>Phases</p><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{JSON.stringify(row.phases,null,2)}</pre></details>
    </>}
    <small>Recorded expiry: {row.expires_at===null?"No fixed expiry; until cancelled or authority revoked":stamp(row.expires_at)}</small>
    {validId(goal)&&<><small>{cron?"Last claimed workflow":"Triggered workflow"}: {goal}</small>{!review&&onOpenWorkflow&&<button type="button" onClick={()=>onOpenWorkflow(goal)}>Open recorded workflow</button>}</>}
  </>;
}
function TriggerPanel({spec,enabled,session,filter,query,dashboard,onOpenWorkflow}){
  const [offset,setOffset]=useState(0);
  const [snapshot,setSnapshot]=useState(null),[review,setReview]=useState(null),[notice,setNotice]=useState(null),[busy,setBusy]=useState(false),[reviewing,setReviewing]=useState(false);
  const read=useRef(null),detailRead=useRef(null),mutation=useRef(false),mounted=useRef(false);
  const live=()=>Boolean(session&&workspaceState.session===session&&workspaceState.firstParty);
  const data=snapshot?.session===session&&snapshot?.offset===offset?snapshot:{rows:[],state:"idle",error:"",lastChecked:null};
  const selected=review?.session===session?review:null;
  const message=notice?.session===session?notice.text:"";
  const refresh=useCallback(async()=>{
    if(!session||workspaceState.session!==session||!workspaceState.firstParty||read.current)return;
    const c=new AbortController();read.current=c;
    const current=()=>read.current===c&&!c.signal.aborted&&workspaceState.session===session&&workspaceState.firstParty;
    setSnapshot(old=>({session,offset,rows:old?.session===session&&old?.offset===offset?old.rows:[],lastChecked:old?.session===session&&old?.offset===offset?old.lastChecked:null,state:"loading",error:""}));
    try{
      const result=await requestJson(spec.route+(offset?"?offset="+offset:""),{signal:c.signal});
      const rows=result?.[spec.key];
      if(!Array.isArray(rows)||rows.length>100||!rows.every(r=>validRecord(spec,r)))throw Error("Invalid trigger records.");
      if(current())setSnapshot({session,offset,nextOffset:result.next_offset===offset+100?result.next_offset:null,rows,state:"ready",error:"",lastChecked:new Date().toISOString()});
    }catch(e){
      if(current())setSnapshot(old=>({session,offset,rows:old?.session===session&&old?.offset===offset?old.rows:[],lastChecked:old?.session===session&&old?.offset===offset?old.lastChecked:null,state:"unavailable",error:e.message||"Could not read trigger records."}));
    }finally{if(read.current===c)read.current=null;}
  },[session,spec,offset]);
  useEffect(()=>{
    mounted.current=true;setReview(null);setNotice(null);setReviewing(false);
    if(enabled)void refresh();
    const timer=enabled?setInterval(()=>{if(document.visibilityState==="visible")void refresh();},15000):null;
    return()=>{mounted.current=false;if(timer)clearInterval(timer);read.current?.abort();read.current=null;detailRead.current?.abort();detailRead.current=null;};
  },[session,enabled,refresh]);
  async function prepare(row,action){
    if(!live()||busy||reviewing||data.state!=="ready"||!validId(row[spec.id]))return;
    if(!canAct(spec,row,action))return;
    detailRead.current?.abort();const c=new AbortController();detailRead.current=c;
    setReview(null);setNotice(null);setReviewing(true);
    try{
      const fresh=await requestJson(spec.route+"/"+encodeURIComponent(row[spec.id]),{signal:c.signal});
      if(!validRecord(spec,fresh)||fresh[spec.id]!==row[spec.id]||!canAct(spec,fresh,action))throw Error("The recorded state changed or cannot be reviewed. Refresh before acting.");
      if(live()&&!c.signal.aborted&&detailRead.current===c)setReview({session,action,row:fresh,requestId: action==="run-now"?crypto.randomUUID():null});
    }catch(e){if(live()&&!c.signal.aborted)setNotice({session,text:e.message||"Review unavailable."});}
    finally{if(detailRead.current===c){detailRead.current=null;if(mounted.current)setReviewing(false);}}
  }
  async function apply(){
    if(!selected||!live()||busy||mutation.current)return;
    const {row,action}=selected,id=row[spec.id];
    if(!validId(id)||!canAct(spec,row,action))return;
    mutation.current=true;setBusy(true);setNotice(null);
    try{
      const receipt=await requestJson(spec.route+"/"+encodeURIComponent(id)+"/"+action,{method:"POST",body:action==="run-now"?{request_id:selected.requestId}:undefined});
      if(!live())return;
      if(receipt?.[spec.id]!==id||(action==="cancel"?receipt.state!=="cancelled":action==="run-now"?receipt.state!=="scheduled":!["active","claimed","scheduled"].includes(receipt.state)))throw Error("Outcome not confirmed.");
      const resultText=action==="run-now"?"Run dispatched. This is a real occurrence;  execution is not confirmed.":action==="confirm"?"Event activation recorded. This does not confirm workflow execution.":spec===SPECS.cron?
        "Recurring schedule cancelled locally. "+(receipt.hatchet_delete_confirmed===true?"Scheduler deletion confirmed.":"Scheduler deletion not confirmed.")+" In-flight work may continue.":"Event subscription cancellation confirmed. Earlier work is not undone.";
      if(mounted.current){setNotice({session,text:resultText});setReview(null);await refresh();}
    }catch(e){
      if(live()&&mounted.current){setNotice({session,text:"Outcome not confirmed. Refresh recorded state before trying again."});setReview(null);await refresh();}
    }finally{mutation.current=false;if(mounted.current)setBusy(false);}
  }
  const shown=data.rows.filter(row=>inFilter(row,filter)&&[row.objective,row.event_type,row.expression_utc,row[spec.id],stateLabel(row.state)].some(v=>typeof v==="string"&&v.toLowerCase().includes(query.trim().toLowerCase())));
  return <section className="dz-center-stack" aria-label={spec.name}>
    <div className="dz-center-section-header"><h3>{spec.name}</h3><button type="button" disabled={data.state==="loading"||busy} onClick={()=>void refresh()}>{data.state==="idle"?"Load ":"Refresh "}{spec.name.toLowerCase()}</button></div>
    {!enabled&&<p className="dz-center-fineprint">New trigger readiness is not reported as enabled. You may still request recorded status; no new work is created by loading.</p>}
    {data.state==="loading"&&<p role="status">Reading {spec.name.toLowerCase()}…</p>}
    {data.state==="unavailable"&&<p role="alert" className="dz-center-error">{data.error}{data.lastChecked?" · Last verified records shown; current state unavailable.":""}</p>}
    {data.state==="ready"&&!data.rows.length&&<p>No {spec.name.toLowerCase()} returned. Request new work in chat.</p>}
    {message&&<p role="status" className="dz-center-info">{message}</p>}
    {reviewing&&<p role="status">Reading exact trigger record for review…</p>}
    {shown.length>0&&<div className={"dz-center-list"+(dashboard?" v4-product-grid":"")}>{shown.map(row=><article key={row[spec.id]} className={"dz-center-row"+(dashboard?" v4-task-card":"")}>
      <span className="dz-center-provider"><UiIcon name="tasks"/></span><div className="dz-center-row-body"><strong>{spec===SPECS.cron?"Recurring schedule":row.event_type}</strong><TriggerFacts spec={spec} row={row} onOpenWorkflow={onOpenWorkflow}/></div>
      <div className="dz-center-row-actions">{canRun(spec,row)&&<button type="button" disabled={data.state!=="ready"||busy||reviewing} onClick={()=>void prepare(row,"run-now")}>Review run now</button>}{canConfirm(spec,row)&&<button type="button" disabled={data.state!=="ready"||busy||reviewing} onClick={()=>void prepare(row,"confirm")}>Review event activation</button>}{canCancel(spec,row)&&<button type="button" disabled={data.state!=="ready"||busy||reviewing} onClick={()=>void prepare(row,"cancel")}>Review cancellation</button>}</div>
    </article>)}</div>}
    {data.rows.length>0&&!shown.length&&<p>No matching {spec.name.toLowerCase()}.</p>}
    {selected&&<section className="dz-center-detail" aria-label="Exact trigger review">
      <h4>{selected.action==="confirm"?"Review event authorization":selected.action==="run-now"?"Review immediate execution":"Review trigger cancellation"}</h4>
      <p>Record: {selected.row[spec.id]}</p><TriggerFacts spec={spec} row={selected.row} review/>
      <p>{selected.action==="confirm"?`Activating this exact draft allows ${selected.row.max_runs===null?"unlimited":"up to "+runLimit(selected.row)} matching event(s) to schedule work ${selected.row.duration_days===null?"until cancelled or authority revoked":"within "+(selected.row.duration_days??30)+" days while your original session remains authorized"}.`:selected.action==="run-now"?"This immediately starts a real occurrence of the approved plan, including authorized effects. It consumes a run if the schedule has a cap.": "Cancellation does not undo completed work. An already claimed workflow may continue."}</p>
      <div className="dz-center-row-actions"><button type="button" disabled={busy} onClick={()=>setReview(null)}>Close review</button><button type="button" disabled={busy||data.state==="unavailable"} onClick={()=>void apply()}>{selected.action==="confirm"?"Confirm event activation":selected.action==="run-now"?"Run approved workflow now":"Confirm cancellation"}</button></div>
    </section>}
    <div className="dz-center-row-actions">{offset>0&&<button type="button" disabled={busy||data.state==="loading"} onClick={()=>setOffset(Math.max(0,offset-100))}>Previous page</button>}{data.nextOffset!=null&&<button type="button" disabled={busy||data.state==="loading"} onClick={()=>setOffset(data.nextOffset)}>Next page</button>}</div>
    <p className="dz-center-fineprint">Up to 100 owner-scoped records per page. Recorded trigger status is not independent proof of execution.</p>
  </section>;
}
export function NativeTriggers({dashboard=false,filter="All",query="",onOpenWorkflow}){
  const s=useWorkspaceState();
  if(!s.firstParty||!s.session)return null;
  return <><TriggerPanel spec={SPECS.cron} enabled={s.nativeCapabilities.native_cron_enabled===true} session={s.session} dashboard={dashboard} filter={filter} query={query} onOpenWorkflow={onOpenWorkflow}/><TriggerPanel spec={SPECS.event} enabled={s.nativeCapabilities.native_events_enabled===true||s.nativeCapabilities.native_library_events_enabled===true} session={s.session} dashboard={dashboard} filter={filter} query={query} onOpenWorkflow={onOpenWorkflow}/></>;
}
