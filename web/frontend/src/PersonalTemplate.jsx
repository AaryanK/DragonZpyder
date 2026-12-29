import React from "react";
import {diagnosticRender} from "./frontend-diagnostics.js";
import { createPortal } from "react-dom";
import { renderMarkdown } from "./markdown.js";
import { useWorkspaceState, workspaceState, patchWorkspace, setWorkspaceDraft, setWorkspaceConsent, setExecutionStrategy } from "./runtime.jsx";
import {readUiPreferences,saveUiPreferences} from "./ui-preferences.js";
import { CommandPalette, QuickAddMenu, ChatAppScope, WorkspaceHub, SidebarToggle, ModeSwitchConfirm, useModalFocus } from "./WorkspaceControls.jsx";
import { WorkspaceCenter } from "./WorkspaceCenter.jsx";
import { NativeMcpCenter, McpConnectionInline } from "./NativeMcpCenter.jsx";
import { ReadOnlyArtifactPreview, ArtifactPreviewWorkspace, ArtifactEditorWorkspace, supportsArtifactPreview, supportsArtifactEditing } from "./NativeFileLibrary.jsx";
import { VoiceOrb } from "./VoiceOrb.jsx";
import "./workspace-center.css";
import { UiIcon } from "./UiIcon.jsx";
import {useProductAppearance} from "./ProductAppearance.jsx";
import {AppearanceEditor} from "./AppearanceSettings.jsx";
import {LuminousShell,LuminousWelcome,LuminousContextPanel,shellText,useCompactViewport} from "./LuminousShell.jsx";
import {extractGenerativeUI,GenerativeUI} from "./GenerativeUI.jsx";
import {McpActionReview} from "./McpActionReview.jsx";
import {WorkflowReview,WorkflowRequestCard} from "./WorkflowReview.jsx";
import {WorkspaceResultCards} from "./WorkspaceResultCards.jsx";
import {validArtifact,subscribeTranscript,getTranscriptSnapshot,getInitialTranscriptSnapshot,summarizeExecutionSteps,executionStepPresentation,executionStepStatus,validWorkflowReview,parseWorkflowRequest} from "./transcript-store.js";
import {requestJson} from "./runtime.jsx";
import {PersonalMemoryControls,EditMemory,MemoryPreferenceSuggestion,possiblePreference,validMemoryItem} from "./PersonalMemoryControls.jsx";
import {ProjectDeletionReview} from "./ProjectDeletionReview.jsx";
import {ProjectPlanning} from "./ProjectPlanning.jsx";
import {useWorkspaceDesk,WorkspaceDesk,NamedWorkspaceLibrary,SharedApplications,ExtensionLibrary} from "./WorkspaceDesk.jsx";
import {DEFAULT_DESK,verifyRecordedLinks} from "./workspace-layout.js";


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
    const origin=workspaceState;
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
    if(workspaceState.session!==origin.session||workspaceState.selectionVersion!==origin.selectionVersion){setError("Chat changed. Capture again in the intended chat.");return;}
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


// Explicit saved memory and opt-in, review-only preference suggestions.
// The first-party API rechecks session/CSRF and owner on every operation.
function PersonalMemoryPanel({compact=false,embedded=false,onClose}={}) {
  const {session,firstParty}=useWorkspaceState();
  const [refreshKey,setRefreshKey]=React.useState(0),[settings,setSettings]=React.useState(null);
  const [open,setOpen]=React.useState(false),[items,setItems]=React.useState([]),[draft,setDraft]=React.useState("");
  const [recall,setRecall]=React.useState(false),[busy,setBusy]=React.useState(false),[error,setError]=React.useState(""),[notice,setNotice]=React.useState("");
  const [memoryQuery,setMemoryQuery]=React.useState(""),[memoryFilter,setMemoryFilter]=React.useState("all"),[loaded,setLoaded]=React.useState(false),[removing,setRemoving]=React.useState(null);
  const visibleItems=embedded?items.filter(item=>(memoryFilter==="all"||(memoryFilter==="recall"?item.recall_in_chat===true:item.recall_in_chat!==true))&&String(item.content||"").toLowerCase().includes(memoryQuery.trim().toLowerCase())):items;
  const dialogRef=React.useRef(null),pendingId=React.useRef(null),active=React.useRef(null),flight=React.useRef(false);
  useModalFocus(dialogRef,open&&!embedded);
  const request=(path,method="GET",body,signal)=>requestJson("/dz/v2/personal/memory"+path,{method,body,signal});
  const current=c=>active.current===c&&!c.signal.aborted&&workspaceState.firstParty&&workspaceState.session===session;
  const read=async c=>{
    const value=await request("","GET",undefined,c.signal);
    if(!Array.isArray(value.memories)||!value.memories.every(validMemoryItem))throw Error("Memory list unavailable.");
    return value.memories;
  };
  const sync=rows=>{setItems(rows);setLoaded(true);setRefreshKey(k=>k+1);};
  const load=async(c=active.current)=>{
    if(!c||!current(c)||flight.current)return;
    flight.current=true;setBusy(true);setError("");setNotice("");
    try{const rows=await read(c);if(current(c))sync(rows);}
    catch{if(current(c)){setError("Memory list unavailable. Refresh to try again.");setLoaded(false);setItems([]);}}
    finally{if(current(c)){flight.current=false;setBusy(false);}}
  };
  React.useEffect(()=>{
    const c=new AbortController();active.current=c;flight.current=false;
    setItems([]);setLoaded(false);setSettings(null);setRemoving(null);setDraft("");setRecall(false);pendingId.current=null;setNotice("");setError("");setBusy(false);
    if((embedded||open)&&firstParty&&session)void load(c);
    return()=>{c.abort();if(active.current===c){active.current=null;flight.current=false;}};
  },[embedded,open,firstParty,session]);
  const save=async()=>{
    const c=active.current;if(!c||!current(c)||!draft.trim()||flight.current)return;
    flight.current=true;setBusy(true);setError("");setNotice("");
    try{
      pendingId.current ||= crypto.randomUUID();const id=pendingId.current,content=draft,allow=recall;
      const item=await request("","POST",{id,content,consent:true,recall_in_chat:allow},c.signal);
      if(!validMemoryItem(item)||item.id!==id||item.content!==content||item.recall_in_chat!==allow)throw Error("Unconfirmed memory");
      const rows=await read(c);if(!rows.some(x=>x.id===id&&x.sha256===item.sha256))throw Error("Unconfirmed memory readback");
      if(current(c)){sync(rows);setDraft("");setRecall(false);pendingId.current=null;setNotice("Memory saved.");}
    }catch{if(current(c)){setError("Memory save unconfirmed. Refresh saved records before changing the draft or trying again.");setLoaded(false);setItems([]);}}
    finally{if(current(c)){flight.current=false;setBusy(false);}}
  };
  const remove=async(item)=>{
    const c=active.current;if(!c||!current(c)||flight.current||removing!==item.id)return;
    flight.current=true;setBusy(true);setError("");setNotice("");
    try{
      const rows=await read(c);if(!rows.some(x=>x.id===item.id&&x.sha256===item.sha256))throw Error("Memory changed");
      if(!current(c))return;
      const receipt=await request("/"+encodeURIComponent(item.id),"DELETE",undefined,c.signal);
      if(receipt?.deleted!==true||receipt.id!==item.id)throw Error("Removal unconfirmed");
      const remaining=await read(c);if(remaining.some(x=>x.id===item.id))throw Error("Removal not read back");
      if(current(c)){sync(remaining);setNotice("Saved memory removed. Earlier chats are unchanged.");}
    }catch{if(current(c)){setError("Removal outcome unconfirmed or record changed. Refresh memories before another attempt.");setLoaded(false);setItems([]);}}
    finally{if(current(c)){flight.current=false;setRemoving(null);setBusy(false);}}
  };
  const close=()=>{setOpen(false);active.current?.abort();setItems([]);setDraft("");setRecall(false);setError("");pendingId.current=null;};
  React.useEffect(()=>{if(!open||embedded)return;const key=e=>{if(e.key==="Escape"&&!busy)close();};window.addEventListener("keydown",key);return()=>window.removeEventListener("keydown",key);},[open,busy]);
  React.useEffect(()=>{if(!embedded&&new URLSearchParams(location.search).get("panel")==="memory")setOpen(true);},[embedded]);
  const trigger=<button id="personal-memory-open" aria-label="Personal memory" type="button" className="nav-link dz-center-nav-link" onClick={()=>setOpen(true)}><span className="nav-glyph"><UiIcon name="idea"/></span><span>{compact?"Memory":"Personal memory"}</span></button>;
  const content=<section ref={dialogRef} className={embedded?"v4-product-body v4-memory-page":"camera-capture-panel dz-memory-panel"} role={embedded?"region":"dialog"} aria-modal={embedded?undefined:true} aria-label="Personal memory">
      <div className="camera-capture-header"><div><h2>Personal memory</h2>{embedded&&<p className="dz-memory-page-subtitle">Choose what DragonZpyder may remember, and manage the facts you saved.</p>}</div><button type="button" aria-label={embedded?"Back to chat":"Close memory"} disabled={busy} onClick={embedded?onClose:close}>{embedded?"Back to chat":"×"}</button></div>
      <div className={embedded?"dz-memory-sections":""}>
        {firstParty&&session&&<PersonalMemoryControls session={session} refreshKey={refreshKey} onSettings={setSettings}/>}
        <section className={embedded?"v4-product-card dz-memory-records":""} aria-label="Saved memory records">
         <div className="v4-section-heading"><div><h3>What DragonZpyder remembers</h3>{loaded&&<small>{items.length} saved {items.length===1?"record":"records"} · {items.filter(item=>item.recall_in_chat===true).length} permit recall</small>}</div><button type="button" disabled={busy} onClick={()=>void load()}>Refresh memories</button></div>
         <p className="dz-memory-page-subtitle">Saved records are separate from past chats. Removing a record does not delete chat history.</p>
         {settings?.recall_enabled===false&&<p role="status" className="dz-memory-paused">Recall is paused for the account. You can still review, edit and add stored records.</p>}
         <fieldset className="dz-memory-add" disabled={busy||!loaded}><legend>Add a memory</legend>
          <textarea rows={2} aria-label="New memory" maxLength={2000} value={draft} onChange={e=>{setDraft(e.target.value);pendingId.current=null;}} placeholder="A fact or preference to remember" />
          <label className="dz-memory-recall"><input type="checkbox" checked={recall} onChange={e=>{setRecall(e.target.checked);pendingId.current=null;}}/> Allow recall in future personal chats</label>
          <button className="camera-capture-action" type="button" disabled={busy||!draft.trim()} onClick={()=>void save()}>Save memory</button>
         </fieldset>
         {error&&<p role="alert" className="camera-capture-error">{error}</p>}{notice&&<p role="status">{notice}</p>}
         {embedded&&items.length>0&&<div className="v4-filter-row dz-memory-filters"><div role="group" aria-label="Memory recall filter">{[["all","All"],["recall","Recall allowed"],["stored","Stored only"]].map(([value,title])=><button key={value} type="button" aria-pressed={memoryFilter===value} onClick={()=>setMemoryFilter(value)}>{title}</button>)}</div><input type="search" aria-label="Search memories" placeholder="Search memories" value={memoryQuery} onChange={e=>setMemoryQuery(e.target.value)}/></div>}
         <div className={embedded?"v4-memory-list":"v4-legacy-memory-list"}>{visibleItems.map(item=><article key={item.id} className={embedded?"v4-memory-item dz-memory-record":"v4-legacy-memory-item"}>
          <div className="v4-memory-copy"><p style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{item.content}</p><small className="dz-memory-permission-tag">{item.recall_in_chat?settings?.recall_enabled===false?"Recall permitted by record · account paused":settings?.recall_enabled===true?"Chat recall allowed":"Recall permitted by record · account setting unknown":"Stored only"}</small></div>
          <div className="dz-memory-item-actions">{firstParty&&session&&<EditMemory key={item.sha256||item.id} item={item} session={session} onSaved={next=>{setItems(old=>old.map(x=>x.id===next.id?next:x));setRefreshKey(k=>k+1);}}/>}<button type="button" disabled={busy||removing!==null} onClick={()=>setRemoving(item.id)}>Remove</button></div>
          {removing===item.id&&<section className="dz-memory-remove-review" aria-label="Remove saved memory confirmation"><p>Remove this saved record? Earlier chat messages are not deleted.</p><div className="dz-project-actions"><button type="button" disabled={busy} onClick={()=>setRemoving(null)}>Cancel removal</button><button type="button" className="dz-danger-button" disabled={busy} onClick={()=>void remove(item)}>Confirm remove</button></div></section>}
         </article>)}</div>
         {busy&&<p role="status">Reading or saving memories…</p>}
         {!items.length&&!busy&&!error&&loaded&&<p>No saved memories.</p>}{embedded&&items.length>0&&!visibleItems.length&&<p>No matching memories.</p>}
        </section>
      </div>
    </section>;
  return embedded?content:<>{trigger}{open&&createPortal(<div className="camera-capture-backdrop">{content}</div>,document.body)}</>;
}

// Layout and copy are the existing DragonZpyder design, now authored as JSX.
// Do not reintroduce the former static HTML templates.
// Only non-sensitive native page names are durable URLs. These are locators,
// never permission: restore them only after the current session is confirmed.
const nativePanels=new Set(["tasks","library","connections","memory","projects","activity","computer","customize","approvals"]);
function readRoutePanel(){
  if(typeof window==="undefined")return "chat";
  const panels=new URLSearchParams(window.location.search).getAll("panel");
  return panels.length===1&&nativePanels.has(panels[0])?panels[0]:"chat";
}
function writeRoutePanel(panel){
  try{
    const url=new URL(window.location.href);
    if(nativePanels.has(panel))url.searchParams.set("panel",panel);
    else url.searchParams.delete("panel");
    if(url.href!==window.location.href)window.history.replaceState(window.history.state,"",url);
  }catch{} // Presentation-only navigation never blocks a supported action.
}

