import React from "react";
import {marked} from "marked";
import {requestJson,workspaceState} from "./runtime.jsx";
import {subscribeTranscript,getTranscriptSnapshot,getInitialTranscriptSnapshot} from "./transcript-store.js";
import {extractGenerativeUI} from "./GenerativeUI.jsx";
import {DEFAULT_DESK,validDeskLayout,deskSnapshot,editDesk,verifyRecordedLinks} from "./workspace-layout.js";

const route="/dz/v2/personal/projects";
const uuid=v=>typeof v==="string"&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(v);
const names={chat:"Chat",work:"Work Area",sources:"Sources"};
const projectPath=id=>route+"/"+encodeURIComponent(id)+"/layout";
export function useWorkspaceDesk(state,enabled){
 const session=enabled&&state.firstParty&&!state.archiveSelected&&uuid(state.conversationId)?state.session:null;
 const cid=session?state.conversationId:null;
 const [loaded,setLoaded]=React.useState(null),[draft,setDraft]=React.useState(null),[local,setLocal]=React.useState(null),[error,setError]=React.useState(null),[busy,setBusy]=React.useState(false),[reload,setReload]=React.useState(0);
 const active=React.useRef(null);
 const scoped=x=>x?.session===session&&x?.cid===cid;
 const receipt=scoped(loaded)?loaded:null,preview=scoped(draft)?draft:null;
 const chatEntry=local?.session===session?local.chats.get(cid):undefined;
 const chatLayout=chatEntry?.layout;
 const saved=chatLayout!==undefined?chatLayout:receipt?.snapshot?.layout??null;
 const layout=preview?.layout??saved;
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
       if(!c.signal.aborted&&active.current===ctx&&current())setLoaded({session,cid,project,snapshot});
     }catch(e){if(!c.signal.aborted&&active.current===ctx)setError({session,cid,message:e.message||"Project layout unavailable."});}
   })();
   return()=>{c.abort();if(active.current===ctx)active.current=null;};
 },[session,cid,reload]);
 React.useEffect(()=>{setLocal(old=>old?.session===session?old:null);setDraft(old=>old?.session===session?old:null);},[session]);
 function propose(value){
   if(!current()||!validDeskLayout(value))return false;
   setDraft({session,cid,layout:value,base:receipt?.snapshot?.revision??null,projectId:receipt?.project?.id??null});
   setError(null);return true;
 }
 function edit(id,kind,delta){
   if(!layout||!current()||busy)return;
   const next=editDesk(layout,id,kind,delta);
   setDraft({session,cid,layout:next,base:preview?preview.base:receipt?.snapshot?.revision??null,projectId:preview?preview.projectId:receipt?.project?.id??null});
 }
 function cancel(){if(current()&&!busy){setDraft(null);setError(null);}}
 function keep(){
   if(!preview||!current()||busy)return;
   setLocal(old=>{const chats=new Map(old?.session===session?old.chats:[]);chats.set(cid,{layout:preview.layout,previous:chats.get(cid)?.layout});return {session,chats};});
   setDraft(null);setError(null);
 }
 function resetChat(){
   if(!current()||busy)return;
   setLocal(old=>{const chats=new Map(old?.session===session?old.chats:[]);const entry=chats.get(cid);if(entry?.previous)chats.set(cid,{layout:entry.previous,previous:entry.layout});else chats.delete(cid);return {session,chats};});
 }
 const conflict=Boolean(preview&&receipt?.snapshot&&(preview.base!==receipt.snapshot.revision||preview.projectId!==receipt.project?.id));
 function rebase(){
   if(!preview||!receipt?.project||!current()||busy)return;
   setDraft({...preview,base:receipt.snapshot.revision,projectId:receipt.project.id});setError(null);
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
     if(JSON.stringify(snapshot.layout)!==JSON.stringify(value))throw Error("Layout save was not confirmed.");
     setLoaded({...receipt,snapshot});setDraft(null);
     // A confirmed project save clears only this chat override.
     setLocal(old=>{const chats=new Map(old?.session===session?old.chats:[]);chats.delete(cid);return {session,chats};});
   }catch(e){
     if(current()&&active.current===ctx){setError({session,cid,message:e.status===409?"Project layout changed. Your draft is preserved. Review the latest revision before saving.":e.message||"Layout save not confirmed."});
       if(e.status===409){try{const snapshot=deskSnapshot(await requestJson(projectPath(receipt.project.id),{signal:ctx.c.signal}));if(current()&&active.current===ctx)setLoaded({...receipt,snapshot});}catch{}}
     }
   }finally{ctx.writing=false;if(active.current===ctx)setBusy(false);}
 }
 return {session,cid,layout,preview,receipt,chatOverride:chatLayout!==undefined,busy,conflict,error:scoped(error)?error.message:"",propose,edit,cancel,keep,resetChat,rebase,refresh:()=>setReload(n=>n+1),save:()=>{if(preview&&!conflict)void write(preview.layout,preview.base);},undo:()=>{if(!preview&&receipt?.snapshot?.revision>0)void write(receipt.snapshot.previous_layout,receipt.snapshot.revision);}};
}

