import React from "react";
import {requestJson,workspaceState,useWorkspaceState} from "./runtime.jsx";
import {McpActionReview} from "./McpActionReview.jsx";
import {ProviderIcon,UiIcon} from "./UiIcon.jsx";

const kinds={email:{label:"Gmail",link:"Open in Gmail",provider:"googlegmail"},event:{label:"Google Calendar",link:"Open event",provider:"googlecalendar"},document:{label:"Google Workspace",link:"Open file",provider:"googledrive"}};
const serviceKinds={gmail:"email",calendar:"event"};
const maxPreview=1200;
export function validWorkspaceCards(value){
  if(!Array.isArray(value))return [];
  const clean=[];
  for(const item of value.slice(0,24)){
    if(!item||typeof item!=="object")continue;
    if(item.kind==="notice"){
      if(Object.hasOwn(serviceKinds,item.service)&&(["empty","denied","unavailable"].includes(item.state)||item.service==="calendar"&&item.state==="events_unconfirmed")){
        clean.push({kind:"notice",service:item.service,state:item.state});
      }
      continue;
    }
    if(!Object.hasOwn(kinds,item.kind)||typeof item.title!=="string"||item.title.length>300)continue;
    let url="";
    try{
      const p=new URL(item.url);
      const hosts={email:["mail.google.com"],event:["calendar.google.com"],document:["docs.google.com","drive.google.com"]}[item.kind];
      if(typeof item.url==="string"&&p.protocol==="https:"&&hosts.includes(p.hostname)&&!p.username&&!p.password&&(!p.port||p.port==="443")&&item.url.length<=1500)url=p.href;
    }catch{}
    const row={kind:item.kind,title:item.title,url};
    for(const key of ["detail","when","end","preview"])if(typeof item[key]==="string")row[key]=item[key].slice(0,key==="preview"?maxPreview:300);
    if(["snippet","body_excerpt"].includes(item.preview_kind))row.preview_kind=item.preview_kind;
    if(typeof item.source_ref==="string"&&/^[a-f0-9]{64}$/.test(item.source_ref)&&["email","event"].includes(item.kind))row.source_ref=item.source_ref;
    clean.push(row);
  }
  return clean;
}