export function PersonalTemplate() {
  const state=useWorkspaceState();
  const [avatarFailed,setAvatarFailed]=React.useState(false);
  const [theme,setTheme]=React.useState("light");
  // The primary shell is V4 in both SSR and the first React render. The
  // explicit V3 rollback URL alone changes it, behind the boot scaffold.
  const [v4,setV4]=React.useState(true);
  const [contextOpen,setContextOpen]=React.useState(false);
  const compactHead=useCompactViewport(820),[headMoreOpen,setHeadMoreOpen]=React.useState(false);
  const headMoreRef=React.useRef(null),headMoreToggle=React.useRef(null);
  React.useEffect(()=>{setHeadMoreOpen(false);},[compactHead]);
  React.useEffect(()=>{
    if(!v4||!compactHead||!headMoreOpen)return;
    const outside=e=>{if(!headMoreRef.current?.contains(e.target))setHeadMoreOpen(false);};
    const escape=e=>{if(e.key==="Escape"){e.preventDefault();e.stopPropagation();setHeadMoreOpen(false);headMoreToggle.current?.focus();}};
    document.addEventListener("pointerdown",outside);document.addEventListener("keydown",escape,true);
    return()=>{document.removeEventListener("pointerdown",outside);document.removeEventListener("keydown",escape,true);};
  },[v4,compactHead,headMoreOpen]);
  const [surface,setSurface]=React.useState("chat");
  React.useEffect(()=>{diagnosticRender({shell:v4?"v4":"legacy",theme,nextSurface:surface});},[v4,theme,surface]);
  const [providerFocus,setProviderFocus]=React.useState("");
  const secondaryRef=React.useRef(null),voiceDialogRef=React.useRef(null);
  const [voiceDialogOpen,setVoiceDialogOpen]=React.useState(false);
  const [voiceCompact,setVoiceCompact]=React.useState(false);
  useModalFocus(voiceDialogRef,voiceDialogOpen&&!voiceCompact);
  React.useEffect(()=>{
    const opened=()=>{setVoiceDialogOpen(true);setVoiceCompact(false);};
    const closed=()=>{setVoiceDialogOpen(false);setVoiceCompact(false);};
    const presentation=e=>{if(typeof e.detail?.compact==="boolean")setVoiceCompact(e.detail.compact);};
    window.addEventListener("dragonzpyder:voice-open",opened);
    window.addEventListener("dragonzpyder:voice-closed",closed);
    window.addEventListener("dragonzpyder:voice-presentation",presentation);
    return()=>{
      window.removeEventListener("dragonzpyder:voice-open",opened);
      window.removeEventListener("dragonzpyder:voice-closed",closed);
      window.removeEventListener("dragonzpyder:voice-presentation",presentation);
    };
  },[]);
  React.useEffect(()=>{if(v4&&surface!=="chat")secondaryRef.current?.focus();},[v4,surface]);
  const selectSurface=page=>{
    if(v4&&state.firstParty&&state.session)writeRoutePanel(page);
    setSurface(page);
  };
  const showChat=()=>{selectSurface("chat");setContextOpen(false);patchWorkspace({sidebarOpen:false});requestAnimationFrame(()=> (document.querySelector(".dz-workflow-request-draft")||document.getElementById("message-input"))?.focus());};
  React.useLayoutEffect(()=>{
    setSurface(v4&&state.firstParty&&state.session?readRoutePanel():"chat");
    setContextOpen(false);setProviderFocus("");
  },[v4,state.profile?.id,state.firstParty,state.session]);
  const appearance=useProductAppearance(v4&&state.firstParty?state.session:null);
  const profileAccount={receipt:appearance.receipt,pending:appearance.pending,error:appearance.error,loading:!!state.session&&!appearance.receipt&&!appearance.error,discovery:appearance.receipt?.preferences?.adaptiveTaskDiscovery===true,setTaskProfile:appearance.setTaskProfile};
  const desk=useWorkspaceDesk(state,v4,appearance.receipt?.preferences?.workspacePreset||"auto",appearance.receipt?.preferences?.adaptiveSuggestions??true,appearance.receipt?.feedback||{},appearance.feedback,appearance.receipt?.preferences?.taskWorkspaceProfiles||{},profileAccount);
  const previewDesk=value=>{if(surface==="chat"&&desk.propose(value))setContextOpen(false);};
  React.useEffect(()=>{if(!v4)return;const escape=e=>{if(e.key!=="Escape"||e.defaultPrevented||Array.from(document.querySelectorAll("[aria-modal=true]")).some(el=>el.getClientRects().length>0))return;if(contextOpen){setContextOpen(false);requestAnimationFrame(()=>document.querySelector(".v4-panel-toggle")?.focus());}else if(surface!=="chat")showChat();};window.addEventListener("keydown",escape);return()=>window.removeEventListener("keydown",escape);},[v4,surface,contextOpen]);
  React.useEffect(()=>{if(appearance.receipt)setTheme(appearance.effectiveTheme);},[appearance.receipt,appearance.effectiveTheme]);
  React.useEffect(()=>{setV4(new URLSearchParams(window.location.search).get("ui")!=="v3");},[]);
  const openCenter=(page,provider="")=>{setProviderFocus(page==="connections"?provider:"");patchWorkspace({sidebarOpen:false});if(v4&&state.firstParty&&state.session){setContextOpen(false);selectSurface(page);return;}window.dispatchEvent(new CustomEvent("dragonzpyder:center-open",{detail:{page}}));};
  const navigateV4=page=>{
    if(page==="chat"){showChat();return;}
    if(["tasks","library","connections","activity"].includes(page)){openCenter(page);return;}
    selectSurface(page);setContextOpen(false);
    patchWorkspace(page==="approvals"?{sidebarOpen:false,approvalOpen:false}:{sidebarOpen:false});
    if(page==="approvals")void state.refreshApprovals?.();
  };
  const locale=appearance.receipt?.preferences?.locale||"en";
  const t=key=>shellText(locale,key);
  // Stay compact while history hydrates; otherwise a new user's advanced
  // disclosure can flash open and change beneath their first click.
  const firstRun=!state.routingResolved||(state.firstParty&&!state.conversations.length&&!state.conversationId);
  const chatTitle=state.conversations.find(c=>c.id===state.conversationId)?.title||t("New chat");
  React.useEffect(()=>setTheme(readUiPreferences().theme),[]);
  // History and optional identity/appearance lookups must not hold fresh
  // draft interaction or independent product surfaces hostage. A bounded
  // anonymous shell release keeps the saved theme hint and no private data
  // while identity is pending. Explicit secondary deep links stay gated.
  const [bootCanInteract,setBootCanInteract]=React.useState(false);
  React.useEffect(()=>{
    if(!state.routingResolved)return;
    const timer=setTimeout(()=>setBootCanInteract(true),900);
    return()=>clearTimeout(timer);
  },[state.routingResolved]);
  React.useLayoutEffect(()=>{
    if(typeof document==="undefined"||!document.documentElement.hasAttribute("data-dz-app-boot"))return;
    if(v4!==(new URLSearchParams(window.location.search).get("ui")!=="v3"))return;
    const panel=readRoutePanel(),nativeReady=v4&&state.firstParty&&state.session;
    if(nativeReady){
      if((!appearance.receipt&&!appearance.error)||surface!==panel)return;
      if(appearance.receipt&&theme!==appearance.effectiveTheme)return;
      if(!state.bootstrapComplete&&!bootCanInteract)return;
    }else if(!state.bootstrapComplete){
      // Before identity is known, only release the native chat shell. All
      // authorization/restore fences in the controller remain authoritative.
      if(!v4||!state.routingResolved||!state.firstParty||state.session||panel!=="chat"||!bootCanInteract)return;
      const hint=document.documentElement.dataset.dzBootTheme;
      if(hint==="dark"||hint==="light"){
        document.documentElement.dataset.workspaceTheme=hint;
        if(theme!==hint){setTheme(hint);return;}
      }
    }
    window.dragonzpyderFinishAppBoot?.();
    if(state.authError)document.getElementById("retry-session")?.focus();
    else if(surface!=="chat")secondaryRef.current?.focus();
  },[state.bootstrapComplete,state.routingResolved,state.firstParty,state.session,state.authError,v4,surface,appearance.receipt,appearance.error,appearance.effectiveTheme,theme,bootCanInteract]);
  function toggleTheme(){const next=theme==="light"?"dark":"light";if(appearance.receipt){void appearance.update({theme:next});return;}if(v4&&state.firstParty&&state.session){patchWorkspace({toast:"Account appearance is unavailable. Try again in Settings."});return;}saveUiPreferences({...readUiPreferences(),theme:next});setTheme(next);}
  React.useEffect(()=>setAvatarFailed(false),[state.profile]);
  React.useEffect(()=>{if(!state.profileMenuOpen)return;const close=e=>{if(e.type==="keydown"){if(e.key==="Escape"){patchWorkspace({profileMenuOpen:false});document.getElementById("profile-button")?.focus();}}else if(!document.getElementById("profile-menu")?.contains(e.target)&&!document.getElementById("profile-button")?.contains(e.target))patchWorkspace({profileMenuOpen:false});};document.addEventListener("keydown",close);document.addEventListener("click",close);return()=>{document.removeEventListener("keydown",close);document.removeEventListener("click",close);};},[state.profileMenuOpen]);
  React.useEffect(()=>{if(state.authError)document.getElementById("retry-session")?.focus();},[state.authError]);
  const avatar=state.profile?.avatarAvailable===true&&!avatarFailed;
  const busy=state.sending||state.meshBusy;
  const approvalCount=state.firstParty?(state.nativeApprovalSummary?.session===state.session&&state.nativeApprovalSummary?.status==="current"?state.nativeApprovalSummary.pending:null):state.approvals.length;
  const canSubmit=!state.runLimitReached;
  const unavailable=state.firstParty&&state.session?.nativeChatEnabled===false;
  const voiceAvailable=Boolean(state.session)&&(!state.firstParty||(state.session.voiceEnabled===true&&state.nativeCapabilities.openrouter_voice_enabled===true&&state.session.nativeChatEnabled!==false))&&!state.archiveSelected;
  const ledger=Boolean(state.firstParty&&state.session&&state.nativeCapabilities.request_ledger_enabled===true&&state.lastRequestId);
  const workflowRequest=v4&&state.firstParty&&!state.archiveSelected?parseWorkflowRequest(state.draft):null;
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

  <LuminousShell locale={locale} pendingNative={state.firstParty&&!state.session&&!state.bootstrapComplete} firstRun={firstRun} enabled={v4} surface={surface} onNavigate={navigateV4} approvalCount={approvalCount} onSearch={()=>window.dispatchEvent(new Event("dragonzpyder:command-open"))}>
    <aside lang={v4?locale:undefined} className={"sidebar"+(state.sidebarOpen?" open":"")} id="sidebar">
      <div className={v4?"sidebar-head v4-sidebar-heading":"sidebar-head"}>
        {v4?<><h2 className="v4-chats-title">{t("Chats")}</h2><button className="new-chat v4-new-chat" id="new-chat" type="button" onClick={()=>state.newChat?.()}><UiIcon name="edit" size={16}/> {t("New chat")}</button></>:<a className="brand" href="/" aria-label="DragonZpyder home"><img src="/brand-icon.png" alt=""/><span>DragonZpyder</span></a>}
        <button className="icon-btn mobile-only" id="close-sidebar" onClick={()=>patchWorkspace({sidebarOpen:false})} aria-label="Close sidebar"><UiIcon name="close"/></button>
      </div>
      {!v4&&<button className="new-chat" id="new-chat" onClick={()=>state.newChat?.()}><UiIcon name="edit"/> New chat</button>}
      <div className="sidebar-search-wrap"><UiIcon name="search"/><input type="search" id="conversation-search" value={state.conversationQuery||""} onChange={e=>patchWorkspace({conversationQuery:e.target.value})} placeholder={v4?t("Search conversations…"):"Search chats"} aria-label={t("Find conversations")} autoComplete="off"/></div>
      {!v4&&<div className="sidebar-navigation" aria-label="Navigation">
        <button type="button" className="nav-link dz-center-nav-link" onClick={() => window.dispatchEvent(new CustomEvent("dragonzpyder:center-open", { detail: { page: "connections" } }))}><span className="nav-glyph"><UiIcon name="plug"/></span> Connections &amp; tools</button>
        <button type="button" className="nav-link dz-center-nav-link" onClick={() => window.dispatchEvent(new CustomEvent("dragonzpyder:center-open", { detail: { page: "tasks" } }))}><span className="nav-glyph"><UiIcon name="tasks"/></span> Tasks &amp; goals</button>
        <button type="button" className="nav-link dz-center-nav-link" onClick={()=>window.dispatchEvent(new CustomEvent("dragonzpyder:center-open",{detail:{page:"library"}}))}><span className="nav-glyph"><UiIcon name="file"/></span> Library</button>
        <PersonalMemoryPanel />
      </div>}
      {v4&&state.firstParty&&state.session&&surface==="chat"&&<V4SidebarProjects key={state.profile?.id||"authenticated"} state={state} onManage={()=>navigateV4("projects")}/> }
      {v4&&state.firstParty&&state.session&&surface==="chat"&&<NamedWorkspaceLibrary state={state} desk={desk}/>}
      <div className="sidebar-label">{v4?"Recent conversations":"Chats"}</div>
      {state.runningRequests.filter(run=>!v4||!run.conversationId||!state.conversations.some(c=>!c.archived&&c.id===run.conversationId)).map(run=><button key={run.id} type="button" className="dz-running-chat-link" data-finished={run.finished} aria-label={(run.finished?"Previous request":"Running conversation")+(state.runningRequests.length>1?": "+run.title:"")} onClick={()=>state.returnToRunning?.(run.id)}><span aria-hidden="true" className="dz-running-chat-dot"/><span><strong>{run.finished?"Previous request":"Running"}</strong><small>{run.title}</small></span></button>)}
      {state.recoveredRequests.map(item=><button key={item.id} type="button" className="dz-running-chat-link" onClick={()=>state.openRecoveredRequest?.(item.id)}><span aria-hidden="true" className="dz-recovery-dot"/>{item.title}</button>)}
      <ConversationList v4={v4}/>
      <div className="sidebar-spacer"></div>
      <WorkspaceHub />
      <button className="side-action dz-mobile-commands" type="button" onClick={() => { document.getElementById("close-sidebar")?.click(); window.dispatchEvent(new Event("dragonzpyder:command-open")); }}><span className="dz-footer-icon"><UiIcon name="search"/></span><span>Commands</span></button>
      <button className="side-action" id="approvals-button" onClick={()=>state.openApprovals?.()}><span className="dz-footer-icon"><UiIcon name="shield"/></span><span>Approvals</span><span className="badge-count" id="approval-count" hidden={!state.approvals.length}>{state.approvals.length}</span></button>
      <a className="side-action" href="/account"><span className="dz-footer-icon"><UiIcon name="user"/></span><span>Settings</span></a>
    </aside>
    <WorkspaceDesk locale={appearance.receipt?.preferences?.locale||"en"} desk={desk} enabled={v4&&surface==="chat"} activity={<ConversationExecutionPanel/>} renderFiles={files=><ArtifactLinks files={files}/>}><section className="workspace" aria-hidden={v4&&surface!=="chat"?true:undefined} inert={v4&&surface!=="chat"?true:undefined}>
      <header className="workspace-head">
        <button className="icon-btn mobile-only" id="open-sidebar" onClick={()=>patchWorkspace({sidebarOpen:true})} aria-label="Open sidebar"><UiIcon name="menu"/></button>
        <SidebarToggle />
        <div className="workspace-heading"><div className="workspace-breadcrumb">{v4&&state.firstParty&&state.session&&!state.archiveSelected&&state.conversationId&&typeof state.renameCurrentConversation==="function"?<ConversationTitleEditor key={state.conversationId} id={state.conversationId} title={chatTitle} rename={state.renameCurrentConversation}/>:<strong title={v4?chatTitle:"Personal"}>{v4?chatTitle:"Personal"}</strong>}</div><div className="runtime-status"><span id="status-dot" data-state={state.runtime.mode||undefined} className={"status-dot "+(state.runtime.mode||"")}></span><span id="status-text" lang={locale} role="status" title={t(state.runtime.text)}>{t(state.runtime.text)}</span></div></div>
        <div className="head-actions">
          {v4&&surface==="chat"&&state.firstParty&&state.session&&!state.archiveSelected&&state.conversations.some(c=>c.id===state.conversationId&&!c.archived)&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(state.conversationId||"")&&<CopyChatLink key={state.conversationId} origin={{session:state.session,conversationId:state.conversationId,selectionVersion:state.selectionVersion}}/>}
          {v4&&!desk.layout&&<button type="button" className="v4-panel-toggle" aria-expanded={contextOpen} aria-controls="v4-context" aria-label="Toggle assistant panel" onClick={()=>setContextOpen(x=>!x)}><UiIcon name="panel"/></button>}
          <div ref={headMoreRef} className={v4&&compactHead?"dz-head-overflow compact":"dz-head-overflow"}>
            {v4&&compactHead&&<button ref={headMoreToggle} type="button" className="dz-head-more" aria-label={t("More chat actions")} title={t("More chat actions")} aria-expanded={headMoreOpen} aria-controls="dz-head-extra" onClick={()=>setHeadMoreOpen(x=>!x)}><UiIcon name="menu" size={18}/></button>}
            <div className="dz-head-extra" id="dz-head-extra" hidden={v4&&compactHead&&!headMoreOpen} onClick={e=>{if(v4&&compactHead){const action=e.target.closest("button");if(action){setHeadMoreOpen(false);if(action.matches(".theme-toggle,.dz-desk-open[aria-pressed]"))requestAnimationFrame(()=>headMoreToggle.current?.focus());}}}}>
              {v4&&surface==="chat"&&desk.session&&<button type="button" className="dz-desk-open" aria-label="Preview research desk" title="Preview research desk" onClick={()=>previewDesk(DEFAULT_DESK)}><UiIcon name="panel" size={18}/></button>}{v4&&surface==="chat"&&desk.session&&!desk.layout&&<button type="button" className="dz-desk-open" disabled={desk.accountPreset!=="auto"} aria-pressed={!desk.autoAllowed} onClick={desk.toggleAutomatic} title={desk.autoAllowed?"Disable automatic layouts":"Enable automatic layouts"}>{desk.autoAllowed?"Auto":"Manual"}</button>}<button type="button" className="dz-command-trigger" id="dz-command-trigger" title="Search commands · Ctrl/⌘ K" aria-label="Open command palette" onClick={() => window.dispatchEvent(new Event("dragonzpyder:command-open"))}><UiIcon name="search"/></button><button className="theme-toggle" id="workspace-theme-toggle" type="button" onClick={toggleTheme} aria-pressed={theme==="dark"} aria-label={theme==="light"?"Switch to dark appearance":"Switch to light appearance"} title="Toggle appearance"><span id="workspace-theme-icon" aria-hidden="true"><UiIcon name="moon" className="dz-theme-moon"/><UiIcon name="sun" className="dz-theme-sun"/></span></button> <button className="ghost-btn" id="approvals-top" onClick={()=>state.openApprovals?.()}>Approvals</button>
            </div>
          </div>
          <button type="button" className="dz-mobile-new" aria-label="New conversation" onClick={() => document.getElementById("new-chat")?.click()}><UiIcon name="edit"/></button><button className="profile-btn" id="profile-button" onClick={()=>patchWorkspace({profileMenuOpen:!state.profileMenuOpen})} aria-label="Account menu" aria-expanded={Boolean(state.profileMenuOpen)}><span id="profile-initial" aria-hidden="true" hidden={avatar}>{state.session?initials:<UiIcon name="user"/>}</span><img id="profile-avatar" alt="" src={avatar?"/dz/identity/v1/avatar":undefined} hidden={!avatar} onError={()=>setAvatarFailed(true)} referrerPolicy="no-referrer"/></button>
        </div>
      </header>
      <main className="chat-main" id="chat-main">
        <section className="empty-state" id="empty-state" hidden={state.welcomeVisible===false} style={state.welcomeVisible===false?{display:"none"}:undefined}>
          {v4?(state.firstParty&&state.historyState==="loading"&&state.selectionVersion===0?<div className="v4-welcome-content"><p role="status">Opening conversations…</p></div>:<LuminousWelcome locale={appearance.receipt?.preferences?.locale||"en"} disabled={unavailable||busy} capabilities={state.firstParty?state.nativeCapabilities:{}} onPrompt={prompt=>state.prompt?.(prompt)}/>):<>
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
        <NativeTranscript v4={v4} active={surface==="chat"} onNavigate={navigateV4} appearance={appearance} onLayoutPreview={previewDesk}/><section className="messages" id="mesh-messages" aria-live="polite" hidden></section>
      </main>
      <button type="button" id="dz-jump-latest" className="dz-jump-latest" aria-label="Jump to latest message" onClick={()=>state.jumpLatest?.()} hidden={!state.showJumpLatest}><span aria-hidden="true">↓</span> Latest messages</button>
      <footer className="composer-wrap">
        {state.activeRunCount>0&&!state.sending&&<p className="dz-background-run-note" role="status">{state.activeRunCount} other {state.activeRunCount===1?"conversation is":"conversations are"} running. {state.runLimitReached?"Concurrent request limit reached.":"You can start an independent request here."}</p>}{state.recoveryLocked&&<p className="dz-background-run-note" role="status">A previous request is unresolved. You can continue chatting; do not repeat that action until its outcome is known.</p>}
        {state.workflowSync?.state==="stale"&&state.workflowSync.conversationId===state.conversationId&&state.workflowSync.selectionVersion===state.selectionVersion&&!state.archiveSelected&&<p className="dz-background-run-note" role="status">Background updates unavailable. Existing results may be stale. <button type="button" disabled={busy} onClick={()=>state.retryWorkflowSync?.()}>Retry background updates</button></p>}
        {state.selectedMcpConnections.length>0&&state.mcpCatalog?.status==="stale"&&<p className="dz-background-run-note" role="status">Selected app status is not current. Your selections are preserved and the server will recheck authorization. <button type="button" onClick={()=>openCenter("connections")}>Review apps</button></p>}
        <div id="dz-runtime-notice" role="status" className="dz-runtime-notice" lang={locale} hidden={state.session?.nativeChatEnabled!==false}>{t("You're signed in, but chat is unavailable. You can edit your draft, but sending is disabled.")}</div>
        {state.runtime.text==="You're offline"&&<p className="dz-background-run-note" role="status" lang={locale}>{t("You're offline. Your draft stays here until you reconnect.")}</p>}
        <span id="dictation-feedback" className="dictation-feedback" role="status" aria-live="polite" hidden></span>
        <form className="composer unified-composer" id="composer" aria-label={t("Chat message composer")} lang={locale} onSubmit={e=>{e.preventDefault();state.submitDraft?.();}}>
          <NativeAttachmentChips/><div id="mesh-attachments" className="mesh-attachments" hidden></div>
          <details id="native-harness-tests" hidden><summary>Engineering tests</summary><a href="/tests">Open test suite</a><p id="native-harness-result" role="status">{state.requestStatus||""}</p></details>
          {workflowRequest&&<WorkflowRequestCard key={state.selectionVersion} raw={state.draft} prepared={workflowRequest} composer disabled={busy}/>}
          <textarea hidden={Boolean(workflowRequest)} dir="auto" id="message-input" rows="2" maxLength="12000" value={state.draft} onChange={e=>setWorkspaceDraft(e.target.value)} onKeyDown={e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();state.submitDraft?.();}}} disabled={state.archiveSelected||busy||Boolean(workflowRequest)} placeholder={t(state.archiveSelected?"Archived history · start a new chat to continue":"Message DragonZpyder…")} aria-label={t("Message DragonZpyder")}></textarea>
          <div className="composer-toolbar">
            <div className="composer-left">
              <QuickAddMenu camera={<CameraAttachment />} navigateCenter={openCenter}/>
              {state.firstParty&&state.session&&!state.archiveSelected&&<ChatAppScope disabled={busy}/>}
              <details id="dz-tools-menu" className="dz-tools-menu" hidden={!state.firstParty||!state.session||state.archiveSelected||!toolOptions.length}><summary><UiIcon name="tools" size={18}/><span id="dz-tools-label">Tools{toolCount?" · "+toolCount:""}</span></summary><div className="dz-tools-popover"><strong>Tools for this message</strong>{toolOptions.map(([key,cap,label])=><label key={key} className="mesh-switch native-consent"><input id={"native-"+key+"-consent"} type="checkbox" checked={state.consent[key]&&state.nativeCapabilities[cap]===true} disabled={busy} onChange={e=>setWorkspaceConsent(key,e.target.checked)}/> {label}</label>)}</div></details>
              {state.firstParty&&state.session&&!state.archiveSelected&&state.nativeCapabilities.adaptive_model_selection_enabled===true&&<select className="mesh-select" aria-label="Execution strategy for this message" title="Uses only independently reviewed eligible models; otherwise the default is retained." disabled={busy} value={state.consent.strategy||"default"} onChange={e=>setExecutionStrategy(e.target.value)}><option value="default">Default strategy</option><option value="personalized">Personalized</option><option value="adaptive">Adaptive to task</option><option value="economy">Cost efficiency</option><option value="speed">Speed</option><option value="quality">Quality first</option></select>}
              {v4&&state.firstParty&&state.session&&<button type="button" className="v4-composer-tasks" aria-label={t("Open scheduled tasks")} title={t("Open scheduled tasks")} onClick={()=>openCenter("tasks")}><UiIcon name="tasks" size={18}/><span>{t("Tasks")}</span></button>}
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
              <button className="dictation-button" id="dictation-toggle" type="button" disabled={Boolean(workflowRequest)} title="Dictate into message" aria-label={t("Start dictation")} aria-pressed="false">
                <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="9" y="2" width="6" height="12" rx="3"></rect><path d="M5 10a7 7 0 0 0 14 0M12 17v5m-4 0h8"></path></svg>
              </button>
              <button className="companion-launch composer-voice" id="companion-open" type="button" hidden={!voiceAvailable} disabled={!voiceAvailable||busy||state.activeRunCount>0} aria-haspopup="dialog" aria-controls="companion-panel" aria-expanded="false" aria-label="Start live AI voice conversation" title="Start a realtime two-way voice conversation"><span className="live-voice-bars" aria-hidden="true"><i></i><i></i><i></i></span><span>{t("Live voice")}</span></button>
              <button className="send-button" id="dz-stop-request" type="button" aria-label="Stop running request" title="Stop running request" onClick={()=>state.stopRequest?.()} hidden={!ledger||!state.sending} disabled={!ledger||!state.sending}><svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor"/></svg></button><button className="send-button" id="send-button" type="submit" aria-label={t("Send message")} hidden={state.archiveSelected||!pending||(state.sending&&ledger)} disabled={state.archiveSelected||busy||unavailable||!canSubmit||state.runtime.text==="You're offline"}><UiIcon name="send"/></button>
            </div>
          </div>
        </form>
        <div id="mesh-status" className="mesh-status" role="status" aria-live="polite" hidden></div>
        <div className="composer-note" id="composer-note">DragonZpyder can make mistakes. Important actions need your review. Use Ctrl/⌘+Shift+C for the camera.</div>
      </footer>
    </section></WorkspaceDesk>
    {v4&&surface!=="chat"&&<section ref={secondaryRef} className="v4-secondary-page" role="region" aria-label="Product workspace" tabIndex={-1}>
      {surface==="computer"?<V4ComputerSurface state={state} onClose={showChat} openFiles={()=>openCenter("library")}/>:surface==="approvals"?<ApprovalDrawer embedded onClose={showChat}/>:state.firstParty&&state.session&&surface==="memory"?<PersonalMemoryPanel key={String(state.session)+":"+(state.profile?.id||"memory")} embedded onClose={showChat}/>:state.firstParty&&state.session&&surface==="customize"?<section className="v4-product-body"><header className="v4-page-heading"><div><h2>Customize</h2><p>Make DragonZpyder your own. Changes are saved to your account.</p></div><button type="button" onClick={showChat}>Back to chat</button></header><AppearanceEditor ownerId={state.session.accountId||"authenticated"} account={appearance}/></section>:state.firstParty&&state.session&&surface==="projects"?<V4Projects state={state} onClose={showChat}/>:state.firstParty&&state.session?<NativeMcpCenter key={surface+":"+providerFocus} embedded page={surface} initialProvider={providerFocus} onClose={showChat}/>:<div className="v4-page-heading"><h2>Sign in to use this workspace</h2><button type="button" onClick={showChat}>Return to chat</button></div>}
    </section>}
    {v4&&surface==="chat"&&!desk.layout&&contextOpen&&<LuminousContextPanel locale={appearance.receipt?.preferences?.locale||"en"} runtime={state.runtime.text} computerAvailable={Boolean(state.firstParty&&state.session&&state.nativeCapabilities.computer_enabled===true)} authenticated={Boolean(state.firstParty&&state.session)} chatTitle={chatTitle} draftFiles={state.agentFiles.length} activeRuns={state.activeRunCount} approvalCount={approvalCount} execution={<ConversationExecutionPanel/>} onNavigate={navigateV4} onClose={()=>{setContextOpen(false);requestAnimationFrame(()=>document.querySelector(".v4-panel-toggle")?.focus());}} onFocusChat={()=>{setContextOpen(false);document.getElementById("message-input")?.focus();}}/>}
  </LuminousShell>
  <CommandPalette />
  <WorkspaceCenter />
  <ModeSwitchConfirm />
  <section ref={voiceDialogRef} className={"companion-panel dz-voice-orb-panel"+(voiceCompact?" dz-voice-compact":"")} id="companion-panel" role={voiceCompact?"region":"dialog"} aria-modal={voiceCompact?undefined:true} aria-label="Live companion" hidden>
    <VoiceOrb compact={voiceCompact} />
  </section>
  <div className="modal-backdrop" id="auth-modal" hidden={!state.authError}><section className="modal auth-card dz-session-error" role="dialog" aria-modal="true" aria-labelledby="auth-title"><img className="dz-session-mark" src="/brand-icon.png" alt="DragonZpyder"/><h2 id="auth-title">Unable to connect</h2><p className="form-error" id="login-error" role="alert" hidden={!state.authError}>{state.authError}</p><button type="button" id="retry-session" className="primary-btn" onClick={()=>window.location.reload()}>Try again</button><a id="dragonzpyder-central-signin-modal" href="/login">Go to sign in</a></section></div>
  <ApprovalDrawer/>
  <div className="menu" id="profile-menu" hidden={!state.profileMenuOpen}><div className="menu-title" id="session-label">{state.profile?.displayName||"Personal session"}</div><button type="button" onClick={() => document.getElementById("workspace-theme-toggle")?.click()}>Appearance</button><a className="menu-account-link" href="/account">Settings</a><button id="logout-button" onClick={()=>state.logout?.()}>Sign out</button></div>
  <div className="toast" id="toast" role="status" hidden={!state.toast} lang={locale}>{t(state.toast)}</div>
  
    </>
  );
}


