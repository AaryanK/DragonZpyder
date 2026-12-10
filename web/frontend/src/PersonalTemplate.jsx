import React from "react";
import { createPortal } from "react-dom";
import { renderMarkdown } from "./markdown.js";
import { useWorkspaceState, patchWorkspace, setWorkspaceDraft, setWorkspaceConsent } from "./runtime.jsx";
import {readUiPreferences,saveUiPreferences} from "./ui-preferences.js";
import { CommandPalette, QuickAddMenu, WorkspaceHub, SidebarToggle, ModeSwitchConfirm, useModalFocus } from "./WorkspaceControls.jsx";
import { WorkspaceCenter } from "./WorkspaceCenter.jsx";
import { NativeMcpCenter } from "./NativeMcpCenter.jsx";
import { ReadOnlyArtifactPreview, supportsArtifactPreview } from "./NativeMcpCenter.jsx";
import { VoiceOrb } from "./VoiceOrb.jsx";
import "./workspace-center.css";
import { UiIcon } from "./UiIcon.jsx";
import {useProductAppearance} from "./ProductAppearance.jsx";
import {AppearanceEditor} from "./AppearanceSettings.jsx";
import {LuminousShell,LuminousWelcome,LuminousContextPanel} from "./LuminousShell.jsx";
import {extractGenerativeUI,GenerativeUI} from "./GenerativeUI.jsx";
import {requestJson} from "./runtime.jsx";


/**
 * Browser-only camera attachment.
 * Capture stays in the browser until the user explicitly sends the draft;
 * it enters the already governed AI Mesh attachment handler.
 */
function CameraAttachment() {
  const [open, setOpen] = React.useState(false);
  const dialogRef = React.useRef(null);
  useModalFocus(dialogRef,open);
  const [error, setError] = React.useState("");
  const preview = React.useRef(null);
  const stream = React.useRef(null);
  const close = React.useCallback(() => {
    stream.current?.getTracks().forEach(track => track.stop());
    stream.current = null;
    setOpen(false);
  }, []);
  React.useEffect(() => {
    if (!open) return;
    let cancelled = false;
    const start = async () => {
      try {
        if (!navigator.mediaDevices?.getUserMedia) throw new Error("Camera access is not supported in this browser.");
        const media = await navigator.mediaDevices.getUserMedia({
          audio: false, video: { facingMode: { ideal: "environment" } },
        });
        if (cancelled) { media.getTracks().forEach(track => track.stop()); return; }
        stream.current = media;
        if (preview.current) {
          preview.current.srcObject = media;
          await preview.current.play().catch(() => {});
        }
      } catch (cause) {
        if (!cancelled) setError(cause?.name === "NotAllowedError"
          ? "Camera permission was declined. You can attach an image instead."
          : "Could not start the camera. Check browser permissions and device availability.");
      }
    };
    start();
    return () => { cancelled = true; stream.current?.getTracks().forEach(track => track.stop()); stream.current = null; };
  }, [open]);
  React.useEffect(() => {
    const handleKeys = (event) => {
      if (event.key === "Escape" && open) close();
      if ((event.ctrlKey || event.metaKey) && event.shiftKey && event.key.toLowerCase() === "c") {
        event.preventDefault();
        setError("");
        if (open) close(); else setOpen(true);
      }
    };
    window.addEventListener("keydown", handleKeys);
    return () => window.removeEventListener("keydown", handleKeys);
  }, [open, close]);
  const capture = async () => {
    const video = preview.current;
    const upload = document.getElementById("mesh-upload");
    if (!video || !upload || !video.videoWidth || !video.videoHeight) {
      setError("Camera is still starting. Try again when the image is visible.");
      return;
    }
    const canvas = document.createElement("canvas");
    const maxSide = 1500;
    const scale = Math.min(1, maxSide / Math.max(video.videoWidth, video.videoHeight));
    canvas.width = Math.round(video.videoWidth * scale);
    canvas.height = Math.round(video.videoHeight * scale);
    canvas.getContext("2d")?.drawImage(video, 0, 0, canvas.width, canvas.height);
    const image = await new Promise(resolve => canvas.toBlob(resolve, "image/jpeg", 0.78));
    if (!image) { setError("Could not capture an image."); return; }
    const file = new File([image], "camera-capture.jpg", { type: "image/jpeg" });
    const files = new DataTransfer();
    files.items.add(file);
    upload.files = files.files;
    upload.dispatchEvent(new Event("change", { bubbles: true }));
    close();
  };
  return <>
    <button className="camera-button" id="camera-capture-toggle" type="button"
      aria-label="Capture image from camera" title="Capture a photo to attach · Ctrl/⌘+Shift+C"
      aria-controls="camera-capture-panel" aria-expanded={open}
      onClick={() => { setError(""); setOpen(true); }}>
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
        strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M3 7h4l2-3h6l2 3h4v13H3z" /><circle cx="12" cy="13" r="4"/>
      </svg>
      <span>Capture photo<small>Preview and attach an image</small></span>
    </button>
    {open && createPortal(<div className="camera-capture-backdrop" onMouseDown={event => { if (event.target === event.currentTarget) close(); }}>
      <section ref={dialogRef} id="camera-capture-panel" className="camera-capture-panel"
        role="dialog" aria-modal="true" aria-labelledby="camera-capture-title">
        <div className="camera-capture-header"><div><div className="eyebrow">Camera / local preview</div>
          <h2 id="camera-capture-title">Capture an image</h2></div>
          <button type="button" onClick={close} aria-label="Close camera">×</button>
        </div>
        <div className="camera-capture-view"><video ref={preview} muted autoPlay playsInline /></div>
        {error && <p className="camera-capture-error" role="alert">{error}</p>}
        <p className="camera-capture-note">The preview stays on your device. Capturing attaches one image to your draft; nothing is sent until you submit it. This may switch the composer to AI Mesh.</p>
        <div className="camera-capture-actions">
          <button type="button" className="camera-cancel" onClick={close}>Cancel</button>
          <button type="button" className="camera-capture-action" onClick={capture} disabled={Boolean(error)}>Capture photo</button>
        </div>
      </section></div>, document.body)}
  </>;
}


