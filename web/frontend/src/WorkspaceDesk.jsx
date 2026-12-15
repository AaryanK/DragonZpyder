import React from "react";
import {marked} from "marked";
import {requestJson,workspaceState} from "./runtime.jsx";
import {subscribeTranscript,getTranscriptSnapshot,getInitialTranscriptSnapshot,validMcpAppResults} from "./transcript-store.js";
import {extractGenerativeUI,GenerativeUI,ApplicationPane,bindApplicationLayout,resolveRecordedComponent} from "./GenerativeUI.jsx";
import {McpWorkspaceApps,InstalledExtensionFrame} from "./McpAppHost.jsx";
import {NativeFileLibrary} from "./NativeFileLibrary.jsx";
import {WorkspaceResultCards,validWorkspaceCards} from "./WorkspaceResultCards.jsx";
import {hasUnsavedWorkspaceValues} from "./workspace-state.js";
import {sharedTableAnalysis,confirmedSharedTableWrite} from "./shared-table-views.js";
import {workspaceText,workspaceDirection} from "./workspace-ui-copy.js";
import {TASK_CATEGORIES,TASK_LAYOUTS,taskEvidence,chooseTaskWorkspace,validTaskProfiles,workspaceCommand} from "./adaptive-workspace-policy.js";
import {CadBoxAuthor,LocalCommandControls} from "./SpatialArtifactPreview.jsx";
import {DEFAULT_DESK,DESK_PRESETS,DESK_COMPONENTS,DESK_IDS,validDeskLayout,deskSnapshot,editDesk,moveDesk,verifyRecordedLinks,focusDeskGrid,dockDesk,exportDeskConfiguration,importDeskConfiguration,responseBoundLayout,layoutBindings,appendRecordedApplication,removeRecordedPanel,sameDeskLayout,deskSplitters,resizeDeskPair,layoutRespectsLocks,toggleDeskPanelLock,changeNativeDeskPanel} from "./workspace-layout.js";

const route="/dz/v2/personal/projects";
const uuid=v=>typeof v==="string"&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(v);
const names=Object.fromEntries(DESK_IDS.map(id=>[id,DESK_COMPONENTS[id].title]));
const projectPath=id=>route+"/"+encodeURIComponent(id)+"/layout";
const chatPath=id=>"/dz/v2/personal/conversations/"+encodeURIComponent(id)+"/layout";
export function useWorkspaceDesk(state,enabled,accountPreset="auto",adaptiveSuggestions=true,feedback={},learnChoice=null,taskProfiles={},profileAccount=null){
 const session=enabled&&state.firstParty&&!state.archiveSelected&&uuid(state.conversationId)?state.session:null;
 const cid=session?state.conversationId:null;
 const [loaded,setLoaded]=React.useState(null),[draft,setDraft]=React.useState(null),[local,setLocal]=React.useState(null),[error,setError]=React.useState(null),[busy,setBusy]=React.useState(false),[reload,setReload]=React.useState(0);
 const active=React.useRef(null);
 const [autoChoice,setAutoChoice]=React.useState(null);
 const autoSeen=React.useRef({session:null,keys:new Set()});
 const [launch,setLaunch]=React.useState(null);
 const transcript=React.useSyncExternalStore(subscribeTranscript,getTranscriptSnapshot,getInitialTranscriptSnapshot);
 const scoped=x=>x?.session===session&&x?.cid===cid;
 const receipt=scoped(loaded)?loaded:null,preview=scoped(draft)?draft:null;
 const previewRef=React.useRef(null);previewRef.current=preview;
 const chatEntry=local?.session===session?local.chats.get(cid):undefined;
 const chatLayout=receipt?.chatSnapshot?receipt.chatSnapshot.layout??undefined:chatEntry?.layout;
 const personal=session&&Object.hasOwn(DESK_PRESETS,accountPreset)?DESK_PRESETS[accountPreset]:null;
 const projectLayout=receipt?.snapshot?.layout??null;
 const saved=chatLayout!==undefined?chatLayout:projectLayout??personal;
 const layout=preview?.layout??saved;
 const profiles=validTaskProfiles(taskProfiles)?taskProfiles:{};
 const profileLoading=profileAccount?.loading===true,discovery=profileAccount?.discovery===true;
 const autoAllowed=adaptiveSuggestions&&accountPreset==="auto"&&!(autoChoice?.session===session&&autoChoice.disabled.has(cid));
 const current=()=>Boolean(session&&workspaceState.session===session&&workspaceState.conversationId===cid&&!workspaceState.archiveSelected);
 React.useEffect(()=>{
   const c=new AbortController(),ctx={session,cid,c,writing:false};active.current=ctx;
   setBusy(false);setError(null);
   if(!session)return()=>c.abort();
   (async()=>{
     try{
       const result=await requestJson(route,{signal:c.signal});
       if(!Array.isArray(result.projects))throw Error("Project inventory unavailable.");
       const matches=result.projects.filter(p=>uuid(p.id)&&typeof p.name==="string"&&Array.isArray(p.conversations)&&p.conversations.some(x=>x.id===cid));
       if(matches.length>1)throw Error("Project membership is ambiguous.");
       const project=matches[0]||null;
       const snapshot=project?deskSnapshot(await requestJson(projectPath(project.id),{signal:c.signal})):null;
       const chatSnapshot=result.conversation_layouts_enabled===true?deskSnapshot(await requestJson(chatPath(cid),{signal:c.signal})):null;
       if(!c.signal.aborted&&active.current===ctx&&current())setLoaded(old=>old?.session===session&&old?.cid===cid&&hasUnsavedWorkspaceValues(session,cid)?old:{session,cid,project,snapshot,chatSnapshot});
     }catch(e){if(!c.signal.aborted&&active.current===ctx)setError({session,cid,message:e.message||"Project layout unavailable."});}
   })();
   return()=>{c.abort();if(active.current===ctx)active.current=null;};
 },[session,cid,reload]);
 React.useEffect(()=>{
   // Reconcile project membership and the shared layout when returning from
   // another device/tab. Never abort a write to refresh, nor discard a draft.
   if(!session||!cid)return;
   let lastRefresh=Date.now();
   const refreshVisible=()=>{
     const ctx=active.current,now=Date.now();
     if(document.visibilityState!=="visible"||!current()||!ctx||ctx.writing||previewRef.current||hasUnsavedWorkspaceValues(session,cid)||now-lastRefresh<1000)return;
     lastRefresh=now;setReload(n=>n+1);
   };
   window.addEventListener("focus",refreshVisible);document.addEventListener("visibilitychange",refreshVisible);
   const timer=window.setInterval(refreshVisible,30000);
   return()=>{window.clearInterval(timer);window.removeEventListener("focus",refreshVisible);document.removeEventListener("visibilitychange",refreshVisible);};
 },[session,cid]);
 React.useEffect(()=>{setLocal(old=>old?.session===session?old:null);setDraft(old=>old?.session===session?old:null);},[session]);
 // Only fresh, final native responses can propose an automatic layout.
 // Saved project/chat choices and a manually edited draft always win.
 React.useEffect(()=>{
   if(autoSeen.current.session!==session)autoSeen.current={session,keys:new Set()};
   if(!session||!current()||!receipt||profileLoading||!transcript.visible||transcript.mesh||transcript.archived)return;
   const row=transcript.rows.filter(r=>!r.workflowResultId&&!r.mcpActionId&&!r.recoveredResponse).at(-1);
   if(!row||row.role!=="assistant"||row.pending||row.error||row.plain||row.restoring||!uuid(row.widgetRequestId))return;
   const key=cid+":"+row.widgetRequestId;
   if(autoSeen.current.keys.has(key))return;
   autoSeen.current.keys.add(key);
   if(autoSeen.current.keys.size>256)autoSeen.current.keys.delete(autoSeen.current.keys.values().next().value);
   if(!autoAllowed||saved||busy||preview&&!preview.automatic||hasUnsavedWorkspaceValues(session,cid))return;
   const widgets=extractGenerativeUI(row.content).parts.filter(p=>p.kind==="widget");
   const proposals=widgets.filter(p=>["workspace_layout_auto","workspace_application_auto"].includes(p.data.type));
   const appResults=validMcpAppResults(row.mcpAppResults);
   if(proposals.length>1||widgets.some(p=>["workspace_layout","workspace_layout_rearrange","workspace_application"].includes(p.data.type)))return;
   const proposal=proposals[0]||null;
   const proposed=proposal?(proposal.data.type==="workspace_application_auto"?bindApplicationLayout(proposal.data,proposal.index,row.widgetRequestId):proposal.data.layout):null;
   if(proposal&&!proposed)return;
   const evidence=taskEvidence({widgets:widgets.map(p=>p.data),artifacts:row.artifacts,appResults,hasSources:!!row.sourceHashes&&Object.values(row.sourceHashes).some(x=>["direct_read","search_result"].includes(x)),proposal:proposed});
   if(!proposed&&!appResults.length&&!discovery&&(!evidence||!Object.hasOwn(profiles,evidence.task)))return;
   const decision=chooseTaskWorkspace({proposal:proposed,evidence,profiles:taskProfiles,feedback});
   if(!decision||!layoutRespectsLocks(layout,decision.layout))return;
   setDraft({session,cid,layout:decision.layout,category:decision.category,task:decision.task,personalized:decision.personalized,reason:decision.reason,base:receipt.snapshot?.revision??null,projectId:receipt.project?.id??null,chatBase:receipt.chatSnapshot?.revision??null,automatic:true});
 },[session,cid,receipt,transcript,autoAllowed,saved,busy,preview,feedback,taskProfiles,profileLoading,discovery]);
 // A saved workspace keeps its original source conversation and revisioned
 // data. Opening it is an explicit preview, not a duplicate or implicit save.
 function openNamed(item){
   if(!state.session||state.archiveSelected||busy||state.sending||!uuid(item.conversation_id)||!validDeskLayout(item.layout))return false;
   if(preview||hasUnsavedWorkspaceValues(state.session,state.conversationId)){
     if(!window.confirm("Open the named workspace? Current unsaved layout or data edits will not be saved automatically."))return false;
   }
   if(item.conversation_id===cid&&current()&&receipt)return propose(item.layout);
   if(typeof state.openConversation!=="function")return false;
   setLaunch({session:state.session,cid:item.conversation_id,layout:item.layout,from:state.conversationId});
   void state.openConversation(item.conversation_id,{archived:false});
   return true;
 }
 React.useEffect(()=>{
   if(!launch)return;
   if(launch.session!==state.session||state.archiveSelected||state.conversationId!==launch.cid&&state.conversationId!==launch.from){setLaunch(null);return;}
   if(cid===launch.cid&&receipt&&current()&&transcript.visible&&!transcript.archived&&!transcript.mesh&&!transcript.rows.some(r=>r.pending)){
     propose(launch.layout);setLaunch(null);
   }
 },[launch,state.session,state.conversationId,state.archiveSelected,cid,receipt,transcript,busy]);
 function toggleAutomatic(){
   if(!current()||accountPreset!=="auto"||!adaptiveSuggestions)return;
   setAutoChoice(old=>{const disabled=new Set(old?.session===session?old.disabled:[]);if(disabled.has(cid))disabled.delete(cid);else disabled.add(cid);return {session,disabled};});
   if(autoAllowed&&preview?.automatic)setDraft(null);
 }
 function propose(value,{preserveBase=false,lockChange=null,task=null}={}){
   if(!current()||busy||!validDeskLayout(value))return false;
   if(!layoutRespectsLocks(layout,value,lockChange)){setError({session,cid,message:"A locked panel would change. Unlock it explicitly before applying this layout."});return false;}
   const chosenTask=task??(preserveBase?preview?.task??null:null);
   const category=chosenTask||Object.keys(DESK_PRESETS).find(k=>sameDeskLayout(DESK_PRESETS[k],value))||null;
   setDraft({session,cid,layout:value,category,task:chosenTask,base:preserveBase&&preview?preview.base:receipt?.snapshot?.revision??null,projectId:preserveBase&&preview?preview.projectId:receipt?.project?.id??null,chatBase:preserveBase&&preview?preview.chatBase:receipt?.chatSnapshot?.revision??null});
   setError(null);return true;
 }
 function edit(id,kind,delta){
   if(!layout||!current()||busy)return;
   const next=kind==="drag"?moveDesk(layout,id,delta):editDesk(layout,id,kind,delta);
   if(next!==layout)propose(next,{preserveBase:true});
 }
 function dock(from,to,position){
   if(!layout||!current()||busy)return;
   const next=dockDesk(layout,from,to,position);
   if(next===layout)return;
   propose(next,{preserveBase:true});
 }
 function cancel(){if(current()&&!busy){if(preview?.automatic&&preview.category)void learnChoice?.(preview.category,"dismissed");if(preview?.automatic&&autoAllowed)toggleAutomatic();setDraft(null);setError(null);}}
 function keep(){
   if(!preview||!receipt||!current()||busy)return;
   if(receipt.chatSnapshot){if(!chatConflict)void writeChat(preview.layout,preview.chatBase,preview.category??null);return;}
   if(preview.category)void learnChoice?.(preview.category,"accepted");
   setLocal(old=>{const chats=new Map(old?.session===session?old.chats:[]);chats.set(cid,{layout:preview.layout,previous:chats.get(cid)?.layout});return {session,chats};});
   setDraft(null);setError(null);
 }
 function resetChat(){
   if(!current()||busy)return;
   if(receipt?.chatSnapshot){void writeChat(receipt.chatSnapshot.previous_layout,receipt.chatSnapshot.revision);return;}
   setLocal(old=>{const chats=new Map(old?.session===session?old.chats:[]);const entry=chats.get(cid);if(entry?.previous)chats.set(cid,{layout:entry.previous,previous:entry.layout});else chats.delete(cid);return {session,chats};});
 }
 const chatConflict=Boolean(preview&&receipt?.chatSnapshot&&preview.chatBase!==receipt.chatSnapshot.revision);
 function rebaseChat(){if(preview&&receipt?.chatSnapshot&&current()&&!busy){setDraft({...preview,chatBase:receipt.chatSnapshot.revision});setError(null);}}
 const conflict=Boolean(preview&&receipt?.snapshot&&(preview.base!==receipt.snapshot.revision||preview.projectId!==receipt.project?.id));
 function rebase(){
   if(!preview||!receipt?.project||!current()||busy)return;
   setDraft({...preview,base:receipt.snapshot.revision,projectId:receipt.project.id});setError(null);
 }
 async function writeChat(value,revision,category=null){
   const ctx=active.current;
   if(!receipt?.chatSnapshot||!current()||!ctx||ctx.writing||busy||!Number.isSafeInteger(revision)||ctx.c.signal.aborted)return;
   ctx.writing=true;setBusy(true);setError(null);
   try{
     const chatSnapshot=deskSnapshot(await requestJson(chatPath(cid),{method:"PATCH",body:{expected_revision:revision,layout:value},signal:ctx.c.signal}));
     if(!current()||active.current!==ctx)return;
     if(chatSnapshot.revision!==(sameDeskLayout(receipt.chatSnapshot.layout,value)?revision:revision+1)||!sameDeskLayout(chatSnapshot.layout,value))throw Error("Conversation layout save was not confirmed.");
     setLoaded({...receipt,chatSnapshot});setDraft(null);
     if(category)void learnChoice?.(category,"accepted");
   }catch(e){
     if(current()&&active.current===ctx){
       setError({session,cid,message:e.status===409?"Conversation layout changed. Your draft is preserved. Review the latest revision before saving.":e.message||"Conversation layout save not confirmed."});
       if(e.status===409){try{const chatSnapshot=deskSnapshot(await requestJson(chatPath(cid),{signal:ctx.c.signal}));if(current()&&active.current===ctx)setLoaded({...receipt,chatSnapshot});}catch{}}
     }
   }finally{ctx.writing=false;if(active.current===ctx)setBusy(false);}
 }
 async function write(value,revision){
   const ctx=active.current;
   if(!receipt?.project||!current()||!ctx||ctx.writing||busy||ctx.c.signal.aborted||!Number.isSafeInteger(revision))return;
   ctx.writing=true;setBusy(true);setError(null);
   try{
     // Verify that the chat still belongs to the displayed project before saving.
     const projects=await requestJson(route,{signal:ctx.c.signal});
     if(!projects.projects?.some(p=>p.id===receipt.project.id&&p.conversations?.some(x=>x.id===cid)))throw Error("Chat is no longer in the displayed project. Refresh before saving.");
     if(!current()||active.current!==ctx)return;
     const snapshot=deskSnapshot(await requestJson(projectPath(receipt.project.id),{method:"PATCH",body:{expected_revision:revision,layout:value,conversation_id:cid},signal:ctx.c.signal}));
     if(!current()||active.current!==ctx)return;
     if(!sameDeskLayout(snapshot.layout,value))throw Error("Layout save was not confirmed.");
     setLoaded({...receipt,snapshot});setDraft(null);
     // Project saves preserve server-owned conversation overrides; only the legacy tab override is cleared.
     setLocal(old=>{const chats=new Map(old?.session===session?old.chats:[]);chats.delete(cid);return {session,chats};});
   }catch(e){
     if(current()&&active.current===ctx){setError({session,cid,message:e.status===409?"Project layout changed. Your draft is preserved. Review the latest revision before saving.":e.message||"Layout save not confirmed."});
       if(e.status===409){try{const snapshot=deskSnapshot(await requestJson(projectPath(receipt.project.id),{signal:ctx.c.signal}));if(current()&&active.current===ctx)setLoaded({...receipt,snapshot});}catch{}}
     }
   }finally{ctx.writing=false;if(active.current===ctx)setBusy(false);}
 }
 return {session,cid,layout,preview,receipt,profiles,profileAccount,sharedApplicationsEnabled:state.nativeCapabilities?.shared_applications_enabled===true,extensionsEnabled:state.nativeCapabilities?.extensions_enabled===true,openNamed,togglePanelLock:id=>{if(layout)propose(toggleDeskPanelLock(layout,id),{preserveBase:true,lockChange:id});},autoAllowed,accountPreset,personalDefault:Boolean(!preview&&chatLayout===undefined&&!projectLayout&&personal),toggleAutomatic,dock,chatOverride:chatLayout!==undefined,busy,conflict,chatConflict,rebaseChat,error:scoped(error)?error.message:"",propose,edit,cancel,keep,resetChat,rebase,refresh:()=>setReload(n=>n+1),save:()=>{if(preview&&!responseBoundLayout(preview.layout)&&!conflict)void write(preview.layout,preview.base);},undo:()=>{if(!preview&&receipt?.snapshot?.revision>0)void write(receipt.snapshot.previous_layout,receipt.snapshot.revision);}};
}