// React owns the execution card. The existing authorized request adapter
// supplies immutable public events; it never mutates the card DOM.
const fileSize=n=>!Number.isSafeInteger(n)||n<0?"Size unavailable":n<1024?n+" B":n<1048576?(n/1024).toFixed(1)+" KB":(n/1048576).toFixed(1)+" MB";
function receiptToolNames(receipt){
  return Array.isArray(receipt?.tool_names)?receipt.tool_names.filter(x=>typeof x==="string"&&/^[A-Za-z_][A-Za-z0-9_-]{0,79}$/.test(x)).slice(0,40):[];
}
function receiptFailureCount(receipt){
  return Number.isInteger(receipt?.failed_tool_count)&&receipt.failed_tool_count>=0&&receipt.failed_tool_count<=100?receipt.failed_tool_count:0;
}
function receiptPendingApprovalCount(receipt){
  return Number.isInteger(receipt?.pending_approval_tool_count)&&receipt.pending_approval_tool_count>=0&&receipt.pending_approval_tool_count<=100?receipt.pending_approval_tool_count:0;
}
function ReceiptEvidence({receipt,inline=false}){
  if(!receipt)return null;
  const names=receiptToolNames(receipt),failures=receiptFailureCount(receipt),approvals=receiptPendingApprovalCount(receipt);
  const checks=Array.isArray(receipt.objective_checks)?receipt.objective_checks.slice(0,60).filter(c=>c&&["artifact","structure","method"].includes(c.kind)&&typeof c.label==="string"&&c.label.length<=180&&["verified","observed","unconfirmed"].includes(c.status)):[];
  const body=<>{checks.length>0&&<section aria-label="Objective evidence"><strong>Checked requirements</strong><ul>{checks.map((c,i)=><li key={i}><span>{c.label}</span> · <strong>{{verified:"Readback verified",observed:"Tool execution observed",unconfirmed:"Not confirmed"}[c.status]}</strong></li>)}</ul><p>Only the listed requirements were checked; this does not establish the entire objective.</p></section>}{!!names.length&&<ul>{names.map((name,i)=><li key={i}>{name}</li>)}</ul>}{failures>0&&<p>{failures} reported failed tool {failures===1?"call":"calls"}.</p>}{approvals>0&&<p role="status">{approvals} {approvals===1?"step needs":"steps need"} your approval. Review before proceeding.</p>}{!names.length&&failures===0&&approvals===0&&<p>No successful or failed tool names were recorded in this receipt.</p>}<p>Backend-reported tool activity only. The overall objective has not been independently verified.</p></>;
  return inline?body:<details className="dz-execution-evidence"><summary>{failures||approvals?"Tool execution"+(failures?" · "+failures+" failed":"")+(approvals?" · "+approvals+" waiting for approval":""):"Tool execution · View receipts"}</summary>{body}</details>;
}
function ExecutionCard({store,compact=false,collapseCompleted=false,receipt,showFiles=true}){
  const snapshot=React.useSyncExternalStore(store.subscribe,store.snapshot);
  const [now,setNow]=React.useState(()=>performance.now());
  React.useEffect(()=>{if(snapshot.finished)return;const timer=setInterval(()=>setNow(performance.now()),1000);return()=>clearInterval(timer);},[snapshot.finished]);
  const elapsed=snapshot.recorded?(Number.isFinite(snapshot.elapsedMs)?Math.floor(snapshot.elapsedMs/1000):null):Math.max(0,Math.floor(((snapshot.endedAt??now)-snapshot.started)/1000));
  const routine=collapseCompleted&&snapshot.finished&&snapshot.phase==="Execution returned"&&!snapshot.files.length&&!snapshot.plan.length&&snapshot.steps.every(step=>step.status==="returned"&&(!step.outcome||["returned","provider_response"].includes(step.outcome)))&&!receiptFailureCount(receipt)&&!receiptPendingApprovalCount(receipt)&&receipt?.status!=="incomplete";
  const {groups,visible,hidden,attention,running}=summarizeExecutionSteps(snapshot.steps);
  const reviewRequired=snapshot.finished&&(attention>0||receiptFailureCount(receipt)>0||receiptPendingApprovalCount(receipt)>0||receipt?.status==="incomplete");
  const activityRow=item=>{const presentation=executionStepPresentation(item);return <li key={item.id} data-status={item.status} data-outcome={item.outcome||undefined}><span className="dz-activity-label"><UiIcon name={presentation.icon} size={16}/><span>{presentation.label}{item.count>1?" × "+item.count:""}</span></span><small>{executionStepStatus(item)}{Number.isFinite(item.elapsed_ms)?" · "+(item.elapsed_ms/1000).toFixed(1)+"s"+(item.count>1?" summed tool time":""):""}</small></li>;};
  const card=<section className={"dz-live-execution"+(compact?" v4-context-execution":"")} aria-label={compact?"Selected response execution":"Execution progress"}>
    <strong>{snapshot.finished?"Recorded execution":"Execution in progress"}</strong><p className="dz-execution-status" role="status">{snapshot.phase}{elapsed===null?" · Recorded duration unavailable":" · "+Math.floor(elapsed/60)+"m "+String(elapsed%60).padStart(2,"0")+"s "+(snapshot.recorded?"recorded execution":"elapsed")}</p>{snapshot.truncated&&<p className="v4-generated-caption">Earlier execution events were not retained.</p>}
    {snapshot.model&&(routine?<small>Reported routing tier: {snapshot.model}</small>:<details className="v4-generated-details"><summary>Model routing details</summary><small>Reported routing tier: {snapshot.model}</small></details>)}
    {!!snapshot.plan.length&&<div className="dz-execution-plan"><strong>Agent task plan (reported, not independently verified)</strong>{reviewRequired&&<p role="status">Some steps still need approval or verification. Review before treating the plan as complete.</p>}{snapshot.plan.map((item,index)=><div className="dz-execution-row" data-status={reviewRequired&&item.status==="completed"?"unconfirmed":item.status} key={index}><span>{item.title}</span><small>{item.status==="completed"?(reviewRequired?"Completion unconfirmed":"Reported complete"):item.status==="pending"?(snapshot.finished?"Not completed":"Pending"):(snapshot.finished?"Stopped before confirmation":"In progress")}</small></div>)}</div>}
    {!!snapshot.steps.length&&<><p className="dz-activity-summary" role="status">{snapshot.steps.length} recorded {snapshot.steps.length===1?"call":"calls"}{running>0?" · "+running+" running":""}{attention>0?" · "+attention+" need attention":""}</p><ol className="dz-execution-tools dz-activity-preview" aria-label="Recorded tool activity">{visible.map(activityRow)}</ol>{hidden>0&&<details className="v4-generated-details"><summary>All activity · {groups.length} operations</summary><ol className="dz-execution-tools" aria-label="All recorded operations">{groups.map(activityRow)}</ol></details>}</>}
    {!!snapshot.steps.length&&<details className="v4-generated-details"><summary>Technical tool names</summary><ol>{snapshot.steps.map(step=><li key={step.id}><span>{step.name}</span><small> · {executionStepStatus(step)}{Number.isFinite(step.elapsed_ms)?" · "+(step.elapsed_ms/1000).toFixed(1)+"s":""}</small></li>)}</ol></details>}
    {showFiles&&snapshot.files.map(({info,verified})=>compact?<p key={info.id}><a href={"/dz/v2/personal/files/"+encodeURIComponent(info.id)} download={info.filename}>{info.filename}</a><small> · {verified?"Integrity verified":"Integrity unconfirmed"}</small></p>:<ArtifactCard key={info.id} info={info} verified={verified}/>)}
  </section>;
  // Routine completed activity is evidence, not generated answer content.
  // Retain live, incomplete, failed, planned and artifact-bearing execution
  // in the full presentation; never hide an uncertain outcome.
  if(routine){
    if(!snapshot.steps.length&&!receipt)return null;
    return <details className="dz-execution-evidence"><summary>Tool execution · View receipts</summary>{card}<ReceiptEvidence receipt={receipt} inline/></details>;
  }
  return <>{card}<ReceiptEvidence receipt={receipt}/></>;
}
// Display only evidence already associated with the selected transcript.
function ConversationExecutionPanel(){
  const data=React.useSyncExternalStore(subscribeTranscript,getTranscriptSnapshot,getInitialTranscriptSnapshot);
  const s=useWorkspaceState();
  if(!s.firstParty||!s.session||s.archiveSelected||data.mesh||data.archived||!data.visible)return <p>Execution records are not available for this view.</p>;
  const row=[...data.rows].reverse().find(r=>r.role==="assistant"&&(r.progress||r.receipts));
  const receipt=row?.receipts;
  const names=receiptToolNames(receipt);
  const failures=Number.isInteger(receipt?.failed_tool_count)&&receipt.failed_tool_count>=0&&receipt.failed_tool_count<=100?receipt.failed_tool_count:null;
  return <section className="v4-context-section" aria-label="Current conversation execution">
    <h3>Latest recorded execution</h3>
    {!row?<p>No execution receipt is associated with this conversation yet.</p>:row.progress?<ExecutionCard store={row.progress.store} receipt={receipt} compact/>:<>
      <p>Stored response receipt · not a live execution probe.</p>
      {failures!==null&&<p>{failures} reported failed tool calls.</p>}{receiptPendingApprovalCount(receipt)>0&&<p>{receiptPendingApprovalCount(receipt)} steps waiting for your approval.</p>}
      {!!names.length&&<ul>{names.map((name,i)=><li key={i}>{name}</li>)}</ul>}
      <p>The overall objective is not independently verified by this receipt.</p>
    </>}
    {!!data.files.length&&<><h3>Conversation files</h3><ul className="v4-context-file-list">{data.files.filter(validArtifact).map(f=><li key={f.id}><a href={"/dz/v2/personal/files/"+encodeURIComponent(f.id)} download={f.filename}>{f.filename}</a></li>)}</ul></>}
  </section>;
}