// Exact user-entered memories; no model extraction or auto-saving.
// The first-party API rechecks session/CSRF and owner on every operation.
function PersonalMemoryPanel({compact=false,embedded=false,onClose}={}) {
  const [open,setOpen]=React.useState(false),[items,setItems]=React.useState([]),[draft,setDraft]=React.useState("");
  const [recall,setRecall]=React.useState(false),[busy,setBusy]=React.useState(false),[error,setError]=React.useState("");
  const [memoryQuery,setMemoryQuery]=React.useState(""),[memoryFilter,setMemoryFilter]=React.useState("all"),[loaded,setLoaded]=React.useState(false);
  const visibleItems=embedded?items.filter(item=>(memoryFilter==="all"||(memoryFilter==="recall"?item.recall_in_chat===true:item.recall_in_chat!==true))&&String(item.content||"").toLowerCase().includes(memoryQuery.trim().toLowerCase())):items;
  const dialogRef=React.useRef(null), pendingId=React.useRef(null);
  useModalFocus(dialogRef,open&&!embedded);
  const request=async(path,method="GET",body)=>{
    const headers={Accept:"application/json"};
    if(method!=="GET"){
      const part=document.cookie.split(";").map(v=>v.trim()).find(v=>v.startsWith("__Host-dz_csrf="));
      if(!part)throw new Error("Sign in again to manage memories.");
      headers["X-DZ-CSRF"]=decodeURIComponent(part.slice("__Host-dz_csrf=".length));
      headers["Content-Type"]="application/json";
    }
    const res=await fetch("/dz/v2/personal/memory"+path,{method,credentials:"same-origin",cache:"no-store",redirect:"error",headers,...(body?{body:JSON.stringify(body)}:{})});
    const value=await res.json().catch(()=>({}));
    if(!res.ok)throw new Error(typeof value.detail==="string"?value.detail:"Memory request failed ("+res.status+").");
    return value;
  };
  const load=async()=>{setBusy(true);setError("");try{const value=await request("");if(!Array.isArray(value.memories))throw Error("Memory list unavailable.");setItems(value.memories);setLoaded(true);}catch(e){setError(e.message);}finally{setBusy(false);}};
  const save=async()=>{if(!draft.trim()||busy)return;setBusy(true);setError("");try{
    pendingId.current ||= crypto.randomUUID();
    const item=await request("","POST",{id:pendingId.current,content:draft,consent:true,recall_in_chat:recall});
    setItems(old=>[item,...old.filter(x=>x.id!==item.id)]);setDraft("");setRecall(false);pendingId.current=null;
  }catch(e){setError(e.message);}finally{setBusy(false);}};
  const remove=async(id)=>{setBusy(true);setError("");try{await request("/"+encodeURIComponent(id),"DELETE");setItems(old=>old.filter(x=>x.id!==id));}catch(e){setError(e.message);}finally{setBusy(false);}};
  const close=()=>{setOpen(false);setItems([]);setDraft("");setRecall(false);setError("");pendingId.current=null;};
  React.useEffect(()=>{if(!open||embedded)return;const key=e=>{if(e.key==="Escape"&&!busy)close();};window.addEventListener("keydown",key);return()=>window.removeEventListener("keydown",key);},[open,busy]);
  React.useEffect(()=>{if(embedded||new URLSearchParams(location.search).get("panel")==="memory"){setOpen(true);load();}},[embedded]);
  const trigger=<button id="personal-memory-open" aria-label="Personal memory" type="button" className="nav-link dz-center-nav-link" onClick={()=>{setOpen(true);load();}}><span className="nav-glyph"><UiIcon name="idea"/></span><span>{compact?"Memory":"Personal memory"}</span></button>;
  const content=<section ref={dialogRef} className={embedded?"v4-product-body v4-memory-page":"camera-capture-panel dz-memory-panel"} role={embedded?"region":"dialog"} aria-modal={embedded?undefined:true} aria-label="Personal memory">
      <div className="camera-capture-header"><h2>Personal memory</h2><button type="button" aria-label="Close memory" disabled={busy} onClick={embedded?onClose:close}>{embedded?"Back to chat":"×"}</button></div>
      {embedded&&<><div className="v4-memory-hero"><span className="v4-memory-symbol"><UiIcon name="idea" size={34}/></span><div><h3>Make it personal.</h3><p>Choose what DragonZpyder can remember and recall in future conversations.</p></div></div>{loaded&&<div className="v4-stat-grid"><article><small>Saved memories</small><strong>{items.length}</strong></article><article><small>Chat recall allowed</small><strong>{items.filter(item=>item.recall_in_chat===true).length}</strong></article><article><small>Stored only</small><strong>{items.filter(item=>item.recall_in_chat!==true).length}</strong></article></div>}<h3 className="v4-section-title">Add a memory</h3></>}
      <p>Save only information you choose. Memories allowed in chat may be sent to the model. Removing a memory does not remove older chat history.</p>
      <textarea rows={4} aria-label="New memory" maxLength={2000} value={draft} disabled={busy} onChange={e=>{setDraft(e.target.value);pendingId.current=null;}} placeholder="A fact or preference to remember" />
      <label className="dz-memory-recall"><input type="checkbox" checked={recall} disabled={busy} onChange={e=>{setRecall(e.target.checked);pendingId.current=null;}}/> Allow recall in future personal chats</label>
      <button className="camera-capture-action" type="button" disabled={busy||!draft.trim()} onClick={save}>Save memory</button>
      {error&&<p role="alert" className="camera-capture-error">{error}</p>}
      {embedded&&<><div className="v4-section-heading"><h3 className="v4-section-title">What DragonZpyder remembers</h3><button type="button" disabled={busy} onClick={load}>Refresh memories</button></div><div className="v4-filter-row"><div role="group" aria-label="Memory recall filter">{[["all","All"],["recall","Recall allowed"],["stored","Stored only"]].map(([value,title])=><button key={value} type="button" aria-pressed={memoryFilter===value} onClick={()=>setMemoryFilter(value)}>{title}</button>)}</div><input type="search" aria-label="Search memories" placeholder="Search memories" value={memoryQuery} onChange={e=>setMemoryQuery(e.target.value)}/></div></>}
      <div className={embedded?"v4-memory-list":"v4-legacy-memory-list"}>{visibleItems.map(item=><div key={item.id} className={embedded?"v4-product-card v4-memory-item":"v4-legacy-memory-item"}>{embedded&&<span className="v4-memory-item-icon"><UiIcon name="idea" size={19}/></span>}<div className="v4-memory-copy"><p style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{item.content}</p><small>{item.recall_in_chat?"Chat recall allowed":"Stored only"}</small></div><button type="button" disabled={busy} onClick={()=>remove(item.id)}>Remove</button></div>)}</div>
      {busy&&embedded&&<p role="status">Reading or saving memories…</p>}
      {!items.length&&!busy&&!error&&loaded&&<p>No saved memories.</p>}{embedded&&items.length>0&&!visibleItems.length&&<p>No matching memories.</p>}
    </section>;
  return embedded?content:<>{trigger}{open&&createPortal(<div className="camera-capture-backdrop">{content}</div>,document.body)}</>;
}