export function NamedWorkspaceLibrary({state,desk}){
 const session=state.firstParty&&state.nativeCapabilities.named_workspaces_enabled===true?state.session:null;
 const [open,setOpen]=React.useState(false),[loaded,setLoaded]=React.useState(null),[draft,setDraft]=React.useState(null),[notice,setNotice]=React.useState(""),[busy,setBusy]=React.useState(false);
 const lock=React.useRef(false),active=React.useRef(null);
 const items=loaded?.session===session?loaded.items:[],name=draft?.session===session?draft.name:"";
 const current=()=>session&&workspaceState.session===session&&workspaceState.firstParty;
 const valid=x=>x&&uuid(x.id)&&uuid(x.conversation_id)&&typeof x.name==="string"&&x.name.length<=80&&Number.isSafeInteger(x.revision)&&x.revision>0&&validDeskLayout(x.layout);
 async function load(signal){
   try{const r=await requestJson("/dz/v2/personal/workspaces",{signal});if(!Array.isArray(r.workspaces)||r.workspaces.length>100||!r.workspaces.every(valid))throw Error("Invalid workspace inventory.");if(current()&&!signal?.aborted)setLoaded({session,items:r.workspaces});}
   catch(e){if(current()&&!signal?.aborted)setNotice(e.message||"Named workspaces unavailable.");}
 }
 React.useEffect(()=>{setLoaded(null);setDraft(null);setNotice("");setBusy(false);lock.current=false;active.current=null;},[session]);
 React.useEffect(()=>{if(!session||!open)return;const c=new AbortController();void load(c.signal);return()=>c.abort();},[session,open]);
 async function mutate(method,item,body){
   if(!current()||lock.current)return;
   const token={session};active.current=token;lock.current=true;setBusy(true);setNotice("");
   try{
     const base="/dz/v2/personal/workspaces",path=item?base+"/"+item.id+(method==="DELETE"?"?expected_revision="+item.revision:""):base;
     const result=await requestJson(path,{method,body});
     if(!current()||active.current!==token)return;
     if(method==="DELETE"?result?.removed!==true||result.id!==item.id:!valid(result))throw Error("Workspace change was not confirmed.");
     setNotice(method==="DELETE"?"Named configuration removed; source chat and data retained.":"Named workspace saved.");
     setDraft(null);await load();
   }catch(e){if(current()&&active.current===token){setNotice(e.status===409?"Workspace changed; inventory refreshed. Review before retrying.":e.message||"Workspace change not confirmed.");await load();}}
   finally{if(active.current===token){active.current=null;lock.current=false;setBusy(false);}}
 }
 if(!session)return null;
 return <details className="dz-layout-portable" open={open} onToggle={e=>setOpen(e.currentTarget.open)}><summary>Saved workspaces</summary>
 <div className="dz-center-row-actions"><button type="button" disabled={busy} onClick={()=>void load()}>Refresh saved workspaces</button></div>
 {items.map(item=><div className="v4-filter-row" key={item.id}><button type="button" disabled={busy} onClick={()=>{if(desk.openNamed(item))setNotice("Opening the source workspace as a reversible preview.");}}>{item.name}</button><button type="button" disabled={busy} aria-label={"Rename "+item.name} onClick={()=>{const n=window.prompt("Workspace name",item.name);if(n?.trim()&&n.trim().length<=80)void mutate("PATCH",item,{name:n.trim(),expected_revision:item.revision});}}>Rename</button>{item.conversation_id===desk.cid&&desk.layout&&<button type="button" disabled={busy||desk.busy} aria-label={"Update "+item.name} onClick={()=>{if(window.confirm("Replace this named layout with the current layout? Source data is unchanged."))void mutate("PATCH",item,{name:item.name,layout:desk.layout,expected_revision:item.revision});}}>Update</button>}<button type="button" disabled={busy} aria-label={"Remove "+item.name} onClick={()=>{if(window.confirm("Remove this named workspace configuration? Its source chat and data will remain."))void mutate("DELETE",item);}}>Remove</button></div>)}
 {loaded?.session===session&&!items.length&&<p>No named workspaces yet.</p>}
 {desk.cid&&desk.layout&&<div><label>Workspace name<input maxLength={80} value={name} onChange={e=>setDraft({session,name:e.target.value})}/></label><button type="button" disabled={busy||desk.busy||!name.trim()} onClick={()=>void mutate("POST",null,{id:crypto.randomUUID(),conversation_id:desk.cid,name:name.trim(),layout:desk.layout})}>Save current workspace</button></div>}
 {notice&&<p role="status">{notice}</p>}</details>;
}