function CopyChatLink({origin}){
 const [notice,setNotice]=React.useState(""),timer=React.useRef(null);
 React.useEffect(()=>()=>clearTimeout(timer.current),[]);
 const current=()=>workspaceState.firstParty&&workspaceState.session===origin.session&&workspaceState.conversationId===origin.conversationId&&workspaceState.selectionVersion===origin.selectionVersion&&!workspaceState.archiveSelected&&workspaceState.conversations.some(c=>c.id===origin.conversationId&&!c.archived);
 async function copy(){
  if(!current())return;
  const link=new URL("/app",window.location.origin);link.searchParams.set("conversation",origin.conversationId);
  try{await navigator.clipboard.writeText(link.href);if(current())setNotice("Chat link copied");}
  catch{if(current())setNotice("Could not copy chat link");}
  clearTimeout(timer.current);timer.current=setTimeout(()=>setNotice(""),2500);
 }
 return <button type="button" className="dz-copy-chat-link" title="Copy chat link (requires your account)" aria-label="Copy chat link" onClick={()=>void copy()}><UiIcon name="copy" size={17}/><span>{notice||"Copy chat link"}</span><span role="status" className="dz-copy-chat-status">{notice}</span></button>;
}
function ConversationTitleEditor({id,title,rename}){
  const [editing,setEditing]=React.useState(false),[draft,setDraft]=React.useState(title),[busy,setBusy]=React.useState(false),[error,setError]=React.useState("");
  const saving=React.useRef(false);
  async function save(e){
    e.preventDefault();
    if(saving.current||!draft.trim())return;
    saving.current=true;setBusy(true);setError("");
    try{await rename(id,draft.trim());setEditing(false);}
    catch(e){setError(e.message||"Rename not confirmed.");}
    finally{saving.current=false;setBusy(false);}
  }
  return editing?<form className="dz-chat-title-editor" onSubmit={save}><input autoFocus aria-label="Conversation title" maxLength={80} required value={draft} disabled={busy} onChange={e=>setDraft(e.target.value)}/><button disabled={busy||!draft.trim()}>Save</button><button type="button" disabled={busy} onClick={()=>setEditing(false)}>Cancel</button>{error&&<small role="alert">{error}</small>}</form>:<span className="dz-chat-title-editor"><strong title={title}>{title}</strong><button type="button" aria-label="Rename conversation" title="Rename conversation" onClick={()=>{setDraft(title);setError("");setEditing(true);}}><UiIcon name="edit" size={15}/></button></span>;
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
  const requestState=item=>{if(item.archived)return undefined;const run=state.runningRequests.find(r=>r.conversationId===item.id);return run?(run.finished?"finished":"running"):undefined;};
  const empty=!data.items.length?({unavailable:"Conversation history is unavailable while the runtime is offline.",error:"Could not load conversations. Try refreshing.",loading:"Loading conversations…"}[data.status]||"No conversations yet"):!filtered.length?"No matching conversations":"";
  return <nav className="conversation-list" id="conversation-list" aria-label="Recent conversations">
    {empty&&<p className="conversation-empty" role="status">{empty}</p>}
    {filtered.map((item,i)=><React.Fragment key={(item.archived?"archive:":"native:")+item.id}>
      {(i===0||group(filtered[i-1])!==group(item))&&<div className="dz-conversation-group">{group(item)}</div>}
      <button type="button" className={"conversation-button"+(item.id===data.selected&&Boolean(item.archived)===data.archived?" active":"")} aria-current={item.id===data.selected&&Boolean(item.archived)===data.archived?"page":undefined} data-request-state={v4?requestState(item):undefined} aria-description={v4&&requestState(item)?(requestState(item)==="running"?"Request running":"Request result ready"):undefined} title={(item.archived?"Archive · ":"")+(item.title||"Conversation")} onClick={()=>data.open?.(item.id,{archived:Boolean(item.archived)})}>{v4?<><UiIcon name="chat" size={16}/><span className="v4-history-title">{item.archived?"Archive · ":""}{item.title||"Conversation"}</span></>:<>{item.archived?"Archive · ":""}{item.title||"Conversation"}</>}{requestState(item)&&(v4||requestState(item)==="running")&&<span aria-hidden="true" className={"dz-running-chat-dot dz-conversation-running-dot"+(requestState(item)==="finished"?" dz-conversation-ready-dot":"")} title={requestState(item)==="running"?"Request running":"Result ready"}/> }</button>
    </React.Fragment>)}
  </nav>;
}