// Layout and copy are the existing DragonZpyder design, now authored as JSX.
// Do not reintroduce the former static HTML templates.
export function PersonalTemplate() {
  const state=useWorkspaceState();
  const [avatarFailed,setAvatarFailed]=React.useState(false);
  const [theme,setTheme]=React.useState("light");
  // V4 changes presentation only. Keep identical SSR and hydration markup;
  // the explicit V3 rollback URL is evaluated after mounting.
  const [v4,setV4]=React.useState(false);
  const [contextOpen,setContextOpen]=React.useState(false);
  const [surface,setSurface]=React.useState("chat");
  const showChat=()=>{setSurface("chat");setContextOpen(false);patchWorkspace({sidebarOpen:false});requestAnimationFrame(()=>document.getElementById("message-input")?.focus());};
  React.useEffect(()=>{setSurface("chat");setContextOpen(false);},[state.profile?.id,state.firstParty,Boolean(state.session)]);
  const appearance=useProductAppearance(v4&&state.firstParty?state.session:null);
  React.useEffect(()=>{if(v4&&state.firstParty&&state.session&&new URLSearchParams(location.search).get("panel")==="memory")setSurface("memory");},[v4,state.firstParty,Boolean(state.session)]);
  React.useEffect(()=>{if(!v4||surface==="chat")return;const escape=e=>{if(e.key==="Escape"&&!document.querySelector("[aria-modal=true]:not([hidden])")&&!e.defaultPrevented){setSurface("chat");setContextOpen(false);}};window.addEventListener("keydown",escape);return()=>window.removeEventListener("keydown",escape);},[v4,surface]);
  React.useEffect(()=>{if(appearance.receipt)setTheme(appearance.effectiveTheme);},[appearance.receipt,appearance.effectiveTheme]);
  React.useEffect(()=>{setV4(new URLSearchParams(window.location.search).get("ui")!=="v3");},[]);
  const openCenter=page=>{patchWorkspace({sidebarOpen:false});if(v4&&state.firstParty&&state.session){setContextOpen(false);setSurface(page);return;}window.dispatchEvent(new CustomEvent("dragonzpyder:center-open",{detail:{page}}));};
  const navigateV4=page=>{
    if(page==="chat"){showChat();return;}
    if(["tasks","library","connections","activity"].includes(page)){openCenter(page);return;}
    setSurface(page);setContextOpen(false);
    patchWorkspace(page==="approvals"?{sidebarOpen:false,approvalOpen:false}:{sidebarOpen:false});
    if(page==="approvals")void state.refreshApprovals?.();
  };
  const chatTitle=state.conversations.find(c=>c.id===state.conversationId)?.title||"New chat";
  React.useEffect(()=>setTheme(readUiPreferences().theme),[]);
  function toggleTheme(){const next=theme==="light"?"dark":"light";if(appearance.receipt){void appearance.update({theme:next});return;}if(v4&&state.firstParty&&state.session){patchWorkspace({toast:"Account appearance is unavailable. Try again in Settings."});return;}saveUiPreferences({...readUiPreferences(),theme:next});setTheme(next);}
  React.useEffect(()=>setAvatarFailed(false),[state.profile]);
  React.useEffect(()=>{if(!state.profileMenuOpen)return;const close=e=>{if(e.type==="keydown"){if(e.key==="Escape"){patchWorkspace({profileMenuOpen:false});document.getElementById("profile-button")?.focus();}}else if(!document.getElementById("profile-menu")?.contains(e.target)&&!document.getElementById("profile-button")?.contains(e.target))patchWorkspace({profileMenuOpen:false});};document.addEventListener("keydown",close);document.addEventListener("click",close);return()=>{document.removeEventListener("keydown",close);document.removeEventListener("click",close);};},[state.profileMenuOpen]);
  React.useEffect(()=>{if(state.authError)document.getElementById("retry-session")?.focus();},[state.authError]);
  const avatar=state.profile?.avatarAvailable===true&&!avatarFailed;
  const busy=state.sending||state.meshBusy;
  const canSubmit=!state.runLimitReached;
  const unavailable=state.firstParty&&state.session?.nativeChatEnabled===false;
  const voiceAvailable=Boolean(state.session)&&(!state.firstParty||(state.session.voiceEnabled===true&&state.nativeCapabilities.openrouter_voice_enabled===true&&state.session.nativeChatEnabled!==false))&&!state.archiveSelected;
  const ledger=Boolean(state.firstParty&&state.session&&state.nativeCapabilities.request_ledger_enabled===true&&state.lastRequestId);
  const pending=Boolean(state.draft.trim()||state.agentFiles.length||state.meshAttachments);
  const automatic=state.nativeCapabilities.automatic_tools_enabled===true&&state.nativeCapabilities.request_ledger_enabled===true&&state.nativeCapabilities.agent_stream_enabled===true;
  const toolOptions=[["computer","computer_enabled","Use isolated computer"],["media","media_enabled","Use media tools"],["durable","durable_workflows_enabled","Allow scheduled work"]].filter(([key,cap])=>state.nativeCapabilities[cap]===true&&(!automatic||(key==="durable"&&state.nativeCapabilities.automatic_workflow_selection!==true)));
  const toolCount=toolOptions.filter(([key])=>state.consent[key]).length;
  React.useEffect(()=>{
    const menu=document.getElementById("dz-tools-menu");
    if(!menu)return;
    const away=e=>{if(menu.open&&!menu.contains(e.target))menu.open=false;};
    const escape=e=>{if(menu.open&&e.key==="Escape"){menu.open=false;menu.querySelector("summary")?.focus();}};
    document.addEventListener("pointerdown",away);document.addEventListener("keydown",escape);
    return()=>{document.removeEventListener("pointerdown",away);document.removeEventListener("keydown",escape);};
  },[]);
  React.useEffect(()=>{const input=document.getElementById("message-input");if(input){input.style.height="auto";input.style.height=Math.min(input.scrollHeight,170)+"px";}},[state.draft]);
  const initials=String(state.profile?.displayName||"").trim().split(/\s+/).filter(Boolean).slice(0,2).map(p=>Array.from(p)[0]).join("").toUpperCase()||"?";
  return (
    <>

  <LuminousShell enabled={v4} surface={surface} onNavigate={navigateV4} approvalCount={state.approvals.length} onSearch={()=>window.dispatchEvent(new Event("dragonzpyder:command-open"))}>
    <aside className={"sidebar"+(state.sidebarOpen?" open":"")} id="sidebar">
      <div className={v4?"sidebar-head v4-sidebar-heading":"sidebar-head"}>
        {v4?<><h2 className="v4-chats-title">Chats</h2><button className="new-chat v4-new-chat" id="new-chat" type="button" onClick={()=>state.newChat?.()}><UiIcon name="edit" size={16}/> New chat</button></>:<a className="brand" href="/" aria-label="DragonZpyder home"><img src="/brand-icon.png" alt=""/><span>DragonZpyder</span></a>}
        <button className="icon-btn mobile-only" id="close-sidebar" onClick={()=>patchWorkspace({sidebarOpen:false})} aria-label="Close sidebar"><UiIcon name="close"/></button>
      </div>
      {!v4&&<button className="new-chat" id="new-chat" onClick={()=>state.newChat?.()}><UiIcon name="edit"/> New chat</button>}
      <div className="sidebar-search-wrap"><UiIcon name="search"/><input type="search" id="conversation-search" value={state.conversationQuery||""} onChange={e=>patchWorkspace({conversationQuery:e.target.value})} placeholder={v4?"Search conversations…":"Search chats"} aria-label="Find conversations" autoComplete="off"/></div>
      {!v4&&<div className="sidebar-navigation" aria-label="Navigation">
        <button type="button" className="nav-link dz-center-nav-link" onClick={() => window.dispatchEvent(new CustomEvent("dragonzpyder:center-open", { detail: { page: "connections" } }))}><span className="nav-glyph"><UiIcon name="plug"/></span> Connections &amp; tools</button>
        <button type="button" className="nav-link dz-center-nav-link" onClick={() => window.dispatchEvent(new CustomEvent("dragonzpyder:center-open", { detail: { page: "tasks" } }))}><span className="nav-glyph"><UiIcon name="tasks"/></span> Tasks &amp; goals</button>
        <button type="button" className="nav-link dz-center-nav-link" onClick={()=>window.dispatchEvent(new CustomEvent("dragonzpyder:center-open",{detail:{page:"library"}}))}><span className="nav-glyph"><UiIcon name="file"/></span> Library</button>
        <PersonalMemoryPanel />
      </div>}
      {v4&&state.firstParty&&state.session&&surface==="chat"&&<V4SidebarProjects key={state.profile?.id||"authenticated"} state={state} onManage={()=>navigateV4("projects")}/> }
      <div className="sidebar-label">{v4?"Recent conversations":"Chats"}</div>
      {state.runningRequests.map(run=><button key={run.id} type="button" className="dz-running-chat-link" data-finished={run.finished} aria-label={(run.finished?"Previous request":"Running conversation")+(state.runningRequests.length>1?": "+run.title:"")} onClick={()=>state.returnToRunning?.(run.id)}><span aria-hidden="true" className="dz-running-chat-dot"/><span><strong>{run.finished?"Previous request":"Running"}</strong><small>{run.title}</small></span></button>)}
      {state.recoveredRequests.map(item=><button key={item.id} type="button" className="dz-running-chat-link" onClick={()=>state.openRecoveredRequest?.(item.id)}><span aria-hidden="true" className="dz-recovery-dot"/>{item.title}</button>)}
      <ConversationList v4={v4}/>
      <div className="sidebar-spacer"></div>
      <WorkspaceHub />
      <button className="side-action dz-mobile-commands" type="button" onClick={() => { document.getElementById("close-sidebar")?.click(); window.dispatchEvent(new Event("dragonzpyder:command-open")); }}><span className="dz-footer-icon"><UiIcon name="search"/></span><span>Commands</span></button>
      <button className="side-action" id="approvals-button" onClick={()=>state.openApprovals?.()}><span className="dz-footer-icon"><UiIcon name="shield"/></span><span>Approvals</span><span className="badge-count" id="approval-count" hidden={!state.approvals.length}>{state.approvals.length}</span></button>
      <a className="side-action" href="/account"><span className="dz-footer-icon"><UiIcon name="user"/></span><span>Settings</span></a>
    </aside>
    <section className="workspace" aria-hidden={v4&&surface!=="chat"?true:undefined} inert={v4&&surface!=="chat"?true:undefined}>
      <header className="workspace-head">
        <button className="icon-btn mobile-only" id="open-sidebar" onClick={()=>patchWorkspace({sidebarOpen:true})} aria-label="Open sidebar"><UiIcon name="menu"/></button>
        <SidebarToggle />
        <div className="workspace-heading"><div className="workspace-breadcrumb"><strong>{v4?chatTitle:"Personal"}</strong></div><div className="runtime-status"><span id="status-dot" data-state={state.runtime.mode||undefined} className={"status-dot "+(state.runtime.mode||"")}></span><span id="status-text">{state.runtime.text}</span></div></div>
        <div className="head-actions">{v4&&<button type="button" className="v4-panel-toggle" aria-expanded={contextOpen} aria-controls="v4-context" aria-label="Toggle assistant panel" onClick={()=>setContextOpen(x=>!x)}><UiIcon name="panel"/></button>}<button type="button" className="dz-command-trigger" id="dz-command-trigger" title="Search commands · Ctrl/⌘ K" aria-label="Open command palette" onClick={() => window.dispatchEvent(new Event("dragonzpyder:command-open"))}><UiIcon name="search"/></button><button className="theme-toggle" id="workspace-theme-toggle" type="button" onClick={toggleTheme} aria-pressed={theme==="dark"} aria-label={theme==="light"?"Switch to dark appearance":"Switch to light appearance"} title="Toggle appearance"><span id="workspace-theme-icon" aria-hidden="true"><UiIcon name="moon" className="dz-theme-moon"/><UiIcon name="sun" className="dz-theme-sun"/></span></button> <button className="ghost-btn" id="approvals-top" onClick={()=>state.openApprovals?.()}>Approvals</button><button type="button" className="dz-mobile-new" aria-label="New conversation" onClick={() => document.getElementById("new-chat")?.click()}><UiIcon name="edit"/></button><button className="profile-btn" id="profile-button" onClick={()=>patchWorkspace({profileMenuOpen:!state.profileMenuOpen})} aria-label="Account menu" aria-expanded={Boolean(state.profileMenuOpen)}><span id="profile-initial" aria-hidden="true" hidden={avatar}>{state.session?initials:<UiIcon name="user"/>}</span><img id="profile-avatar" alt="" src={avatar?"/dz/identity/v1/avatar":undefined} hidden={!avatar} onError={()=>setAvatarFailed(true)} referrerPolicy="no-referrer"/></button></div>
      </header>
      <main className="chat-main" id="chat-main">
        <section className="empty-state" id="empty-state" hidden={state.welcomeVisible===false} style={state.welcomeVisible===false?{display:"none"}:undefined}>
          {v4?<LuminousWelcome disabled={unavailable||busy} onPrompt={prompt=>state.prompt?.(prompt)}/>:<>
          <div className="welcome-emblem"><img src="/brand-icon.png" alt="" className="hero-logo"/></div>
          <div className="eyebrow">YOUR SPACE TO THINK AND MAKE</div>
          <h1>What shall we work on?</h1>
          <p>Ask a question or give DragonZpyder a task.</p>
          <div className="welcome-section-title">Start anywhere</div>
          <div className="prompt-grid">
            <button className="prompt-chip" onClick={e=>state.prompt?.(e.currentTarget.dataset.prompt||"")} disabled={unavailable||busy} data-prompt="Help me think through a new idea."><UiIcon name="idea"/>Explore an idea</button>
            <button className="prompt-chip" onClick={e=>state.prompt?.(e.currentTarget.dataset.prompt||"")} disabled={unavailable||busy} data-prompt="Help me plan a project from scratch."><UiIcon name="plan"/>Plan a project</button>
            <button className="prompt-chip" onClick={e=>state.prompt?.(e.currentTarget.dataset.prompt||"")} disabled={unavailable||busy} data-prompt="Help me turn my notes into a clear draft."><UiIcon name="edit"/>Write something</button>
          </div>
          </>}
        </section>
        <NativeTranscript v4={v4} active={surface==="chat"} onNavigate={navigateV4}/><section className="messages" id="mesh-messages" aria-live="polite" hidden></section>
      </main>
      <button type="button" id="dz-jump-latest" className="dz-jump-latest" aria-label="Jump to latest message" onClick={()=>state.jumpLatest?.()} hidden={!state.showJumpLatest}><span aria-hidden="true">↓</span> Latest messages</button>
      <footer className="composer-wrap">
        {state.activeRunCount>0&&!state.sending&&<p className="dz-background-run-note" role="status">{state.activeRunCount} other {state.activeRunCount===1?"conversation is":"conversations are"} running. {state.runLimitReached?"Concurrent request limit reached.":"You can start an independent request here."}</p>}{state.recoveryLocked&&<p className="dz-background-run-note" role="status">A previous request is unresolved. You can continue chatting; do not repeat that action until its outcome is known.</p>}
        {state.workflowSync?.state==="stale"&&state.workflowSync.conversationId===state.conversationId&&state.workflowSync.selectionVersion===state.selectionVersion&&!state.archiveSelected&&<p className="dz-background-run-note" role="status">Background updates unavailable. Existing results may be stale. <button type="button" disabled={busy} onClick={()=>state.retryWorkflowSync?.()}>Retry background updates</button></p>}
        {state.selectedMcpConnections.length>0&&state.mcpCatalog?.status==="stale"&&<p className="dz-background-run-note" role="status">Selected app status is not current. Your selections are preserved and the server will recheck authorization. <button type="button" onClick={()=>openCenter("connections")}>Review apps</button></p>}
        <div id="dz-runtime-notice" role="status" className="dz-runtime-notice" hidden={state.session?.nativeChatEnabled!==false}>Chat is currently unavailable. You are signed in; you can edit your draft, but sending is disabled.</div>
        <span id="dictation-feedback" className="dictation-feedback" role="status" aria-live="polite" hidden></span>
        <form className="composer unified-composer" id="composer" aria-label="Chat message composer" onSubmit={e=>{e.preventDefault();state.submitDraft?.();}}>
          <NativeAttachmentChips/><div id="mesh-attachments" className="mesh-attachments" hidden></div>
          <details id="native-harness-tests" hidden><summary>Engineering tests</summary><a href="/tests">Open test suite</a><p id="native-harness-result" role="status">{state.requestStatus||""}</p></details>
          <textarea id="message-input" rows="2" maxLength="12000" value={state.draft} onChange={e=>setWorkspaceDraft(e.target.value)} onKeyDown={e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();state.submitDraft?.();}}} disabled={state.archiveSelected||busy} placeholder={state.archiveSelected?"Archived history · start a new chat to continue":"Message DragonZpyder…"} aria-label="Message DragonZpyder"></textarea>
          <div className="composer-toolbar">
            <div className="composer-left">
              <QuickAddMenu camera={<CameraAttachment />} />
              <details id="dz-tools-menu" className="dz-tools-menu" hidden={!state.firstParty||!state.session||state.archiveSelected||!toolOptions.length}><summary><UiIcon name="tools" size={18}/><span id="dz-tools-label">Tools{toolCount?" · "+toolCount:""}</span></summary><div className="dz-tools-popover"><strong>Tools for this message</strong>{toolOptions.map(([key,cap,label])=><label key={key} className="mesh-switch native-consent"><input id={"native-"+key+"-consent"} type="checkbox" checked={state.consent[key]&&state.nativeCapabilities[cap]===true} disabled={busy} onChange={e=>setWorkspaceConsent(key,e.target.checked)}/> {label}</label>)}</div></details>
              {v4&&state.firstParty&&state.session&&<button type="button" className="v4-composer-tasks" aria-label="Open scheduled tasks" title="Scheduled tasks" onClick={()=>openCenter("tasks")}><UiIcon name="tasks" size={18}/><span>Tasks</span></button>}
              <button type="button" id="mesh-switch" className="mesh-switch" hidden={state.firstParty} aria-pressed="false" title="Switch between permissioned Agent and direct AI Mesh"><span aria-hidden="true">✦</span> Agent</button>
              <div id="mesh-controls" className="mesh-controls" hidden>
                <select id="mesh-task" className="mesh-select task-select" aria-label="AI Mesh task">
                  <option value="chat">Text &amp; files</option>
                  <option value="image">Create image</option>
                  <option value="transcribe">Transcribe audio</option>
                  <option value="speech">Create speech</option>
                  <option value="video">Create video</option>
                </select>
                <select id="mesh-model" className="mesh-select model-select" aria-label="OpenRouter model"><option value="">Loading models…</option></select>
              </div>
            </div>
            <div className="composer-right">
              <button className="dictation-button" id="dictation-toggle" type="button" title="Dictate into message" aria-label="Start dictation" aria-pressed="false">
                <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="9" y="2" width="6" height="12" rx="3"></rect><path d="M5 10a7 7 0 0 0 14 0M12 17v5m-4 0h8"></path></svg>
              </button>
              <button className="companion-launch composer-voice" id="companion-open" type="button" hidden={!voiceAvailable} disabled={!voiceAvailable||busy||state.activeRunCount>0} aria-haspopup="dialog" aria-controls="companion-panel" aria-expanded="false" aria-label="Start live AI voice conversation" title="Start a realtime two-way voice conversation"><span className="live-voice-bars" aria-hidden="true"><i></i><i></i><i></i></span><span>Live voice</span></button>
              <button className="send-button" id="dz-stop-request" type="button" aria-label="Stop running request" title="Stop running request" onClick={()=>state.stopRequest?.()} hidden={!ledger||!state.sending} disabled={!ledger||!state.sending}><svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor"/></svg></button><button className="send-button" id="send-button" type="submit" aria-label="Send message" hidden={state.archiveSelected||!pending||(state.sending&&ledger)} disabled={state.archiveSelected||busy||unavailable||!canSubmit}><UiIcon name="send"/></button>
            </div>
          </div>
        </form>
        <div id="mesh-status" className="mesh-status" role="status" aria-live="polite" hidden></div>
        <div className="composer-note" id="composer-note">DragonZpyder can make mistakes. Important actions need your review. Use Ctrl/⌘+Shift+C for the camera.</div>
      </footer>
    </section>
    {v4&&surface!=="chat"&&<section className="v4-secondary-page" aria-label="Product workspace">
      {surface==="computer"?<V4ComputerSurface state={state} onClose={showChat} openFiles={()=>openCenter("library")}/>:surface==="approvals"?<ApprovalDrawer embedded onClose={showChat}/>:state.firstParty&&state.session&&surface==="memory"?<PersonalMemoryPanel key={state.profile?.id||"memory"} embedded onClose={showChat}/>:state.firstParty&&state.session&&surface==="customize"?<section className="v4-product-body"><header className="v4-page-heading"><div><h2>Customize</h2><p>Make DragonZpyder your own. Changes are saved to your account.</p></div><button type="button" onClick={showChat}>Back to chat</button></header><AppearanceEditor ownerId="authenticated" account={appearance}/></section>:state.firstParty&&state.session&&surface==="projects"?<V4Projects state={state} onClose={showChat}/>:state.firstParty&&state.session?<NativeMcpCenter key={surface} embedded page={surface} onClose={showChat}/>:<div className="v4-page-heading"><h2>Sign in to use this workspace</h2><button type="button" onClick={showChat}>Return to chat</button></div>}
    </section>}
    {v4&&surface==="chat"&&contextOpen&&<LuminousContextPanel runtime={state.runtime.text} computerAvailable={Boolean(state.firstParty&&state.session&&state.nativeCapabilities.computer_enabled===true)} authenticated={Boolean(state.firstParty&&state.session)} chatTitle={chatTitle} draftFiles={state.agentFiles.length} activeRuns={state.activeRunCount} approvalCount={state.approvals.length} onNavigate={navigateV4} onClose={()=>setContextOpen(false)} onFocusChat={()=>{setContextOpen(false);document.getElementById("message-input")?.focus();}}/>}
  </LuminousShell>
  <CommandPalette />
  <WorkspaceCenter />
  <ModeSwitchConfirm />
  <section className="companion-panel dz-voice-orb-panel" id="companion-panel" role="dialog" aria-modal="true" aria-label="Live companion" hidden>
    <VoiceOrb />
  </section>
  <div className="modal-backdrop" id="auth-modal" hidden={!state.authError}><section className="modal auth-card dz-session-error" role="dialog" aria-modal="true" aria-labelledby="auth-title"><img className="dz-session-mark" src="/brand-icon.png" alt="DragonZpyder"/><h2 id="auth-title">Unable to connect</h2><p className="form-error" id="login-error" role="alert" hidden={!state.authError}>{state.authError}</p><button type="button" id="retry-session" className="primary-btn" onClick={()=>window.location.reload()}>Try again</button><a id="dragonzpyder-central-signin-modal" href="/login">Go to sign in</a></section></div>
  <ApprovalDrawer/>
  <div className="menu" id="profile-menu" hidden={!state.profileMenuOpen}><div className="menu-title" id="session-label">{state.profile?.displayName||"Personal session"}</div><button type="button" onClick={() => document.getElementById("workspace-theme-toggle")?.click()}>Appearance</button><a className="menu-account-link" href="/account">Settings</a><button id="logout-button" onClick={()=>state.logout?.()}>Sign out</button></div>
  <div className="toast" id="toast" role="status" hidden={!state.toast}>{state.toast}</div>
  
    </>
  );
}