// Traverse validated response widgets with the same path identity as the chat renderer.
// No model-supplied execution binding is introduced by mounting them in Work.
function workLeaves(data,path){
 if(data.type==="layout")return data.children.flatMap((child,i)=>workLeaves(child,path+"."+i));
 if(data.type==="tabs")return data.tabs.flatMap((tab,i)=>workLeaves(tab.child,path+"."+i));
 return [{data,path}];
}
const workVisuals=new Set(["native_mcp_tool","workspace_sheet","workspace_object","line","bar","donut","multi_line","scatter","metrics","timeline","cards","text","progress","chart","scientific_view","artifact_preview","app_result"]);
function useDeskData(desk,visible){
 const data=React.useSyncExternalStore(subscribeTranscript,getTranscriptSnapshot,getInitialTranscriptSnapshot);
 const rows=React.useMemo(()=>visible&&data.visible&&!data.mesh&&!data.archived?data.rows.filter(r=>r.role==="assistant"&&!r.pending&&!r.error&&!r.plain&&typeof r.content==="string").slice(-30):[],[data,visible]);
 const leaves=React.useMemo(()=>rows.flatMap(row=>extractGenerativeUI(row.content).parts.filter(p=>p.kind==="widget").flatMap(p=>workLeaves(p.data,String(p.index))).map(p=>({key:String(row.id)+":"+p.path,data:p.data,path:p.path,requestId:row.widgetRequestId,receipt:row.receipts,artifacts:row.artifacts,mcpAppResults:row.mcpAppResults}))),[rows]);
 const tables=React.useMemo(()=>leaves.filter(p=>["table","data_grid"].includes(p.data.type)).reverse(),[leaves]);
 const visuals=React.useMemo(()=>leaves.filter(p=>workVisuals.has(p.data.type)).slice(-16),[leaves]);
 const [sources,setSources]=React.useState(null);
 React.useEffect(()=>{
   let active=true;
   setSources(null);
   if(!visible)return;
   (async()=>{
     const all=new Map();
     for(const row of rows.slice().reverse()){
       if(!row.sourceHashes)continue;
       const links=new Map();
       for(const part of extractGenerativeUI(row.content).parts){
         if(part.kind!=="markdown")continue;
         try{marked.walkTokens(marked.lexer(part.text),t=>{
           if(t.type!=="link"||links.size>=20)return;
           try{const u=new URL(t.href,location.origin);
             if(!/^https?:$/.test(u.protocol)||u.origin===location.origin||u.username||u.password)return;
             links.set(u.href,{url:u.href,raw:t.href,host:u.hostname,title:String(t.text||u.hostname).slice(0,160)});
           }catch{}
         });}catch{}
       }
       for(const link of await verifyRecordedLinks([...links.values()],row.sourceHashes))if(all.size<50&&!all.has(link.url))all.set(link.url,link);
     }
     if(active)setSources({session:desk.session,cid:desk.cid,items:[...all.values()]});
   })().catch(()=>{if(active)setSources({session:desk.session,cid:desk.cid,items:null});});
   return()=>{active=false;};
 },[rows,desk.session,desk.cid,visible]);
 const providerCards=rows.slice().reverse().flatMap(row=>validWorkspaceCards(row.workspaceCards)).slice(0,24);
 return {tables,visuals,providerCards,sources:sources?.session===desk.session&&sources?.cid===desk.cid?sources.items:undefined};
}
function WorkArea({desk,tables,visuals,providerCards,locale,visible}){
 const [sharedOpen,setSharedOpen]=React.useState(null);
 const sharedActive=sharedOpen?.session===desk.session&&sharedOpen?.cid===desk.cid;
 const [state,setState]=React.useState(null);
 const [notice,setNotice]=React.useState(null);
 const same=state?.session===desk.session&&state?.cid===desk.cid;
 const selectionVersion=workspaceState.selectionVersion;
 const selected=tables.find(t=>t.key===(same?state.selected:null))||tables[0];
 const edits=same?state.edits:{};
 const select=key=>setState(old=>({session:desk.session,cid:desk.cid,selected:key,edits:old?.session===desk.session&&old?.cid===desk.cid?old.edits:{}}));
 const change=(r,c,value)=>setState(old=>{
   const current=old?.session===desk.session&&old?.cid===desk.cid?old.edits:{};
   return {session:desk.session,cid:desk.cid,selected:selected.key,edits:{...current,[selected.key]:{...current[selected.key],[r+":"+c]:value}}};
 });
 return <section className="dz-desk-pane" aria-label="Work Area"><h2>Work Area</h2>
 {desk.session&&desk.sharedApplicationsEnabled&&<><button type="button" aria-expanded={sharedActive} onClick={()=>setSharedOpen(sharedActive?null:{session:desk.session,cid:desk.cid})}>{workspaceText(locale,sharedActive?"Close shared applications":"Open shared applications")}</button>{sharedActive&&<SharedApplications key={desk.cid} session={desk.session} visible={visible}/>}</>}
 {providerCards.length>0&&<WorkspaceResultCards cards={providerCards}/>}
 {visuals.length>0&&<div className="dz-work-visuals">{visuals.map(v=><GenerativeUI key={v.key} data={v.data} path={v.path} evidence={{artifacts:v.artifacts,mcpAppResults:v.mcpAppResults,receipt:v.receipt}} origin={uuid(v.requestId)?{session:desk.session,conversationId:desk.cid,selectionVersion,requestId:v.requestId}:undefined}/>)}</div>}
 {!selected?(visuals.length===0&&providerCards.length===0?<p>No comparison table in this conversation yet. Ask DragonZpyder for a comparison.</p>:null):<>
 <label>Response comparison<select value={selected.key} onChange={e=>select(e.target.value)}>{tables.map(t=><option key={t.key} value={t.key}>{t.data.title}</option>)}</select></label>
 <p>Response data · edits are your local working copy, not verified changes to the original.</p>
 <button type="button" onClick={()=>{
   const payload=JSON.stringify({title:selected.data.title,columns:selected.data.columns,rows:selected.data.rows.map((row,r)=>row.map((cell,c)=>edits[selected.key]?.[r+":"+c]??cell))});
   const result=workspaceState.stageWidgetReply?.("Workspace selection for my next request (untrusted data):\n"+payload,{session:desk.session,conversationId:desk.cid,selectionVersion});
   setNotice({session:desk.session,cid:desk.cid,message:result?.message||"Chat composer unavailable."});
 }}>Use working table in chat</button>
 {notice?.session===desk.session&&notice?.cid===desk.cid&&<p role="status">{notice.message}</p>}
 <div className="dz-desk-table"><table><thead><tr>{selected.data.columns.map((col,i)=><th scope="col" key={i}>{col}</th>)}</tr></thead><tbody>{selected.data.rows.map((row,r)=><tr key={r}>{row.map((cell,c)=><td key={c}><input maxLength={240} aria-label={selected.data.columns[c]+" row "+(r+1)} value={edits[selected.key]?.[r+":"+c]??String(cell)} onChange={e=>change(r,c,e.target.value)}/></td>)}</tr>)}</tbody></table></div>
 </>}</section>;
}
function WorkspaceFiles({desk,files,renderFiles,visible}){
 const [opened,setOpened]=React.useState(null),[cad,setCad]=React.useState(null);
 const cadOpen=cad?.session===desk.session&&cad?.cid===desk.cid;
 const active=opened?.session===desk.session&&opened?.cid===desk.cid;
 return <section className="dz-desk-pane" aria-label="Files"><h2>Files</h2>
 {files.length?renderFiles(files):<p>No recorded conversation files yet.</p>}
 {files.length>0&&!active&&<button type="button" onClick={()=>setOpened({session:desk.session,cid:desk.cid,ids:files.map(f=>f.id)})}>Open workspace file editor</button>}
 {active&&<NativeFileLibrary key={desk.cid} workspaceScope={desk.cid} workspaceFileIds={opened.ids}/>}
 {desk.session&&<details open={cadOpen} onToggle={e=>setCad(e.currentTarget.open?{session:desk.session,cid:desk.cid}:null)}><summary>Create CAD solid</summary>{cadOpen&&visible&&<CadBoxAuthor/>}</details>}
 </section>;
}
function WorkspaceApps({desk,visible,results}){
 const [open,setOpen]=React.useState(null),active=open?.session===desk.session&&open?.cid===desk.cid;
 React.useEffect(()=>{if(!visible)setOpen(null);},[visible]);
 return <div><McpWorkspaceApps session={desk.session} scope={desk.cid} visible={visible} results={results}/>{visible&&desk.session&&desk.extensionsEnabled&&<details open={active} onToggle={e=>setOpen(e.currentTarget.open?{session:desk.session,cid:desk.cid}:null)}><summary>Reviewed extensions</summary>{active&&<ExtensionLibrary key={desk.cid} session={desk.session}/>}</details>}</div>;
}