// Native transcript has a single React renderer; the transport updates rows by
// stable identity. Mesh has its own separate DOM surface during its migration.
function MarkdownBody({text,plain,streaming,error,files=[],sourceHashes,allowUI=false,onStage,origin,onNavigate,evidence}){
  const markdownNodes=React.useRef(new Map());
  const [links,setLinks]=React.useState([]);
  const presentation=React.useMemo(()=>allowUI&&(!plain||error)?extractGenerativeUI(text,{preview:Boolean(streaming),recovery:Boolean(error)}):{widgets:[],parts:[{kind:"markdown",text}]},[allowUI,plain,streaming,error,text]);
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
    const list=[...unique.values()];setLinks([]);
    if(sourceHashes&&typeof sourceHashes==="object"&&crypto.subtle){
      verifyRecordedLinks(list,sourceHashes).then(resolved=>{if(!cancelled)setLinks(resolved);}).catch(()=>{});
    }
    return()=>{cancelled=true;};
  },[presentation,plain,streaming,files,sourceHashes]);
  return <>
    {streaming&&presentation.widgets.length>0&&<p className="v4-generated-caption" role="status">Provisional visual preview · may change before the final response.</p>}
    {presentation.parts.map((part,i)=>part.kind==="markdown"?
      <div key={"markdown:"+i} ref={node=>{if(node)markdownNodes.current.set(i,node);else markdownNodes.current.delete(i);}} className={"message-content"+(error?" error":"")} style={plain||streaming?{whiteSpace:"pre-wrap"}:undefined}>{plain||streaming?part.text:null}</div>:
      part.kind==="pending"?<p key={"pending:"+i} className="v4-generated-caption" role="status">{part.text}</p>:
      <GenerativeUI key={(streaming?"preview:":"final:")+part.index+":"+JSON.stringify(part.data)} data={part.data} onStage={streaming?undefined:onStage} origin={streaming?undefined:origin} onNavigate={streaming?undefined:onNavigate} path={String(part.index)} evidence={streaming?undefined:evidence}/>)}
    {links.length>0&&!streaming&&!plain&&<details className="dz-response-links"><summary><UiIcon name="globe" size={16}/> Recorded sources <small>{links.length}</small></summary><p>Retrieval labels come from recorded search or page-read receipts. They do not independently verify claims.</p>{links.map(link=><a key={link.url} href={link.url} target="_blank" rel="noopener noreferrer nofollow"><span className="dz-source-mark" aria-hidden="true">{link.host.replace(/^www\./,"").slice(0,1).toUpperCase()}</span><span>{link.title}<small>{link.host} · {link.evidence==="direct_read"?"Page read":"Search result"}</small></span></a>)}</details>}
  </>;
}
function MessageCopy({text}){
  const [label,setLabel]=React.useState("Copy response"),timer=React.useRef(null);
  React.useEffect(()=>()=>clearTimeout(timer.current),[]);
  async function copy(){try{await navigator.clipboard.writeText(text);setLabel("Copied");}catch{setLabel("Copy unavailable");}clearTimeout(timer.current);timer.current=setTimeout(()=>setLabel("Copy response"),1800);}
  return <div className="dz-message-actions"><button type="button" className="dz-message-copy" aria-label="Copy assistant response" title={label} onClick={copy}><UiIcon name={label==="Copied"?"check":"copy"} size={16}/> {label}</button></div>;
}
function ArtifactCard({info,verified}){
  const state=useWorkspaceState();
  const [open,setOpen]=React.useState(false),[expanded,setExpanded]=React.useState(false),[editor,setEditor]=React.useState(false);
  const ext=info.filename.includes(".")?info.filename.split(".").pop().toLowerCase():"file";
  const url="/dz/v2/personal/files/"+encodeURIComponent(info.id);
  return <div className="dz-artifact-shell"><div className="dz-artifact-card"><span className="dz-artifact-kind" aria-hidden="true"><UiIcon name="file" size={22}/><small>{ext.slice(0,5).toUpperCase()}</small></span><div className="dz-artifact-details"><strong>{info.filename}</strong><small>{fileSize(info.size)}{info.delivery_state==="draft_or_unconfirmed"?" · Draft / requirements unconfirmed":info.delivery_state==="verified_revision"?" · Selected verified revision":""}{verified===undefined?"":verified?" · Readback checked":" · Readback unconfirmed"}</small></div>{supportsArtifactPreview(info)&&<button type="button" className="dz-artifact-download" aria-label={"Preview "+info.filename} aria-expanded={open} onClick={()=>setOpen(!open)}>{open?"Close preview":"Preview"}</button>}{state.firstParty&&state.session&&state.conversationId&&!state.archiveSelected&&supportsArtifactEditing(info)&&<button type="button" className="dz-artifact-download" onClick={()=>setEditor(true)} aria-label={"Open editor for "+info.filename}>Edit</button>}<a className="dz-artifact-download" href={url} download={info.filename} aria-label={"Download "+info.filename}>Download</a></div>{open&&<div className="dz-artifact-preview"><button type="button" className="dz-artifact-download" onClick={()=>setExpanded(true)}>Expand preview</button>{!expanded&&<ReadOnlyArtifactPreview file={info}/>}</div>}{expanded&&<ArtifactPreviewWorkspace file={info} onClose={()=>setExpanded(false)}/>} {editor&&<ArtifactEditorWorkspace file={info} onClose={()=>setEditor(false)}/>}</div>;
}
function ArtifactLinks({files}){
  return files.filter(validArtifact).slice(0,100).map(info=><ArtifactCard key={info.id} info={info} verified={info.integrity_verified}/>);
}
function RecoveryActions({check}){
  const [busy,setBusy]=React.useState(false),[note,setNote]=React.useState(""),[dismissed,setDismissed]=React.useState(false);
  if(dismissed)return null;
  return <div className="dz-message-actions"><button type="button" disabled={busy} onClick={async()=>{setBusy(true);try{setNote(await check());}catch{setNote("Status unavailable. Do not automatically resend.");}finally{setBusy(false);}}}>Check request status</button><button type="button" onClick={()=>setDismissed(true)}>Dismiss notice</button><small role="status">{note}</small></div>;
}
function resolveArtifactLinks(text,files){
  const normalized=text.replace(/\]\(\/v2\/personal\/files\/([0-9a-f-]{36})\)/gi,(match,id)=>files.some(f=>validArtifact(f)&&f.id===id)?"](/dz/v2/personal/files/"+encodeURIComponent(id)+")":match);
  return normalized.replace(/\]\((?:sandbox:)?\/mnt\/data\/([^\s)]+)\)/g,(match,encoded)=>{try{const name=decodeURIComponent(encoded);const matches=files.filter(f=>validArtifact(f)&&f.filename===name);return matches.length===1?"](/dz/v2/personal/files/"+encodeURIComponent(matches[0].id)+")":match;}catch{return match;}});
}
function InlineProjectDeletion({project,origin}){
 const state=useWorkspaceState();
 const [closed,setClosed]=React.useState(false),[receipt,setReceipt]=React.useState(null);
 const current=origin&&state.firstParty&&state.session===origin.session&&state.conversationId===origin.conversationId&&state.selectionVersion===origin.selectionVersion&&!state.archiveSelected;
 if(!current)return null;
 if(receipt)return <p role="status">Folder deleted. {receipt.preserved_conversation_count} conversations kept.</p>;
 if(closed)return <p role="status">Deletion review closed. Open Projects and refresh before another action.</p>;
 return <ProjectDeletionReview project={project} session={origin.session} origin={origin} onCancel={()=>setClosed(true)} onDeleted={value=>{
   if(workspaceState.session!==origin.session||workspaceState.conversationId!==origin.conversationId||workspaceState.selectionVersion!==origin.selectionVersion||value.id!==project.id)return;
   setReceipt(value);patchWorkspace({projectInventoryRevision:(workspaceState.projectInventoryRevision||0)+1});
 }}/>;
}
// Live review receipts never perform mutation until a separate current-user click.
function reviewCurrent(origin){
 return !!origin&&workspaceState.firstParty&&workspaceState.session===origin.session&&workspaceState.conversationId===origin.conversationId&&workspaceState.selectionVersion===origin.selectionVersion&&!workspaceState.archiveSelected&&!workspaceState.sending&&!workspaceState.recoveryLocked;
}
function InlineFileCleanup({review,origin}){
 const state=useWorkspaceState(), [selected,setSelected]=React.useState([]),[confirm,setConfirm]=React.useState(false),[busy,setBusy]=React.useState(false),[done,setDone]=React.useState(false),[note,setNote]=React.useState(""),[usage,setUsage]=React.useState(review.usage);
 const lock=React.useRef(false);
 const remove=async()=>{
  if(lock.current||!reviewCurrent(origin)||!confirm||!selected.length||done)return;
  lock.current=true;setBusy(true);let count=0;
  try{
   for(const f of review.files.filter(f=>selected.includes(f.id))){
    if(!reviewCurrent(origin))throw Error("Review context changed");
    const r=await requestJson("/dz/v2/personal/files/"+encodeURIComponent(f.id)+"?confirm=true&expected_sha256="+f.sha256,{method:"DELETE"});
    if(r?.deleted!==f.id||r.integrity_verified!==true)throw Error("Unconfirmed");
    count++;if(!reviewCurrent(origin))return;setUsage(r.usage||usage);
   }
   setNote(count+" selected files deleted and verified.");
  }catch{if(reviewCurrent(origin))setNote(count+" deletions verified. Remaining outcome unconfirmed; refresh Files before retrying.");}
  finally{setDone(true);setBusy(false);}
 };
 if(!origin||state.session!==origin.session||state.conversationId!==origin.conversationId||state.selectionVersion!==origin.selectionVersion)return null;
 return <section className="approval-inline" aria-label="Review Library cleanup"><b>Review Library cleanup</b>
  <p>{usage.files} of {usage.file_limit} files · {Math.round(usage.bytes/1024)} of {Math.round(usage.byte_limit/1024)} KiB used.</p>
  {!done&&<><p>Select only files you no longer need. Nothing is preselected.{review.more?" Showing the latest 20; open Files for more.":""}</p>
  {review.files.map(f=><label key={f.id} style={{display:"block"}}><input type="checkbox" disabled={busy||confirm} checked={selected.includes(f.id)} onChange={e=>setSelected(old=>e.target.checked?[...old,f.id]:old.filter(id=>id!==f.id))}/>{f.filename} · {Math.ceil(f.size/1024)} KiB</label>)}
  {confirm?<><p>Permanent deletion may break links or future workflow inputs. Delete these {selected.length} selected files?</p><button className="approve-btn" disabled={busy||!reviewCurrent(origin)} onClick={()=>void remove()}>Confirm selected file deletion</button><button disabled={busy} onClick={()=>setConfirm(false)}>Back</button></>:<button className="approve-btn" disabled={!selected.length||busy||!reviewCurrent(origin)} onClick={()=>setConfirm(true)}>Review selected files</button>}</>}
  {note&&<p role="status">{note}</p>}
 </section>;
}
function InlineConnectionLifecycle({review,origin}){
 const state=useWorkspaceState(),[alias,setAlias]=React.useState(""),[confirm,setConfirm]=React.useState(false),[busy,setBusy]=React.useState(false),[note,setNote]=React.useState(""),[done,setDone]=React.useState(false);
 const locked=React.useRef(false),account=review.accounts.find(a=>a.connection_id===alias);
 const disconnect=async()=>{
  if(locked.current||!reviewCurrent(origin)||!account||!confirm||done)return;
  locked.current=true;setBusy(true);
  try{const r=await requestJson("/dz/internal/mcp/connections/"+encodeURIComponent(alias)+"?confirm=true&expected_digest="+account.review_digest,{method:"DELETE"});
   if(r?.disconnected!==true)throw Error("Unconfirmed");
   if(reviewCurrent(origin))setNote("Local connection revoked and verified. Future app access may require authorization.");
  }catch{if(reviewCurrent(origin))setNote("Disconnection unconfirmed. Refresh Connected Apps before retrying.");}
  finally{setDone(true);setBusy(false);}
 };
 if(!origin||state.session!==origin.session||state.conversationId!==origin.conversationId||state.selectionVersion!==origin.selectionVersion)return null;
 if(review.action==="connect")return <McpConnectionInline request={{provider_id:review.provider,mode:"connect"}} origin={origin} additional/>;
 return <section className="approval-inline" aria-label="Review account disconnection"><b>Review connected account</b>
  {!review.accounts.length&&<p>No active connection for this app.</p>}
  {!done&&review.accounts.map(a=><div key={a.connection_id}><label><input type="radio" disabled={busy||confirm} checked={alias===a.connection_id} onChange={()=>setAlias(a.connection_id)}/>{a.label||"Connected account"} ({a.connection_id.slice(-6)})</label><ul>{a.scopes.map(scope=><li key={scope}>{scope}</li>)}</ul></div>)}
  {!done&&review.accounts.length>0&&(confirm?<><p>Disconnecting this exact account revokes local access for future chats and workflows. Existing provider data is not deleted.</p><button className="approve-btn" disabled={busy||!reviewCurrent(origin)} onClick={()=>void disconnect()}>Confirm disconnect</button><button disabled={busy} onClick={()=>setConfirm(false)}>Back</button></>:<button className="approve-btn" disabled={!account||!reviewCurrent(origin)} onClick={()=>setConfirm(true)}>Review disconnection</button>)}
  {note&&<p role="status">{note}</p>}
 </section>;
}
function TranscriptRow({row,files,inlineFiles=[],v4=false,onStage,origin,onNavigate,latestTask=false,continueApproval=false,appearance,onLayoutPreview,continueIncomplete}){
  const isUser=row.role==="user",pending=row.pending===true;
  const workflowRequest=v4&&isUser&&!row.plain?parseWorkflowRequest(row.content):null;
  const review=v4&&!isUser&&!pending&&!row.error&&origin&&validWorkflowReview(row.workflowDraft,row.widgetRequestId,origin.conversationId);
  return <article className={"message "+(isUser?"user":"assistant")+(pending?" dz-running":"")} data-history-match={row.historyNavigateMatch===true?"true":undefined} tabIndex={row.historyNavigateMatch===true?-1:undefined} style={row.historyNavigateMatch===true?{outline:"2px solid currentColor",outlineOffset:"4px",borderRadius:"8px"}:undefined}><div className="message-avatar" aria-hidden={v4?true:undefined}>{isUser?(v4?<UiIcon name="user" size={17}/>:"You"):<img className="dz-assistant-mark" src="/brand-icon.png" alt=""/>}</div><div className="message-body"><div className="message-role">{isUser?"You":"DragonZpyder"}{v4&&pending&&!row.progress&&<span className="v4-message-status">Working</span>}{v4&&row.workflowResultId&&<span className="v4-message-status">Background workflow</span>}</div>
    {row.progress&&pending&&<ExecutionCard store={row.progress.store}/> }
    {workflowRequest?<WorkflowRequestCard raw={row.content} prepared={workflowRequest}/>:review?<WorkflowReview row={row} origin={origin} latest={latestTask}/>:pending&&!row.content?<div className="message-content"><span className="thinking"><i/><i/><i/></span></div>:<MarkdownBody text={row.content} plain={isUser||row.plain||(row.error&&row.receipts?.presentation_status!=="independent_content_retained")} streaming={pending} error={row.error} files={Array.isArray(row.artifacts)&&row.artifacts.length?row.artifacts:files} sourceHashes={row.sourceHashes} allowUI={v4&&!isUser} onStage={!isUser&&!pending&&!row.error?onStage:undefined} origin={!isUser&&!pending&&!row.error&&origin?{...origin,requestId:row.widgetRequestId}:undefined} onNavigate={onNavigate} evidence={!isUser&&!row.error?{store:row.progress?.store,receipt:row.receipts,artifacts:row.artifacts,mcpAppResults:row.mcpAppResults,appearance,onLayoutPreview}:undefined}/>}
    {v4&&!isUser&&!pending&&!row.error&&<WorkspaceResultCards cards={row.workspaceCards} origin={origin?{...origin,requestId:row.widgetRequestId}:null}/>}
    {v4&&origin&&latestTask&&!pending&&!row.error&&row.fileCleanupReview&&<InlineFileCleanup review={row.fileCleanupReview} origin={origin}/>}
    {v4&&origin&&latestTask&&!pending&&!row.error&&row.connectionLifecycleReview&&<InlineConnectionLifecycle review={row.connectionLifecycleReview} origin={origin}/>}
    {v4&&origin&&latestTask&&!pending&&!row.error&&row.projectDeletionReview&&<InlineProjectDeletion project={row.projectDeletionReview} origin={origin}/>}
    {inlineFiles.length>0&&<section className="v4-message-artifacts" aria-label="Files from this response"><h3>Files from this response</h3><ArtifactLinks files={inlineFiles}/></section>}
    {!isUser&&!pending&&<MessageCopy text={row.content}/>}
    {!isUser&&!pending&&row.receipts?.presentation_status==="independent_content_retained"&&<div className="message-meta">Independent answer retained · {row.receipts.objective_status==="requirements_unconfirmed"?"Required outcome unconfirmed":"Objective not independently verified"}</div>}
    {row.recoveredResponse&&<div className="message-meta">Recovered response · original position unavailable</div>}
    {row.meta&&<div className="message-meta">{row.meta}</div>}
    {!pending&&row.progress?<ExecutionCard store={row.progress.store} collapseCompleted receipt={row.receipts} showFiles={!v4}/>:<ReceiptEvidence receipt={row.receipts}/>}
    {row.approval&&<div className="approval-inline"><b>Approval required</b><p>Review the exact action before allowing execution.</p><button type="button" className="approve-btn" onClick={row.approval}>Review approval</button></div>}
    {v4&&origin&&row.mcpActionState==="pending"&&row.mcpActionId&&<McpActionReview key={row.mcpActionId} inline origin={origin} targetActionId={row.mcpActionId} continueTask={continueApproval} resumeParent={row.mcpRequestId} resumeId={row.mcpResumeId}/>}
    {v4&&origin&&latestTask&&!pending&&row.mcpConnectionRequest&&<McpConnectionInline request={row.mcpConnectionRequest} origin={origin} parentRequestId={row.widgetRequestId}/>}
    {v4&&origin&&continueApproval&&row.mcpActionState==="completed"&&row.mcpRequestId&&row.mcpResumeId&&<button type="button" disabled={pending} onClick={()=>workspaceState.resumeConnection?.(row.mcpRequestId,row.mcpResumeId,origin)}>Continue original task</button>}
    {continueIncomplete&&!isUser&&!pending&&!row.error&&row.continuationAvailable===true&&<button type="button" className="ghost-btn" onClick={continueIncomplete}>{row.recoveryRequiresReconciliation?"Reconcile and continue":"Continue unfinished work"}</button>}
    {row.recovery&&<RecoveryActions check={row.recovery}/>}
  </div></article>;
}
function NativeTranscript({v4=false,active=true,onNavigate,appearance,onLayoutPreview}){
  const data=React.useSyncExternalStore(subscribeTranscript,getTranscriptSnapshot,getInitialTranscriptSnapshot);
  const state=useWorkspaceState();
  const origin=v4&&active&&data.visible&&!data.mesh&&!data.archived&&state.firstParty&&state.session&&state.conversationId&&!state.archiveSelected?{session:state.session,conversationId:state.conversationId,selectionVersion:state.selectionVersion}:undefined;
  const onStage=origin&&typeof state.stageWidgetReply==="function"?message=>state.stageWidgetReply(message,origin):undefined;
  // Deliverables stay attached to their response, separate from execution logs.
  // Only explicit response metadata or recorded artifact events are eligible.
  const inlineByRow=new Map(),seen=new Set();
  if(v4)for(const row of data.rows){
    if(row.role!=="assistant")continue;
    const byId=new Map();
    for(const f of (Array.isArray(row.artifacts)?row.artifacts:[]).filter(validArtifact).slice(0,100))byId.set(f.id,f);
    for(const {info,verified} of row.progress?.store.snapshot().files||[])if(validArtifact(info))byId.set(info.id,{...byId.get(info.id),...info,integrity_verified:verified===true||byId.get(info.id)?.integrity_verified===true});
    const files=[];
    for(const f of byId.values())if(!seen.has(f.id)){seen.add(f.id);files.push(f);}
    if(!row.pending&&files.length)inlineByRow.set(row.id,files);
  }
  const remaining=data.files.filter(f=>!seen.has(f.id));
  const latestTaskRow=data.rows.filter(x=>!x.workflowResultId&&!x.mcpActionId&&!x.recoveredResponse).at(-1);
  const latestUserRow=origin?data.rows.filter(x=>x.role==="user"&&!x.pending&&!x.error).at(-1):null;
  const latestContinuationRow=data.rows.filter(x=>!x.workflowResultId&&!x.mcpActionId).at(-1);
  const taskActions=data.rows.filter(x=>x.mcpActionId&&x.mcpRequestId&&x.mcpRequestId===latestTaskRow?.widgetRequestId);
  const pendingActions=taskActions.filter(x=>x.mcpActionState==="pending"),completedActions=taskActions.filter(x=>x.mcpActionState==="completed");
  const continuationAction=!taskActions.some(x=>["uncertain","executing"].includes(x.mcpActionState))?(pendingActions.length===1?pendingActions[0].id:pendingActions.length===0&&completedActions.length===1?completedActions[0].id:null):null;
  return <section className={"messages"+(data.visible&&!data.mesh?" active":"")} id="messages" aria-live="polite" hidden={data.mesh}>
    {data.archived&&<p className="message-meta">Read-only Operly archive. Start a new chat to use DragonZpyder.</p>}
    {data.rows.map(row=><TranscriptRow key={row.id} row={row} latestTask={row.id===latestTaskRow?.id} continueApproval={row.id===continuationAction} continueIncomplete={origin&&row.id===latestContinuationRow?.id&&!state.sending&&!state.meshBusy&&!state.runLimitReached&&typeof state.continueIncompleteRequest==="function"?()=>state.continueIncompleteRequest(row.id,origin):undefined} files={data.files} inlineFiles={inlineByRow.get(row.id)} v4={v4} onStage={onStage} origin={origin} onNavigate={origin?onNavigate:undefined} appearance={appearance} onLayoutPreview={onLayoutPreview}/>)}
    {origin&&latestUserRow&&possiblePreference(latestUserRow.content)&&<MemoryPreferenceSuggestion key={String(latestUserRow.id)+":"+origin.selectionVersion} origin={origin} content={latestUserRow.content}/>}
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
  if(s.firstParty){
    const native=<aside ref={ref} className={embedded?"v4-product-body v4-approvals-page":"drawer"} role={embedded?"region":"dialog"} aria-modal={embedded?undefined:true} aria-label="Pending approvals"><div className="drawer-head"><div><div className="eyebrow">Explicit authorization</div><h2>Approvals</h2></div><button type="button" aria-label="Close approvals" onClick={embedded?onClose:()=>patchWorkspace({approvalOpen:false})}>{embedded?"Back to chat":"×"}</button></div>{(embedded||s.approvalOpen)&&<McpActionReview inbox/>}</aside>;
    return embedded?native:<div className="drawer-backdrop" id="approvals-drawer" hidden={!s.approvalOpen} onClick={e=>{if(e.target===e.currentTarget)patchWorkspace({approvalOpen:false});}}>{native}</div>;
  }
  const content=<aside ref={ref} className={embedded?"v4-product-body v4-approvals-page":"drawer"} role={embedded?"region":"dialog"} aria-modal={embedded?undefined:true} aria-label="Pending approvals"><div className="drawer-head"><div><div className="eyebrow">Human boundary</div><h2 id={embedded?undefined:"approvals-title"}>Pending approvals</h2></div><button type="button" className="icon-btn" id={embedded?undefined:"close-approvals"} aria-label="Close approvals" onClick={embedded?onClose:()=>patchWorkspace({approvalOpen:false})}>{embedded?"Back to chat":"×"}</button></div><p className="modal-copy">Review the exact action and content before allowing DragonZpyder to execute it.</p>{embedded&&<><div className="v4-stat-grid"><article><small>Approval requests shown</small><strong>{s.approvals.length}</strong><span>Current account response</span></article><article><small>Decision boundary</small><strong className="v4-approval-stat-text">{s.firstParty?"Provider":"Personal"}</strong><span>{s.firstParty?"Provider approvals remain with their authorized provider.":"Review each exact action."}</span></article></div><div className="v4-section-heading"><h3 className="v4-section-title">Approval queue</h3><button type="button" disabled={Boolean(s.approvalBusy)} onClick={()=>void s.refreshApprovals?.()}>Refresh approvals</button></div></>}<div id={embedded?undefined:"approval-list"} className={embedded?"approval-list v4-product-grid":"approval-list"}>{!s.approvals.length?<div className="empty-approvals">{s.firstParty?"No approval requests are exposed by this Personal runtime. Provider-specific approvals remain with their authorized provider.":"No Personal actions are waiting for approval."}</div>:s.approvals.map(a=><article className="approval-card" key={a.id}><div className="approval-top">{embedded&&<span className="v4-approval-icon"><UiIcon name="shield"/></span>}<div className="approval-capability">{a.capability_id||"Personal action"}</div><div className="approval-state">{a.status||"pending"}</div></div>{embedded&&<button type="button" className="v4-approval-review" aria-expanded={expanded===a.id} onClick={()=>setExpanded(old=>old===a.id?null:a.id)}>{expanded===a.id?"Hide action details":"Review exact action"}</button>}{(!embedded||expanded===a.id)&&<><div className="argument-list">{Object.entries(a.arguments&&typeof a.arguments==="object"?a.arguments:{}).map(([k,v])=><div className="argument-row" key={k}><span>{k}</span><code>{stringify(v)}</code></div>)}{!Object.keys(a.arguments||{}).length&&<div className="message-meta">No arguments were supplied.</div>}</div><div className="approval-meta">{a.arguments_hash&&<span>Review hash: {a.arguments_hash}</span>}{a.expires_at&&<span>Expires: {new Date(a.expires_at).toLocaleString()}</span>}<span>Approval: {a.id}</span></div><div className="approval-actions"><button type="button" className="approve-btn" disabled={s.firstParty||Boolean(s.approvalBusy)} onClick={()=>s.approve?.(a)}>Approve exact action</button><button type="button" className="reject-btn" disabled={s.firstParty||Boolean(s.approvalBusy)} onClick={()=>s.reject?.(a)}>Reject</button></div></>}</article>)}</div></aside>;
  return embedded?content:<div className="drawer-backdrop" id="approvals-drawer" hidden={!s.approvalOpen} onClick={e=>{if(e.target===e.currentTarget)patchWorkspace({approvalOpen:false});}}>{content}</div>;
}

