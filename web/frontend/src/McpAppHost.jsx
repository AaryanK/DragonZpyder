import React from "react";
import {AppBridge,PostMessageTransport} from "@modelcontextprotocol/ext-apps/app-bridge";
import {requestJson,useWorkspaceState,workspaceState} from "./runtime.jsx";
import {McpActionReview} from "./McpActionReview.jsx";

const aliasValid=v=>typeof v==="string"&&/^c[a-f0-9]{30}$/.test(v);
const toolValid=v=>typeof v==="string"&&/^[A-Za-z0-9_.:-]{1,160}$/.test(v);
const route=alias=>"/dz/internal/mcp/connections/"+encodeURIComponent(alias)+"/app-views";
const errorResult=()=>({isError:true,content:[{type:"text",text:"This app operation is unavailable, denied or unconfirmed. Do not replay automatically."}]});
const bytes=v=>new TextEncoder().encode(v).length;
// Same bounded table contract as the server; validation is UX defense, not authority.
export function validExtensionTable(data){
 return !!data&&typeof data==="object"&&!Array.isArray(data)&&Object.keys(data).length===2&&Array.isArray(data.columns)&&data.columns.length>=1&&data.columns.length<=12&&data.columns.every(c=>c&&Object.keys(c).length===2&&typeof c.label==="string"&&c.label.length>=1&&c.label.length<=80&&["text","number"].includes(c.kind))&&Array.isArray(data.rows)&&data.rows.length<=200&&data.rows.every(row=>Array.isArray(row)&&row.length===data.columns.length&&row.every((v,i)=>typeof v==="string"&&v.length<=500&&!/[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(v)&&(data.columns[i].kind==="text"||v===""||v.length<=32&&/^[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$/.test(v)&&Number.isFinite(Number(v))&&Math.abs(Number(v))<=1e12)))&&bytes(JSON.stringify(data))<=131072;
}
export function stageExtensionCells(receipt,revision,edits){
 if(!receipt||!Number.isSafeInteger(revision)||revision<1||receipt.revision!==revision||!["owner","editor"].includes(receipt.role)||!validExtensionTable(receipt.data)||!Array.isArray(edits)||!edits.length||edits.length>200)return null;
 const data=JSON.parse(JSON.stringify(receipt.data)),seen=new Set();
 for(const edit of edits){
  if(!edit||Object.keys(edit).length!==3||!Number.isInteger(edit.row)||!Number.isInteger(edit.column)||edit.row<0||edit.row>=data.rows.length||edit.column<0||edit.column>=data.columns.length||typeof edit.value!=="string")return null;
  const key=edit.row+":"+edit.column;if(seen.has(key))return null;seen.add(key);
  data.rows[edit.row][edit.column]=edit.value;
 }
 return validExtensionTable(data)&&JSON.stringify(data)!==JSON.stringify(receipt.data)?data:null;
}


// Trusted outer relay. Both frames have opaque origins. The outer CSP also
// constrains nested frame navigation; provider HTML never enters host DOM.
// Provider CSP/permissions cannot weaken this deliberately offline policy.
export function sandboxDocument(origin){
 const trustedOrigin=JSON.stringify(origin).replace(/</g,"\\u003c");
 const innerPolicy="default-src 'none'; script-src 'unsafe-inline' blob:; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; media-src data: blob:; connect-src 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'";
 return '<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'unsafe-inline\' blob:; style-src \'unsafe-inline\'; img-src data: blob:; media-src data: blob:; font-src data:; frame-src about: blob: data:; connect-src \'none\'; base-uri \'none\'; form-action \'none\'; object-src \'none\'"><style>html,body{margin:0;height:100%;overflow:hidden}iframe{width:100%;height:100%;border:0;display:block}</style><iframe title="Provider app view" sandbox="allow-scripts" referrerpolicy="no-referrer"></iframe><script>'+
 'const origin='+trustedOrigin+',policy='+JSON.stringify(innerPolicy)+',frame=document.querySelector("iframe");let loaded=false,count=0;'+
 'window.addEventListener("message",e=>{const m=e.data;if(!m||typeof m!=="object"||Array.isArray(m)||m.jsonrpc!=="2.0")return;try{if(JSON.stringify(m).length>(e.source===parent&&m.method==="ui/notifications/sandbox-resource-ready"?2097152:220000))return;}catch{return;}'+
 'if(e.source===parent&&e.origin===origin){if(m.method==="ui/notifications/sandbox-resource-ready"){if(loaded||typeof m.params?.html!=="string"||m.params.html.length>1048576)return;loaded=true;frame.srcdoc="<meta http-equiv=\\"Content-Security-Policy\\" content=\\""+policy+"\\">"+m.params.html;return;}if(loaded)frame.contentWindow.postMessage(m,"*");}'+
 'else if(loaded&&e.source===frame.contentWindow&&e.origin==="null"&&++count<=800&&m.method!=="ui/notifications/sandbox-proxy-ready"&&m.method!=="ui/notifications/sandbox-resource-ready"){parent.postMessage(m,origin);}});'+
 'parent.postMessage({jsonrpc:"2.0",method:"ui/notifications/sandbox-proxy-ready",params:{}},origin);<'+ '/script>';
}

async function verifyView(v,tool){
 if(!v||v.tool_name!==tool||typeof v.html!=="string"||bytes(v.html)>1048576||!v.html.trim()||
    !/^[a-f0-9]{64}$/.test(v.sha256)||typeof v.view_token!=="string"||v.view_token.length>2048||
    !Array.isArray(v.read_tools)||v.read_tools.length>40||!v.read_tools.every(toolValid)||v.action_tools!==undefined&&(!Array.isArray(v.action_tools)||v.action_tools.length>40||!v.action_tools.every(toolValid))||!globalThis.crypto?.subtle)throw Error("Invalid app view receipt.");
 const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(v.html))),b=>b.toString(16).padStart(2,"0")).join("");
 if(digest!==v.sha256)throw Error("App resource integrity check failed.");
 return v;
}
export function McpAppFrame({view,alias,session,scope,onClose,initialResult=null,datasetExchange=null}){
 const iframe=React.useRef(null),pendingAction=React.useRef(null),hostRead=React.useRef(null);
 const [review,setReview]=React.useState(null),[selection,setSelection]=React.useState(null),[selectionNotice,setSelectionNotice]=React.useState(""),[datasetBusy,setDatasetBusy]=React.useState(false);
 const selectionVersion=workspaceState.selectionVersion;
 const finishAction=React.useCallback(result=>{const pending=pendingAction.current;if(!pending||pending.id!==result.action_id)return;clearTimeout(pending.timer);pendingAction.current=null;const out=result.app_result?.result;const valid=result.state==="completed"&&result.app_result?.result_truncated===false&&out&&Array.isArray(out.content)&&out.content.every(x=>x?.type==="text"&&typeof x.text==="string");pending.resolve?.(valid?{content:out.content.map(x=>({type:"text",text:x.text})),...(out.structuredContent&&typeof out.structuredContent==="object"&&!Array.isArray(out.structuredContent)?{structuredContent:out.structuredContent}:{})}:errorResult());},[]);
 const [status,setStatus]=React.useState("Starting isolated app"),[height,setHeight]=React.useState(340),[reads,setReads]=React.useState(0);
 React.useEffect(()=>{
   const node=iframe.current,controller=new AbortController();let active=true,initialized=false,loaded=false,remaining=12,inflight=0,contextUpdates=0;
   const current=()=>active&&!controller.signal.aborted&&workspaceState.session===session&&(!scope||workspaceState.conversationId===scope);
   const bridge=new AppBridge(null,{name:"DragonZpyder",version:"1.0.0"},{serverTools:{},...(scope?{updateModelContext:{text:{},structuredContent:{}}}:{})},{hostContext:{theme:document.documentElement.dataset.theme==="dark"?"dark":"light",displayMode:"inline",availableDisplayModes:["inline"]}});
   const fail=()=>{if(current())setStatus("App connection unavailable. Close and reopen to try again.");};
   bridge.onsandboxready=()=>{if(current()&&!loaded){loaded=true;void bridge.sendSandboxResourceReady({html:view.html,sandbox:"allow-scripts"}).catch(fail);}};
   bridge.oninitialized=()=>{if(current()&&!initialized){initialized=true;clearTimeout(timer);setStatus(view.action_tools?.length?"Connected · reviewed reads and actions":"Connected · reviewed reads only");if(initialResult){void bridge.sendToolInput({arguments:initialResult.arguments}).then(()=>current()?bridge.sendToolResult(initialResult.result):undefined).then(()=>{if(current())setStatus("Connected · recorded result loaded");}).catch(fail);}}};
   bridge.onsizechange=({height:h})=>{if(current()&&Number.isFinite(h))setHeight(Math.max(220,Math.min(720,Math.round(h))));};
   if(scope)bridge.onupdatemodelcontext=async params=>{
     if(!current()||!initialized||workspaceState.selectionVersion!==selectionVersion||++contextUpdates>40)throw Error("App context update unavailable.");
     const content=params.content??[];
     const structured=params.structuredContent;
     if(!Array.isArray(content)||content.length>12||!content.every(x=>x?.type==="text"&&typeof x.text==="string")||structured!==undefined&&(!structured||typeof structured!=="object"||Array.isArray(structured)))throw Error("Unsupported app context.");
     // App context is untrusted data. Receipt of an SDK request is not a user
     // gesture, chat instruction, or consent to expose private information.
     const payload=JSON.stringify({tool:view.tool_name,content:content.map(x=>({type:"text",text:x.text})),...(structured!==undefined?{structuredContent:structured}:{})});
     if(bytes(payload)>10000)throw Error("App context exceeds the host limit.");
     setSelection({payload,structured,scope,session,selectionVersion});setSelectionNotice("");
     return {};
   };
   bridge.oncalltool=async params=>{
     const isRead=view.read_tools.includes(params.name),isAction=(view.action_tools||[]).includes(params.name);
     if(!current()||!initialized||(!isRead&&!isAction)||remaining<=0||inflight>=2||isAction&&pendingAction.current)return errorResult();
     const args=params.arguments??{};
     try{if(!args||typeof args!=="object"||Array.isArray(args)||bytes(JSON.stringify(args))>16000)return errorResult();}catch{return errorResult();}
     remaining--;inflight++;
     try{
       if(isAction&&!isRead){
         // The app asks for a draft. The trusted host review is the only
         // authority to execute the exact recorded external mutation.
         pendingAction.current={preparing:true};
         const action=await requestJson(route(alias)+"/action",{method:"POST",body:{view_token:view.view_token,tool_name:params.name,arguments:args,...(scope?{conversation_id:scope}:{})},signal:controller.signal});
         if(!current()||action?.state!=="pending"||action.connection_id!==alias||action.tool_name!==params.name||!/^[-a-f0-9]{36}$/i.test(action.action_id)){pendingAction.current=null;return errorResult();}
         return await new Promise(resolve=>{
           const timer=setTimeout(()=>{if(pendingAction.current?.id===action.action_id){pendingAction.current={id:action.action_id,resolve:null,timer:null};resolve(errorResult());}},45000);
           pendingAction.current={id:action.action_id,resolve,timer};setReview(action.action_id);
         });
       }
       const answer=await requestJson(route(alias)+"/read",{method:"POST",body:{view_token:view.view_token,tool_name:params.name,arguments:args},signal:controller.signal});
       if(!current()||answer?.receipt?.status!=="completed"||answer.receipt.capability_id!==params.name||answer.receipt.provider_id!==alias)return errorResult();
       const result=answer.result;
       if(!result||!Array.isArray(result.content)||!result.content.every(x=>x?.type==="text"&&typeof x.text==="string"))return errorResult();
       setReads(n=>n+1);
       return {content:result.content.map(x=>({type:"text",text:x.text})),...(result.structuredContent!==undefined?{structuredContent:result.structuredContent}:{})};
     }catch{if(pendingAction.current?.preparing)pendingAction.current=null;return errorResult();}finally{inflight--;}
   };
   hostRead.current=async args=>{
     if(!current()||!initialized||workspaceState.selectionVersion!==selectionVersion||!initialResult||!view.read_tools.includes(view.tool_name)||remaining<=0||inflight>=2)throw Error("Reviewed app read unavailable.");
     if(!args||typeof args!=="object"||Array.isArray(args)||bytes(JSON.stringify(args))>16000)throw Error("Invalid dataset arguments.");
     remaining--;inflight++;
     try{
       const answer=await requestJson(route(alias)+"/read",{method:"POST",body:{view_token:view.view_token,tool_name:view.tool_name,arguments:args},signal:controller.signal});
       if(!current()||workspaceState.selectionVersion!==selectionVersion||answer?.receipt?.status!=="completed"||answer.receipt.capability_id!==view.tool_name||answer.receipt.provider_id!==alias)throw Error("Read receipt unavailable.");
       const result=answer.result;
       if(!result||result.isError===true||!Array.isArray(result.content)||!result.content.every(x=>x?.type==="text"&&typeof x.text==="string"))throw Error("Invalid app result.");
       const payload=JSON.stringify({tool:view.tool_name,content:result.content,...(result.structuredContent!==undefined?{structuredContent:result.structuredContent}:{})});
       if(bytes(payload)>48000)throw Error("App result exceeds host limit.");
       await bridge.sendToolInput({arguments:args});
       if(!current()||workspaceState.selectionVersion!==selectionVersion)throw Error("App scope changed.");
       await bridge.sendToolResult(result);
       if(current()){setReads(n=>n+1);setSelection({payload,structured:result.structuredContent,scope,session,selectionVersion});}
     }finally{inflight--;}
   };
   const timer=setTimeout(fail,12000);
   // The SDK validates MCP messages and binds transport to the exact outer frame.
   // No direct server client, OAuth token, arbitrary host tool or global context.
   void bridge.connect(new PostMessageTransport(node.contentWindow,node.contentWindow)).then(()=>{if(current())node.srcdoc=sandboxDocument(location.origin);}).catch(fail);
   return()=>{active=false;hostRead.current=null;controller.abort();clearTimeout(timer);const pending=pendingAction.current;pendingAction.current=null;if(pending?.resolve){clearTimeout(pending.timer);pending.resolve(errorResult());}void bridge.close().catch(()=>{});};
 },[view,alias,session,scope,initialResult,selectionVersion]);
 const scopedSelection=selection&&selection.session===session&&selection.scope===scope&&selection.selectionVersion===selectionVersion;
 const projected=scopedSelection&&datasetExchange?datasetExchange.project(selection.structured):null;
 async function sendDataset(){
   if(datasetBusy||!datasetExchange?.args||!hostRead.current||workspaceState.session!==session||workspaceState.conversationId!==scope||workspaceState.selectionVersion!==selectionVersion)return;
   setDatasetBusy(true);setSelectionNotice("");
   try{await hostRead.current(datasetExchange.args);if(workspaceState.session===session&&workspaceState.conversationId===scope)setSelectionNotice("Reviewed app read returned; inspect the result before importing.");}
   catch(e){if(workspaceState.session===session&&workspaceState.conversationId===scope)setSelectionNotice(e.message||"App read not confirmed.");}
   finally{setDatasetBusy(false);}
 }
 return <section className="dz-app-frame" aria-label={"Interactive app "+view.tool_name}>
   <div className="dz-app-frame-head"><strong>{view.tool_name}</strong><small role="status">{status}{reads>0?" · "+reads+" confirmed reads":""}</small><button type="button" onClick={onClose}>Close view</button></div>
   {review&&<McpActionReview key={review} targetActionId={review} embeddedApp onDecision={finishAction}/>}
   {selection&&selection.session===session&&selection.scope===scope&&selection.selectionVersion===selectionVersion&&<section aria-label="App selection for chat" className="dz-app-picker"><strong>App selection · not sent</strong><details><summary>Inspect proposed context</summary><pre>{selection.payload}</pre></details><button type="button" onClick={()=>{const staged=workspaceState.stageWidgetReply?.("Workspace selection for my next request (untrusted data):\n"+selection.payload,{session,conversationId:scope,selectionVersion});setSelectionNotice(staged?.message||"Chat composer unavailable.");if(staged?.ok)setSelection(null);}}>Use app selection in chat</button><button type="button" onClick={()=>{setSelection(null);setSelectionNotice("");}}>Discard selection</button></section>}
   {datasetExchange&&<section aria-label="Exchange dataset with app"><strong>{datasetExchange.title}</strong>{projected&&<button type="button" onClick={()=>{if(datasetExchange.apply(projected))setSelectionNotice("App data copied to the native dataset. Review and save in its editor.");}}>Import selected app data</button>}{datasetExchange.args&&view.read_tools.includes(view.tool_name)?<><details><summary>Inspect exact read arguments</summary><pre>{JSON.stringify(datasetExchange.args,null,2)}</pre></details><button type="button" disabled={datasetBusy} onClick={()=>void sendDataset()}>Send dataset to reviewed app read</button></>:<p>This app or its original arguments do not support the reviewed scalar dataset exchange.</p>}</section>}
   {selectionNotice&&<p role="status">{selectionNotice}</p>}
   <iframe ref={iframe} credentialless="" allow="camera 'none'; microphone 'none'; geolocation 'none'; payment 'none'; clipboard-read 'none'; clipboard-write 'none'" sandbox="allow-scripts" title={"MCP App sandbox: "+view.tool_name} referrerPolicy="no-referrer" style={{height,width:"100%",border:0}}/>
 </section>;
}

