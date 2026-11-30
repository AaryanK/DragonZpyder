import React from "react";
import { createPortal } from "react-dom";
import { renderMarkdown } from "./markdown.js";
import { useWorkspaceState, patchWorkspace, setWorkspaceDraft, setWorkspaceConsent } from "./runtime.jsx";
import {readUiPreferences,saveUiPreferences} from "./ui-preferences.js";
import { CommandPalette, QuickAddMenu, WorkspaceHub, SidebarToggle, ModeSwitchConfirm, useModalFocus } from "./WorkspaceControls.jsx";
import { WorkspaceCenter } from "./WorkspaceCenter.jsx";
import { VoiceOrb } from "./VoiceOrb.jsx";
import "./workspace-center.css";
import { UiIcon } from "./UiIcon.jsx";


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
function PersonalMemoryPanel() {
  const [open,setOpen]=React.useState(false),[items,setItems]=React.useState([]),[draft,setDraft]=React.useState("");
  const [recall,setRecall]=React.useState(false),[busy,setBusy]=React.useState(false),[error,setError]=React.useState("");
  const dialogRef=React.useRef(null), pendingId=React.useRef(null);
  useModalFocus(dialogRef,open);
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
  const load=async()=>{setBusy(true);setError("");try{const value=await request("");setItems(value.memories||[]);}catch(e){setError(e.message);}finally{setBusy(false);}};
  const save=async()=>{if(!draft.trim()||busy)return;setBusy(true);setError("");try{
    pendingId.current ||= crypto.randomUUID();
    const item=await request("","POST",{id:pendingId.current,content:draft,consent:true,recall_in_chat:recall});
    setItems(old=>[item,...old.filter(x=>x.id!==item.id)]);setDraft("");setRecall(false);pendingId.current=null;
  }catch(e){setError(e.message);}finally{setBusy(false);}};
  const remove=async(id)=>{setBusy(true);setError("");try{await request("/"+encodeURIComponent(id),"DELETE");setItems(old=>old.filter(x=>x.id!==id));}catch(e){setError(e.message);}finally{setBusy(false);}};
  const close=()=>{setOpen(false);setItems([]);setDraft("");setRecall(false);setError("");pendingId.current=null;};
  React.useEffect(()=>{if(!open)return;const key=e=>{if(e.key==="Escape"&&!busy)close();};window.addEventListener("keydown",key);return()=>window.removeEventListener("keydown",key);},[open,busy]);
  React.useEffect(()=>{if(new URLSearchParams(location.search).get("panel")==="memory"){setOpen(true);load();}},[]);
  return <><button id="personal-memory-open" type="button" className="nav-link dz-center-nav-link" onClick={()=>{setOpen(true);load();}}><span className="nav-glyph"><UiIcon name="idea"/></span> Personal memory</button>
    {open&&createPortal(<div className="camera-capture-backdrop"><section ref={dialogRef} className="camera-capture-panel" role="dialog" aria-modal="true" aria-label="Personal memory">
      <div className="camera-capture-header"><h2>Personal memory</h2><button type="button" aria-label="Close memory" disabled={busy} onClick={close}>×</button></div>
      <p>Save only information you choose. Memories allowed in chat may be sent to the model. Removing a memory does not remove older chat history.</p>
      <textarea aria-label="New memory" maxLength={2000} value={draft} disabled={busy} onChange={e=>{setDraft(e.target.value);pendingId.current=null;}} placeholder="A fact or preference to remember" />
      <label><input type="checkbox" checked={recall} disabled={busy} onChange={e=>{setRecall(e.target.checked);pendingId.current=null;}}/> Allow recall in future personal chats</label>
      <button className="camera-capture-action" type="button" disabled={busy||!draft.trim()} onClick={save}>Save memory</button>
      {error&&<p role="alert" className="camera-capture-error">{error}</p>}
      <div style={{maxHeight:"32vh",overflowY:"auto"}}>{items.map(item=><div key={item.id} style={{padding:"8px 0",borderBottom:"1px solid currentColor"}}><p style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{item.content}</p><small>{item.recall_in_chat?"Chat recall allowed":"Stored only"}</small><button type="button" disabled={busy} onClick={()=>remove(item.id)}>Remove</button></div>)}</div>
      {!items.length&&!busy&&<p>No saved memories.</p>}
    </section></div>,document.body)}
  </>;
}