// React owns the execution card. The existing authorized request adapter
// supplies immutable public events; it never mutates the card DOM.
const outputFormats=[
  ["PDF report",/\bpdf\b/i,["pdf"]],["Word document",/\b(docx|word document)\b/i,["docx"]],
  ["Excel workbook",/\b(xlsx|excel|spreadsheet)\b/i,["xlsx"]],["PowerPoint presentation",/\b(pptx|powerpoint)\b/i,["pptx"]],
  ["CSV dataset",/\bcsv\b/i,["csv"]],["JSON dataset",/\bjson\b/i,["json"]],
  ["Visualization",/\b(visualization|visualisation|png|chart image)\b/i,["png","jpg","jpeg","webp"]],
  ["Python script",/\b(python script|\.py file)\b/i,["py"]]
];
const validArtifact=f=>f&&typeof f.id==="string"&&/^[a-f0-9-]{36}$/i.test(f.id)&&typeof f.filename==="string";
const fileSize=n=>!Number.isSafeInteger(n)||n<0?"Size unavailable":n<1024?n+" B":n<1048576?(n/1024).toFixed(1)+" KB":(n/1048576).toFixed(1)+" MB";
function ExecutionCard({store}){
  const snapshot=React.useSyncExternalStore(store.subscribe,store.snapshot);
  const [now,setNow]=React.useState(()=>performance.now());
  React.useEffect(()=>{if(snapshot.finished)return;const timer=setInterval(()=>setNow(performance.now()),1000);return()=>clearInterval(timer);},[snapshot.finished]);
  const elapsed=Math.max(0,Math.floor(((snapshot.endedAt??now)-snapshot.started)/1000));
  const items=snapshot.requested.map(([name,,extensions])=>({name,file:snapshot.files.find(f=>f.verified&&extensions.includes(f.info.filename.split(".").pop().toLowerCase()))||snapshot.files.find(f=>extensions.includes(f.info.filename.split(".").pop().toLowerCase()))}));
  return <section className="dz-live-execution" aria-label="Execution progress">
    <strong>Working on your request</strong><p className="dz-execution-status" role="status">{snapshot.phase} · {Math.floor(elapsed/60)}m {String(elapsed%60).padStart(2,"0")}s elapsed</p>
    {snapshot.model&&<small>Reported routing tier: {snapshot.model}</small>}
    {items.length>0&&<><small>Detected file formats from your request. File integrity is not content or objective verification.</small><progress aria-label="Detected requested file formats published" max={items.length} value={items.filter(x=>x.file).length}/><div>{items.map(({name,file})=><div className="dz-execution-row" key={name}><span>{name}</span><small>{file?(file.verified?"Integrity verified":"Published; integrity not confirmed"):snapshot.finished?"Not confirmed":"Awaiting evidence"}</small></div>)}</div></>}
    {!!snapshot.plan.length&&<div className="dz-execution-plan"><strong>Agent task plan (reported, not independently verified)</strong>{snapshot.plan.map((item,index)=><div className="dz-execution-row" key={index}><span>{item.title}</span><small>{{pending:"Pending",in_progress:"In progress",completed:"Reported complete"}[item.status]}</small></div>)}</div>}
    {!!snapshot.steps.length&&<ol className="dz-execution-tools" aria-label="Recorded tool activity">{snapshot.steps.map(item=><li key={item.id}><span>{item.name}</span><small>{{dispatched:"Dispatched",returned:"Returned",failed:"Failed",unconfirmed:"Unconfirmed"}[item.status]}{Number.isFinite(item.elapsed_ms)?" · "+(item.elapsed_ms/1000).toFixed(1)+"s":""}</small></li>)}</ol>}
    {snapshot.files.map(({info,verified})=><ArtifactCard key={info.id} info={info} verified={verified}/>)}
  </section>;
}
export function createExecutionProgress(prompt){
  const listeners=new Set(),files=new Map(),steps=new Map();
  let state={started:performance.now(),phase:"Waiting for execution",finished:false,requested:outputFormats.filter(([,pattern])=>pattern.test(prompt)),files:[],steps:[],plan:[],model:""},sequence=0;
  const store={snapshot:()=>state,subscribe:fn=>{listeners.add(fn);return()=>listeners.delete(fn);}};
  const publish=patch=>{state={...state,...patch,files:[...files.values()],steps:[...steps.values()]};listeners.forEach(fn=>fn());};
  const file=(info,verified=false)=>{if(validArtifact(info))files.set(info.id,{info,verified:verified||files.get(info.id)?.verified===true});};
  return {store,
    event(event){
      if(state.finished||!event)return;
      if(Number.isInteger(event.sequence)){if(event.sequence<=sequence)return;sequence=event.sequence;}
      if(event.type==="phase"&&typeof event.message==="string")publish({phase:event.message.slice(0,180)});
      else if(event.type==="plan_status"&&Array.isArray(event.items))publish({plan:event.items.filter(x=>x&&typeof x.title==="string"&&["pending","in_progress","completed"].includes(x.status)).slice(0,40)});
      else if(event.type==="tool_status"&&typeof event.id==="string"&&typeof event.name==="string"&&["dispatched","returned","failed"].includes(event.status)&&(steps.has(event.id)||steps.size<200)){steps.set(event.id,event);publish({});}
      else if(event.type==="artifact_status"&&event.status==="integrity_verified"){file(event.artifact,true);publish({});}
      else if(event.type==="artifact_status"&&event.status==="readback_unconfirmed")publish({phase:"File readback not confirmed"});
    },
    finish(result,error){
      if(state.finished)return;
      for(const info of Array.isArray(result?.artifacts)?result.artifacts:[])file(info,info.integrity_verified===true);
      for(const [id,step] of steps)if(step.status==="dispatched")steps.set(id,{...step,status:"unconfirmed"});
      publish({finished:true,endedAt:performance.now(),model:typeof result?.model_route==="string"?result.model_route.slice(0,100):"",phase:error?"Execution outcome not confirmed":result?.status==="completed"?"Execution returned":result?.status==="incomplete"?"Execution incomplete":"Execution ended"});
    }
  };
}