function localZone(){
  try{return Intl.DateTimeFormat().resolvedOptions().timeZone||"UTC";}catch{return "UTC";}
}
function dateOnly(value){
  if(typeof value!=="string"||!/^\d{4}-\d{2}-\d{2}$/.test(value))return null;
  const at=new Date(value+"T00:00:00Z");
  return Number.isFinite(at.getTime())&&at.toISOString().slice(0,10)===value?value:null;
}
function shiftDay(day,by){
  if(!dateOnly(day))return null;
  const at=new Date(day+"T00:00:00Z");at.setUTCDate(at.getUTCDate()+by);
  return dateOnly(at.toISOString().slice(0,10));
}
function weekStart(day){
  if(!dateOnly(day))return null;
  return shiftDay(day,-(new Date(day+"T00:00:00Z").getUTCDay()+6)%7);
}
function dayLabel(day,weekday=true){
  if(!dateOnly(day))return "Local date unconfirmed";
  return new Intl.DateTimeFormat(undefined,{...(weekday?{weekday:"short"}:{}),month:"short",day:"numeric",year:"numeric",timeZone:"UTC"}).format(new Date(day+"T00:00:00Z"));
}
function zonedDate(value){
  // An offset or explicit zone is required. Do not silently interpret an
  // unzoned provider time as local or shift an all-day event into another day.
  if(typeof value!=="string"||!/(?:Z|[+-]\d{2}:?\d{2}|GMT|UTC)(?:\s*\([^)]{1,30}\))?$/i.test(value.trim())||dateOnly(value))return null;
  const d=new Date(value);
  return Number.isFinite(d.getTime())?d:null;
}
function localDay(at,zone){
  const parts=new Intl.DateTimeFormat("en-CA",{year:"numeric",month:"2-digit",day:"2-digit",timeZone:zone}).formatToParts(at);
  const get=type=>parts.find(p=>p.type===type)?.value;
  return dateOnly(get("year")+"-"+get("month")+"-"+get("day"));
}
function timeLabel(at,zone){
  return new Intl.DateTimeFormat(undefined,{hour:"numeric",minute:"2-digit",timeZone:zone}).format(at);
}
function emailDate(value,zone){
  if(!value)return "";
  const d=zonedDate(value);
  if(!d)return value;
  return new Intl.DateTimeFormat(undefined,{month:"short",day:"numeric",hour:"numeric",minute:"2-digit",timeZone:zone}).format(d);
}
export function eventPresentation(item,zone){
  const day=dateOnly(item.when);
  if(day){
    const end=dateOnly(item.end);
    const last=end&&end>day?shiftDay(end,-1):day;
    return {day,last,key:day+"T00:00:00",label:last&&last!==day?"All day · "+dayLabel(day,false)+" – "+dayLabel(last,false):"All day"};
  }
  const start=zonedDate(item.when),end=zonedDate(item.end);
  if(start){
    const first=localDay(start,zone);
    const last=end&&end>start?localDay(new Date(end.getTime()-1),zone):first;
    const endDay=end?localDay(end,zone):null;
    const label=timeLabel(start,zone)+(end&&end>=start?" – "+(endDay!==first?dayLabel(endDay,false)+" ":"")+timeLabel(end,zone):item.end?" (end unconfirmed)":"");
    return {day:first,last,key:first+"T"+String(start.getTime()).padStart(15,"0"),label};
  }
  return {day:null,last:null,key:"~",label:item.when?[item.when,item.end].filter(Boolean).join(" – ")+" (zone not confirmed)":"Time unavailable"};
}
function SourceLink({item}){
  return item.url?<a className="dz-workspace-result-source" href={item.url} target="_blank" rel="noopener noreferrer">{kinds[item.kind].link}<span aria-hidden="true">↗</span></a>:<small className="dz-workspace-result-muted">No source link returned</small>;
}
function Header({kind,count,children}){
  const k=kinds[kind];
  return <header className="dz-workspace-result-header"><ProviderIcon provider={k.provider} size={28}/><div><strong>{k.label}</strong><small>{count?count+" returned "+({email:count===1?"message":"messages",event:count===1?"event":"events",document:count===1?"file":"files"}[kind]):"Read result"}</small></div>{children}</header>;
}
const noticeCopy={
  empty:"The provider returned no records in this result page.",
  denied:"A read was denied. Check the connected account’s access.",
  unavailable:"A read did not return a confirmed result. Try again only after checking the connection.",
  events_unconfirmed:"Calendar did not return an event list. Your schedule is unconfirmed; this does not mean you are free."
};
function Notices({rows,service}){
  return [...new Set(rows.filter(r=>r.kind==="notice"&&r.service===service).map(r=>r.state))].map(state=><p className="dz-workspace-result-notice" role="status" data-result-state={state} key={state}>{noticeCopy[state]}</p>);
}
const uuid=v=>typeof v==="string"&&/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(v);
function CardAction({item,origin}){
  const state=useWorkspaceState(),[editing,setEditing]=React.useState(false),[title,setTitle]=React.useState(item.title);
  const [busy,setBusy]=React.useState(false),[status,setStatus]=React.useState(""),[blocked,setBlocked]=React.useState(false),[read,setRead]=React.useState(null),[approval,setApproval]=React.useState(null);
  const flight=React.useRef(null);
  const current=()=>Boolean(origin?.session&&uuid(origin.requestId)&&uuid(origin.conversationId)&&workspaceState.firstParty&&workspaceState.session===origin.session&&workspaceState.conversationId===origin.conversationId&&workspaceState.selectionVersion===origin.selectionVersion&&!workspaceState.archiveSelected);
  React.useEffect(()=>()=>{flight.current?.abort();flight.current=null;},[origin?.session,origin?.conversationId,origin?.requestId,origin?.selectionVersion,item.source_ref]);
  async function submit(){
    if(!current()||!item.source_ref||flight.current||blocked||approval)return;
    const c=new AbortController();flight.current=c;setBusy(true);setStatus("Checking selected source…");
    try{
      const r=await requestJson("/dz/internal/mcp/workspace-card-action",{method:"POST",signal:c.signal,body:{conversation_id:origin.conversationId,request_id:origin.requestId,source_ref:item.source_ref,action:item.kind==="email"?"read_message":"edit_event_title",...(item.kind==="event"?{title:title.trim()}:{})}});
      if(c.signal.aborted||!current())return;
      if(item.kind==="email"){
        const row=validWorkspaceCards([r?.card])[0];
        if(r?.kind!=="read"||row?.kind!=="email"||!r?.receipt?.result_sha256||!(/^[a-f0-9]{64}$/.test(r.receipt.result_sha256)))throw Error("Unconfirmed read");
        setRead(row);setStatus("Selected message read returned.");setBlocked(true);
      }else{
        const a=r?.approval;
        if(r?.kind!=="review"||!uuid(a?.action_id)||a.tool_name!=="update_event"||a.arguments?.summary!==title.trim())throw Error("Unconfirmed review");
        setApproval(a.action_id);setBlocked(true);setStatus(a.state==="pending"?"Title change prepared, not applied. Review the exact action.":"Existing action receipt found. Inspect its recorded state; no repeat.");
      }
    }catch{
      if(!c.signal.aborted&&current()){setBlocked(true);setStatus("Source action unavailable or outcome unconfirmed. Inspect existing approvals or refresh the original result; do not automatically repeat.");}
    }finally{if(flight.current===c){flight.current=null;if(current())setBusy(false);}}
  }
  if(!item.source_ref||!state.firstParty||!current())return null;
  return <div className="dz-workspace-card-action">
    {item.kind==="email"?<button type="button" disabled={busy||blocked} onClick={()=>void submit()}>Read selected message</button>:editing?<form onSubmit={e=>{e.preventDefault();void submit();}}><label>New event title<input aria-label="New event title" maxLength={200} value={title} disabled={busy||blocked} onChange={e=>setTitle(e.target.value)}/></label><button type="submit" disabled={busy||blocked||!title.trim()||title.trim()===item.title}>Prepare title change</button></form>:<button type="button" onClick={()=>setEditing(true)}>Edit event title</button>}
    {status&&<p role="status">{status}</p>}
    {read&&<p className="dz-workspace-result-preview">{read.preview||"No text excerpt returned."}</p>}
    {approval&&<McpActionReview key={approval} targetActionId={approval} inline origin={origin} embeddedApp onDecision={result=>setStatus(result.state==="completed"?"Provider response received. Effect not independently verified.":result.state==="uncertain"?"Outcome uncertain. Inspect the provider before another action.":"Review recorded. Check the exact action receipt.")}/>}
  </div>;
}
function EmailList({records,notices,zone,origin}){
  const [expanded,setExpanded]=React.useState(null),[all,setAll]=React.useState(false),[query,setQuery]=React.useState("");
  const normalized=query.trim().toLocaleLowerCase();
  const filtered=records.map((record,index)=>({record,index})).filter(({record})=>!normalized||[record.title,record.detail].some(text=>text?.toLocaleLowerCase().includes(normalized)));
  const shown=all||normalized?filtered:filtered.slice(0,5);
  const id=React.useId();
  return <section className="dz-workspace-result-panel" aria-label="Gmail results">
    <Header kind="email" count={records.length}/>
    <Notices rows={notices} service="gmail"/>
    {records.length>0&&<>
      {records.length>5&&<label className="dz-workspace-result-search"><UiIcon name="search" size={16}/><input type="search" aria-label="Filter returned emails" placeholder="Filter returned emails" maxLength={120} value={query} onChange={e=>{setQuery(e.target.value);setExpanded(null);}}/></label>}
      <ul className="dz-workspace-result-list">{shown.map(({record:item,index})=><li key={index}>
        <button type="button" className="dz-workspace-email-row" aria-expanded={expanded===index} aria-controls={id+"-"+index} onClick={()=>setExpanded(expanded===index?null:index)}>
          <span className="dz-workspace-email-main"><strong>{item.title}</strong>{item.detail&&<small title={item.detail}>{item.detail}</small>}</span>
          {item.when&&<time dateTime={item.when} className="dz-workspace-email-date">{emailDate(item.when,zone)}</time>}
          <span className="dz-workspace-result-chevron" aria-hidden="true">{expanded===index?"▴":"▾"}</span>
        </button>
        <div id={id+"-"+index} hidden={expanded!==index} className="dz-workspace-email-detail">
          {expanded===index&&<>{item.detail&&<p className="dz-workspace-result-muted">From: {item.detail}</p>}{item.preview?<><small>{item.preview_kind==="snippet"?"Returned snippet":"Returned text excerpt"}</small><p className="dz-workspace-result-preview">{item.preview}</p></>:<p className="dz-workspace-result-muted">No message preview returned.</p>}<SourceLink item={item}/><CardAction item={item} origin={origin}/></>}
        </div>
      </li>)}</ul>
      {!shown.length&&<p className="dz-workspace-result-notice">No matching returned messages.</p>}
      {!normalized&&filtered.length>5&&<button type="button" className="dz-workspace-result-more" onClick={()=>{setAll(!all);setExpanded(null);}}>{all?"Show fewer messages":"Show all "+filtered.length+" returned messages"}</button>}
      <p className="dz-workspace-result-footnote">Recorded results · previewing here does not mark messages read.</p>
    </>}
  </section>;
}
function CalendarList({records,notices,zone,origin}){
  const rows=records.map((item,index)=>({item,index,...eventPresentation(item,zone)})).sort((a,b)=>a.day===null?(b.day===null?0:1):b.day===null?-1:a.key<b.key?-1:a.key>b.key?1:0);
  const first=rows.find(r=>r.day)?.day;
  const [mode,setMode]=React.useState("agenda"),[date,setDate]=React.useState(first||""),[all,setAll]=React.useState(false);
  const current=dateOnly(date)||first;
  const start=mode==="week"?weekStart(current):current;
  const end=mode==="week"?shiftDay(start,6):start;
  const filtered=mode==="agenda"?rows:rows.filter(row=>row.day&&row.last&&row.day<=end&&row.last>=start);
  const shown=all?filtered:filtered.slice(0,7);
  const groups=new Map();
  for(const row of shown){
    const key=row.day||"unknown";
    if(!groups.has(key))groups.set(key,[]);
    groups.get(key).push(row);
  }
  return <section className="dz-workspace-result-panel" aria-label="Calendar results">
    <Header kind="event" count={records.length}/>
    <Notices rows={notices} service="calendar"/>
    {records.length>0&&<>
      {first&&<div className="dz-workspace-calendar-controls">
        <div className="dz-workspace-calendar-modes" role="group" aria-label="Calendar view">{["agenda","day","week"].map(value=><button type="button" key={value} aria-pressed={mode===value} onClick={()=>{setMode(value);setAll(false);}}>{value[0].toUpperCase()+value.slice(1)}</button>)}</div>
        {mode!=="agenda"&&<div className="dz-workspace-calendar-date"><button type="button" aria-label={mode==="week"?"Previous week":"Previous day"} onClick={()=>setDate(shiftDay(current,mode==="week"?-7:-1)||current)}>‹</button><input type="date" aria-label="Calendar date" value={current} onChange={e=>dateOnly(e.target.value)&&setDate(e.target.value)}/><button type="button" aria-label={mode==="week"?"Next week":"Next day"} onClick={()=>setDate(shiftDay(current,mode==="week"?7:1)||current)}>›</button></div>}
      </div>}
      <p className="dz-workspace-result-footnote">Local time: {zone} · returned events only{mode==="week"&&start&&end?" · "+dayLabel(start,false)+" – "+dayLabel(end,false):""}</p>
      {mode!=="agenda"&&rows.some(r=>!r.day)&&<p className="dz-workspace-result-footnote">Events without a confirmed date appear in Agenda.</p>}
      {[...groups].map(([day,items])=><section className="dz-workspace-calendar-day" key={day}>
        <h4>{dayLabel(day)}</h4><ul className="dz-workspace-result-list">{items.map(({item,index,label})=><li key={index} className="dz-workspace-calendar-event">
          <div className="dz-workspace-calendar-event-time">{label}</div><div className="dz-workspace-calendar-event-main"><strong>{item.title}</strong>{item.detail&&<small>{item.detail}</small>}<SourceLink item={item}/><CardAction item={item} origin={origin}/></div>
        </li>)}</ul>
      </section>)}
      {filtered.length>7&&<button type="button" className="dz-workspace-result-more" onClick={()=>setAll(!all)}>{all?"Show fewer events":"Show all "+filtered.length+" returned events in view"}</button>}
      {!filtered.length&&<p className="dz-workspace-result-notice" role="status">No returned events in this selected range. This is not a calendar availability check.</p>}
    </>}
  </section>;
}
function FileList({records}){
  return <section className="dz-workspace-result-panel" aria-label="Workspace files"><Header kind="document" count={records.length}/><ul className="dz-workspace-result-list">{records.map((item,i)=><li className="dz-workspace-result-file" key={i}>
    <strong>{item.title}</strong>{item.detail&&<small>{item.detail}</small>}{item.preview&&<details><summary>Returned preview</summary><p className="dz-workspace-result-preview">{item.preview}</p></details>}<SourceLink item={item}/>
  </li>)}</ul></section>;
}
export function WorkspaceResultCards({cards,origin}){
  const records=validWorkspaceCards(cards);
  if(!records.length)return null;
  const emails=records.filter(r=>r.kind==="email"),events=records.filter(r=>r.kind==="event"),files=records.filter(r=>r.kind==="document");
  const notices=records.filter(r=>r.kind==="notice"),zone=localZone();
  return <section className="dz-workspace-result-cards" aria-label="Google Workspace results">
    {(emails.length>0||notices.some(n=>n.service==="gmail"))&&<EmailList records={emails} notices={notices} zone={zone} origin={origin}/>}
    {(events.length>0||notices.some(n=>n.service==="calendar"))&&<CalendarList records={events} notices={notices} zone={zone} origin={origin}/>}
    {files.length>0&&<FileList records={files}/>}
  </section>;
}