// Layout and copy are the existing DragonZpyder design, now authored as JSX.
// Do not reintroduce the former static HTML templates.
export function PersonalTemplate() {
  const state=useWorkspaceState();
  const [avatarFailed,setAvatarFailed]=React.useState(false);
  const [theme,setTheme]=React.useState("light");
  React.useEffect(()=>setTheme(readUiPreferences().theme),[]);
  function toggleTheme(){const next=theme==="light"?"dark":"light";saveUiPreferences({...readUiPreferences(),theme:next});setTheme(next);}
  React.useEffect(()=>setAvatarFailed(false),[state.profile]);
  React.useEffect(()=>{if(!state.profileMenuOpen)return;const close=e=>{if(e.type==="keydown"){if(e.key==="Escape"){patchWorkspace({profileMenuOpen:false});document.getElementById("profile-button")?.focus();}}else if(!document.getElementById("profile-menu")?.contains(e.target)&&!document.getElementById("profile-button")?.contains(e.target))patchWorkspace({profileMenuOpen:false});};document.addEventListener("keydown",close);document.addEventListener("click",close);return()=>{document.removeEventListener("keydown",close);document.removeEventListener("click",close);};},[state.profileMenuOpen]);
  React.useEffect(()=>{if(state.authError)document.getElementById("retry-session")?.focus();},[state.authError]);
  const avatar=state.profile?.avatarAvailable===true&&!avatarFailed;
  const busy=state.sending||state.meshBusy;
  const unavailable=state.firstParty&&state.session?.nativeChatEnabled===false;
  const voiceAvailable=Boolean(state.session)&&(!state.firstParty||state.session.voiceEnabled===true)&&!state.archiveSelected;
  const ledger=Boolean(state.firstParty&&state.session&&state.nativeCapabilities.request_ledger_enabled===true&&state.lastRequestId);
  const pending=Boolean(state.draft.trim()||state.agentFiles.length||state.meshAttachments);
  const automatic=state.nativeCapabilities.automatic_tools_enabled===true&&state.nativeCapabilities.request_ledger_enabled===true&&state.nativeCapabilities.agent_stream_enabled===true;
  const toolOptions=[["computer","computer_enabled","Use isolated computer"],["media","media_enabled","Use media tools"],["durable","durable_workflows_enabled","Allow scheduled work"]].filter(([key,cap])=>state.nativeCapabilities[cap]===true&&(!automatic||key==="durable"));
  const toolCount=toolOptions.filter(([key])=>state.consent[key]).length;
  React.useEffect(()=>{const input=document.getElementById("message-input");if(input){input.style.height="auto";input.style.height=Math.min(input.scrollHeight,170)+"px";}},[state.draft]);
  const initials=String(state.profile?.displayName||"").trim().split(/\s+/).filter(Boolean).slice(0,2).map(p=>Array.from(p)[0]).join("").toUpperCase()||"?";
  return (
    <>

  <div className="app-shell" id="app-shell">
    <aside className={"sidebar"+(state.sidebarOpen?" open":"")} id="sidebar">
      <div className="sidebar-head">
        <a className="brand" href="/" aria-label="DragonZpyder home"><img src="/brand-icon.png" alt=""/><span>DragonZpyder</span></a>
        <button className="icon-btn mobile-only" id="close-sidebar" onClick={()=>patchWorkspace({sidebarOpen:false})} aria-label="Close sidebar"><UiIcon name="close"/></button>
      </div>
      <button className="new-chat" id="new-chat" onClick={()=>state.newChat?.()}><UiIcon name="edit"/> New chat</button>
      <div className="sidebar-search-wrap"><UiIcon name="search"/><input type="search" id="conversation-search" value={state.conversationQuery||""} onChange={e=>patchWorkspace({conversationQuery:e.target.value})} placeholder="Search chats" aria-label="Find conversations" autoComplete="off"/></div>
      <div className="sidebar-navigation" aria-label="Navigation">
        <button type="button" className="nav-link dz-center-nav-link" onClick={() => window.dispatchEvent(new CustomEvent("dragonzpyder:center-open", { detail: { page: "connections" } }))}><span className="nav-glyph"><UiIcon name="plug"/></span> Connections &amp; tools</button>
        <button type="button" className="nav-link dz-center-nav-link" onClick={() => window.dispatchEvent(new CustomEvent("dragonzpyder:center-open", { detail: { page: "tasks" } }))}><span className="nav-glyph"><UiIcon name="tasks"/></span> Tasks &amp; goals</button>
        <button type="button" className="nav-link dz-center-nav-link" onClick={()=>window.dispatchEvent(new CustomEvent("dragonzpyder:center-open",{detail:{page:"library"}}))}><span className="nav-glyph"><UiIcon name="file"/></span> Library</button>
        <PersonalMemoryPanel />
      </div>
      <div className="sidebar-label">Chats</div>
      <ConversationList/>
      <div className="sidebar-spacer"></div>
      <WorkspaceHub />
      <button className="side-action dz-mobile-commands" type="button" onClick={() => { document.getElementById("close-sidebar")?.click(); window.dispatchEvent(new Event("dragonzpyder:command-open")); }}><span className="dz-footer-icon"><UiIcon name="search"/></span><span>Commands</span></button>
      <button className="side-action" id="approvals-button" onClick={()=>state.openApprovals?.()}><span className="dz-footer-icon"><UiIcon name="shield"/></span><span>Approvals</span><span className="badge-count" id="approval-count" hidden={!state.approvals.length}>{state.approvals.length}</span></button>
      <a className="side-action" href="/account"><span className="dz-footer-icon"><UiIcon name="user"/></span><span>Settings</span></a>
    </aside>
    <section className="workspace">
      <header className="workspace-head">
        <button className="icon-btn mobile-only" id="open-sidebar" onClick={()=>patchWorkspace({sidebarOpen:true})} aria-label="Open sidebar"><UiIcon name="menu"/></button>
        <SidebarToggle />
        <div className="workspace-heading"><div className="workspace-breadcrumb"><strong>Personal</strong></div><div className="runtime-status"><span id="status-dot" data-state={state.runtime.mode||undefined} className={"status-dot "+(state.runtime.mode||"")}></span><span id="status-text">{state.runtime.text}</span></div></div>
        <div className="head-actions"><button type="button" className="dz-command-trigger" id="dz-command-trigger" title="Search commands · Ctrl/⌘ K" aria-label="Open command palette" onClick={() => window.dispatchEvent(new Event("dragonzpyder:command-open"))}><UiIcon name="search"/></button><button className="theme-toggle" id="workspace-theme-toggle" type="button" onClick={toggleTheme} aria-pressed={theme==="dark"} aria-label={theme==="light"?"Switch to dark appearance":"Switch to light appearance"} title="Toggle appearance"><span id="workspace-theme-icon" aria-hidden="true"><UiIcon name="moon" className="dz-theme-moon"/><UiIcon name="sun" className="dz-theme-sun"/></span></button> <button className="ghost-btn" id="approvals-top" onClick={()=>state.openApprovals?.()}>Approvals</button><button type="button" className="dz-mobile-new" aria-label="New conversation" onClick={() => document.getElementById("new-chat")?.click()}><UiIcon name="edit"/></button><button className="profile-btn" id="profile-button" onClick={()=>patchWorkspace({profileMenuOpen:!state.profileMenuOpen})} aria-label="Account menu" aria-expanded={Boolean(state.profileMenuOpen)}><span id="profile-initial" aria-hidden="true" hidden={avatar}>{state.session?initials:<UiIcon name="user"/>}</span><img id="profile-avatar" alt="" src={avatar?"/dz/identity/v1/avatar":undefined} hidden={!avatar} onError={()=>setAvatarFailed(true)} referrerPolicy="no-referrer"/></button></div>
      </header>
      <main className="chat-main" id="chat-main">
        <section className="empty-state" id="empty-state" hidden={state.welcomeVisible===false} style={state.welcomeVisible===false?{display:"none"}:undefined}>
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
        </section>
        <NativeTranscript/><section className="messages" id="mesh-messages" aria-live="polite" hidden></section>
      </main>
      <button type="button" id="dz-jump-latest" className="dz-jump-latest" aria-label="Jump to latest message" onClick={()=>state.jumpLatest?.()} hidden={!state.showJumpLatest}><span aria-hidden="true">↓</span> Latest messages</button>
      <footer className="composer-wrap">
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
              <button className="companion-launch composer-voice" id="companion-open" type="button" hidden={!voiceAvailable} disabled={!voiceAvailable||busy} aria-haspopup="dialog" aria-controls="companion-panel" aria-expanded="false" aria-label="Start live AI voice conversation" title="Start a realtime two-way voice conversation"><span className="live-voice-bars" aria-hidden="true"><i></i><i></i><i></i></span><span>Live voice</span></button>
              <button className="send-button" id="dz-stop-request" type="button" aria-label="Stop running request" title="Stop running request" onClick={()=>state.stopRequest?.()} hidden={!ledger||!state.sending} disabled={!ledger||!state.sending}><svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor"/></svg></button><button className="send-button" id="send-button" type="submit" aria-label="Send message" hidden={state.archiveSelected||!pending||(state.sending&&ledger)} disabled={state.archiveSelected||busy||unavailable}><UiIcon name="send"/></button>
            </div>
          </div>
        </form>
        <div id="mesh-status" className="mesh-status" role="status" aria-live="polite" hidden></div>
        <div className="composer-note" id="composer-note">DragonZpyder can make mistakes. Important actions need your review. Use Ctrl/⌘+Shift+C for the camera.</div>
      </footer>
    </section>
  </div>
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
// Receipts drive the activity UI; model prose never creates trusted previews.
const validArtifact=f=>f&&typeof f.id==="string"&&/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(f.id)&&typeof f.filename==="string";
const fileSize=n=>!Number.isSafeInteger(n)||n<0?"Size unavailable":n<1024?n+" B":n<1048576?(n/1024).toFixed(1)+" KB":(n/1048576).toFixed(1)+" MB";
const artifactPath=f=>"/dz/v2/personal/files/"+encodeURIComponent(f.id);
const mediaTypes={png:"image/png",jpg:"image/jpeg",jpeg:"image/jpeg",webp:"image/webp",gif:"image/gif",mp3:"audio/mpeg",wav:"audio/wav",mp4:"video/mp4",webm:"video/webm"};
function mediaType(file){
  const expected=mediaTypes[file.filename.split(".").pop().toLowerCase()];
  return expected&&file.content_type===expected?expected:null;
}
function matchesMedia(bytes,type){
  const t=(offset,length)=>String.fromCharCode(...bytes.slice(offset,offset+length));
  if(type==="image/png")return bytes[0]===137&&t(1,3)==="PNG"&&bytes[4]===13&&bytes[5]===10&&bytes[6]===26&&bytes[7]===10;
  if(type==="image/jpeg")return bytes[0]===255&&bytes[1]===216&&bytes[2]===255;
  if(type==="image/gif")return ["GIF87a","GIF89a"].includes(t(0,6));
  if(type==="image/webp")return t(0,4)==="RIFF"&&t(8,4)==="WEBP";
  if(type==="audio/wav")return t(0,4)==="RIFF"&&t(8,4)==="WAVE";
  if(type==="audio/mpeg")return t(0,3)==="ID3"||(bytes[0]===255&&(bytes[1]&224)===224);
  if(type==="video/mp4")return t(4,4)==="ftyp";
  if(type==="video/webm")return bytes[0]===26&&bytes[1]===69&&bytes[2]===223&&bytes[3]===163;
  return false;
}
function ArtifactPreview({info}){
  const type=mediaType(info),[preview,setPreview]=React.useState({}),[expanded,setExpanded]=React.useState(false),dialog=React.useRef(null);
  React.useEffect(()=>{
    if(!type||!Number.isSafeInteger(info.size)||info.size<=0||info.size>10*1024*1024||!/^[a-f0-9]{64}$/i.test(info.sha256||""))return;
    const controller=new AbortController();let url="";
    setPreview({loading:true});
    (async()=>{
      try{
        const response=await fetch(artifactPath(info),{credentials:"same-origin",cache:"no-store",redirect:"error",signal:controller.signal});
        if(!response.ok||!response.body)throw Error("Preview unavailable");
        const reader=response.body.getReader(),chunks=[];let size=0;
        try{for(;;){const {value,done}=await reader.read();if(done)break;size+=value.byteLength;if(size>info.size)throw Error("File size mismatch");chunks.push(value);}}finally{await reader.cancel().catch(()=>{});}
        const bytes=new Uint8Array(size);let offset=0;for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.byteLength;}
        if(size!==info.size||!matchesMedia(bytes,type))throw Error("Preview format mismatch");
        const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),b=>b.toString(16).padStart(2,"0")).join("");
        if(digest!==info.sha256.toLowerCase())throw Error("File integrity mismatch");
        if(controller.signal.aborted)return;
        url=URL.createObjectURL(new Blob([bytes],{type}));setPreview({url});
      }catch{if(!controller.signal.aborted)setPreview({error:true});}
    })();
    return()=>{controller.abort();if(url)URL.revokeObjectURL(url);};
  },[info.id,info.size,info.sha256,type]);
  React.useEffect(()=>{if(expanded&&dialog.current&&!dialog.current.open)dialog.current.showModal();},[expanded]);
  if(!type)return null;
  if(!preview.url)return preview.loading?<p className="dz-preview-note" role="status">Preparing preview…</p>:<p className="dz-preview-note">Preview unavailable · download original</p>;
  if(type.startsWith("image/"))return <><button type="button" className="dz-image-preview" aria-label={"Expand "+info.filename} onClick={()=>setExpanded(true)}><img src={preview.url} alt={info.filename}/></button>{expanded&&<dialog ref={dialog} className="dz-artifact-dialog" onClose={()=>setExpanded(false)} onClick={e=>{if(e.target===dialog.current)dialog.current.close();}}><button type="button" autoFocus onClick={()=>dialog.current.close()}>Close preview</button><img src={preview.url} alt={info.filename}/></dialog>}</>;
  if(type.startsWith("audio/"))return <audio className="dz-media-preview" controls preload="metadata" src={preview.url} aria-label={info.filename} onError={()=>setPreview({error:true})}/>;
  return <video className="dz-media-preview" controls playsInline preload="metadata" src={preview.url} aria-label={info.filename} onError={()=>setPreview({error:true})}/>;
}
function ArtifactCard({info,verified}){
  return <article className="dz-artifact-deliverable"><ArtifactPreview info={info}/><div className="dz-artifact-card"><span className="dz-artifact-kind">{info.filename.split(".").pop().slice(0,5).toUpperCase()}</span><div className="dz-artifact-details"><strong>{info.filename}</strong><small>{fileSize(info.size)}{verified===true?" · Integrity checked":verified===false?" · Readback unconfirmed":""}</small></div><a className="dz-artifact-download" href={artifactPath(info)} download={info.filename} aria-label={"Download "+info.filename}>Download</a></div></article>;
}
const activityLabels={web_search:"Researching sources",computer_python:"Running Python",computer_shell:"Running commands",generate_image:"Creating an image",create_document_artifact:"Preparing a document",create_spreadsheet_artifact:"Building a spreadsheet",generate_speech:"Creating audio",write_todos:"Organizing the task",schedule_workflow:"Registering a workflow",graph_schedule:"Registering a workflow",goal_schedule:"Registering a goal",computer_publish_file:"Publishing a file",create_text_artifact:"Preparing a text file",task:"Delegating a task"};
function ExecutionCard({store}){
  const snapshot=React.useSyncExternalStore(store.subscribe,store.snapshot);
  const [now,setNow]=React.useState(()=>performance.now());
  React.useEffect(()=>{if(snapshot.finished)return;const timer=setInterval(()=>setNow(performance.now()),1000);return()=>clearInterval(timer);},[snapshot.finished]);
  const elapsed=Math.max(0,Math.floor(((snapshot.endedAt??now)-snapshot.started)/1000));
  const active=snapshot.steps.filter(x=>x.status==="dispatched");
  const recovering=!snapshot.finished&&/reconnect|stop requested/i.test(snapshot.phase);
  const state=snapshot.finished?snapshot.outcome:recovering?"waiting":"running";
  const title=state==="running"?(active.length?activityLabels[active.at(-1).name]||"Using a tool":"Working on your request"):state==="waiting"?"Waiting for confirmation":state==="returned"?"Execution returned":state==="incomplete"?"Work incomplete":"Execution outcome unconfirmed";
  return <section className="dz-live-execution" data-execution-state={state} aria-label="Execution progress">
    <div className="dz-execution-head"><span className="dz-agent-presence" aria-hidden="true"><i/><i/><i/><b/></span><div><strong>{title}</strong><p className="dz-execution-status" role="status">{snapshot.phase} · {Math.floor(elapsed/60)}m {String(elapsed%60).padStart(2,"0")}s elapsed</p></div></div>
    {state==="running"&&<div className="dz-agent-track" aria-hidden="true"><i/></div>}
    {!snapshot.finished&&active.length>1&&<p className="dz-preview-note">{active.length} tool calls active</p>}
    {!snapshot.finished&&snapshot.plan.length>0&&<div className="dz-execution-plan">{snapshot.plan.filter(x=>x.status==="in_progress").slice(0,2).map((item,index)=><div className="dz-execution-row" key={index}><span>{item.title}</span><small>In progress</small></div>)}</div>}
    {(snapshot.steps.length>0||snapshot.plan.length>0||snapshot.model)&&<details className="dz-execution-diagnostics"><summary>Execution details · {snapshot.steps.length} tool calls</summary>
      {snapshot.model&&<small>Reported routing tier: {snapshot.model}</small>}
      {!!snapshot.plan.length&&<div className="dz-execution-plan"><strong>Agent task plan (reported, not independently verified)</strong>{snapshot.plan.map((item,index)=><div className="dz-execution-row" key={index}><span>{item.title}</span><small>{{pending:"Pending",in_progress:"In progress",completed:"Reported complete"}[item.status]}</small></div>)}</div>}
      {!!snapshot.steps.length&&<ol className="dz-execution-tools" aria-label="Recorded tool activity">{snapshot.steps.map(item=><li key={item.id}><span>{item.name}</span><small>{{dispatched:"Dispatched",returned:"Returned",failed:"Failed",unconfirmed:"Unconfirmed"}[item.status]}{Number.isFinite(item.elapsed_ms)?" · "+(item.elapsed_ms/1000).toFixed(1)+"s":""}</small></li>)}</ol>}
      <p className="dz-preview-note">Tool and file receipts do not establish objective completion.</p>
    </details>}
    {!!snapshot.files.length&&<div className="dz-deliverables"><strong>Available files · {snapshot.files.length}</strong>{snapshot.files.map(({info,verified})=><ArtifactCard key={info.id} info={info} verified={verified}/>)}</div>}
  </section>;
}
export function createExecutionProgress(prompt){
  const listeners=new Set(),files=new Map(),steps=new Map();
  let state={started:performance.now(),phase:"Waiting for execution",finished:false,outcome:"unknown",files:[],steps:[],plan:[],model:""},sequence=0;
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
      publish({finished:true,outcome:error?"unknown":result?.status==="completed"?"returned":result?.status==="incomplete"?"incomplete":"unknown",endedAt:performance.now(),model:typeof result?.model_route==="string"?result.model_route.slice(0,100):"",phase:error?"Execution outcome not confirmed":result?.status==="completed"?"Execution returned":result?.status==="incomplete"?"Execution incomplete":"Execution ended"});
    }
  };
}