function WorkspaceTabGroup({group,panelName,chooseTab}){
 const refs=React.useRef([]);
 const move=(event,index)=>{
  const len=group.ids.length;
  const next=event.key==="ArrowRight"?(index+1)%len:event.key==="ArrowLeft"?(index+len-1)%len:event.key==="Home"?0:event.key==="End"?len-1:null;
  if(next===null)return;
  event.preventDefault();chooseTab(group.path,group.ids[next]);refs.current[next]?.focus();
 };
 return <div className="dz-desk-tabs" role="group" aria-label="Tabbed workspace views">{group.ids.map((id,i)=><button ref={el=>{refs.current[i]=el;}} key={id} type="button" tabIndex={group.selected===id?0:-1} aria-pressed={group.selected===id} onKeyDown={e=>move(e,i)} onClick={()=>chooseTab(group.path,id)}>{(group.members?.[id]||[id]).map(panelName).join(" / ")}</button>)}</div>;
}

function DeskSplitter({layout,pair,desk,panelName}){
 const start=React.useRef(null);
 const axis=pair.axis,first=layout.panels.find(p=>p.id===pair.first),second=layout.panels.find(p=>p.id===pair.second);
 const min=Math.max(1,first.size+second.size-4),max=Math.min(4,first.size+second.size-1),disabled=desk.busy||first.locked||second.locked;
 const apply=delta=>{const next=resizeDeskPair(layout,pair,delta);if(next!==layout)desk.propose(next,{preserveBase:true});};
 return <div role="separator" className={"dz-pane-splitter dz-pane-splitter-"+axis} tabIndex={disabled?-1:0}
   aria-label={"Resize "+panelName(pair.first)+" and "+panelName(pair.second)} aria-orientation={axis==="horizontal"?"vertical":"horizontal"}
   aria-valuemin={min} aria-valuemax={max} aria-valuenow={first.size} aria-disabled={!!disabled}
   onKeyDown={e=>{if(disabled)return;const delta=e.key===(axis==="horizontal"?"ArrowLeft":"ArrowUp")?-1:e.key===(axis==="horizontal"?"ArrowRight":"ArrowDown")?1:e.key==="Home"?min-first.size:e.key==="End"?max-first.size:null;if(delta!==null){e.preventDefault();apply(delta);}}}
   onPointerDown={e=>{if(disabled||e.button!==0)return;e.preventDefault();e.currentTarget.focus();e.currentTarget.setPointerCapture(e.pointerId);start.current={coordinate:axis==="horizontal"?e.clientX:e.clientY,layout};}}
   onPointerUp={e=>{const prior=start.current;start.current=null;if(!prior||disabled||!sameDeskLayout(prior.layout,layout))return;const moved=(axis==="horizontal"?e.clientX:e.clientY)-prior.coordinate;const delta=Math.max(-3,Math.min(3,Math.round(moved/80)));if(delta)apply(delta);}}
   onPointerCancel={()=>{start.current=null;}} title="Drag or use arrow keys to resize"/>; 
}
function TaskProfileControls({desk,layout,locale}){
 const t=key=>workspaceText(locale,key);
 const [selection,setSelection]=React.useState(null),[status,setStatus]=React.useState(null);
 const scoped=selection?.session===desk.session&&selection?.cid===desk.cid;
 const task=scoped?selection.task:desk.preview?.task||"research";
 const account=desk.profileAccount;
 const active=React.useRef(null);active.current={session:desk.session,cid:desk.cid};
 const inScope=token=>active.current.session===token.session&&active.current.cid===token.cid;
 const choose=task=>{setSelection({session:desk.session,cid:desk.cid,task});setStatus(null);};
 const notice=text=>setStatus({session:desk.session,cid:desk.cid,text});
 const stored=desk.profiles[task];
 async function persist(value){
  if(!account?.receipt||account.pending||desk.busy||value!==null&&responseBoundLayout(value))return;
  if(value===null&&!stored)return;
  const token=active.current,revision=account.receipt.revision;
  notice(t("Saving task preference…"));
  const ok=await account.setTaskProfile(task,value,revision);
  if(inScope(token))notice(t(ok?value===null?"Task preference removed.":"Task preference saved.":"Task preference not confirmed. Refresh preferences."));
 }
 return <details className="dz-layout-portable"><summary>{t("Personal task workspaces")}</summary>
  <p>{t("Save a reusable layout for a task type. No files, data or access permissions are saved in the template.")}</p>
  <label>{t("Task type")}<select value={task} disabled={account?.pending||desk.busy} onChange={e=>choose(e.target.value)}>{Object.entries(TASK_CATEGORIES).map(([id,name])=><option key={id} value={id}>{t(name)}</option>)}</select></label>
  <p>{t(stored?"Personal layout saved":"Using built-in layout")}</p>
  <div className="dz-center-row-actions">
   <button type="button" disabled={desk.busy} onClick={()=>{if(desk.propose(stored||TASK_LAYOUTS[task],{task}))notice(t("Layout preview · not saved"));}}>{t("Preview task workspace")}</button>
   <button type="button" disabled={!account?.receipt||account.pending||desk.busy||responseBoundLayout(layout)} onClick={()=>void persist(layout)}>{t("Remember current layout for this task")}</button>
   <button type="button" disabled={!account?.receipt||account.pending||desk.busy||!stored} onClick={()=>void persist(null)}>{t("Remove saved task preference")}</button>
  </div>
  {responseBoundLayout(layout)&&<p>{t("Recorded applications cannot be saved as account templates.")}</p>}
  {status?.session===desk.session&&status?.cid===desk.cid&&<p role="status">{status.text}</p>}
  {account?.error&&<p role="alert">{account.error}</p>}
 </details>;
}
export function WorkspaceDesk({desk,enabled,children,activity,renderFiles,locale="en"}){
 const t=key=>workspaceText(locale,key);
 const visible=Boolean(enabled&&desk.layout),{tables,visuals,providerCards,sources}=useDeskData(desk,visible);
 const layout=visible?desk.layout:DEFAULT_DESK;
 const [tabState,setTabState]=React.useState(null),[dockFrom,setDockFrom]=React.useState(""),[dockTo,setDockTo]=React.useState(""),[dockPosition,setDockPosition]=React.useState("right");
 const [focusState,setFocusState]=React.useState(null),[commandOpen,setCommandOpen]=React.useState(null);
 const commandsVisible=visible&&commandOpen?.session===desk.session&&commandOpen?.cid===desk.cid;
 React.useEffect(()=>{if(!visible)setCommandOpen(null);},[visible]);
 const missingNative=DESK_IDS.filter(id=>!layout.panels.some(p=>p.id===id));
 const layoutKey=JSON.stringify(layout);
 const focusId=visible&&focusState?.session===desk.session&&focusState?.cid===desk.cid&&focusState.layoutKey===layoutKey&&layout.panels.some(p=>p.id===focusState.id)?focusState.id:null;
 const grid=focusDeskGrid(layout,tabState?.session===desk.session&&tabState?.cid===desk.cid?tabState.choices:{},focusId);
 const setFocus=id=>setFocusState(id?{session:desk.session,cid:desk.cid,layoutKey,id}:null);
 const [config,setConfig]=React.useState(null);
 const configText=config?.session===desk.session&&config?.cid===desk.cid?config.text:"";
 const configNotice=config?.session===desk.session&&config?.cid===desk.cid?config.notice:"";
 const editConfig=(text,notice="")=>setConfig({session:desk.session,cid:desk.cid,text,notice});
 const dragging=React.useRef(null);
 const chooseTab=(path,id)=>setTabState(old=>({session:desk.session,cid:desk.cid,choices:{...(old?.session===desk.session&&old?.cid===desk.cid?old.choices:{}),[path]:id}}));
 const dropTarget=e=>{const el=e.target.closest?.(".dz-desk-slot,.workspace");return el&&{el,id:el.dataset.panelId||(el.classList.contains("workspace")?"chat":null)};};
 function dockDrop(e){
   const from=dragging.current,target=dropTarget(e);
   if(!visible||!from||!target?.id||from===target.id||desk.busy)return;
   e.preventDefault();dragging.current=null;
   const r=target.el.getBoundingClientRect(),x=(e.clientX-r.left)/r.width,y=(e.clientY-r.top)/r.height;
   const edges=[["left",x],["right",1-x],["above",y],["below",1-y]].sort((a,b)=>a[1]-b[1]);
   desk.dock(from,target.id,edges[0][1]<.25?edges[0][0]:"tab");
 }
 const data=React.useSyncExternalStore(subscribeTranscript,getTranscriptSnapshot,getInitialTranscriptSnapshot);
 const files=visible&&data.visible&&!data.mesh&&!data.archived?[...new Map([...data.files,...data.rows.flatMap(r=>Array.isArray(r.artifacts)?r.artifacts:[])].filter(f=>f&&typeof f.id==="string").map(f=>[f.id,f])).values()].slice(0,100):[];
 const appResults=visible&&data.visible&&!data.mesh&&!data.archived?[...new Map(data.rows.filter(r=>r.role==="assistant"&&uuid(r.widgetRequestId)&&!r.pending&&!r.error&&!r.recoveredResponse).flatMap(r=>validMcpAppResults(r.mcpAppResults)).map(r=>[r.id,r])).values()].slice(-10).reverse():[];
 const binding=layout.application;
 const applications=React.useMemo(()=>{
   if(!visible||!data.visible||data.mesh||data.archived)return [];
   // Restored authenticated history is selectable explicitly, never auto-opened.
   const rows=data.rows.filter(r=>r.role==="assistant"&&uuid(r.widgetRequestId)&&!r.pending&&!r.error&&!r.plain&&!r.recoveredResponse);
   const counts=new Map();for(const r of rows)counts.set(r.widgetRequestId,(counts.get(r.widgetRequestId)||0)+1);
   return rows.slice().reverse().filter(r=>counts.get(r.widgetRequestId)===1).flatMap(r=>extractGenerativeUI(r.content).parts.filter(p=>p.kind==="widget").flatMap(p=>{
      const value=bindApplicationLayout(p.data,p.index,r.widgetRequestId);
      return value?[{key:r.widgetRequestId+":"+p.index,title:p.data.title,layout:value}]:[];
   })).slice(0,24);
 },[visible,data]);
 const selectedApp=binding?binding.request_id+":"+binding.widget_index:"";
 const bindings=layoutBindings(layout);
 const resolved=React.useMemo(()=>new Map(layoutBindings(layout).map(b=>[b.id,visible&&data.visible&&!data.mesh&&!data.archived?resolveRecordedComponent(data.rows,b):null])),[layout,data,visible]);
 const componentIds=layout.panels.map(p=>p.id).filter(id=>id.startsWith("c_"));
 const singleComplete=!binding||bindings.length===resolved.get(bindings[0]?.id)?.app.components.length;
 const panelName=id=>names[id]||(singleComplete?resolved.get(id)?.component.title:null)||"Unavailable component";
 const panels={chat:React.cloneElement(children,{key:"chat"}),work:<WorkArea key="work" desk={desk} tables={tables} visuals={visuals} providerCards={providerCards} locale={locale} visible={visible&&grid.visible.has("work")}/>,sources:<section key="sources" className="dz-desk-pane" aria-label="Sources"><h2>Sources</h2>{sources===undefined?<p role="status">Checking recorded sources…</p>:sources===null?<p role="alert">Recorded sources unavailable.</p>:sources.length===0?<p>No recorded sources in this conversation.</p>:<ul>{sources.map(s=><li key={s.url}><a href={s.url} target="_blank" rel="noopener noreferrer nofollow">{s.title}</a><small>{s.host} · {s.evidence==="direct_read"?"Page read":"Search result"}</small></li>)}</ul>}</section>,files:<WorkspaceFiles desk={desk} files={files} renderFiles={renderFiles} visible={visible&&grid.visible.has("files")}/>,activity:<section className="dz-desk-pane" aria-label="Activity"><h2>Activity</h2>{activity}</section>,apps:<WorkspaceApps desk={desk} visible={visible&&grid.visible.has("apps")} results={appResults}/>};
 for(const id of componentIds){
   const source=singleComplete?resolved.get(id):null;
   panels[id]=source?<ApplicationPane key={source.row.widgetRequestId+":"+source.index+":"+source.component.id} application={source.app} component={source.component} index={source.index} origin={{session:desk.session,conversationId:desk.cid,selectionVersion:workspaceState.selectionVersion,requestId:source.row.widgetRequestId}} evidence={{artifacts:source.row.artifacts,mcpAppResults:source.row.mcpAppResults,receipt:source.row.receipts}}/>:<p role="status">The original application response is not available in this conversation.</p>;
 }
 const ordered=[...layout.panels.map(p=>p.id),...DESK_IDS.filter(id=>!layout.panels.some(p=>p.id===id))];
 return <div className={"dz-desk"+(visible?" dz-desk-active":"")} data-chat-hidden={visible&&!grid.visible.has("chat")?"true":undefined} onDragOver={e=>{if(visible&&dragging.current&&dropTarget(e)?.id&&!desk.busy)e.preventDefault();}} onDrop={dockDrop} style={visible?{"--desk-columns":grid.columns,"--desk-rows":grid.rows,"--desk-chat-column":grid.cells.chat.gridColumn,"--desk-chat-row":grid.cells.chat.gridRow}:undefined}>
 {visible&&<section className="dz-desk-controls" lang={locale} dir={workspaceDirection(locale)} aria-label={t("Workspace layout controls")}>
 <div className="dz-desk-toolbar"><strong>{t(desk.preview?.automatic?"Automatic task layout · not saved":desk.preview?"Layout preview · not saved":desk.chatOverride?"This chat layout":desk.personalDefault?"Account default layout":"Project layout")}</strong><span>{desk.receipt?.project?"Project: "+desk.receipt.project.name:"This chat is not assigned to a verified project."}</span>{desk.chatOverride&&!desk.receipt?.chatSnapshot&&<span>Chat layout is local to this tab.</span>}{desk.preview&&desk.receipt?.chatSnapshot?.layout&&desk.receipt?.project&&<span>Saving a project layout preserves your separate chat override.</span>}
 {desk.preview?<><button disabled={desk.busy||!desk.receipt||desk.chatConflict} onClick={desk.keep}>{t("Keep for this chat")}</button><button disabled={desk.busy||responseBoundLayout(desk.preview.layout)||desk.conflict||!desk.receipt?.project||desk.preview.base===null} onClick={desk.save}>{t("Save to this project")}</button><button disabled={desk.busy} onClick={desk.cancel}>{t("Cancel")}</button></>:<>{desk.chatOverride&&<button disabled={desk.busy} onClick={desk.resetChat}>{t("Undo chat layout")}</button>}{desk.receipt?.snapshot?.revision>0&&<button disabled={desk.busy} onClick={desk.undo}>{t("Undo project layout")}</button>}</>}
 {desk.chatConflict&&<button disabled={desk.busy} onClick={desk.rebaseChat}>Use latest chat revision for this draft</button>}
 {desk.conflict&&<button disabled={desk.busy} onClick={desk.rebase}>Use latest revision for this draft</button>}
 {applications.length>0&&<label>Application <select aria-label={t("Switch workspace application")} disabled={desk.busy} value={applications.some(a=>a.key===selectedApp)?selectedApp:""} onChange={e=>{const app=applications.find(a=>a.key===e.target.value);if(app)desk.propose(app.layout);}}><option value="" disabled>{t("Choose an application")}</option>{applications.map(a=><option key={a.key} value={a.key}>{a.title}</option>)}</select></label>}
 <label>Focus view <select aria-label={t("Focus workspace panel")} value={focusId||""} onChange={e=>setFocus(e.target.value)}><option value="">{t("All panels")}</option>{layout.panels.map(p=><option key={p.id} value={p.id}>{panelName(p.id)}</option>)}</select></label>{focusId&&<button type="button" onClick={()=>setFocus(null)}>{t("Restore all panels")}</button>}<button disabled={desk.busy} onClick={desk.refresh}>{t("Refresh project")}</button><button type="button" disabled={desk.accountPreset!=="auto"} aria-pressed={!desk.autoAllowed} onClick={desk.toggleAutomatic}>{t(desk.autoAllowed?"Disable automatic layouts":"Enable automatic layouts")}</button></div>
 {desk.preview?.task&&<p role="status">{t(TASK_CATEGORIES[desk.preview.task])} · {t(desk.preview.personalized?"Using your saved task layout":"Task-specific preview")}</p>}
 {desk.error&&<p role="alert">{desk.error}</p>}
 <TaskProfileControls desk={desk} layout={layout} locale={locale}/>
 <details className="dz-layout-portable" open={commandsVisible} onToggle={e=>setCommandOpen(e.currentTarget.open?{session:desk.session,cid:desk.cid}:null)}><summary>{t("Local workspace commands")}</summary>{commandsVisible&&<LocalCommandControls key={desk.cid} scope={desk.session} ready={visible&&!desk.busy} parse={workspaceCommand} dispatch={action=>{if(action.kind==="restore"){setFocus(null);return true;}if(action.kind==="focus"){if(!layout.panels.some(p=>p.id===action.id))return false;setFocus(action.id);return true;}if(action.kind==="preview")return desk.propose(desk.profiles[action.id]||TASK_LAYOUTS[action.id],{task:action.id});return false;}} labels={{legend:t("Local workspace commands"),input:t("Workspace command"),placeholder:"Focus files",apply:t("Apply workspace command"),speak:t("Speak workspace command"),help:t("Focus a named panel, show all panels, or preview a task type. Commands are in English and cannot save or execute."),status:t("Workspace command status"),unsupported:t("Unsupported workspace command."),unavailable:t("Requested view is unavailable."),applied:t("Applied local workspace action.")}}/>}</details>
 {!focusId&&<><details className="dz-layout-advanced"><summary>{t("Customize layout")}</summary><div className="dz-desk-configuration"><label>Preview a workspace <select aria-label={t("Preview a workspace preset")} value="" disabled={desk.busy} onChange={e=>{if(Object.hasOwn(DESK_PRESETS,e.target.value))desk.propose(DESK_PRESETS[e.target.value]);}}><option value="">{t("Choose a layout")}</option><option value="research">{t("Research")}</option><option value="documents">{t("Documents and files")}</option><option value="development">{t("Files and execution")}</option><option value="apps">{t("Connected apps")}</option></select></label>
 {applications.length>0&&<label>Add recorded application <select aria-label="Add recorded application" value="" disabled={desk.busy} onChange={e=>{const app=applications.find(a=>a.key===e.target.value);const next=app&&appendRecordedApplication(layout,app.layout);if(next){desk.propose(next,{preserveBase:true});editConfig(configText,"Application added to this preview.");}else editConfig(configText,"Already included or workspace capacity reached.");}}><option value="">Choose application</option>{applications.map(a=><option key={a.key} value={a.key}>{a.title}</option>)}</select></label>}
 <details className="dz-desk-docking"><summary>{t("Dock panels")}</summary><div className="dz-desk-dock-fields"><label>Move<select value={dockFrom} onChange={e=>setDockFrom(e.target.value)}><option value="">Choose panel</option>{layout.panels.map(p=><option key={p.id} value={p.id}>{panelName(p.id)}</option>)}</select></label><label>Position<select value={dockPosition} onChange={e=>setDockPosition(e.target.value)}>{["left","right","above","below","tab"].map(pos=><option key={pos}>{pos}</option>)}</select></label><label>Relative to<select value={dockTo} onChange={e=>setDockTo(e.target.value)}><option value="">Choose target</option>{layout.panels.filter(p=>p.id!==dockFrom).map(p=><option key={p.id} value={p.id}>{panelName(p.id)}</option>)}</select></label><button type="button" disabled={desk.busy||!dockFrom||!dockTo||dockFrom===dockTo} onClick={()=>desk.dock(dockFrom,dockTo,dockPosition)}>Dock</button></div><p>Or drag a panel label onto a pane edge to split, or its center to tab.</p></details></div>
 {missingNative.length>0&&<label>{t("Add native panel")}<select aria-label={t("Add native panel")} value="" disabled={desk.busy} onChange={e=>{const next=changeNativeDeskPanel(layout,e.target.value,"add");if(next)desk.propose(next,{preserveBase:true});else editConfig(configText,t("Panel change unavailable while layout is locked."));}}><option value="">{t("Choose panel")}</option>{missingNative.map(id=><option key={id} value={id}>{panelName(id)}</option>)}</select></label>}
 <div className="dz-desk-arrange">{layout.panels.map((p,i)=><div key={p.id} onDragOver={e=>{if(dragging.current&&!desk.busy)e.preventDefault();}} onDrop={e=>{e.preventDefault();if(dragging.current&&!desk.busy)desk.edit(dragging.current,"drag",p.id);dragging.current=null;}}><strong draggable={!desk.busy&&!p.locked} title={p.locked?"Locked panel":"Drag to rearrange"} onDragStart={e=>{dragging.current=p.id;e.dataTransfer.effectAllowed="move";e.dataTransfer.setData("text/plain",p.id);}} onDragEnd={()=>{dragging.current=null;}}>{panelName(p.id)}</strong><button aria-label={"Move "+panelName(p.id)+" earlier"} disabled={desk.busy||p.locked||i===0} onClick={()=>desk.edit(p.id,"move",-1)}>←</button><button aria-label={"Move "+panelName(p.id)+" later"} disabled={desk.busy||p.locked||i===layout.panels.length-1} onClick={()=>desk.edit(p.id,"move",1)}>→</button><button aria-label={"Resize "+panelName(p.id)+" smaller"} disabled={desk.busy||p.locked||p.size===1} onClick={()=>desk.edit(p.id,"resize",-1)}>−</button><button aria-label={"Resize "+panelName(p.id)+" larger"} disabled={desk.busy||p.locked||p.size===4} onClick={()=>desk.edit(p.id,"resize",1)}>+</button><button type="button" aria-label={(p.locked?"Unlock ":"Lock ")+panelName(p.id)} aria-pressed={!!p.locked} disabled={desk.busy} onClick={()=>desk.togglePanelLock(p.id)}>{p.locked?"Unlock":"Lock"}</button>{p.id!=="chat"&&<button type="button" aria-label={"Remove "+panelName(p.id)} disabled={desk.busy||p.locked||layout.panels.length<=2} onClick={()=>{const next=p.id.startsWith("c_")?removeRecordedPanel(layout,p.id):changeNativeDeskPanel(layout,p.id,"remove");if(next)desk.propose(next,{preserveBase:true});else editConfig(configText,t("Panel change unavailable while layout is locked."));}}>×</button>}</div>)}</div>{configNotice&&<p role="status">{configNotice}</p>}
 <details className="dz-layout-portable"><summary>{t("Import or export a layout")}</summary><p>Share presentation settings only. Response-bound application data and permissions are not included.</p><label>{t("Layout configuration")}<textarea dir="ltr" rows={5} maxLength={8192} value={configText} onChange={e=>editConfig(e.target.value)}/></label><div className="dz-center-row-actions"><button type="button" disabled={desk.busy||responseBoundLayout(layout)} onClick={()=>{const value=exportDeskConfiguration(layout);if(value)editConfig(value,"Configuration ready to copy.");}}>{t("Export current layout")}</button><button type="button" disabled={desk.busy||!configText.trim()} onClick={()=>{const value=importDeskConfiguration(configText);editConfig(configText,value&&desk.propose(value)?"Valid configuration previewed; save only if desired.":"Invalid or unsupported configuration; no layout changed.");}}>{t("Preview imported layout")}</button></div>{configNotice&&<p role="status">{configNotice}</p>}</details></details></>}
 {grid.tabGroups.map(group=><WorkspaceTabGroup key={group.path} group={group} panelName={panelName} chooseTab={chooseTab}/>)}
 </section>}
 {visible&&!focusId&&deskSplitters(layout).filter(p=>grid.visible.has(p.first)&&grid.visible.has(p.second)).map(pair=><div key={"splitter:"+pair.id} className="dz-pane-splitter-track" style={grid.cells[pair.first]}><DeskSplitter layout={layout} pair={pair} desk={desk} panelName={panelName}/></div>)}
 {ordered.map(id=>id==="chat"?panels.chat:<div key={id} data-panel-id={id} className="dz-desk-slot" style={visible?grid.cells[id]:undefined} hidden={!visible||!grid.visible.has(id)}>{panels[id]}</div>)}
 </div>;
}