function ConversationList({v4=false}){
  const state=useWorkspaceState();
  const data={items:state.conversations,selected:state.conversationId,archived:state.archiveSelected,status:state.historyState,open:state.openConversation};
  const filtered=data.items.filter(x=>(x.title||"Conversation").toLocaleLowerCase().includes((state.conversationQuery||"").trim().toLocaleLowerCase()));
  const now=new Date();const today=new Date(now.getFullYear(),now.getMonth(),now.getDate());
  function group(item){
    const date=new Date(item.updated_at||item.created_at||"");
    if(!Number.isFinite(date.getTime()))return "Conversations";
    const days=Math.round((today-new Date(date.getFullYear(),date.getMonth(),date.getDate()))/86400000);
    return days<=0?"Today":days===1?"Yesterday":days<7?"Previous 7 days":"Earlier";
  }
  const empty=!data.items.length?({unavailable:"Conversation history is unavailable while the runtime is offline.",error:"Could not load conversations. Try refreshing.",loading:"Loading conversations…"}[data.status]||"No conversations yet"):!filtered.length?"No matching conversations":"";
  return <nav className="conversation-list" id="conversation-list" aria-label="Recent conversations">
    {empty&&<p className="conversation-empty" role="status">{empty}</p>}
    {filtered.map((item,i)=><React.Fragment key={(item.archived?"archive:":"native:")+item.id}>
      {(i===0||group(filtered[i-1])!==group(item))&&<div className="dz-conversation-group">{group(item)}</div>}
      <button type="button" className={"conversation-button"+(item.id===data.selected&&Boolean(item.archived)===data.archived?" active":"")} aria-current={item.id===data.selected&&Boolean(item.archived)===data.archived?"page":undefined} title={(item.archived?"Archive · ":"")+(item.title||"Conversation")} onClick={()=>data.open?.(item.id,{archived:Boolean(item.archived)})}>{v4?<><UiIcon name="chat" size={16}/><span className="v4-history-title">{item.archived?"Archive · ":""}{item.title||"Conversation"}</span></>:<>{item.archived?"Archive · ":""}{item.title||"Conversation"}</>}{!item.archived&&state.runningRequests.some(run=>run.conversationId===item.id&&!run.finished)&&<span aria-hidden="true" className="dz-running-chat-dot dz-conversation-running-dot"/>}</button>
    </React.Fragment>)}
  </nav>;
}