function ConversationList(){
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
      <button type="button" className={"conversation-button"+(item.id===data.selected&&Boolean(item.archived)===data.archived?" active":"")} aria-current={item.id===data.selected&&Boolean(item.archived)===data.archived?"page":undefined} title={(item.archived?"Archive · ":"")+(item.title||"Conversation")} onClick={()=>data.open?.(item.id,{archived:Boolean(item.archived)})}>{item.archived?"Archive · ":""}{item.title||"Conversation"}</button>
    </React.Fragment>)}
  </nav>;
}


// Native transcript has a single React renderer; the transport updates rows by
// stable identity. Mesh has its own separate DOM surface during its migration.
const initialTranscript={rows:[],visible:false,mesh:false,archived:false,files:[],notice:""};
let transcript=initialTranscript,transcriptSequence=0;
const transcriptListeners=new Set();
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
export function addTranscriptRow(role,content,options={}){
  const id=++transcriptSequence;
  publishTranscript({visible:true,rows:[...transcript.rows,{id,role,content:String(content||""),...options}]});
  return {id,update(patch){if(transcript.rows.some(row=>row.id===id))publishTranscript({rows:transcript.rows.map(row=>row.id===id?{...row,...patch}:row)});}};
}
function MarkdownBody({text,plain,streaming,error}){
  const ref=React.useRef(null);
  React.useEffect(()=>{if(!plain&&!streaming&&ref.current)renderMarkdown(ref.current,String(text||"").replace(/\r\n?/g,"\n").replace(/^\s*(?:\*\*Operly:\*\*|\*\*Operly\*\*:|Operly:)\s*/i,""));},[text,plain,streaming]);
  return <div ref={ref} className={"message-content"+(error?" error":"")} style={plain||streaming?{whiteSpace:"pre-wrap"}:undefined}>{plain||streaming?text:null}</div>;
}
function MessageCopy({text}){
  const [label,setLabel]=React.useState("Copy"),timer=React.useRef(null);
  React.useEffect(()=>()=>clearTimeout(timer.current),[]);
  async function copy(){try{await navigator.clipboard.writeText(text);setLabel("Copied");}catch{setLabel("Copy unavailable");}clearTimeout(timer.current);timer.current=setTimeout(()=>setLabel("Copy"),1800);}
  return <div className="dz-message-actions"><button type="button" className="dz-message-copy" aria-label="Copy assistant response" onClick={copy}>{label}</button></div>;
}
function ArtifactLinks({files}){
  return files.filter(validArtifact).slice(0,100).map(info=><ArtifactCard key={info.id} info={info}/>);
}
function RecoveryActions({check}){
  const [busy,setBusy]=React.useState(false),[note,setNote]=React.useState(""),[dismissed,setDismissed]=React.useState(false);
  if(dismissed)return null;
  return <div className="dz-message-actions"><button type="button" disabled={busy} onClick={async()=>{setBusy(true);try{setNote(await check());}catch{setNote("Status unavailable. Do not automatically resend.");}finally{setBusy(false);}}}>Check request status</button><button type="button" onClick={()=>setDismissed(true)}>Dismiss notice</button><small role="status">{note}</small></div>;
}
function TranscriptRow({row}){
  const isUser=row.role==="user",pending=row.pending===true;
  const names=Array.isArray(row.receipts?.tool_names)?row.receipts.tool_names.filter(x=>typeof x==="string"&&/^[A-Za-z_][A-Za-z0-9_-]{0,79}$/.test(x)).slice(0,40):[];
  const failures=Number.isInteger(row.receipts?.failed_tool_count)&&row.receipts.failed_tool_count>=0&&row.receipts.failed_tool_count<=100?row.receipts.failed_tool_count:0;
  return <article className={"message "+(isUser?"user":"assistant")+(pending?" dz-running":"")}><div className="message-avatar">{isUser?"You":"✳"}</div><div className="message-body"><div className="message-role">{isUser?"You":"DragonZpyder"}</div>
    {row.progress&&<ExecutionCard store={row.progress.store}/>}
    {pending&&!row.content?(row.progress?null:<div className="message-content"><span className="thinking"><i/><i/><i/></span></div>):<MarkdownBody text={row.content} plain={isUser||row.plain||row.error} streaming={pending} error={row.error}/>}
    {!isUser&&!pending&&<MessageCopy text={row.content}/>}
    {row.meta&&<div className="message-meta">{row.meta}</div>}
    {row.receipts&&<details className="dz-execution-evidence"><summary>{failures?"Tool execution · "+failures+" failed":"Tool execution · View receipts"}</summary>{!!names.length&&<ul>{names.map((name,i)=><li key={i}>{name}</li>)}</ul>}<p>Backend-reported tool activity only. The overall objective has not been independently verified.</p></details>}
    {row.approval&&<div className="approval-inline"><b>Approval required</b><p>Review the exact action before allowing execution.</p><button type="button" className="approve-btn" onClick={row.approval}>Review approval</button></div>}
    {row.recovery&&<RecoveryActions check={row.recovery}/>}
  </div></article>;
}
function NativeTranscript(){
  const data=React.useSyncExternalStore(subscribeTranscript,()=>transcript,()=>initialTranscript);
  return <section className={"messages"+(data.visible&&!data.mesh?" active":"")} id="messages" aria-live="polite" hidden={data.mesh}>
    {data.archived&&<p className="message-meta">Read-only Operly archive. Start a new chat to use DragonZpyder.</p>}
    {data.rows.map(row=><TranscriptRow key={row.id} row={row}/>)}
    {data.notice&&<p role="status">{data.notice}</p>}
    {!!data.files.length&&<section className="dz-conversation-outputs"><h3>Files from this conversation</h3><ArtifactLinks files={data.files}/></section>}
  </section>;
}