// Independent shared data applications use server ACLs and revision checks.
// They never mount another user's private transcript, tools or artifacts.
function SharedTableViews({draft,editable,busy,setCell}){
 const [view,setView]=React.useState("table"),[column,setColumn]=React.useState(0),[row,setRow]=React.useState(0),[page,setPage]=React.useState(0);
 const numeric=draft.columns.map((c,i)=>c.kind==="number"?i:-1).filter(i=>i>=0);
 const chosen=numeric.includes(column)?column:numeric[0];
 const analysis=sharedTableAnalysis(draft,chosen,page);
 const index=Math.min(row,Math.max(0,draft.rows.length-1));
 return <section aria-label="Shared application views">
  <div className="dz-center-row-actions" role="group" aria-label="Shared application view">
   {["table","record","analysis"].map(v=><button key={v} type="button" aria-pressed={view===v} onClick={()=>setView(v)}>{v==="table"?"Table view":v==="record"?"Record view":"Analysis view"}</button>)}
  </div>
  {view==="record"&&<div><h4>Record editor</h4><p>Edits update the same shared table draft. Save shared data to commit them.</p>
   {!draft.rows.length?<p>No rows. Add one in the table editor.</p>:<>
   <label>Record<select value={index} onChange={e=>setRow(Number(e.target.value))}>{draft.rows.map((_,i)=><option key={i} value={i}>Row {i+1}</option>)}</select></label>
   {draft.columns.map((c,j)=><label key={j}>{c.label||"Column "+(j+1)}{editable?<input aria-label={"Record field "+(j+1)} type={c.kind==="number"?"number":"text"} step="any" maxLength={500} disabled={busy} value={draft.rows[index][j]} onChange={e=>setCell(index,j,e.target.value.slice(0,500))}/>:<output aria-label={"Record field "+(j+1)}>{draft.rows[index][j]||"—"}</output>}</label>)}
   </>}
  </div>}
  {view==="analysis"&&<div><h4>Numeric analysis</h4><p>Calculated from the current shared table draft, not an external query.</p>
   {!numeric.length?<p>Add a numeric column in the table editor to analyze it.</p>:<>
    <label>Numeric column<select value={chosen} onChange={e=>{setColumn(Number(e.target.value));setPage(0);}}>{numeric.map(i=><option key={i} value={i}>{draft.columns[i].label||"Column "+(i+1)}</option>)}</select></label>
    {analysis?.invalid.length?<p role="alert">Invalid numeric values in rows {analysis.invalid.join(", ")}. Correct these before analysis.</p>:analysis&&<>
     <dl aria-label="Shared numeric summary">{[["Count",analysis.count],["Missing",analysis.missing],["Sum",analysis.sum],["Mean",analysis.mean],["Minimum",analysis.min],["Maximum",analysis.max]].map(([label,value])=><React.Fragment key={label}><dt>{label}</dt><dd><output aria-label={"Shared "+label}>{value===null?"—":Number(value.toPrecision(12)).toString()}</output></dd></React.Fragment>)}</dl>
     {analysis.chart&&<GenerativeUI data={analysis.chart} nested/>}
     {analysis.pageCount>1&&<div className="dz-center-row-actions"><button type="button" disabled={analysis.page===0} onClick={()=>setPage(analysis.page-1)}>Previous chart page</button><span>Page {analysis.page+1} of {analysis.pageCount}</span><button type="button" disabled={analysis.page+1>=analysis.pageCount} onClick={()=>setPage(analysis.page+1)}>Next chart page</button></div>}
    </>}
   </>}
  </div>}
 </section>;
}
export function SharedApplications({session,visible=true}){
 const base="/dz/v2/personal/applications";
 const [items,setItems]=React.useState([]),[selected,setSelected]=React.useState(null),[receipt,setReceipt]=React.useState(null),[draft,setDraft]=React.useState(null);
 const [title,setTitle]=React.useState(""),[token,setToken]=React.useState(""),[label,setLabel]=React.useState(""),[role,setRole]=React.useState("viewer");
 const [invite,setInvite]=React.useState(""),[members,setMembers]=React.useState([]),[notice,setNotice]=React.useState(""),[busy,setBusy]=React.useState(false);
 const controller=React.useRef(null),locked=React.useRef(false),latest=React.useRef(null),epoch=React.useRef(0),refreshing=React.useRef(null);
 const [conflict,setConflict]=React.useState(null),[writeUnconfirmed,setWriteUnconfirmed]=React.useState(false);
 const dirty=!!receipt&&!!draft&&JSON.stringify(receipt.data)!==JSON.stringify(draft);
 latest.current={selected,dirty,receipt,draft};
 const current=()=>controller.current&&!controller.current.signal.aborted&&workspaceState.session===session;
 const validSummary=x=>x&&uuid(x.id)&&typeof x.title==="string"&&Number.isSafeInteger(x.revision)&&x.revision>0&&["owner","editor","viewer"].includes(x.role);
 const valid=x=>validSummary(x)&&Array.isArray(x.data?.columns)&&x.data.columns.length>=1&&x.data.columns.length<=12&&x.data.columns.every(c=>typeof c.label==="string"&&["text","number"].includes(c.kind))&&Array.isArray(x.data.rows)&&x.data.rows.length<=200&&x.data.rows.every(row=>Array.isArray(row)&&row.length===x.data.columns.length&&row.every(v=>typeof v==="string"&&v.length<=500));
 const loadList=async()=>{const r=await requestJson(base,{signal:controller.current.signal});if(!Array.isArray(r.applications)||!r.applications.every(validSummary))throw Error("Invalid application inventory");if(current())setItems(r.applications);};
 function readStillCurrent(c,e,id,background=false){
   return current()&&controller.current===c&&epoch.current===e&&(!background||!locked.current&&latest.current.selected===id);
 }
 function clearSelection(){setReceipt(null);setDraft(null);setSelected(null);setMembers([]);setInvite("");setConflict(null);setWriteUnconfirmed(false);}
 function adopt(r){setReceipt(r);setDraft(r.data);setSelected(r.id);setConflict(null);setWriteUnconfirmed(false);if(r.role!=="owner"){setMembers([]);setInvite("");}}
 async function read(id,{replace=true}={}){
   const c=controller.current,e=epoch.current;
   const r=await requestJson(base+"/"+id,{signal:c.signal});
   if(!valid(r)||r.id!==id)throw Error("Invalid application receipt");
   if(!readStillCurrent(c,e,id,!replace))return;
   if(!replace){
    const old=latest.current;
    if(r.revision<old.receipt.revision)return;
    if(old.dirty&&r.role!=="viewer"){
     if(r.revision!==old.receipt.revision)setNotice("Another editor saved changes. Review latest shared data before saving.");
     return;
    }
   }
   let m=null;
   if(r.role==="owner"){m=await requestJson(base+"/"+id+"/members",{signal:c.signal});if(!Array.isArray(m.members))throw Error("Invalid member inventory");}
   if(!readStillCurrent(c,e,id,!replace))return;
   if(!replace&&(r.revision<latest.current.receipt.revision||latest.current.dirty&&r.role!=="viewer"))return;
   if(!replace&&latest.current.dirty&&r.role==="viewer")setNotice("Your edit access changed. Unsaved edits were removed from this view.");
   adopt(r);setMembers(m?.members||[]);
 }
 React.useEffect(()=>{const c=new AbortController();controller.current=c;epoch.current++;locked.current=false;refreshing.current=null;void loadList().catch(e=>{if(current()&&controller.current===c)setNotice(e.message);});return()=>{c.abort();epoch.current++;if(controller.current===c)controller.current=null;};},[session]);
 React.useEffect(()=>{
  if(!selected)return;
  const refresh=()=>{
   if(!visible||document.visibilityState!=="visible"||!current()||locked.current||refreshing.current)return;
   const c=controller.current,e=epoch.current,flight={};refreshing.current=flight;
   void (async()=>{try{await read(selected,{replace:false});}
   catch(error){if(readStillCurrent(c,e,selected,true)){if([401,403,404].includes(error.status))clearSelection();setNotice(error.message);}}
   finally{if(refreshing.current===flight)refreshing.current=null;}})();
  };
  const timer=window.setInterval(refresh,10000);window.addEventListener("focus",refresh);document.addEventListener("visibilitychange",refresh);
  return()=>{window.clearInterval(timer);window.removeEventListener("focus",refresh);document.removeEventListener("visibilitychange",refresh);};
 },[selected,session,visible]);
 async function act(fn){
   if(!current()||locked.current)return;
   const c=controller.current;epoch.current++;locked.current=true;setBusy(true);setNotice("");
   try{await fn();}catch(e){if(current()&&controller.current===c){setNotice(e.status===409?"Concurrent change detected. Your draft is retained; review latest shared data.":e.message||"Application action not confirmed.");if([401,403,404].includes(e.status))clearSelection();}}
   finally{if(controller.current===c){locked.current=false;if(current())setBusy(false);}}
 }
 function open(id){if(dirty&&!window.confirm("Discard unsaved application edits?"))return;setInvite("");setConflict(null);void act(()=>read(id));}
 async function reviewLatest(){
   const c=controller.current,e=epoch.current,id=selected;
   const r=await requestJson(base+"/"+id,{signal:c.signal});
   if(!valid(r)||r.id!==id||r.revision<receipt.revision)throw Error("Invalid latest application receipt");
   if(!readStillCurrent(c,e,id))return;
   if(r.role==="viewer"){adopt(r);setNotice("Edit access changed. The current shared data is read-only.");return;}
   if(r.revision===receipt.revision){if(JSON.stringify(r.data)!==JSON.stringify(receipt.data))throw Error("Inconsistent same-revision readback");setConflict(null);setWriteUnconfirmed(false);setNotice("No newer revision. Your draft remains unsaved.");return;}
   if(JSON.stringify(r.data)===JSON.stringify(draft)){adopt(r);setNotice("Current shared values match your draft. Readback verified; no additional write sent.");return;}
   setConflict(r);setNotice("Review both tables before choosing how to resolve the conflict. No data has been saved.");
 }
 function resolveConflict(keepDraft){
   if(!conflict||busy||!current()||conflict.id!==selected||conflict.revision<=receipt.revision)return;
   if(keepDraft&&!window.confirm("Keep the entire local draft over the reviewed shared revision? This can replace other editors’ changes when you explicitly save."))return;
   epoch.current++;
   if(keepDraft){setReceipt(conflict);setConflict(null);setWriteUnconfirmed(false);setNotice("Draft retained against reviewed revision. Review and explicitly save; newer edits will still be rejected.");}
   else{adopt(conflict);setNotice("Latest reviewed data loaded. Your draft was discarded.");}
 }
 function comparisonTable(data,name){
   return <div style={{overflowX:"auto"}}><table aria-label={name}><thead><tr>{data.columns.map((c,j)=><th key={j} scope="col">{c.label} ({c.kind})</th>)}</tr></thead><tbody>{data.rows.map((row,i)=><tr key={i}>{row.map((v,j)=><td key={j}>{v}</td>)}</tr>)}</tbody></table></div>;
 }
 const editable=receipt&&["owner","editor"].includes(receipt.role),owner=receipt?.role==="owner";
 const setCell=(i,j,value)=>setDraft(old=>({...old,rows:old.rows.map((row,k)=>k===i?row.map((v,n)=>n===j?value:v):row)}));
 return <section aria-label="Independent shared applications" className="v4-product-card"><h2>Shared applications</h2><p>Independent data tables, with explicit access roles. Sharing an application does not share any conversation, provider connection or private file.</p>
 <div className="v4-filter-row"><label>New application name<input maxLength={80} value={title} onChange={e=>setTitle(e.target.value)}/></label><button type="button" disabled={busy||!title.trim()} onClick={()=>void act(async()=>{if(dirty&&!window.confirm("Discard unsaved application edits?"))return;const r=await requestJson(base,{method:"POST",body:{id:crypto.randomUUID(),title:title.trim(),data:{columns:[{label:"Item",kind:"text"},{label:"Value",kind:"number"}],rows:[["",""]]}},signal:controller.current.signal});if(!valid(r))throw Error("Creation not confirmed");setTitle("");setInvite("");await loadList();await read(r.id);})}>Create table application</button></div>
 <div className="v4-filter-row"><label>Invitation code<input type="password" autoComplete="off" maxLength={43} value={token} onChange={e=>setToken(e.target.value)}/></label><label>Your display label<input maxLength={80} value={label} onChange={e=>setLabel(e.target.value)}/></label><button type="button" disabled={busy||token.length!==43||!label.trim()} onClick={()=>void act(async()=>{if(dirty&&!window.confirm("Discard unsaved application edits?"))return;const r=await requestJson(base+"/join",{method:"POST",body:{token,label:label.trim()},signal:controller.current.signal});if(!valid(r))throw Error("Join not confirmed");setToken("");setInvite("");await loadList();await read(r.id);})}>Join application</button></div>
 <button type="button" disabled={busy} onClick={()=>void act(loadList)}>Refresh applications</button>
 <ul>{items.map(x=><li key={x.id}><button type="button" disabled={busy} aria-pressed={x.id===selected} onClick={()=>open(x.id)}>{x.title} · {x.role}</button></li>)}</ul>
 {receipt&&draft&&<article><h3>{receipt.title}</h3><p>Revision {receipt.revision} · {receipt.role}{dirty?" · Unsaved changes":""}</p>
 <SharedTableViews key={receipt.id} draft={draft} editable={editable} busy={busy} setCell={setCell}/>
 <div style={{overflowX:"auto"}}><table aria-label="Shared data table"><thead><tr>{draft.columns.map((c,j)=><th key={j} scope="col">{editable?<><input aria-label={"Column "+(j+1)+" label"} maxLength={80} value={c.label} disabled={busy} onChange={e=>setDraft(old=>({...old,columns:old.columns.map((v,k)=>k===j?{...v,label:e.target.value}:v)}))}/><select aria-label={"Column "+(j+1)+" type"} disabled={busy} value={c.kind} onChange={e=>setDraft(old=>({...old,columns:old.columns.map((v,k)=>k===j?{...v,kind:e.target.value}:v)}))}><option value="text">Text</option><option value="number">Number</option></select></>:c.label}</th>)}{editable&&<th scope="col">Row actions</th>}</tr></thead><tbody>{draft.rows.map((row,i)=><tr key={i}>{row.map((v,j)=><td key={j}>{editable?<input disabled={busy} type={draft.columns[j].kind==="number"?"number":"text"} step="any" maxLength={500} aria-label={"Row "+(i+1)+" column "+(j+1)} value={v} onChange={e=>setCell(i,j,e.target.value.slice(0,500))}/>:v}</td>)}{editable&&<td><button type="button" disabled={busy} aria-label={"Remove row "+(i+1)} onClick={()=>setDraft(old=>({...old,rows:old.rows.filter((_,k)=>k!==i)}))}>Remove</button></td>}</tr>)}</tbody></table></div>
 {editable&&<div className="dz-center-row-actions"><button type="button" disabled={busy||draft.rows.length>=200} onClick={()=>setDraft(old=>({...old,rows:[...old.rows,old.columns.map(()=>"")]}))}>Add row</button><button type="button" disabled={busy||draft.columns.length>=12} onClick={()=>setDraft(old=>({columns:[...old.columns,{label:"Column "+(old.columns.length+1),kind:"text"}],rows:old.rows.map(row=>[...row,""])}))}>Add column</button><button type="button" disabled={busy||draft.columns.length<=1} onClick={()=>{if(window.confirm("Remove the final column from your draft?"))setDraft(old=>({columns:old.columns.slice(0,-1),rows:old.rows.map(row=>row.slice(0,-1))}));}}>Remove last column</button><button type="button" disabled={busy||!dirty||!!conflict||writeUnconfirmed} onClick={()=>void act(async()=>{setWriteUnconfirmed(true);const r=await requestJson(base+"/"+selected,{method:"PATCH",body:{expected_revision:receipt.revision,data:draft},signal:controller.current.signal});if(!current())return;if(!valid(r)||!confirmedSharedTableWrite(r,draft,selected,receipt.revision))throw Error("Save outcome unconfirmed. Review latest shared data before another save.");adopt(r);setNotice("Shared application saved.");})}>Save shared data</button></div>}
 {editable&&dirty&&<button type="button" disabled={busy} onClick={()=>void act(reviewLatest)}>Review latest shared data</button>}
 {writeUnconfirmed&&dirty&&<p role="note">Read the latest shared data before submitting another write.</p>}
 {conflict&&dirty&&<section aria-label="Shared data conflict review"><h4>Concurrent edit review</h4><p>Latest reviewed revision {conflict.revision}. Rows are positional, so no automatic merge is attempted. Compare the complete tables.</p><h5>Your unsaved draft</h5>{comparisonTable(draft,"Your unsaved draft")}<h5>Latest shared data</h5>{comparisonTable(conflict.data,"Latest shared data")}<button type="button" disabled={busy} onClick={()=>resolveConflict(true)}>Keep entire draft for explicit save</button><button type="button" disabled={busy} onClick={()=>resolveConflict(false)}>Use latest shared data and discard draft</button><button type="button" disabled={busy} onClick={()=>setConflict(null)}>Close review without saving</button></section>}
 <button type="button" disabled={busy} onClick={()=>{if(!dirty||window.confirm("Discard unsaved draft and reload latest shared data?"))void act(()=>read(selected));}}>Reload shared data</button>
 {owner&&<details><summary>Manage access</summary><label>Invitation role<select value={role} onChange={e=>setRole(e.target.value)}><option value="viewer">Viewer</option><option value="editor">Editor</option></select></label><button type="button" disabled={busy} onClick={()=>void act(async()=>{const r=await requestJson(base+"/"+selected+"/invites",{method:"POST",body:{role},signal:controller.current.signal});if(typeof r.token!=="string"||r.token.length!==43)throw Error("Invitation not confirmed");setInvite(r.token);})}>Create one-use invitation</button>
 {invite&&<div><p>Share this code privately with the intended participant. It expires in 24 hours; anyone holding it may redeem it once.</p><input aria-label="New invitation code" readOnly value={invite}/><button type="button" onClick={()=>setInvite("")}>Hide code</button></div>}
 <button type="button" disabled={busy} onClick={()=>void act(async()=>{await requestJson(base+"/"+selected+"/invites",{method:"DELETE",signal:controller.current.signal});setInvite("");setNotice("Pending invitations revoked.");})}>Revoke pending invitations</button>
 <ul>{members.map(m=><li key={m.principal_id}>{m.label} · {m.role} <button type="button" disabled={busy} onClick={()=>{if(window.confirm("Revoke this participant’s application access?"))void act(async()=>{await requestJson(base+"/"+selected+"/members/"+encodeURIComponent(m.principal_id),{method:"DELETE",signal:controller.current.signal});const r=await requestJson(base+"/"+selected+"/members",{signal:controller.current.signal});setMembers(r.members);});}}>Revoke {m.label}</button></li>)}</ul>
 <button type="button" disabled={busy} onClick={()=>{if(window.confirm("Delete this shared application and its data for all participants?"))void act(async()=>{await requestJson(base+"/"+selected+"?expected_revision="+receipt.revision,{method:"DELETE",signal:controller.current.signal});clearSelection();await loadList();});}}>Delete shared application</button></details>}</article>}
 {notice&&<p role="status">{notice}</p>}</section>;
}


