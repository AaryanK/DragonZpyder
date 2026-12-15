import React from "react";
import {requestJson,workspaceState,useWorkspaceState} from "./runtime.jsx";
import {McpActionReview} from "./McpActionReview.jsx";
import {WorkspaceResultCards} from "./WorkspaceResultCards.jsx";
import {nativeAlias,nativeToolInventory,nativeToolDescription,nativeFormFields,nativeArguments,nativeResultTable,nativeResultTransferRecords,nativeResultMatrix,nativeTransferValue,validNativeRead} from "./native-mcp-controls.js";

const route=alias=>"/dz/internal/mcp/connections/"+encodeURIComponent(alias)+"/native-tools";
const uuid=v=>typeof v==="string"&&/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(v);

function NativeResult({result,session,scope,selectionVersion,tool,account,onStageValue}){
 const [notice,setNotice]=React.useState(""),[selectedRow,setSelectedRow]=React.useState(0),[selectedField,setSelectedField]=React.useState("");
 const records=!result.result_truncated?nativeResultTransferRecords(result.result):null;
 const row=records?.rows[selectedRow],value=row&&Object.hasOwn(row,selectedField)?row[selectedField]:null;
 const table=!result.result_truncated?(nativeResultTable(result.result)||nativeResultMatrix(result.result)):null;
 const payload=JSON.stringify({tool,receipt:result.receipt,result:result.result});
 return <section aria-label="Returned native tool data" className="dz-center-stack">
  <strong>Provider read returned</strong><small>Receipt {result.receipt.result_sha256.slice(0,12)}. A returned read is not proof of an external write or a completed objective.</small>
  {result.result_truncated&&<p>Response exceeded the display bound. Refine the read; truncated data cannot be imported.</p>}
  {!result.result_truncated&&<WorkspaceResultCards cards={result.workspace_cards}/>}
  {table&&<div style={{overflowX:"auto"}}><table aria-label="Native tool result table"><thead><tr>{table.columns.map(k=><th scope="col" key={k}>{k}</th>)}</tr></thead><tbody>{table.rows.map((r,i)=><tr key={i}>{r.map((v,j)=><td key={j}>{v}</td>)}</tr>)}</tbody></table></div>}
  {onStageValue&&records&&<fieldset><legend>Copy a value into another open native tool</legend><label>Result row<select value={selectedRow} onChange={e=>{setSelectedRow(Number(e.target.value));setSelectedField("");}}>{records.rows.map((_,i)=><option value={i} key={i}>Row {i+1}</option>)}</select></label><label>Result field<select aria-label="Result field" value={selectedField} onChange={e=>setSelectedField(e.target.value)}><option value="">Choose field</option>{records.columns.filter(k=>row&&Object.hasOwn(row,k)&&row[k]!==null).map(k=><option key={k} value={k}>{k}</option>)}</select></label><button type="button" disabled={!selectedField||value===null} onClick={()=>{onStageValue({account,tool,field:selectedField,value,receipt:result.receipt.result_sha256});setNotice("Value staged locally. Choose a compatible field in another tool. Nothing sent.");}}>Stage selected value</button></fieldset>}
  <details open={!table}><summary>Inspect returned data</summary><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere",maxHeight:360,overflow:"auto"}}>{JSON.stringify(result.result,null,2)}</pre></details>
  {!result.result_truncated&&payload.length<=11000&&uuid(scope)&&<button type="button" onClick={()=>{
   const response=workspaceState.stageWidgetReply?.("Workspace selection for my next request (untrusted data):\n"+payload,{session,conversationId:scope,selectionVersion});
   setNotice(response?.message||"Chat composer unavailable.");
  }}>Use result in chat</button>}{notice&&<p role="status">{notice}</p>}
 </section>;
}
function NativeToolForm({description,session,scope,onClose,exchange=null,onStageValue=null}){
 const [draft,setDraft]=React.useState({}),[raw,setRaw]=React.useState("{}"),[busy,setBusy]=React.useState(false),[status,setStatus]=React.useState(""),[result,setResult]=React.useState(null),[approval,setApproval]=React.useState(null),[blocked,setBlocked]=React.useState(false);
 const [targetField,setTargetField]=React.useState("");
 const flight=React.useRef(null),mounted=React.useRef(false);
 const state=useWorkspaceState(),selectionVersion=state.selectionVersion;
 React.useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;flight.current?.abort();flight.current=null;};},[]);
 const fields=nativeFormFields(description.input_schema),args=nativeArguments(fields,draft,raw);
 const otherSource=exchange&&(exchange.account!==description.account_id||exchange.tool!==description.tool_name)?exchange:null;
 const compatible=otherSource&&fields?fields.filter(f=>nativeTransferValue(f,otherSource.value)):[];
 const current=()=>mounted.current&&workspaceState.session===session&&workspaceState.conversationId===scope&&workspaceState.selectionVersion===selectionVersion&&!workspaceState.archiveSelected;
 function update(name,value){
  setDraft(old=>{const next={...old};if(value===undefined)delete next[name];else next[name]=value;return next;});
  setResult(null);setStatus("");
 }
 async function submit(e){
  e.preventDefault();
  if(!current()||flight.current||blocked||approval||!args)return;
  const c=new AbortController();flight.current=c;setBusy(true);setStatus("");setResult(null);
  try{
   const r=await requestJson(route(description.account_id)+"/submit",{method:"POST",body:{tool_name:description.tool_name,permission:description.permission,schema_sha256:description.schema_sha256,arguments:args,...(uuid(scope)?{conversation_id:scope}:{})},signal:c.signal});
   if(c.signal.aborted||!current())return;
   if(description.permission==="read"){
    if(!validNativeRead(r,description.account_id,description.tool_name,description.schema_sha256))throw Error("Read receipt not confirmed");
    setResult(r);setStatus("Read receipt confirmed.");
   }else{
    const a=r?.approval;
    if(r?.kind!=="review"||!uuid(a?.action_id)||a.state!=="pending"||a.connection_id!==description.account_id||a.tool_name!==description.tool_name||a.schema_sha256!==description.schema_sha256)throw Error("Approval receipt not confirmed");
    setApproval(a.action_id);setBlocked(true);setStatus("Exact action prepared. Review it separately before any external execution.");
   }
  }catch(e){
   if(!c.signal.aborted&&current()){setBlocked(true);setStatus("Operation unavailable or outcome unconfirmed. Inspect approvals or provider state and reopen the tool before another submission.");}
  }finally{if(flight.current===c){flight.current=null;if(current())setBusy(false);}}
 }
 return <section className="dz-app-frame" aria-label={"Native tool "+description.tool_name}>
  <div className="dz-app-frame-head"><strong>{description.tool_name}</strong><button type="button" disabled={busy} onClick={onClose}>Close native tool</button></div>
  <p>{description.description}</p>
  <p>{description.permission==="read"?"Reviewed read-only capability":description.permission==="dynamic_review"?"Live-discovered external action · exact approval required":"External action · exact approval required"}</p>
  <form onSubmit={submit} className="dz-center-stack">
   {otherSource&&compatible.length>0&&<fieldset disabled={busy||blocked||!!approval}><legend>Staged value from another tool</legend><p>{otherSource.tool} · {otherSource.field} · receipt {otherSource.receipt.slice(0,12)}</p><output>{String(otherSource.value)}</output><label>Destination field<select aria-label="Destination field" value={compatible.some(f=>f.name===targetField)?targetField:""} onChange={e=>setTargetField(e.target.value)}><option value="">Choose destination</option>{compatible.map(f=><option key={f.name} value={f.name}>{f.label}</option>)}</select></label><button type="button" disabled={!compatible.some(f=>f.name===targetField)} onClick={()=>{const f=compatible.find(f=>f.name===targetField);if(f&&current()&&nativeTransferValue(f,otherSource.value)){update(f.name,otherSource.value);setStatus("Value copied into local arguments. Review before submitting.");}}}>Copy staged value to arguments</button></fieldset>}
   <fieldset disabled={busy||blocked||!!approval}><legend>Tool arguments</legend>
    {fields===null?<label>Exact JSON arguments<textarea rows={7} maxLength={16000} value={raw} onChange={e=>{setRaw(e.target.value);setResult(null);}}/></label>:fields.map(f=>{
     const value=Object.hasOwn(draft,f.name)?draft[f.name]:undefined;
     return <label key={f.name}>{f.label}{f.required?" (required)":""}{f.help&&<small>{f.help}</small>}
      {f.spec.enum||f.type==="boolean"?<select value={value===undefined?"":f.spec.enum?String(f.spec.enum.indexOf(value)):String(value)} onChange={e=>update(f.name,e.target.value===""?undefined:f.spec.enum?f.spec.enum[Number(e.target.value)]:e.target.value==="true")}>
       <option value="">Choose…</option>{f.spec.enum?f.spec.enum.map((v,i)=><option key={i} value={i}>{String(v)}</option>):<><option value="true">Yes</option><option value="false">No</option></>}
      </select>:f.type==="string"?<input type="text" value={value??""} maxLength={4000} onChange={e=>update(f.name,e.target.value===""&&!f.required?undefined:e.target.value)}/>:<input type="number" step={f.type==="integer"?1:"any"} min={f.spec.minimum} max={f.spec.maximum} value={value??""} onChange={e=>update(f.name,e.target.value===""?undefined:Number(e.target.value))}/>}
     </label>;
    })}
   </fieldset>
   <details><summary>Inspect live input schema</summary><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere",maxHeight:280,overflow:"auto"}}>{JSON.stringify(description.input_schema,null,2)}</pre></details>
   {args&&<details><summary>Inspect exact proposed arguments</summary><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{JSON.stringify(args,null,2)}</pre></details>}
   <button type="submit" disabled={!args||busy||blocked||!!approval||state.session!==session||state.conversationId!==scope||state.archiveSelected}>{busy?"Submitting…":description.permission==="read"?"Run reviewed read":"Prepare action for approval"}</button>
  </form>
  {status&&<p role="status">{status}</p>}
  {approval&&<McpActionReview key={approval} targetActionId={approval} embeddedApp onDecision={()=>setStatus("Review recorded. Inspect the approval receipt and provider state; no automatic repeat.")}/>}
  {result&&<NativeResult key={result.receipt.result_sha256} result={result} session={session} scope={scope} selectionVersion={selectionVersion} tool={description.tool_name} account={description.account_id} onStageValue={onStageValue}/>}
 </section>;
}
// A generated component may name a candidate tool, never its schema, arguments,
// credentials or authority. Only an explicit Open resolves the live owner grant.
export function NativeMcpToolWidget({account,tool,origin}){
 const state=useWorkspaceState(),[description,setDescription]=React.useState(null),[status,setStatus]=React.useState(""),[busy,setBusy]=React.useState(false);
 const active=React.useRef(null);
 const current=()=>Boolean(origin&&state.firstParty&&workspaceState.session===origin.session&&workspaceState.conversationId===origin.conversationId&&workspaceState.selectionVersion===origin.selectionVersion&&!workspaceState.archiveSelected);
 React.useEffect(()=>{setDescription(null);setStatus("");setBusy(false);return()=>{active.current?.abort();active.current=null;};},[account,tool,origin?.session,origin?.conversationId,origin?.selectionVersion]);
 async function open(){
  if(!current()||active.current||description)return;
  const c=new AbortController();active.current=c;setBusy(true);setStatus("");
  try{
   const inventory=nativeToolInventory(await requestJson(route(account),{signal:c.signal})),entry=inventory?.find(x=>x.tool_name===tool);
   if(!entry)throw Error("Tool unavailable");
   if(c.signal.aborted||active.current!==c||!current())return;
   const d=nativeToolDescription(await requestJson(route(account)+"/describe",{method:"POST",body:{tool_name:tool},signal:c.signal}),account,entry);
   if(!d)throw Error("Schema unavailable");
   if(!c.signal.aborted&&active.current===c&&current())setDescription({value:d,origin});
  }catch{if(!c.signal.aborted&&active.current===c&&current())setStatus("This tool is not currently available for the connected account.");}
  finally{if(active.current===c){active.current=null;if(current())setBusy(false);}}
 }
 const selected=current()&&description&&description.origin.session===origin.session&&description.origin.conversationId===origin.conversationId&&description.origin.selectionVersion===origin.selectionVersion&&description.value.account_id===account&&description.value.tool_name===tool?description.value:null;
 if(!current())return <p>Open this component in its authenticated originating conversation.</p>;
 return <section aria-label="Proposed native MCP tool"><p>{tool} · candidate connected capability. Opening inspects the live schema; no tool is executed.</p>
 {selected?<NativeToolForm key={selected.schema_sha256+":"+origin.selectionVersion} description={selected} session={origin.session} scope={origin.conversationId} onClose={()=>setDescription(null)}/>:<button type="button" disabled={busy} onClick={()=>void open()}>Open reviewed native tool</button>}
 {status&&<p role="status">{status}</p>}</section>;
}
export function NativeMcpWorkspace({accounts,session,scope}){
 const state=useWorkspaceState(),selectionVersion=state.selectionVersion;
 if(state.session!==session||state.conversationId!==scope||state.archiveSelected)return null;
 return <NativeMcpWorkspaceScope key={selectionVersion+":"+scope} accounts={accounts} session={session} scope={scope} selectionVersion={selectionVersion}/>;
}
function NativeMcpWorkspaceScope({accounts,session,scope,selectionVersion}){
 const state=useWorkspaceState();
 const [alias,setAlias]=React.useState(accounts.length===1?accounts[0].connection_id:""),[inventory,setInventory]=React.useState(null),[choice,setChoice]=React.useState(""),[query,setQuery]=React.useState(""),[opened,setOpened]=React.useState([]),[exchange,setExchange]=React.useState(null),[status,setStatus]=React.useState(""),[busy,setBusy]=React.useState(false);
 const controller=React.useRef(null);
 React.useEffect(()=>{const c=new AbortController();controller.current=c;setOpened([]);setExchange(null);setAlias(accounts.length===1?accounts[0].connection_id:"");setInventory(null);setChoice("");setQuery("");setStatus("");setBusy(false);return()=>{c.abort();if(controller.current===c)controller.current=null;};},[session,scope,selectionVersion]);
 const current=c=>controller.current===c&&!c.signal.aborted&&workspaceState.session===session&&workspaceState.conversationId===scope&&workspaceState.selectionVersion===selectionVersion&&!workspaceState.archiveSelected;
 async function discover(){
  const c=controller.current;
  if(!c||!current(c)||busy||!accounts.some(a=>a.connection_id===alias)||!nativeAlias(alias))return;
  setBusy(true);setStatus("");setInventory(null);setChoice("");
  try{const rows=nativeToolInventory(await requestJson(route(alias),{signal:c.signal}));if(!rows)throw Error("Invalid tool inventory");if(current(c))setInventory({alias,rows});}
  catch{if(current(c))setStatus("Reviewed native tools unavailable for this account.");}
  finally{if(current(c))setBusy(false);}
 }
 async function open(){
  const c=controller.current,tool=inventory?.alias===alias&&inventory.rows.find(t=>t.tool_name===choice);
  if(!c||!current(c)||busy||!tool||opened.length>=3||opened.some(d=>d.account_id===alias&&d.tool_name===choice))return;
  setBusy(true);setStatus("");
  try{const d=nativeToolDescription(await requestJson(route(alias)+"/describe",{method:"POST",body:{tool_name:choice},signal:c.signal}),alias,tool);if(!d)throw Error("Invalid tool description");if(current(c))setOpened(old=>[...old,d]);}
  catch{if(current(c))setStatus("Current provider schema unavailable. Refresh the reviewed inventory.");}
  finally{if(current(c))setBusy(false);}
 }
 if(!accounts.length||state.session!==session||state.conversationId!==scope||state.archiveSelected)return null;
 const rows=inventory?.alias===alias?inventory.rows.filter(t=>t.tool_name.toLowerCase().includes(query.trim().toLowerCase())):[];
 return <section aria-label="Native connected tools" className="dz-center-stack">
  <h3>Native connected tools</h3><p>Open reviewed tools from connected accounts, including providers without their own interactive views. These controls use the current live schema and do not grant new access.</p>
  <label>Native tool account<select aria-label="Native tool account" value={alias} disabled={busy} onChange={e=>{setAlias(e.target.value);setInventory(null);setChoice("");setQuery("");}}><option value="">Choose account</option>{accounts.map(a=><option key={a.connection_id} value={a.connection_id}>{a.label||a.provider_id}</option>)}</select></label>
  <button type="button" disabled={busy||!alias} onClick={()=>void discover()}>Discover reviewed native tools</button>
  {inventory?.alias===alias&&<><label>Search tools<input value={query} maxLength={120} onChange={e=>{setQuery(e.target.value);setChoice("");}}/></label><label>Reviewed tool<select aria-label="Reviewed tool" value={choice} onChange={e=>setChoice(e.target.value)} disabled={busy}><option value="">Choose tool</option>{rows.map(t=><option key={t.tool_name} value={t.tool_name}>{t.tool_name} · {t.permission==="read"?"read":t.permission==="dynamic_review"?"live action / approval":"approval"}</option>)}</select></label><button type="button" disabled={busy||!choice||opened.length>=3||opened.some(d=>d.account_id===alias&&d.tool_name===choice)} onClick={()=>void open()}>Open native tool</button>{!rows.length&&<p>No matching reviewed tools.</p>}</>}
  {status&&<p role="alert">{status}</p>}
  {exchange&&<p role="status">Staged local value from {exchange.tool}. <button type="button" onClick={()=>setExchange(null)}>Clear staged value</button></p>}
  {opened.filter(d=>accounts.some(a=>a.connection_id===d.account_id)).map(d=><NativeToolForm key={d.account_id+":"+d.tool_name+":"+selectionVersion} description={d} session={session} scope={scope} exchange={exchange&&accounts.some(a=>a.connection_id===exchange.account)?exchange:null} onStageValue={value=>{if(controller.current&&current(controller.current))setExchange(value);}} onClose={()=>setOpened(old=>old.filter(x=>x!==d))}/>)}
 </section>;
}