// A real availability projection, not an emulated terminal or invented VM metrics.
function ComputerCommandPanel({session,available,cancellationEnabled}){
 const [command,setCommand]=React.useState(""),[busy,setBusy]=React.useState(false),[receipt,setReceipt]=React.useState(null),[error,setError]=React.useState("");
 const [stopping,setStopping]=React.useState(false),[stopNotice,setStopNotice]=React.useState(""),[stopConfirmed,setStopConfirmed]=React.useState(false);
 const inflight=React.useRef(null);
 // A navigation or a Stop action must not abort the command HTTP request or imply that its process stopped.
 React.useEffect(()=>{setCommand("");setReceipt(null);setError("");setBusy(false);setStopping(false);setStopNotice("");setStopConfirmed(false);return()=>{inflight.current=null;};},[session]);
 const active=o=>inflight.current===o&&workspaceState.session===session;
 const release=o=>{if(active(o)&&o.terminal&&!o.stopping)inflight.current=null;};
 const execute=async e=>{
   e.preventDefault();if(inflight.current||!available||!command.trim()||!window.crypto?.randomUUID)return;
   const o={id:window.crypto.randomUUID(),terminal:false,stopping:false,cancelled:false};inflight.current=o;
   setBusy(true);setReceipt(null);setError("");setStopNotice("");setStopConfirmed(false);
   try{
     const r=await requestJson("/dz/v2/personal/computer/command",{method:"POST",body:{command_id:o.id,command,timeout_seconds:30}});
     if(r.command_id!==o.id||typeof r.cleanup_confirmed!=="boolean"||!["returned","duplicate_or_capacity_rejected","execution_unconfirmed"].includes(r.outcome))throw Error("Unconfirmed command");
     if(active(o))setReceipt(r);
   }catch(e){if(active(o))setError("Command outcome is unknown. Check computer status before retrying; it may already have executed.");}
   finally{if(active(o)){o.terminal=true;setBusy(false);release(o);}}
 };
 const stop=async()=>{
   const o=inflight.current;
   if(!o||!active(o)||!available||!cancellationEnabled||o.terminal||o.stopping||o.cancelled)return;
   o.stopping=true;setStopping(true);setStopNotice("Requesting stop… completed effects may persist.");
   try{
     const r=await requestJson("/dz/v2/personal/computer/command/cancel",{method:"POST",body:{command_id:o.id}});
     if(r.command_id!==o.id||!["cancelled","already_completed","not_active","unconfirmed"].includes(r.state)||typeof r.cleanup_confirmed!=="boolean"||typeof r.cancelled!=="boolean"||r.cancelled!==(r.state==="cancelled")||r.cleanup_confirmed!==["cancelled","already_completed"].includes(r.state))throw Error("Unconfirmed stop");
     if(!active(o))return;
     if(r.state==="cancelled"){o.cancelled=true;setStopConfirmed(true);setStopNotice("Stop confirmed; process cleanup confirmed. Completed effects may persist.");}
     else if(r.state==="already_completed"){o.cancelled=true;setStopConfirmed(true);setStopNotice("Command already completed before the stop; process cleanup confirmed. Completed effects may persist.");}
     else if(r.state==="not_active")setStopNotice("No active command was confirmed for this stop request. This is not proof that it stopped; check the command result.");
     else setStopNotice("Stop outcome unconfirmed. The command may still be running; check the command result.");
   }catch(e){if(active(o))setStopNotice("Stop outcome unconfirmed. The command may still be running; check the command result.");}
   finally{if(active(o)){o.stopping=false;setStopping(false);release(o);}}
 };
 return <section className="v4-product-card fe15-terminal" aria-label="Isolated command console"><h3>Command console</h3><p>Run a shell command directly in isolated compute, with existing capacity and budget controls. Each command is bounded to 30 seconds. No interactive PTY or host access; files persist only when the configured runtime supports it.</p><form onSubmit={execute}><label>Shell command<textarea spellCheck={false} maxLength={16000} value={command} onChange={e=>setCommand(e.target.value)} placeholder="printf 'Hello from DragonZpyder\n'"/></label><button type="submit" disabled={!available||busy||stopping||!command.trim()}>{busy?"Running…":"Run command"}</button>{busy&&cancellationEnabled&&<button type="button" disabled={!available||stopping||stopConfirmed} onClick={()=>void stop()}>{stopping?"Stopping…":"Stop command"}</button>}</form>{stopNotice&&<p role="status">{stopNotice}{busy&&stopConfirmed?" Waiting for the command result.":""}</p>}{error&&<p role="alert">{error}</p>}{receipt&&<section aria-label="Command result"><p>{receipt.outcome==="returned"?"Command returned":receipt.outcome==="duplicate_or_capacity_rejected"?"Admission rejected":"Execution unconfirmed"}{Number.isInteger(receipt.exit_code)?" · Exit "+receipt.exit_code:""} · {receipt.cleanup_confirmed?"Cleanup confirmed":"Cleanup not confirmed"}</p>{receipt.cancelled===true&&receipt.cleanup_confirmed===true&&<p>Command cancellation and cleanup confirmed. Completed effects may persist.</p>}{receipt.timed_out&&<p>Command timed out.</p>}{["stdout","stderr","output"].filter(k=>typeof receipt[k]==="string"&&receipt[k]).map(k=><div key={k}><strong>{k}</strong><pre>{receipt[k]}</pre></div>)}</section>}</section>;
}
// Static raster only; no browser transport, embedded HTML, remote URL or CDP.
function ComputerBrowserPreview({session,available}){
 const [files,setFiles]=React.useState([]),[selected,setSelected]=React.useState(""),[busy,setBusy]=React.useState(false),[receipt,setReceipt]=React.useState(null),[notice,setNotice]=React.useState("");
 const request=React.useRef(null);
 React.useEffect(()=>{setFiles([]);setSelected("");setReceipt(null);setNotice("");setBusy(false);return()=>{request.current?.abort();request.current=null;};},[session]);
 const perform=async(render)=>{
   if(request.current||!available)return;
   const file=files.find(f=>f.id===selected);
   if(render&&(!file||!window.crypto?.randomUUID))return;
   const c=new AbortController();request.current=c;setBusy(true);setNotice("");setReceipt(null);
   const active=()=>!c.signal.aborted&&workspaceState.session===session;
   try{
     if(!render){
       const r=await requestJson("/dz/v2/personal/files?offset=0&limit=100",{signal:c.signal});
       if(!Array.isArray(r.files)||r.files.length>100)throw Error("Invalid file list");
       if(active()){setFiles(r.files.filter(f=>validArtifact(f)&&/^[a-f0-9]{64}$/.test(f.sha256)&&Number.isSafeInteger(f.size)&&f.size>0&&f.size<=65536&&["text/html","application/xhtml+xml"].includes(f.content_type)&&/\.(html?|xhtml)$/i.test(f.filename)));setSelected("");setNotice("Showing eligible HTML files from the latest 100 files.");}
     }else{
       const id=window.crypto.randomUUID();
       const r=await requestJson("/dz/v2/personal/computer/browser-preview",{method:"POST",body:{command_id:id,artifact_id:file.id,expected_sha256:file.sha256},signal:c.signal});
       if(!active())return;
       if(r.command_id!==id||r.source_id!==file.id||r.source_sha256!==file.sha256)throw Error("Unconfirmed receipt");
       if(r.outcome!=="rendered"||r.cleanup_confirmed!==true){setNotice(r.outcome==="render_failed"&&r.cleanup_confirmed===true?"Render failed; no screenshot published.":r.outcome==="duplicate_or_capacity_rejected"&&r.cleanup_confirmed===true?"Computer admission rejected.":"Render or cleanup unconfirmed. Check computer status and Files before retrying.");return;}
       const a=r.artifact;
       if(r.render_mode!=="static_offline"||r.javascript_enabled!==false||r.width!==960||r.height!==640||!validArtifact(a)||a.content_type!=="image/png"||!/\.png$/i.test(a.filename)||!/^[a-f0-9]{64}$/.test(a.sha256)||!Number.isSafeInteger(a.size)||a.size<=0||a.size>1048576)throw Error("Unconfirmed screenshot");
       setReceipt(a);
     }
   }catch(e){if(active())setNotice(render?"Preview outcome unconfirmed. Check computer status and Files before retrying.":"Unable to read your HTML files.");}
   finally{if(request.current===c){request.current=null;if(active())setBusy(false);}}
 };
 return <section className="v4-product-card" aria-label="Offline Chromium preview"><h3>Chromium snapshot</h3><p>Render one of your published HTML files into a 960 × 640 PNG using isolated Chromium. JavaScript and network requests are disabled. This is a static screenshot, not a remote desktop or an interactive browser. Rendering uses Computer capacity and saves a PNG to Files.</p>
 <button type="button" disabled={!available||busy} onClick={()=>void perform(false)}>Find HTML files</button>
 <label>HTML file<select aria-label="HTML file" disabled={!available||busy||!files.length} value={selected} onChange={e=>{setSelected(e.target.value);setReceipt(null);}}><option value="">Choose a file</option>{files.map(f=><option key={f.id} value={f.id}>{f.filename}</option>)}</select></label>
 <button type="button" disabled={!available||busy||!selected} onClick={()=>void perform(true)}>{busy?"Working…":"Render and save PNG"}</button>
 {notice&&<p role="status">{notice}</p>}{receipt&&<div className="dz-artifact-preview" aria-label="Rendered Chromium screenshot"><p>Static screenshot saved to Files.</p><ReadOnlyArtifactPreview file={receipt}/><a href={"/dz/v2/personal/files/"+encodeURIComponent(receipt.id)} download={receipt.filename}>Download PNG</a></div>}
 </section>;
}
function V4ComputerSurface({state,onClose,openFiles}){
 const signedIn=Boolean(state.firstParty&&state.session);
 const available=signedIn&&state.nativeCapabilities.computer_enabled===true;
 const [ledger,setLedger]=React.useState(null),[loading,setLoading]=React.useState(false),[error,setError]=React.useState("");
 const request=React.useRef(null),liveRequest=React.useRef(null);
 const [live,setLive]=React.useState(null),[liveBusy,setLiveBusy]=React.useState(false),[liveError,setLiveError]=React.useState("");
 const currentSession=state.session;
 const checkLive=async(reclaim=false,stopId=null)=>{if(liveRequest.current||!signedIn)return;if(stopId&&(!live?.sessions.some(x=>x.run_id===stopId&&x.can_request_stop===true)||!window.confirm("Request cancellation of this running agent task? Completed operations are not undone.")))return;if(reclaim&&!window.confirm("Reconcile one idle or stale computer allocation? Running work is not deliberately interrupted."))return;const c=new AbortController();liveRequest.current=c;setLiveBusy(true);setLiveError("");setLive(null);try{if(stopId){const receipt=await requestJson("/dz/v2/personal/requests/"+encodeURIComponent(stopId)+"/cancel",{method:"POST",signal:c.signal});if(receipt.request_id!==stopId||receipt.cancel_requested!==true)throw Error("Stop not confirmed.");if(!c.signal.aborted&&workspaceState.session===currentSession)setLiveError("Stop requested. Execution settlement has not yet been confirmed.");}if(reclaim){const receipt=await requestJson("/dz/v2/personal/computer/reclaim",{method:"POST",signal:c.signal});if(!Number.isInteger(receipt.claimed)||!Number.isInteger(receipt.confirmed))throw Error("Cleanup not confirmed.");if(!c.signal.aborted&&workspaceState.session===currentSession)setLiveError(receipt.confirmed?"Cleanup confirmed.":receipt.claimed?"Cleanup not confirmed; record retained.":"No eligible idle or stale allocation found.");}const r=await requestJson("/dz/v2/personal/computer/sessions",{signal:c.signal});if(!Array.isArray(r.sessions)||r.sessions.length>4||r.sessions.some(x=>typeof x.run_id!=="string"||typeof x.live_verified!=="boolean"))throw Error("Live status unavailable.");if(!c.signal.aborted&&workspaceState.session===currentSession){setLive(r);if(reclaim)void refresh();}}catch(e){if(!c.signal.aborted&&workspaceState.session===currentSession)setLiveError("Live status or cleanup could not be confirmed.");}finally{if(liveRequest.current===c){liveRequest.current=null;if(!c.signal.aborted)setLiveBusy(false);}}};
 React.useEffect(()=>{setLive(null);setLiveError("");setLiveBusy(false);return()=>{liveRequest.current?.abort();liveRequest.current=null;};},[currentSession]);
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
   <header className="v4-page-heading"><div><h2>Computer</h2><p>Run code, analyze information and work with generated files.</p></div><button type="button" onClick={onClose}>Return to chat</button></header>
   <div className="v4-computer-hero"><div className="v4-computer-symbol"><UiIcon name="computer" size={38}/></div><div><h3>DragonZpyder Computer</h3><p>{available?"Use isolated compute for supported tasks. Availability is checked when work starts.":"Computer tool availability is not confirmed for this session."}</p></div></div>
   <h3 className="v4-section-title">Execution workspace</h3><div className="v4-product-grid"><article className="v4-product-card"><UiIcon name="computer"/><h3>Run code</h3><p>Ask DragonZpyder to run Python, analyze data or execute a supported shell task.</p><button type="button" onClick={onClose}>Open chat</button></article><article className="v4-product-card"><UiIcon name="folder"/><h3>Your files</h3><p>Browse, preview and reuse uploaded and generated files.</p><button type="button" onClick={openFiles}>Open files</button></article></div>
   {signedIn&&<><ComputerCommandPanel session={currentSession} available={available} cancellationEnabled={state.nativeCapabilities.computer_shell_cancellation_enabled===true}/><ComputerBrowserPreview session={currentSession} available={available}/></>}
   {ledger&&ledger.uncertain>0&&<p role="status" className="fe15-computer-notice">{ledger.uncertain} computer cleanup {ledger.uncertain===1?"record needs":"records need"} reconciliation. This is a recorded status, not live telemetry.</p>}
   {signedIn&&<section className="v4-product-card" aria-label="Live computer sessions"><h3>Computer sessions</h3><p>Check signed runtime status for recent recorded allocations. Unknown status does not prove a computer has stopped.</p><div className="dz-center-row-actions"><button type="button" disabled={liveBusy} onClick={()=>void checkLive()}>Check live sessions</button><button type="button" disabled={liveBusy} onClick={()=>void checkLive(true)}>Reconcile idle or stale computer</button></div>{liveBusy&&<p role="status">Checking computer…</p>}{liveError&&<p role="status">{liveError}</p>}{live&&<><small>Checked {new Date(live.observed_at).toLocaleString()}</small>{live.sessions.length===0?<p>No recorded active or uncertain allocations with a known runtime ID.</p>:<ul>{live.sessions.map(x=><li key={x.run_id}>{x.live_verified?"Runtime: "+x.live_state:"Runtime status unconfirmed"} · Record: {x.recorded_state}{x.expires_at?" · Expires "+new Date(x.expires_at).toLocaleString():""}{x.can_request_stop===true&&<button type="button" disabled={liveBusy} onClick={()=>void checkLive(false,x.run_id)}>Request stop</button>}</li>)}</ul>}{live.truncated&&<small>Showing up to four recent records.</small>}</>}</section>}
   <details className="fe15-diagnostics fe15-computer-details"><summary>Execution status and technical details</summary>
   <div className="v4-section-heading"><h3 className="v4-section-title">Recorded allocations</h3>{signedIn&&<button type="button" disabled={loading} onClick={()=>void refresh()}>Refresh computer status</button>}</div>
   {loading&&!ledger&&<p role="status">Reading allocation ledger…</p>}{error&&<p role="alert">{error}</p>}
   {ledger?<><div className="v4-stat-grid"><article><small>Reserved</small><strong>{ledger.reserved}</strong><span>Pending allocation records</span></article><article><small>Active records</small><strong>{ledger.active}</strong><span>{ledger.retained} retained lease records</span></article><article><small>Uncertain cleanup</small><strong>{ledger.uncertain}</strong><span>Awaiting reconciliation</span></article></div><p className="dz-center-fineprint">Owner allocation ledger · {new Date(ledger.observed_at).toLocaleString()}. These are recorded accounting states, not live machine or process telemetry.</p></>:!loading&&!error&&<p>{signedIn?"No allocation status received.":"Sign in to read your allocation records."}</p>}
   <p>The command console runs bounded isolated jobs. Persistent interactive sessions and live CPU/storage metrics are not exposed by this interface. Allocation status does not verify a live computer.</p></details>
 </section>;
}

