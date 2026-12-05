import React from "react";
import {requestJson,useWorkspaceState,workspaceState} from "./runtime.jsx";

// Fixed, reviewed projections; model data never supplies a route, identifier,
// query, credential, method, transformation, executable action or destination.
const id=v=>typeof v==="string"&&/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(v);
const count=v=>Number.isSafeInteger(v)&&v>=0;
const clean=(v,max=160)=>typeof v==="string"?v.replace(/[\u0000-\u001f\u007f-\u009f\u200b-\u200f\u202a-\u202e\u2060-\u206f]/g," ").trim().slice(0,max):"";
const states=Object.freeze({active:"Scheduled / between phases",inflight:"Running (last recorded)",preparing:"Preparing",blocked:"Needs attention",uncertain:"Result unconfirmed",completed:"Completed",cancelled:"Cancelled",failed:"Failed"});
const stamp=v=>typeof v==="string"&&Number.isFinite(Date.parse(v))?new Date(v).toLocaleString():"Time unavailable";
function list(value,key,valid,project){
  if(!Array.isArray(value?.[key]))throw Error("Invalid source response.");
  const rows=value[key];
  const accepted=rows.filter(x=>x&&typeof x==="object"&&valid(x));
  if(accepted.length!==rows.length)throw Error("Invalid source response.");
  return {rows:accepted.slice(0,10).map(project),more:accepted.length>10||value.next_offset!=null};
}
export const LIVE_SOURCES=Object.freeze({
  workflows:Object.freeze({name:"Native workflows",surface:"tasks",route:"/dz/v2/personal/workflows",note:"Recorded workflow states, not a live execution probe. Showing up to 10 returned records.",project:r=>list(r,"workflows",x=>id(x.goal_id)&&typeof x.state==="string",x=>({label:clean(x.objective)||clean(x.title)||"Workflow",detail:(x.cancel_requested&&["active","inflight","preparing"].includes(x.state)?"Stop requested":Object.hasOwn(states,x.state)?states[x.state]:"Unknown state")+(count(x.completed_phases)&&count(x.total_phases)&&x.total_phases>0&&x.completed_phases<=x.total_phases?" · "+x.completed_phases+" / "+x.total_phases+" phases recorded":"")}))}),
  files:Object.freeze({name:"Personal file library",surface:"library",route:"/dz/v2/personal/files",note:"Published file metadata only, not computer filesystem contents. Showing up to 10 returned records.",project:r=>list(r,"files",x=>id(x.id)&&typeof x.filename==="string"&&["generated","upload"].includes(x.direction),x=>({label:clean(x.filename)||"File",detail:(x.direction==="generated"?"Generated":"Uploaded")+(count(x.size)?" · "+x.size.toLocaleString()+" bytes":"")}))}),
  projects:Object.freeze({name:"Personal projects",surface:"projects",route:"/dz/v2/personal/projects",note:"Recorded project folders and returned chat counts. Showing up to 10 returned records.",project:r=>list(r,"projects",x=>id(x.id)&&typeof x.name==="string"&&Array.isArray(x.conversations),x=>({label:clean(x.name)||"Project",detail:x.conversations.length+" returned chats"}))}),
  computer:Object.freeze({name:"Computer allocation ledger",surface:"computer",route:"/dz/v2/personal/computer/allocations",note:"Owner allocation accounting; not live machine, CPU or storage telemetry.",project:r=>{
    if(r?.source!=="owner_allocation_ledger"||r.live_runtime_verified!==false||!["reserved","active","uncertain","retained"].every(k=>count(r[k]))||r.retained>r.active||!Number.isFinite(Date.parse(r.observed_at)))throw Error("Invalid allocation response.");
    return {metrics:[["Reserved",r.reserved],["Active records",r.active],["Uncertain cleanup",r.uncertain],["Retained leases",r.retained]],observed:stamp(r.observed_at)};
  }}),
  connections:Object.freeze({name:"Connected apps",surface:"connections",route:"/dz/internal/mcp/connections",note:"Reviewed active connection metadata only. No connector content, scopes, credentials or provider calls. Showing up to 10 returned records.",project:r=>{
    if(!Array.isArray(r?.connections))throw Error("Invalid connection response.");
    const active=r.connections.filter(x=>x?.status==="active");
    return list({connections:active},"connections",x=>typeof x.connection_id==="string"&&/^c[a-f0-9]{30}$/.test(x.connection_id)&&typeof x.provider_id==="string",x=>({label:clean(x.label)||clean(x.provider_id)||"Connected app",detail:clean(x.provider_id)+" · Active account record"}));
  }})
});
export const validLiveSource=source=>typeof source==="string"&&Object.hasOwn(LIVE_SOURCES,source);
function sameOrigin(origin,state){
  return Boolean(origin&&state.firstParty&&state.session&&state.session===origin.session&&id(origin.conversationId)&&state.conversationId===origin.conversationId&&state.selectionVersion===origin.selectionVersion&&!state.archiveSelected&&state.session.nativeChatEnabled!==false);
}
export function LiveRecords({source,origin,onNavigate}){
  const s=useWorkspaceState();
  const available=sameOrigin(origin,s);
  const spec=validLiveSource(source)?LIVE_SOURCES[source]:null;
  const request=React.useRef(null);
  const [snapshot,setSnapshot]=React.useState(null),[busy,setBusy]=React.useState(false),[error,setError]=React.useState("");
  // Data is view-local and cleared on session, conversation or surface changes.
  React.useEffect(()=>{
    setSnapshot(null);setBusy(false);setError("");
    return()=>{request.current?.abort();request.current=null;};
  },[source,origin?.session,origin?.conversationId,origin?.selectionVersion,available]);
  const current=snapshot&&available&&snapshot.session===s.session&&snapshot.conversationId===s.conversationId&&snapshot.selectionVersion===s.selectionVersion&&snapshot.source===source?snapshot:null;
  const load=async()=>{
    if(!spec||!sameOrigin(origin,workspaceState)||request.current)return;
    const controller=new AbortController();request.current=controller;setBusy(true);setSnapshot(null);setError("");
    const timer=setTimeout(()=>controller.abort(),15000);
    try{
      const result=await requestJson(spec.route,{signal:controller.signal});
      const projected=spec.project(result);
      if(!controller.signal.aborted&&sameOrigin(origin,workspaceState))setSnapshot({source,session:origin.session,conversationId:origin.conversationId,selectionVersion:origin.selectionVersion,received:new Date().toLocaleString(),data:projected});
    }catch{
      if(request.current===controller&&sameOrigin(origin,workspaceState))setError("Source unavailable. No current records confirmed.");
    }finally{
      clearTimeout(timer);
      if(request.current===controller){request.current=null;setBusy(false);}
    }
  };
  if(!spec)return null;
  return <div className="v4-generated-live">
    <div className="v4-generated-source-label"><strong>{spec.name}</strong><span>Account data · read-only</span></div>
    <p className="v4-generated-caption">{spec.note}</p>
    {!available?<p role="status">Live data is unavailable in this view.</p>:<>
      <div className="v4-generated-live-actions">
        <button type="button" disabled={busy} onClick={()=>void load()}>{busy?"Reading records…":current?"Refresh records":"Load current records"}</button>
        {onNavigate&&<button type="button" onClick={()=>{if(sameOrigin(origin,workspaceState))onNavigate(spec.surface);}}>Open workspace</button>}
      </div>
      {!current&&!busy&&!error&&<p className="v4-generated-caption">Nothing is retrieved until you choose Load current records.</p>}
      {busy&&<p role="status">Reading the authenticated source…</p>}
      {error&&<p role="alert">{error}</p>}
      {current&&<>
        {current.data.metrics?<div className="v4-generated-metrics">{current.data.metrics.map(([name,value])=><article key={name}><small>{name}</small><strong>{value}</strong></article>)}</div>:current.data.rows.length?<div className="v4-generated-live-list">{current.data.rows.map((r,i)=><article key={i}><strong>{r.label}</strong><small>{r.detail}</small></article>)}</div>:<p>No records returned.</p>}
        {current.data.more&&<p className="v4-generated-caption">Additional records may be available in the workspace.</p>}
        <p className="v4-generated-caption">Read at {current.received}{current.data.observed?" · Ledger observed "+current.data.observed:""}. Refresh to check for changes.</p>
      </>}
    </>}
  </div>;
}