// Native transcript has a single React renderer; the transport updates rows by
// stable identity. Mesh has its own separate DOM surface during its migration.
const initialTranscript={rows:[],visible:false,mesh:false,archived:false,files:[],notice:""};
let transcript=initialTranscript,transcriptSequence=0;
const transcriptListeners=new Set(),retainedTranscripts=new Set();
export function retainTranscript(){const handle={snapshot:transcript};retainedTranscripts.add(handle);return handle;}
export function restoreTranscript(handle){if(retainedTranscripts.has(handle))publishTranscript(handle.snapshot);}
export function releaseTranscript(handle){retainedTranscripts.delete(handle);}
const subscribeTranscript=fn=>{transcriptListeners.add(fn);return()=>transcriptListeners.delete(fn);};
function publishTranscript(patch){
  transcript={...transcript,...patch};
  transcriptListeners.forEach(fn=>fn());
}
export function clearTranscript({visible=false,archived=false}={}){
  publishTranscript({rows:[],visible,archived,files:[],notice:""});
}
export function setTranscriptVisibility(visible){publishTranscript({visible});}
export function setTranscriptMesh(mesh){publishTranscript({mesh});}
export function setTranscriptFiles(files){publishTranscript({files:Array.isArray(files)?files.filter(validArtifact).slice(0,100):[]});}
export function setTranscriptNotice(notice){publishTranscript({notice:String(notice||"")});}
export function appendWorkflowResults(receipts,conversationId){
  if(!Array.isArray(receipts))return 0;
  const seen=new Set(transcript.rows.map(row=>row.workflowResultId).filter(Boolean));
  let count=0;
  for(const item of receipts){
    if(item?.conversation_id!==conversationId||typeof item.id!=="string"||!/^workflow-result:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}:(?:failure:)?\d+$/i.test(item.id)||seen.has(item.id)||typeof item.content!=="string"||!item.content.trim())continue;
    seen.add(item.id);
    const time=typeof item.created_at==="string"?new Date(item.created_at):null;
    const stamp=time&&Number.isFinite(time.getTime())?time.toLocaleString():"";
    addTranscriptRow("assistant",item.content,{workflowResultId:item.id,
      error:/^workflow-result:[0-9a-f-]{36}:failure:/i.test(item.id),
      meta:(/^workflow-result:[0-9a-f-]{36}:failure:/i.test(item.id)?"Background workflow · needs attention":"Background workflow")+(item.objective?" · "+String(item.objective).slice(0,100):"")+(stamp?" · "+stamp:""),
      artifacts:Array.isArray(item.artifacts)?item.artifacts.filter(validArtifact):[],restoring:true});
    count++;
  }
  return count;
}
export function applyMcpActionUpdates(updates,conversationId){
  if(!Array.isArray(updates))return 0;
  const labels={pending:"Awaiting your approval in Connected Apps.",executing:"Approved action is executing.",completed:"The MCP provider returned a response. The external effect has not been independently verified.",cancelled:"Action cancelled.",expired:"Action approval expired.",rejected:"Action rejected.",uncertain:"Action outcome is uncertain. Do not retry automatically."};
  let count=0;
  for(const item of updates.slice(0,175)){
    if(item?.conversation_id!==conversationId||typeof item.action_id!=="string"||!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(item.action_id)||!Object.hasOwn(labels,item.state))continue;
    const old=transcript.rows.find(row=>row.mcpActionId===item.action_id);
    const content=labels[item.state];
    if(old?.mcpActionState===item.state)continue;
    if(old)publishTranscript({rows:transcript.rows.map(row=>row.id===old.id?{...row,content,mcpActionState:item.state}:row)});
    else addTranscriptRow("assistant",content,{mcpActionId:item.action_id,mcpActionState:item.state,meta:"MCP action · "+item.action_id.slice(0,8),restoring:true});
    count++;
  }
  return count;
}
export function addTranscriptRow(role,content,options={}){
  const id=++transcriptSequence;
  publishTranscript({visible:true,rows:[...transcript.rows,{id,role,content:String(content||""),...options}]});
  return {id,update(patch){
    const updateRows=rows=>rows.map(row=>row.id===id?{...row,...patch}:row);
    for(const handle of retainedTranscripts)if(handle.snapshot.rows.some(row=>row.id===id))handle.snapshot={...handle.snapshot,rows:updateRows(handle.snapshot.rows)};
    if(transcript.rows.some(row=>row.id===id))publishTranscript({rows:updateRows(transcript.rows)});
  }};
}
function MarkdownBody({text,plain,streaming,error,files=[],sourceHashes,allowUI=false,onStage,origin,onNavigate,evidence}){
  const markdownNodes=React.useRef(new Map());
  const [links,setLinks]=React.useState([]);
  const presentation=React.useMemo(()=>allowUI&&!plain&&!error?extractGenerativeUI(text,{preview:Boolean(streaming)}):{widgets:[],parts:[{kind:"markdown",text}]},[allowUI,plain,streaming,error,text]);
  React.useEffect(()=>{
    if(plain||streaming){setLinks([]);return;}
    let cancelled=false,firstMarkdown=true;
    const unique=new Map();
    for(const [index,part] of presentation.parts.entries()){
      if(part.kind!=="markdown")continue;
      const node=markdownNodes.current.get(index);
      if(!node)continue;
      let content=resolveArtifactLinks(String(part.text||""),files).replace(/\r\n?/g,"\n");
      if(firstMarkdown){content=content.replace(/^\s*(?:\*\*Operly:\*\*|\*\*Operly\*\*:|Operly:)\s*/i,"");firstMarkdown=false;}
      renderMarkdown(node,content);
      for(const a of node.querySelectorAll("a[href]")){
        try{const u=new URL(a.getAttribute("href"),location.origin);
          if(!/^https?:$/.test(u.protocol)||u.origin===location.origin||u.username||u.password)continue;
          if(!unique.has(u.href)&&unique.size<20)unique.set(u.href,{url:u.href,raw:a.getAttribute("href"),host:u.hostname,title:(a.textContent||u.hostname).trim().slice(0,160)});
        }catch{}
      }
    }
    const list=[...unique.values()];setLinks(list);
    if(sourceHashes&&typeof sourceHashes==="object"&&crypto.subtle){
      Promise.all(list.map(async link=>{
        for(const value of new Set([link.raw,link.url])){
          const bytes=new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(value)));
          const digest=Array.from(bytes,b=>b.toString(16).padStart(2,"0")).join("");
          const kind=sourceHashes[digest];
          if(kind==="direct_read"||kind==="search_result")return {...link,evidence:kind};
        }
        return link;
      })).then(resolved=>{if(!cancelled)setLinks(resolved);}).catch(()=>{});
    }
    return()=>{cancelled=true;};
  },[presentation,plain,streaming,files,sourceHashes]);
  return <>
    {streaming&&presentation.widgets.length>0&&<p className="v4-generated-caption" role="status">Provisional visual preview · may change before the final response.</p>}
    {presentation.parts.map((part,i)=>part.kind==="markdown"?
      <div key={"markdown:"+i} ref={node=>{if(node)markdownNodes.current.set(i,node);else markdownNodes.current.delete(i);}} className={"message-content"+(error?" error":"")} style={plain||streaming?{whiteSpace:"pre-wrap"}:undefined}>{plain||streaming?part.text:null}</div>:
      part.kind==="pending"?<p key={"pending:"+i} className="v4-generated-caption" role="status">{part.text}</p>:
      <GenerativeUI key={(streaming?"preview:":"final:")+part.index+":"+JSON.stringify(part.data)} data={part.data} onStage={streaming?undefined:onStage} origin={streaming?undefined:origin} onNavigate={streaming?undefined:onNavigate} path={String(part.index)} evidence={streaming?undefined:evidence}/>)}
    {links.length>0&&!streaming&&!plain&&<details className="dz-response-links"><summary><UiIcon name="globe" size={16}/> {links.some(link=>link.evidence)?"Sources and links":"Links in response"} <small>{links.length}</small></summary><p>Retrieval labels come from recorded search or page-read receipts. They do not independently verify claims.</p>{links.map(link=><a key={link.url} href={link.url} target="_blank" rel="noopener noreferrer nofollow"><span className="dz-source-mark" aria-hidden="true">{link.host.replace(/^www\./,"").slice(0,1).toUpperCase()}</span><span>{link.title}<small>{link.host} · {link.evidence==="direct_read"?"Page read":link.evidence==="search_result"?"Search result":"Retrieval unconfirmed"}</small></span></a>)}</details>}
  </>;
}
function MessageCopy({text}){
  const [label,setLabel]=React.useState("Copy response"),timer=React.useRef(null);
  React.useEffect(()=>()=>clearTimeout(timer.current),[]);
  async function copy(){try{await navigator.clipboard.writeText(text);setLabel("Copied");}catch{setLabel("Copy unavailable");}clearTimeout(timer.current);timer.current=setTimeout(()=>setLabel("Copy response"),1800);}
  return <div className="dz-message-actions"><button type="button" className="dz-message-copy" aria-label="Copy assistant response" title={label} onClick={copy}><UiIcon name={label==="Copied"?"check":"copy"} size={16}/> {label}</button></div>;
}
function ArtifactCard({info,verified}){
  const [open,setOpen]=React.useState(false);
  const ext=info.filename.includes(".")?info.filename.split(".").pop().toLowerCase():"file";
  const url="/dz/v2/personal/files/"+encodeURIComponent(info.id);
  return <div className="dz-artifact-shell"><div className="dz-artifact-card"><span className="dz-artifact-kind" aria-hidden="true"><UiIcon name="file" size={22}/><small>{ext.slice(0,5).toUpperCase()}</small></span><div className="dz-artifact-details"><strong>{info.filename}</strong><small>{fileSize(info.size)}{verified===undefined?"":verified?" · Readback checked":" · Readback unconfirmed"}</small></div>{supportsArtifactPreview(info)&&<button type="button" className="dz-artifact-download" aria-label={"Preview "+info.filename} aria-expanded={open} onClick={()=>setOpen(!open)}>{open?"Close preview":"Preview"}</button>}<a className="dz-artifact-download" href={url} download={info.filename} aria-label={"Download "+info.filename}>Download</a></div>{open&&<div className="dz-artifact-preview"><ReadOnlyArtifactPreview file={info}/></div>}</div>;
}
function ArtifactLinks({files}){
  return files.filter(validArtifact).slice(0,100).map(info=><ArtifactCard key={info.id} info={info}/>);
}
function RecoveryActions({check}){
  const [busy,setBusy]=React.useState(false),[note,setNote]=React.useState(""),[dismissed,setDismissed]=React.useState(false);
  if(dismissed)return null;
  return <div className="dz-message-actions"><button type="button" disabled={busy} onClick={async()=>{setBusy(true);try{setNote(await check());}catch{setNote("Status unavailable. Do not automatically resend.");}finally{setBusy(false);}}}>Check request status</button><button type="button" onClick={()=>setDismissed(true)}>Dismiss notice</button><small role="status">{note}</small></div>;
}
function resolveArtifactLinks(text,files){
  return text.replace(/\]\((?:sandbox:)?\/mnt\/data\/([^\s)]+)\)/g,(match,encoded)=>{try{const name=decodeURIComponent(encoded);const matches=files.filter(f=>validArtifact(f)&&f.filename===name);return matches.length===1?"](/dz/v2/personal/files/"+encodeURIComponent(matches[0].id)+")":match;}catch{return match;}});
}
function TranscriptRow({row,files,inlineFiles=[],v4=false,onStage,origin,onNavigate}){
  const isUser=row.role==="user",pending=row.pending===true;
  const names=Array.isArray(row.receipts?.tool_names)?row.receipts.tool_names.filter(x=>typeof x==="string"&&/^[A-Za-z_][A-Za-z0-9_-]{0,79}$/.test(x)).slice(0,40):[];
  const failures=Number.isInteger(row.receipts?.failed_tool_count)&&row.receipts.failed_tool_count>=0&&row.receipts.failed_tool_count<=100?row.receipts.failed_tool_count:0;
  return <article className={"message "+(isUser?"user":"assistant")+(pending?" dz-running":"")}><div className="message-avatar" aria-hidden={v4?true:undefined}>{isUser?(v4?<UiIcon name="user" size={17}/>:"You"):<img className="dz-assistant-mark" src="/brand-icon.png" alt=""/>}</div><div className="message-body"><div className="message-role">{isUser?"You":"DragonZpyder"}{v4&&pending&&<span className="v4-message-status">Working</span>}{v4&&row.workflowResultId&&<span className="v4-message-status">Background workflow</span>}</div>
    {row.progress&&<ExecutionCard store={row.progress.store}/>}
    {pending&&!row.content?<div className="message-content"><span className="thinking"><i/><i/><i/></span></div>:<MarkdownBody text={row.content} plain={isUser||row.plain||row.error} streaming={pending} error={row.error} files={Array.isArray(row.artifacts)&&row.artifacts.length?row.artifacts:files} sourceHashes={row.sourceHashes} allowUI={v4&&!isUser} onStage={!isUser&&!pending&&!row.error?onStage:undefined} origin={!isUser&&!pending&&!row.error&&origin?{...origin,requestId:row.widgetRequestId}:undefined} onNavigate={onNavigate} evidence={!isUser&&!row.error?{store:row.progress?.store,receipt:row.receipts}:undefined}/>}
    {inlineFiles.length>0&&<section className="v4-message-artifacts" aria-label="Files from this response"><h3>Files from this response</h3><ArtifactLinks files={inlineFiles}/></section>}
    {!isUser&&!pending&&<MessageCopy text={row.content}/>}
    {row.meta&&<div className="message-meta">{row.meta}</div>}
    {row.receipts&&<details className="dz-execution-evidence"><summary>{failures?"Tool execution · "+failures+" failed":"Tool execution · View receipts"}</summary>{!!names.length&&<ul>{names.map((name,i)=><li key={i}>{name}</li>)}</ul>}<p>Backend-reported tool activity only. The overall objective has not been independently verified.</p></details>}
    {row.approval&&<div className="approval-inline"><b>Approval required</b><p>Review the exact action before allowing execution.</p><button type="button" className="approve-btn" onClick={row.approval}>Review approval</button></div>}
    {row.recovery&&<RecoveryActions check={row.recovery}/>}
  </div></article>;
}
function NativeTranscript({v4=false,active=true,onNavigate}){
  const data=React.useSyncExternalStore(subscribeTranscript,()=>transcript,()=>initialTranscript);
  const state=useWorkspaceState();
  const origin=v4&&active&&data.visible&&!data.mesh&&!data.archived&&state.firstParty&&state.session&&state.conversationId&&!state.archiveSelected?{session:state.session,conversationId:state.conversationId,selectionVersion:state.selectionVersion}:undefined;
  const onStage=origin&&typeof state.stageWidgetReply==="function"?message=>state.stageWidgetReply(message,origin):undefined;
  // Associate only explicit, validated row artifacts. Never infer provenance
  // from filenames, response text or conversation-wide outputs. Progress cards
  // already show their own files, so do not introduce another copy there.
  const inlineByRow=new Map(),seen=new Set();
  if(v4)for(const row of data.rows){
    if(row.role!=="assistant"||row.pending||row.progress||!Array.isArray(row.artifacts))continue;
    const files=[];for(const f of row.artifacts.filter(validArtifact).slice(0,100)){if(!seen.has(f.id)){seen.add(f.id);files.push(f);}}
    if(files.length)inlineByRow.set(row.id,files);
  }
  const remaining=data.files.filter(f=>!seen.has(f.id));
  return <section className={"messages"+(data.visible&&!data.mesh?" active":"")} id="messages" aria-live="polite" hidden={data.mesh}>
    {data.archived&&<p className="message-meta">Read-only Operly archive. Start a new chat to use DragonZpyder.</p>}
    {data.rows.map(row=><TranscriptRow key={row.id} row={row} files={data.files} inlineFiles={inlineByRow.get(row.id)} v4={v4} onStage={onStage} origin={origin} onNavigate={origin?onNavigate:undefined}/>)}
    {data.notice&&<p role="status">{data.notice}</p>}
    {!!remaining.length&&<section className="dz-conversation-outputs"><h3>Files from this conversation</h3><ArtifactLinks files={remaining}/></section>}
  </section>;
}