// Read the same owner-scoped project inventory as the project manager.
 // Mount only in Chat so returning from a mutation refreshes the sidebar.
function V4SidebarProjects({state,onManage}){
  const [projects,setProjects]=React.useState(null),[error,setError]=React.useState("");
  React.useEffect(()=>{
    const c=new AbortController();setError("");setProjects(null);
    const session=state.session;
    requestJson("/dz/v2/personal/projects",{signal:c.signal}).then(r=>{
      if(c.signal.aborted||workspaceState.session!==session)return;
      if(!Array.isArray(r.projects))throw Error("Project list unavailable.");
      setProjects(r.projects.filter(p=>typeof p.id==="string"&&typeof p.name==="string"&&Array.isArray(p.conversations)));
    }).catch(e=>{if(!c.signal.aborted&&workspaceState.session===session)setError(e.message||"Project list unavailable.");});
    return()=>c.abort();
  },[state.session,state.projectInventoryRevision]);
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
function V4ProjectAttention({session,onOpen,refreshKey}){
 const [receipt,setReceipt]=React.useState(null),[failed,setFailed]=React.useState(false);
 React.useEffect(()=>{
  const c=new AbortController();setReceipt(null);setFailed(false);
  requestJson("/dz/v2/personal/projects/attention",{signal:c.signal}).then(value=>{
   if(c.signal.aborted||workspaceState.session!==session)return;
   if(!Array.isArray(value.items)||value.items.length>20||!value.items.every(x=>typeof x.project_id==="string"&&typeof x.name==="string"&&Array.isArray(x.reasons)&&x.reasons.every(r=>["target_date_passed","target_date_approaching","pending_dependencies","high_priority","workflow_requires_review","blocking_other_projects"].includes(r))))throw Error("Invalid project attention");
   setReceipt(value);
  }).catch(()=>{if(!c.signal.aborted&&workspaceState.session===session)setFailed(true);});
  return()=>c.abort();
 },[session,refreshKey]);
 const labels={target_date_passed:"Target date passed",target_date_approaching:"Target date approaching",pending_dependencies:"Pending dependencies",high_priority:"High priority",workflow_requires_review:"Recorded workflow requires review",blocking_other_projects:"Blocking other project goals"};
 return <section className="v4-product-card" aria-label="Project attention"><h3>Projects needing attention</h3>
 <p>Based on saved priorities, target dates, dependencies and recorded workflow status. No work starts automatically.</p>
 {failed?<p role="status">Project recommendations unavailable.</p>:!receipt?<p role="status">Loading project priorities…</p>:receipt.items.length===0?<p>No recorded project reminders.</p>:receipt.items.map(x=><div className="v4-filter-row" key={x.project_id}><span>{x.name} — {x.reasons.map(r=>labels[r]).join(", ")}</span><button type="button" onClick={()=>onOpen(x.project_id)}>Review plan</button></div>)}
 {receipt?.truncated&&<p>More projects may require review.</p>}</section>;
}
function V4Projects({state,onClose}){
 const [plansEnabled,setPlansEnabled]=React.useState(false),[deletionEnabled,setDeletionEnabled]=React.useState(false),[attentionRefresh,setAttentionRefresh]=React.useState(0);
 const [data,setData]=React.useState(null),[error,setError]=React.useState(""),[notice,setNotice]=React.useState(""),[busy,setBusy]=React.useState(false),[name,setName]=React.useState(""),[selected,setSelected]=React.useState(null),[rename,setRename]=React.useState(""),[conversation,setConversation]=React.useState(""),[query,setQuery]=React.useState(""),[deleting,setDeleting]=React.useState(null);
 const controller=React.useRef(null),flight=React.useRef(false),deleteOrigin=React.useRef(null);
 const route="/dz/v2/personal/projects",session=state.session;
 const current=c=>controller.current===c&&!c.signal.aborted&&workspaceState.session===session;
 const refresh=async(c)=>{const r=await requestJson(route,{signal:c.signal});if(!Array.isArray(r.projects))throw Error("Invalid project response");if(current(c)){setData(r.projects);setPlansEnabled(r.project_plans_enabled===true);setDeletionEnabled(r.project_deletion_preview_enabled===true);}};
 React.useEffect(()=>{const c=new AbortController();controller.current=c;flight.current=false;setData(null);setError("");setNotice("");setSelected(null);setDeleting(null);setDeletionEnabled(false);setBusy(false);refresh(c).catch(()=>{if(current(c))setError("Project inventory unavailable.");});return()=>{c.abort();if(controller.current===c)controller.current=null;};},[session]);
 const mutate=async(path,method,body)=>{const c=controller.current;if(!c||!current(c)||busy||flight.current)return false;flight.current=true;setBusy(true);setError("");try{await requestJson(route+path,{method,body,signal:c.signal});await refresh(c);if(current(c)){patchWorkspace({projectInventoryRevision:(workspaceState.projectInventoryRevision||0)+1});return true;}return false;}catch(e){if(current(c))setError(e.message);return false;}finally{flight.current=false;if(current(c))setBusy(false);}};
 const active=data?.find(x=>x.id===selected),deletionProject=data?.find(x=>x.id===deleting);
 const native=state.conversations.filter(x=>!x.archived);
 const visible=data?.filter(x=>x.name.toLowerCase().includes(query.trim().toLowerCase()));
 const openProject=p=>{setSelected(p.id);setRename(p.name);setConversation("");};
 const openDelete=(p,button)=>{if(!deletionEnabled||busy)return;deleteOrigin.current=button;setDeleting(p.id);setNotice("");};
 const stopDelete=()=>{setDeleting(null);requestAnimationFrame(()=>deleteOrigin.current?.focus());};
 const deleted=receipt=>{
  if(workspaceState.session!==session||receipt.id!==deleting)return;
  setData(old=>old?.filter(x=>x.id!==receipt.id));if(selected===receipt.id)setSelected(null);setDeleting(null);
  patchWorkspace({projectInventoryRevision:(workspaceState.projectInventoryRevision||0)+1});
  setNotice("Folder deleted. "+receipt.preserved_conversation_count+" conversations kept.");
  setAttentionRefresh(n=>n+1);
  const c=controller.current;if(c&&current(c))void refresh(c).catch(()=>{if(current(c))setError("Deletion was confirmed; refresh the project inventory to see its latest state.");});
 };
 return <section className="v4-product-body dz-project-page" aria-label="Project folders"><header className="v4-page-heading"><div><h2>Projects</h2><p>Organize your conversations into personal project folders. Folders do not change memory or tool permissions.</p></div><button type="button" onClick={onClose}>Back to chat</button></header>
 <section className="v4-product-card dz-project-toolbar"><form className="v4-filter-row" onSubmit={async e=>{e.preventDefault();if(await mutate("","POST",{id:crypto.randomUUID(),name:name.trim()}))setName("");}}><input aria-label="Project name" maxLength={80} required value={name} onChange={e=>setName(e.target.value)} placeholder="New project name"/><button disabled={busy||!data||!name.trim()} type="submit">Create project</button></form><div className="v4-filter-row"><input type="search" aria-label="Search projects" placeholder="Search projects" value={query} onChange={e=>setQuery(e.target.value)}/><button type="button" disabled={busy} onClick={()=>{const c=controller.current;if(c&&current(c))void refresh(c).then(()=>setError("")).catch(()=>setError("Project inventory unavailable."));}}>Refresh projects</button></div></section>
 {error&&<p role="alert">{error}</p>}{notice&&<p role="status">{notice}</p>}{!data&&!error&&<p role="status">Loading projects…</p>}{data?.length===0&&<p>No projects yet.</p>}{data?.length>0&&visible?.length===0&&<p>No matching projects.</p>}
 {deletionProject&&<ProjectDeletionReview key={deletionProject.id} project={deletionProject} session={session} onCancel={stopDelete} onDeleted={deleted}/>}
 <div className="v4-product-grid dz-project-list">{visible?.map(x=><article className="v4-product-card dz-project-card" key={x.id}><div className="dz-project-card-head"><UiIcon name="folder"/><div><h3>{x.name}</h3><small>{x.conversations.length} chats in this folder</small></div></div><div className="dz-project-actions"><button type="button" aria-pressed={selected===x.id} onClick={()=>openProject(x)}>Open project</button><button type="button" className="dz-danger-button" aria-label={"Delete folder "+x.name} title={deletionEnabled?"Review deletion impact":"Safe deletion preview unavailable"} disabled={busy||!deletionEnabled||deleting!==null} onClick={e=>openDelete(x,e.currentTarget)}>Delete folder</button></div></article>)}</div>
 {data?.length>0&&!deletionEnabled&&<p className="dz-memory-page-subtitle">Folder deletion is unavailable until the server supports a verified impact preview.</p>}
 {active&&<article className="v4-product-card dz-project-detail"><div className="v4-section-heading"><h3>{active.name}</h3><button type="button" onClick={()=>setSelected(null)}>Close project details</button></div><form className="v4-filter-row" onSubmit={async e=>{e.preventDefault();await mutate("/"+active.id,"PATCH",{name:rename.trim()});}}><input aria-label="Rename project" maxLength={80} required value={rename} onChange={e=>setRename(e.target.value)}/><button type="submit" disabled={busy||!rename.trim()||rename.trim()===active.name}>Rename</button></form>
 {plansEnabled&&<ProjectPlanning key={active.id} project={active} projects={data} session={state.session} onSaved={()=>setAttentionRefresh(n=>n+1)}/>}
 <form className="v4-filter-row" onSubmit={async e=>{e.preventDefault();if(await mutate("/"+active.id+"/conversations/"+conversation,"PUT"))setConversation("");}}><select aria-label="Add conversation" value={conversation} onChange={e=>setConversation(e.target.value)}><option value="">Select a conversation</option>{native.filter(x=>!active.conversations.some(y=>y.id===x.id)).map(x=><option key={x.id} value={x.id}>{x.title||"Conversation"}</option>)}</select><button type="submit" disabled={busy||!conversation}>Move to project</button></form>
 {active.conversations.map(x=><div className="v4-filter-row" key={x.id}><button type="button" onClick={()=>{onClose();void state.openConversation?.(x.id,{archived:false});}}>{x.title||"Conversation"}</button><button disabled={busy} type="button" onClick={()=>void mutate("/"+active.id+"/conversations/"+x.id,"DELETE")}>Remove from folder</button></div>)}
 </article>}{plansEnabled&&<V4ProjectAttention session={state.session} refreshKey={attentionRefresh+":"+JSON.stringify(data?.map(p=>[p.id,p.name]))} onOpen={id=>{const p=data?.find(x=>x.id===id);if(p)openProject(p);}}/>}{state.nativeCapabilities.shared_applications_enabled===true&&<SharedApplications key={state.session.accountId||state.profile?.id} session={state.session}/>} {state.nativeCapabilities.extensions_enabled===true&&<ExtensionLibrary key={"extensions:"+(state.session.accountId||state.profile?.id)} session={state.session}/>}</section>;
}