function useDeskData(desk,visible){
 const data=React.useSyncExternalStore(subscribeTranscript,getTranscriptSnapshot,getInitialTranscriptSnapshot);
 const rows=React.useMemo(()=>visible&&data.visible&&!data.mesh&&!data.archived?data.rows.filter(r=>r.role==="assistant"&&!r.pending&&!r.error&&!r.plain&&typeof r.content==="string").slice(-30):[],[data,visible]);
 const tables=React.useMemo(()=>rows.flatMap(row=>extractGenerativeUI(row.content).parts.filter(p=>p.kind==="widget"&&["table","data_grid"].includes(p.data?.type)).map(p=>({key:String(row.id)+":"+p.index,data:p.data}))).reverse(),[rows]);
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
 return {tables,sources:sources?.session===desk.session&&sources?.cid===desk.cid?sources.items:undefined};
}
function WorkArea({desk,tables}){
 const [state,setState]=React.useState(null);
 const same=state?.session===desk.session&&state?.cid===desk.cid;
 const selected=tables.find(t=>t.key===(same?state.selected:null))||tables[0];
 const edits=same?state.edits:{};
 const select=key=>setState(old=>({session:desk.session,cid:desk.cid,selected:key,edits:old?.session===desk.session&&old?.cid===desk.cid?old.edits:{}}));
 const change=(r,c,value)=>setState(old=>{
   const current=old?.session===desk.session&&old?.cid===desk.cid?old.edits:{};
   return {session:desk.session,cid:desk.cid,selected:selected.key,edits:{...current,[selected.key]:{...current[selected.key],[r+":"+c]:value}}};
 });
 return <section className="dz-desk-pane" aria-label="Work Area"><h2>Work Area</h2>
 {!selected?<p>No comparison table in this conversation yet. Ask DragonZpyder for a comparison.</p>:<>
 <label>Response comparison<select value={selected.key} onChange={e=>select(e.target.value)}>{tables.map(t=><option key={t.key} value={t.key}>{t.data.title}</option>)}</select></label>
 <p>Response data · edits are your local working copy, not verified changes to the original.</p>
 <div className="dz-desk-table"><table><thead><tr>{selected.data.columns.map((col,i)=><th scope="col" key={i}>{col}</th>)}</tr></thead><tbody>{selected.data.rows.map((row,r)=><tr key={r}>{row.map((cell,c)=><td key={c}><input maxLength={240} aria-label={selected.data.columns[c]+" row "+(r+1)} value={edits[selected.key]?.[r+":"+c]??String(cell)} onChange={e=>change(r,c,e.target.value)}/></td>)}</tr>)}</tbody></table></div>
 </>}</section>;
}
export function WorkspaceDesk({desk,enabled,children}){
 const visible=Boolean(enabled&&desk.layout),{tables,sources}=useDeskData(desk,visible);
 const layout=visible?desk.layout:DEFAULT_DESK;
 const panels={chat:React.cloneElement(children,{key:"chat"}),work:<WorkArea key="work" desk={desk} tables={tables}/>,sources:<section key="sources" className="dz-desk-pane" aria-label="Sources"><h2>Sources</h2>{sources===undefined?<p role="status">Checking recorded sources…</p>:sources===null?<p role="alert">Recorded sources unavailable.</p>:sources.length===0?<p>No recorded sources in this conversation.</p>:<ul>{sources.map(s=><li key={s.url}><a href={s.url} target="_blank" rel="noopener noreferrer nofollow">{s.title}</a><small>{s.host} · {s.evidence==="direct_read"?"Page read":"Search result"}</small></li>)}</ul>}</section>};
 return <div className={"dz-desk"+(visible?" dz-desk-active":"")} style={visible?{"--desk-columns":layout.panels.map(p=>"minmax(0,"+p.size+"fr)").join(" ")}:undefined}>
 {visible&&<section className="dz-desk-controls" aria-label="Workspace layout controls">
 <div className="dz-desk-toolbar"><strong>{desk.preview?"Layout preview · not saved":desk.chatOverride?"This chat layout":"Project layout"}</strong><span>{desk.receipt?.project?"Project: "+desk.receipt.project.name:"This chat is not assigned to a verified project."}</span>
 {desk.preview?<><button disabled={desk.busy} onClick={desk.keep}>Keep for this chat</button><button disabled={desk.busy||desk.conflict||!desk.receipt?.project||desk.preview.base===null} onClick={desk.save}>Save to this project</button><button disabled={desk.busy} onClick={desk.cancel}>Cancel</button></>:<>{desk.chatOverride&&<button disabled={desk.busy} onClick={desk.resetChat}>Undo chat layout</button>}{desk.receipt?.snapshot?.revision>0&&<button disabled={desk.busy} onClick={desk.undo}>Undo project layout</button>}</>}
 {desk.conflict&&<button disabled={desk.busy} onClick={desk.rebase}>Use latest revision for this draft</button>}
 <button disabled={desk.busy} onClick={desk.refresh}>Refresh project</button></div>
 {desk.error&&<p role="alert">{desk.error}</p>}
 <div className="dz-desk-arrange">{layout.panels.map((p,i)=><div key={p.id}><strong>{names[p.id]}</strong><button aria-label={"Move "+names[p.id]+" earlier"} disabled={desk.busy||i===0} onClick={()=>desk.edit(p.id,"move",-1)}>←</button><button aria-label={"Move "+names[p.id]+" later"} disabled={desk.busy||i===2} onClick={()=>desk.edit(p.id,"move",1)}>→</button><button aria-label={"Resize "+names[p.id]+" smaller"} disabled={desk.busy||p.size===1} onClick={()=>desk.edit(p.id,"resize",-1)}>−</button><button aria-label={"Resize "+names[p.id]+" larger"} disabled={desk.busy||p.size===4} onClick={()=>desk.edit(p.id,"resize",1)}>+</button></div>)}</div>
 </section>}
 {layout.panels.map(p=>p.id==="chat"?panels.chat:<div key={p.id} className="dz-desk-slot" hidden={!visible}>{panels[p.id]}</div>)}
 </div>;
}