export function McpAppPicker({alias,session,scope}){
 const [views,setViews]=React.useState(null),[opened,setOpened]=React.useState([]),[busy,setBusy]=React.useState(false),[error,setError]=React.useState("");
 const active=React.useRef(null);
 React.useEffect(()=>{const c=new AbortController();active.current=c;setViews(null);setOpened([]);setError("");setBusy(false);return()=>{c.abort();if(active.current===c)active.current=null;};},[alias,session,scope]);
 const current=c=>c&&!c.signal.aborted&&active.current===c&&workspaceState.session===session&&(!scope||workspaceState.conversationId===scope);
 async function discover(){
   const c=active.current;if(!current(c)||busy||!aliasValid(alias))return;
   setBusy(true);setError("");
   try{const result=await requestJson(route(alias),{signal:c.signal});
     if(!Array.isArray(result.views)||result.views.length>40||!result.views.every(x=>toolValid(x.tool_name)))throw Error("Invalid interactive view inventory.");
     if(current(c))setViews([...new Set(result.views.map(x=>x.tool_name))]);
   }catch(e){if(current(c))setError(e.status===404?"Interactive app host is not enabled.":"Interactive app discovery unavailable.");}
   finally{if(current(c))setBusy(false);}
 }
 async function open(tool){
   const c=active.current;if(!current(c)||busy||!views?.includes(tool)||opened.length>=2||opened.some(x=>x.tool_name===tool))return;
   setBusy(true);setError("");
   try{const view=await verifyView(await requestJson(route(alias)+"/open",{method:"POST",body:{tool_name:tool},signal:c.signal}),tool);
     if(current(c))setOpened(old=>[...old,view]);
   }catch(e){if(current(c))setError(e.message||"Interactive app unavailable.");}
   finally{if(current(c))setBusy(false);}
 }
 return <div className="dz-app-picker">
 <button type="button" disabled={busy} onClick={discover}>{views===null?"Discover interactive views":"Refresh interactive views"}</button>
 {error&&<p role="alert">{error}</p>}
 {views?.length===0&&<p>No reviewed interactive views were advertised by this connected provider.</p>}
 {views?.map(tool=><button type="button" key={tool} disabled={busy||opened.length>=2||opened.some(x=>x.tool_name===tool)} onClick={()=>open(tool)}>Open {tool}</button>)}
 {opened.map(view=><McpAppFrame key={view.view_token} view={view} alias={alias} session={session} scope={scope} onClose={()=>setOpened(old=>old.filter(v=>v!==view))}/>)}
 </div>;
}
export function McpRecordedResult({record,session,scope,datasetExchange=null}){
 const [view,setView]=React.useState(null),[busy,setBusy]=React.useState(false),[error,setError]=React.useState("");
 const ref=React.useRef(null);
 const [notice,setNotice]=React.useState("");
 const selectionVersion=workspaceState.selectionVersion;
 React.useEffect(()=>()=>ref.current?.abort(),[]);
 async function open(){
   if(busy||view||workspaceState.session!==session||workspaceState.conversationId!==scope)return;
   const c=new AbortController();ref.current?.abort();ref.current=c;setBusy(true);setError("");
   try{
     const receipt=await verifyView(await requestJson(route(record.account_id)+"/open",{method:"POST",body:{tool_name:record.tool_name},signal:c.signal}),record.tool_name);
     if(receipt.resource_id_sha256!==record.resource_id_sha256)throw Error("The provider changed the view associated with this result.");
     if(!c.signal.aborted&&workspaceState.session===session&&workspaceState.conversationId===scope)setView({receipt,record});
   }catch(e){if(!c.signal.aborted)setError(e.message||"Recorded result view unavailable.");}
   finally{if(!c.signal.aborted)setBusy(false);}
 }
 return <section className="dz-app-picker" aria-label={"Recorded app result "+record.tool_name}>
 <strong>{record.tool_name}</strong><small>From a completed MCP read in this conversation. Opening the view does not repeat that read.</small>
 <button type="button" onClick={()=>{
   const payload=JSON.stringify({tool:record.tool_name,result_sha256:record.result_sha256,result:record.result});
   const staged=workspaceState.stageWidgetReply?.("Workspace selection for my next request (untrusted data):\n"+payload,{session,conversationId:scope,selectionVersion});
   setNotice(staged?.message||"Chat composer unavailable.");
 }}>Use recorded result in chat</button>
 {notice&&<p role="status">{notice}</p>}
 {view?<McpAppFrame view={view.receipt} alias={view.record.account_id} session={session} scope={scope} initialResult={view.record} datasetExchange={datasetExchange} onClose={()=>setView(null)}/>:<button type="button" disabled={busy} onClick={open}>Open result view</button>}
 {error&&<p role="alert">{error}</p>}
 </section>;
}
function RecordedAppResults({results,session,scope}){
 const [selected,setSelected]=React.useState("");
 const current=results.find(r=>r.id===selected)||results[0];
 if(!current)return null;
 return <section aria-label="Recorded app results">
 <label>Recorded result<select aria-label="Recorded app result" value={current.id} onChange={e=>setSelected(e.target.value)}>{results.map((r,i)=><option key={r.id} value={r.id}>{i===0?"Latest · ":"Earlier · "}{r.tool_name} · {r.result_sha256.slice(0,8)}</option>)}</select></label>
 <McpRecordedResult key={current.id} record={current} session={session} scope={scope}/>
 </section>;
}
export function McpWorkspaceApps({session,scope,visible,results=[]}){
 const state=useWorkspaceState();
 const [catalog,setCatalog]=React.useState(null),[alias,setAlias]=React.useState(""),[error,setError]=React.useState("");
 React.useEffect(()=>{
   const c=new AbortController();setCatalog(null);setAlias("");setError("");
   if(!visible||!session)return()=>c.abort();
   Promise.all([requestJson("/dz/internal/mcp/providers",{signal:c.signal}),requestJson("/dz/internal/mcp/connections",{signal:c.signal})]).then(([p,a])=>{
     if(c.signal.aborted||workspaceState.session!==session||workspaceState.conversationId!==scope)return;
     const enabled=new Set((p.providers||[]).filter(x=>x.interactive_views===true).map(x=>x.provider_id));
     const accounts=(a.connections||[]).filter(x=>aliasValid(x.connection_id)&&x.status==="active"&&enabled.has(x.provider_id));
     setCatalog({session,scope,accounts});if(accounts.length===1)setAlias(accounts[0].connection_id);
   }).catch(()=>{if(!c.signal.aborted)setError("Connected app inventory unavailable.");});
   return()=>c.abort();
 },[visible,session,scope]);
 if(!visible||state.session!==session||state.conversationId!==scope)return null;
 const accounts=catalog?.session===session&&catalog?.scope===scope?catalog.accounts:null;
 return <section className="dz-desk-pane" aria-label="Interactive apps"><h2>Interactive apps</h2>
 {results.length>0&&<RecordedAppResults key={scope} results={results} session={session} scope={scope}/>}
 {error?<p role="alert">{error}</p>:!accounts?<p role="status">Checking app availability…</p>:!accounts.length?<p>No connected accounts with a configured interactive app host. Connect a compatible provider in Apps.</p>:<>
 <label>Connected app<select value={alias} onChange={e=>setAlias(e.target.value)}><option value="">Choose an account</option>{accounts.map(x=><option key={x.connection_id} value={x.connection_id}>{x.label||x.provider_id}</option>)}</select></label>
 {accounts.some(x=>x.connection_id===alias)&&<McpAppPicker key={alias} alias={alias} session={session} scope={scope}/>}</>}
 </section>;
}