function NativeAttachmentChips(){
  const state=useWorkspaceState();
  const data={files:state.firstParty?state.agentFiles:[],busy:state.sending,remove:state.removeAttachment};
  return <div id="native-attachments" className="mesh-attachments" hidden={!data.files.length}>{data.files.map((file,i)=><span key={i} className="mesh-file-chip"><span>{file.name}</span><button type="button" disabled={data.busy} aria-label={"Remove "+file.name} onClick={()=>data.remove?.(file)}>×</button></span>)}</div>;
}


function ApprovalDrawer({embedded=false,onClose}={}){
  const s=useWorkspaceState(),ref=React.useRef(null);
  const [expanded,setExpanded]=React.useState(null);
  useModalFocus(ref,!embedded&&s.approvalOpen);
  const stringify=v=>{if(typeof v==="string")return v;try{return JSON.stringify(v,null,2);}catch{return String(v);}};
  const content=<aside ref={ref} className={embedded?"v4-product-body v4-approvals-page":"drawer"} role={embedded?"region":"dialog"} aria-modal={embedded?undefined:true} aria-label="Pending approvals"><div className="drawer-head"><div><div className="eyebrow">Human boundary</div><h2 id={embedded?undefined:"approvals-title"}>Pending approvals</h2></div><button type="button" className="icon-btn" id={embedded?undefined:"close-approvals"} aria-label="Close approvals" onClick={embedded?onClose:()=>patchWorkspace({approvalOpen:false})}>{embedded?"Back to chat":"×"}</button></div><p className="modal-copy">Review the exact action and content before allowing DragonZpyder to execute it.</p>{embedded&&<><div className="v4-stat-grid"><article><small>Approval requests shown</small><strong>{s.approvals.length}</strong><span>Current account response</span></article><article><small>Decision boundary</small><strong className="v4-approval-stat-text">{s.firstParty?"Provider":"Personal"}</strong><span>{s.firstParty?"Provider approvals remain with their authorized provider.":"Review each exact action."}</span></article></div><div className="v4-section-heading"><h3 className="v4-section-title">Approval queue</h3><button type="button" disabled={Boolean(s.approvalBusy)} onClick={()=>void s.refreshApprovals?.()}>Refresh approvals</button></div></>}<div id={embedded?undefined:"approval-list"} className={embedded?"approval-list v4-product-grid":"approval-list"}>{!s.approvals.length?<div className="empty-approvals">{s.firstParty?"No approval requests are exposed by this Personal runtime. Provider-specific approvals remain with their authorized provider.":"No Personal actions are waiting for approval."}</div>:s.approvals.map(a=><article className="approval-card" key={a.id}><div className="approval-top">{embedded&&<span className="v4-approval-icon"><UiIcon name="shield"/></span>}<div className="approval-capability">{a.capability_id||"Personal action"}</div><div className="approval-state">{a.status||"pending"}</div></div>{embedded&&<button type="button" className="v4-approval-review" aria-expanded={expanded===a.id} onClick={()=>setExpanded(old=>old===a.id?null:a.id)}>{expanded===a.id?"Hide action details":"Review exact action"}</button>}{(!embedded||expanded===a.id)&&<><div className="argument-list">{Object.entries(a.arguments&&typeof a.arguments==="object"?a.arguments:{}).map(([k,v])=><div className="argument-row" key={k}><span>{k}</span><code>{stringify(v)}</code></div>)}{!Object.keys(a.arguments||{}).length&&<div className="message-meta">No arguments were supplied.</div>}</div><div className="approval-meta">{a.arguments_hash&&<span>Review hash: {a.arguments_hash}</span>}{a.expires_at&&<span>Expires: {new Date(a.expires_at).toLocaleString()}</span>}<span>Approval: {a.id}</span></div><div className="approval-actions"><button type="button" className="approve-btn" disabled={s.firstParty||Boolean(s.approvalBusy)} onClick={()=>s.approve?.(a)}>Approve exact action</button><button type="button" className="reject-btn" disabled={s.firstParty||Boolean(s.approvalBusy)} onClick={()=>s.reject?.(a)}>Reject</button></div></>}</article>)}</div></aside>;
  return embedded?content:<div className="drawer-backdrop" id="approvals-drawer" hidden={!s.approvalOpen} onClick={e=>{if(e.target===e.currentTarget)patchWorkspace({approvalOpen:false});}}>{content}</div>;
}