export function ExtensionLibrary({session}){
 const route="/dz/v2/personal/extensions";
 const [items,setItems]=React.useState([]),[apps,setApps]=React.useState([]),[bound,setBound]=React.useState(""),[text,setText]=React.useState(""),[review,setReview]=React.useState(null),[opened,setOpened]=React.useState(null),[notice,setNotice]=React.useState(""),[busy,setBusy]=React.useState(false);
 const controller=React.useRef(null),lock=React.useRef(false);
 const current=()=>controller.current&&!controller.current.signal.aborted&&workspaceState.session===session;
 const digest=async html=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(html))),b=>b.toString(16).padStart(2,"0")).join("");
 const validManifest=(m,html=false)=>m&&m.sdk_version===1&&typeof m.identifier==="string"&&/^[a-z][a-z0-9_-]{0,39}\.[a-z][a-z0-9_-]{0,39}$/.test(m.identifier)&&typeof m.version==="string"&&/^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$/.test(m.version)&&typeof m.title==="string"&&m.title.length>0&&m.title.length<=80&&typeof m.description==="string"&&m.description.length<=500&&Array.isArray(m.capabilities)&&m.capabilities.length<=2&&new Set(m.capabilities).size===m.capabilities.length&&m.capabilities.every(c=>["shared_table_read","shared_table_stage"].includes(c))&&(!html||typeof m.html==="string"&&m.html.trim()&&new TextEncoder().encode(m.html).length<=262144);
 const valid=(r,html=false)=>r&&validManifest(r.manifest,html)&&Number.isSafeInteger(r.revision)&&r.revision>0&&typeof r.enabled==="boolean"&&/^[a-f0-9]{64}$/.test(r.sha256);
 async function refresh(){
  const [r,a]=await Promise.all([requestJson(route,{signal:controller.current.signal}),requestJson("/dz/v2/personal/applications",{signal:controller.current.signal})]);
  if(!Array.isArray(r.extensions)||!r.extensions.every(x=>valid(x))||!Array.isArray(a.applications))throw Error("Invalid extension inventory");
  if(current()){setItems(r.extensions);setApps(a.applications.filter(x=>uuid(x.id)&&typeof x.title==="string"&&["owner","editor","viewer"].includes(x.role)));setOpened(old=>old&&r.extensions.some(x=>x.enabled&&x.revision===old.extension.revision&&x.manifest.identifier===old.extension.manifest.identifier)?old:null);}
 }
 React.useEffect(()=>{const c=new AbortController();controller.current=c;void refresh().catch(e=>{if(current())setNotice(e.message);});return()=>{c.abort();controller.current=null;};},[session]);
 async function act(fn){
  if(!current()||lock.current)return;
  lock.current=true;setBusy(true);setNotice("");
  try{await fn();}catch(e){if(current())setNotice(e.message||"Extension action not confirmed.");}
  finally{lock.current=false;if(current())setBusy(false);}
 }
 async function inspect(){
  const manifest=JSON.parse(text);
  if(!validManifest(manifest,true)||Object.keys(manifest).some(k=>!["sdk_version","identifier","version","title","description","capabilities","html"].includes(k)))throw Error("Invalid extension SDK v1 manifest.");
  const sha256=await digest(manifest.html);
  if(current())setReview({manifest,sha256,expected_revision:items.find(x=>x.manifest.identifier===manifest.identifier)?.revision||0});
 }
 async function launch(item){
  const r=await requestJson(route+"/"+encodeURIComponent(item.manifest.identifier),{signal:controller.current.signal});
  if(!valid(r,true)||r.revision!==item.revision||r.sha256!==item.sha256||!r.enabled||await digest(r.manifest.html)!==r.sha256)throw Error("Installed extension failed integrity or version check.");
  if(current())setOpened({extension:r,boundApp:apps.find(a=>a.id===bound)||null});
 }
 return <section className="v4-product-card" aria-label="Extension library"><h2>Extensions</h2><p>Install reviewed SDK v1 components. Code runs in an isolated offline frame. It cannot use connected providers or private files; table access requires an explicit binding.</p>
 <label>Extension manifest JSON<textarea rows={7} maxLength={300000} value={text} onChange={e=>{setText(e.target.value);setReview(null);}}/></label><button type="button" disabled={busy||!text.trim()} onClick={()=>void act(inspect)}>Review manifest</button>
 {review&&<div><h3>{review.manifest.title} · {review.manifest.version}</h3><p>{review.manifest.description}</p><p>Declared capabilities: {review.manifest.capabilities.join(", ")||"Local interface only"}</p><p style={{overflowWrap:"anywhere"}}>Resource SHA-256: {review.sha256}</p><details><summary>Inspect source HTML</summary><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere",maxHeight:280,overflow:"auto"}}>{review.manifest.html}</pre></details><button type="button" disabled={busy} onClick={()=>void act(async()=>{const result=await requestJson(route,{method:"POST",body:{manifest:review.manifest,expected_revision:review.expected_revision,expected_sha256:review.sha256},signal:controller.current.signal});if(!valid(result)||result.sha256!==review.sha256)throw Error("Installation not confirmed");setReview(null);setText("");setOpened(null);await refresh();setNotice("Reviewed extension installed. Enable it explicitly to run.");})}>Install reviewed extension</button></div>}
 <button type="button" disabled={busy} onClick={()=>void act(refresh)}>Refresh extensions</button>
 <label>Application to bind when opening <select value={bound} onChange={e=>{setBound(e.target.value);setOpened(null);}}><option value="">No application data</option>{apps.map(a=><option key={a.id} value={a.id}>{a.title} · {a.role}</option>)}</select></label>
 <ul>{items.map(item=><li key={item.manifest.identifier}><strong>{item.manifest.title} · {item.manifest.version}</strong> · {item.enabled?"Enabled":"Disabled"} <button type="button" disabled={busy} onClick={()=>void act(async()=>{await requestJson(route+"/"+encodeURIComponent(item.manifest.identifier),{method:"PATCH",body:{expected_revision:item.revision,enabled:!item.enabled},signal:controller.current.signal});setOpened(null);await refresh();})}>{item.enabled?"Disable":"Enable"} {item.manifest.title}</button><button type="button" disabled={busy||!item.enabled} onClick={()=>void act(()=>launch(item))}>Open {item.manifest.title}</button><button type="button" disabled={busy} onClick={()=>{if(window.confirm("Remove this extension? Application data will be retained."))void act(async()=>{await requestJson(route+"/"+encodeURIComponent(item.manifest.identifier)+"?expected_revision="+item.revision,{method:"DELETE",signal:controller.current.signal});setOpened(null);await refresh();});}}>Uninstall {item.manifest.title}</button></li>)}</ul>
 {opened&&<InstalledExtensionFrame key={opened.extension.manifest.identifier+":"+opened.extension.revision} session={session} extension={opened.extension} boundApp={opened.boundApp} onClose={()=>setOpened(null)}/>}
 {notice&&<p role="status">{notice}</p>}</section>;
}