function NativeAttachmentChips(){
  const state=useWorkspaceState();
  const data={files:state.firstParty?state.agentFiles:[],busy:state.sending,remove:state.removeAttachment};
  return <div id="native-attachments" className="mesh-attachments" hidden={!data.files.length}>{data.files.map((file,i)=><span key={i} className="mesh-file-chip"><span>{file.name}</span><button type="button" disabled={data.busy} aria-label={"Remove "+file.name} onClick={()=>data.remove?.(file)}>×</button></span>)}</div>;
}


function ApprovalDrawer(){
  const s=useWorkspaceState(),ref=React.useRef(null);
  useModalFocus(ref,s.approvalOpen);
  const stringify=v=>{if(typeof v==="string")return v;try{return JSON.stringify(v,null,2);}catch{return String(v);}};
  return <div className="drawer-backdrop" id="approvals-drawer" hidden={!s.approvalOpen} onClick={e=>{if(e.target===e.currentTarget)patchWorkspace({approvalOpen:false});}}><aside ref={ref} className="drawer" role="dialog" aria-modal="true" aria-labelledby="approvals-title"><div className="drawer-head"><div><div className="eyebrow">Human boundary</div><h2 id="approvals-title">Pending approvals</h2></div><button type="button" className="icon-btn" id="close-approvals" aria-label="Close approvals" onClick={()=>patchWorkspace({approvalOpen:false})}>×</button></div><p className="modal-copy">Review the exact action and content before allowing DragonZpyder to execute it.</p><div id="approval-list" className="approval-list">{!s.approvals.length?<div className="empty-approvals">No Personal actions are waiting for approval.</div>:s.approvals.map(a=><article className="approval-card" key={a.id}><div className="approval-top"><div className="approval-capability">{a.capability_id||"Personal action"}</div><div className="approval-state">{a.status||"pending"}</div></div><div className="argument-list">{Object.entries(a.arguments&&typeof a.arguments==="object"?a.arguments:{}).map(([k,v])=><div className="argument-row" key={k}><span>{k}</span><code>{stringify(v)}</code></div>)}{!Object.keys(a.arguments||{}).length&&<div className="message-meta">No arguments were supplied.</div>}</div><div className="approval-meta">{a.arguments_hash&&<span>Review hash: {a.arguments_hash}</span>}{a.expires_at&&<span>Expires: {new Date(a.expires_at).toLocaleString()}</span>}<span>Approval: {a.id}</span></div><div className="approval-actions"><button type="button" className="approve-btn" disabled={Boolean(s.approvalBusy)} onClick={()=>s.approve?.(a)}>Approve exact action</button><button type="button" className="reject-btn" disabled={Boolean(s.approvalBusy)} onClick={()=>s.reject?.(a)}>Reject</button></div></article>)}</div></aside></div>;
}