// A real availability projection, not an emulated terminal or invented VM metrics.
function V4ComputerSurface({state,onClose,openFiles}){
 const signedIn=Boolean(state.firstParty&&state.session);
 const available=signedIn&&state.nativeCapabilities.computer_enabled===true;
 const [ledger,setLedger]=React.useState(null),[loading,setLoading]=React.useState(false),[error,setError]=React.useState("");
 const request=React.useRef(null);
 const refresh=React.useCallback(async()=>{
   if(!signedIn||request.current)return;
   const c=new AbortController();request.current=c;setLoading(true);setError("");
   try{
     const r=await requestJson("/dz/v2/personal/computer/allocations",{signal:c.signal});
     if(r.source!=="owner_allocation_ledger"||r.live_runtime_verified!==false||!["reserved","active","uncertain","retained"].every(k=>Number.isSafeInteger(r[k])&&r[k]>=0)||r.retained>r.active||!Number.isFinite(Date.parse(r.observed_at)))throw Error("Computer allocation status unavailable.");
     if(!c.signal.aborted)setLedger(r);
   }catch(e){if(!c.signal.aborted){setLedger(null);setError("Computer allocation status unavailable. Try refreshing.");}}
   finally{if(request.current===c)request.current=null;if(!c.signal.aborted)setLoading(false);}
 },[signedIn]);
 React.useEffect(()=>{
   setLedger(null);setError("");
   if(!signedIn)return;
   void refresh();
   const timer=setInterval(()=>{if(document.visibilityState==="visible")void refresh();},15000);
   return()=>{clearInterval(timer);request.current?.abort();request.current=null;};
 },[refresh,state.profile?.id,signedIn]);
 return <section className="v4-product-body v4-computer-page" aria-label="Computer workspace">
   <header className="v4-page-heading"><div><h2>Computer</h2><p>Isolated execution, files and recorded allocation status.</p></div><button type="button" onClick={onClose}>Return to chat</button></header>
   <div className="v4-computer-hero"><div className="v4-computer-symbol"><UiIcon name="computer" size={38}/></div><div><h3>DragonZpyder Computer</h3><p>{available?"Computer tools are configured for this account. Execution remains subject to live authorization, capacity and budget.":"Computer tool availability is not confirmed for this session."}</p></div></div>
   <div className="v4-section-heading"><h3 className="v4-section-title">Recorded allocations</h3>{signedIn&&<button type="button" disabled={loading} onClick={()=>void refresh()}>Refresh computer status</button>}</div>
   {loading&&!ledger&&<p role="status">Reading allocation ledger…</p>}{error&&<p role="alert">{error}</p>}
   {ledger?<><div className="v4-stat-grid"><article><small>Reserved</small><strong>{ledger.reserved}</strong><span>Pending allocation records</span></article><article><small>Active records</small><strong>{ledger.active}</strong><span>{ledger.retained} retained lease records</span></article><article><small>Uncertain cleanup</small><strong>{ledger.uncertain}</strong><span>Awaiting reconciliation</span></article></div><p className="dz-center-fineprint">Owner allocation ledger · {new Date(ledger.observed_at).toLocaleString()}. These are recorded accounting states, not live machine or process telemetry.</p></>:!loading&&!error&&<p>{signedIn?"No allocation status received.":"Sign in to read your allocation records."}</p>}
   <h3 className="v4-section-title">Execution workspace</h3><div className="v4-product-grid"><article className="v4-product-card"><UiIcon name="computer"/><h3>Run code</h3><p>Use Python and shell through the governed chat harness. The computer is allocated when required.</p><button type="button" onClick={onClose}>Open chat</button></article><article className="v4-product-card"><UiIcon name="folder"/><h3>Published files</h3><p>Browse uploaded and generated artifacts. This is not a live computer filesystem.</p><button type="button" onClick={openFiles}>Open files</button></article></div>
   <h3 className="v4-section-title">Runtime controls</h3><article className="v4-product-card"><p>Direct terminal, session start/stop, live storage and CPU metrics are not exposed by this interface. Allocation status does not verify a live computer.</p></article>
 </section>;
}

// Read the same owner-scoped project inventory as the project manager.
 // Mount only in Chat so returning from a mutation refreshes the sidebar.
function V4SidebarProjects({state,onManage}){
  const [projects,setProjects]=React.useState(null),[error,setError]=React.useState("");
  React.useEffect(()=>{
    const c=new AbortController();
    requestJson("/dz/v2/personal/projects",{signal:c.signal}).then(r=>{
      if(c.signal.aborted)return;
      if(!Array.isArray(r.projects))throw Error("Project list unavailable.");
      setProjects(r.projects.filter(p=>typeof p.id==="string"&&typeof p.name==="string"&&Array.isArray(p.conversations)));
    }).catch(e=>{if(!c.signal.aborted)setError(e.message||"Project list unavailable.");});
    return()=>c.abort();
  },[]);
  return <div className="v4-sidebar-projects">
    <div className="v4-side-section"><span>Projects</span><button type="button" aria-label="Manage project folders" onClick={onManage}><UiIcon name="plus" size={16}/></button></div>
    {!projects&&!error&&<small role="status">Loading folders…</small>}
    {error&&<small role="status">Folders unavailable. Open project manager to retry.</small>}
    {projects?.map(p=><details className="v4-sidebar-folder" key={p.id}>
      <summary><UiIcon name="folder" size={17}/><span>{p.name}</span><small>{p.conversations.length}</small></summary>
      {p.conversations.length===0?<small>No chats yet</small>:p.conversations.filter(c=>typeof c.id==="string").map(c=><button type="button" key={c.id} aria-current={c.id===state.conversationId&&!state.archiveSelected?"page":undefined} onClick={()=>{patchWorkspace({sidebarOpen:false});void state.openConversation?.(c.id,{archived:false});}}><UiIcon name="chat" size={14}/><span>{c.title||"Conversation"}</span></button>)}
    </details>)}
    <button type="button" className="v4-project-link" onClick={onManage}><UiIcon name="folder" size={17}/><span>Project folders</span><span aria-hidden="true">›</span></button>
  </div>;
}
function V4Projects({state,onClose}){
 const [data,setData]=React.useState(null),[error,setError]=React.useState(""),[busy,setBusy]=React.useState(false),[name,setName]=React.useState(""),[selected,setSelected]=React.useState(null),[rename,setRename]=React.useState(""),[conversation,setConversation]=React.useState("");
 const controller=React.useRef(null);
 const route="/dz/v2/personal/projects";
 const refresh=async(signal)=>{const r=await requestJson(route,{signal});if(!Array.isArray(r.projects))throw Error("Invalid project response");if(!signal?.aborted)setData(r.projects);};
 React.useEffect(()=>{const c=new AbortController();controller.current=c;refresh(c.signal).catch(e=>{if(!c.signal.aborted)setError(e.message);});return()=>c.abort();},[]);
 const mutate=async(path,method,body)=>{const c=controller.current;if(!c||c.signal.aborted||busy)return false;setBusy(true);setError("");try{await requestJson(route+path,{method,body,signal:c.signal});await refresh(c.signal);return !c.signal.aborted;}catch(e){if(!c.signal.aborted)setError(e.message);return false;}finally{if(!c.signal.aborted)setBusy(false);}};
 const active=data?.find(x=>x.id===selected);
 const native=state.conversations.filter(x=>!x.archived);
 return <section className="v4-product-body" aria-label="Project folders"><header className="v4-page-heading"><div><h2>Projects</h2><p>Organize your conversations into personal project folders. Folders do not change memory or tool permissions.</p></div><button type="button" onClick={onClose}>Back to chat</button></header>
 <form className="v4-filter-row" onSubmit={async e=>{e.preventDefault();if(await mutate("","POST",{id:crypto.randomUUID(),name:name.trim()}))setName("");}}><input aria-label="Project name" maxLength={80} required value={name} onChange={e=>setName(e.target.value)} placeholder="New project name"/><button disabled={busy||!data||!name.trim()} type="submit">Create project</button></form>
 {error&&<p role="alert">{error}</p>}{!data&&!error&&<p role="status">Loading projects…</p>}{data?.length===0&&<p>No projects yet.</p>}
 <div className="v4-product-grid">{data?.map(x=><article className="v4-product-card" key={x.id}><UiIcon name="folder"/><h3>{x.name}</h3><p>{x.conversations.length} chats</p><button type="button" aria-pressed={selected===x.id} onClick={()=>{setSelected(x.id);setRename(x.name);setConversation("");}}>Open project</button></article>)}</div>
 {active&&<article className="v4-product-card"><h3>{active.name}</h3><form className="v4-filter-row" onSubmit={async e=>{e.preventDefault();await mutate("/"+active.id,"PATCH",{name:rename.trim()});}}><input aria-label="Rename project" maxLength={80} required value={rename} onChange={e=>setRename(e.target.value)}/><button type="submit" disabled={busy||!rename.trim()||rename.trim()===active.name}>Rename</button></form>
 <form className="v4-filter-row" onSubmit={async e=>{e.preventDefault();if(await mutate("/"+active.id+"/conversations/"+conversation,"PUT"))setConversation("");}}><select aria-label="Add conversation" value={conversation} onChange={e=>setConversation(e.target.value)}><option value="">Select a conversation</option>{native.filter(x=>!active.conversations.some(y=>y.id===x.id)).map(x=><option key={x.id} value={x.id}>{x.title||"Conversation"}</option>)}</select><button type="submit" disabled={busy||!conversation}>Move to project</button></form>
 {active.conversations.map(x=><div className="v4-filter-row" key={x.id}><button type="button" onClick={()=>{onClose();void state.openConversation?.(x.id,{archived:false});}}>{x.title||"Conversation"}</button><button disabled={busy} type="button" onClick={()=>void mutate("/"+active.id+"/conversations/"+x.id,"DELETE")}>Remove from folder</button></div>)}
 <button type="button" disabled={busy} onClick={async()=>{if(window.confirm("Delete this folder? Its conversations will be kept.")&&await mutate("/"+active.id,"DELETE"))setSelected(null);}}>Delete folder</button></article>}</section>;
}