// Executable third-party components reuse the exact MCP Apps sandbox relay.
// Unlike a connected provider, this installed resource has no server identity
// or tool access except the explicit local application binding below.
export function InstalledExtensionFrame({extension,session,boundApp,onClose}){
 const iframe=React.useRef(null),active=React.useRef(false),pending=React.useRef(null),controller=React.useRef(null),applyLock=React.useRef(false),writeBlocked=React.useRef(false);
 const [status,setStatus]=React.useState("Starting isolated extension"),[height,setHeight]=React.useState(340),[review,setReview]=React.useState(null),[busy,setBusy]=React.useState(false);
 const manifest=extension.manifest,route="/dz/v2/personal/extensions/"+encodeURIComponent(manifest.identifier);
 const current=()=>active.current&&workspaceState.session===session&&!controller.current?.signal.aborted;
 React.useEffect(()=>{
  const node=iframe.current,c=new AbortController();controller.current=c;active.current=true;pending.current=null;applyLock.current=false;writeBlocked.current=false;setReview(null);setBusy(false);
  let initialized=false,loaded=false,calls=0,inflight=false,lastRead=null;
  const sameMount=()=>current()&&controller.current===c;
  const bridge=new AppBridge(null,{name:"DragonZpyder extensions",version:"1.0.0"},{serverTools:{}},{hostContext:{displayMode:"inline",availableDisplayModes:["inline"]}});
  const fail=()=>{if(sameMount())setStatus("Extension unavailable. Close and reopen to retry.");};
  bridge.onsandboxready=()=>{if(sameMount()&&!loaded){loaded=true;void bridge.sendSandboxResourceReady({html:manifest.html,sandbox:"allow-scripts"}).catch(fail);}};
  bridge.oninitialized=()=>{if(sameMount()){initialized=true;clearTimeout(timer);setStatus("Isolated extension ready");}};
  bridge.onsizechange=({height:h})=>{if(sameMount()&&Number.isFinite(h))setHeight(Math.max(220,Math.min(720,Math.round(h))));};
  bridge.oncalltool=async params=>{
   if(!sameMount()||!initialized||!boundApp||++calls>40||inflight||!manifest.capabilities.includes(params.name))return errorResult();
   const args=params.arguments??{};
   if(!args||typeof args!=="object"||Array.isArray(args))return errorResult();
   if(params.name==="shared_table_read"){
    if(Object.keys(args).length)return errorResult();
    inflight=true;
    try{
     const r=await requestJson(route+"/read",{method:"POST",body:{extension_revision:extension.revision,app_id:boundApp.id},signal:c.signal});
     if(!sameMount()||r.id!==boundApp.id||!Number.isSafeInteger(r.revision)||r.revision<1||!["owner","editor","viewer"].includes(r.role)||!validExtensionTable(r.data))return errorResult();
     lastRead=JSON.parse(JSON.stringify(r));
     return {content:[{type:"text",text:JSON.stringify(r)}],structuredContent:r};
    }catch(e){lastRead=null;if(sameMount()&&[401,403,404,409].includes(e.status))onClose();else fail();return errorResult();}finally{inflight=false;}
   }
   if(params.name==="shared_table_stage"){
    if(pending.current||applyLock.current||writeBlocked.current||!["owner","editor"].includes(boundApp.role)||!Number.isSafeInteger(args.expected_revision)||args.expected_revision<1||Object.keys(args).length!==2)return errorResult();
    let data;
    if(Object.hasOwn(args,"edits")){
     if(!manifest.capabilities.includes("shared_table_read"))return errorResult();
     data=stageExtensionCells(lastRead,args.expected_revision,args.edits);
    }else if(Object.hasOwn(args,"data")&&validExtensionTable(args.data))data=JSON.parse(JSON.stringify(args.data));
    if(!data)return errorResult();
    const staged={expected_revision:args.expected_revision,data};
    pending.current=staged;setReview(staged);
    return {content:[{type:"text",text:"Draft staged only. No data was saved; the user may review and apply it in the trusted host."}]};
   }
   return errorResult();
  };
  const timer=setTimeout(fail,12000);
  void bridge.connect(new PostMessageTransport(node.contentWindow,node.contentWindow)).then(()=>{if(sameMount())node.srcdoc=sandboxDocument(location.origin);}).catch(fail);
  const recheck=async()=>{
   if(!sameMount())return;
   try{
    const r=await requestJson(route,{signal:c.signal});
    if(!sameMount())return;
    if(r.revision!==extension.revision||r.sha256!==extension.sha256||!r.enabled)onClose();
   }catch(e){if(sameMount()&&(e.status===404||e.status===409||e.status===403||e.status===401))onClose();}
  };
  const refresh=window.setInterval(recheck,10000);
  return()=>{active.current=false;pending.current=null;c.abort();clearTimeout(timer);window.clearInterval(refresh);void bridge.close().catch(()=>{});};
 },[extension,session,boundApp]);
 async function apply(){
  const staged=pending.current,c=controller.current;
  if(!current()||!staged||applyLock.current||writeBlocked.current)return;
  // Consume one explicit review before any await. An ambiguous response must
  // never leave a clickable replay of the same mutation in the trusted host.
  applyLock.current=true;pending.current=null;setReview(null);setBusy(true);setStatus("Applying reviewed data…");
  const sameMount=()=>current()&&controller.current===c;
  try{
   const r=await requestJson(route+"/apply",{method:"POST",body:{extension_revision:extension.revision,app_id:boundApp.id,...staged},signal:c.signal});
   if(!sameMount())return;
   if(r.id!==boundApp.id||!Number.isSafeInteger(r.revision)||r.revision!==staged.expected_revision+1||JSON.stringify(r.data)!==JSON.stringify(staged.data))throw Error("Save not confirmed");
   setStatus("Reviewed application data saved.");
  }catch(e){
   if(sameMount()){
    writeBlocked.current=true;
    setStatus(e.status===409?"Revision changed or extension is no longer active. Reopen and review the latest shared data before any new write.": "Save outcome not confirmed. Check shared data in the host before reopening this extension; the reviewed write cannot be replayed here.");
    if([401,403,404].includes(e.status))onClose();
   }
  }finally{if(sameMount()){applyLock.current=false;setBusy(false);}}
 }
 return <section aria-label={"Installed extension "+manifest.title} className="dz-app-frame"><div className="dz-app-frame-head"><strong>{manifest.title} · {manifest.version}</strong><span role="status">{status}</span><button type="button" onClick={onClose}>Close extension</button></div>
 <p>{boundApp?"Explicitly bound application: "+boundApp.title:"No application data bound. Local interface only."}</p>
 {review&&<section aria-label="Review extension data change"><h4>Review proposed replacement for {boundApp.title}</h4><p>Expected revision {review.expected_revision}. This replaces the table data only if the revision and your permission still match.</p><details open><summary>Exact proposed data</summary><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere",maxHeight:260,overflow:"auto"}}>{JSON.stringify(review.data,null,2)}</pre></details><button type="button" disabled={busy} onClick={()=>void apply()}>Apply reviewed data</button><button type="button" disabled={busy} onClick={()=>{if(!applyLock.current){pending.current=null;setReview(null);}}}>Reject proposed data</button></section>}
 <iframe ref={iframe} credentialless="" allow="camera 'none'; microphone 'none'; geolocation 'none'; payment 'none'; clipboard-read 'none'; clipboard-write 'none'; display-capture 'none'" sandbox="allow-scripts" title={"Extension sandbox: "+manifest.title} referrerPolicy="no-referrer" style={{height,width:"100%",border:0}}/></section>;
}
