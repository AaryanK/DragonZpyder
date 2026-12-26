import { UiIcon, ProviderIcon, providerName } from "./UiIcon.jsx";
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useWorkspaceState, workspaceState, requestJson, setMcpSelection, patchWorkspace, normalizeMcpCatalog } from "./runtime.jsx";

// Progressive disclosure for the existing Personal chat. Controls call existing
// production adapters; they never bypass permission checks or create new APIs.
const act = (id) => document.getElementById(id)?.click();
const focusSearch = () => {
  const input = document.getElementById("conversation-search");
  if (!input) return;
  act("open-sidebar");
  requestAnimationFrame(() => input.focus());
};
const openWorkspace = () => window.dispatchEvent(new Event("dragonzpyder:workspace-open"));
const openCenter = page => window.dispatchEvent(new CustomEvent("dragonzpyder:center-open", { detail: { page } }));

const openPersonalTools = () => workspaceState.firstParty ? window.open("/account#dz-capabilities","_blank","noopener,noreferrer") : openCenter("capabilities");
const openBusinessWorkspaces = () => workspaceState.firstParty ? window.open("https://operly.dragonzpyder.xyz/","_blank","noopener,noreferrer") : openCenter("workspaces");
const COMMANDS = [
  { title: "Start a new conversation", hint: "Chat", words: "new create chat", run: () => act("new-chat") },
  { title: "Find a conversation", hint: "History", words: "search conversation history", run: focusSearch },
  { title: "Attach a file", hint: "Input", words: "upload file pdf document image", run: () => act("mesh-upload") },
  { title: "Capture a photo", hint: "Camera", words: "camera picture image photo", run: () => act("camera-capture-toggle") },
  { title: "Capture your screen", hint: "Input", words: "screenshot share screen", run: () => act("screen-capture-toggle") },
  { title: "Dictate a message", hint: "Voice", words: "microphone speech voice dictation", run: () => act("dictation-toggle") },
  { title: "Start live voice", hint: "Voice", words: "voice call audio", run: () => act("companion-open") },
  { title: "Choose Agent / AI Mesh", hint: "Mode", words: "model select agent mesh", run: () => document.getElementById("mesh-switch")?.focus() },
  { title: "Review pending approvals", hint: "Safety", words: "approve permissions actions", run: () => act("approvals-top") },
  { title: "Open workspace navigation", hint: "Navigate", words: "agents jobs projects memory files automations", run: openWorkspace },
  { title: "Connected apps", hint: "Connections", words: "google canva account tools providers", run: () => workspaceState.firstParty?location.assign("/account?section=connected-apps#dz-connections"):openCenter("connections") },
  { title: "Discover personal tools", hint: "Capabilities", words: "functions tool catalog capabilities", run: openPersonalTools },
  { title: "Tasks and goals", hint: "Automation", words: "scheduled jobs goals execution", run: () => openCenter("tasks") },
  { title: "Your workspaces", hint: "Scopes", words: "workspace memberships business", run: openBusinessWorkspaces },
  { title: "Account and sign-in", hint: "Settings", words: "account identity password settings", run: () => { window.location.href = "/account"; } },
];


/**
 * Confirm a destructive conversational context change without performing an
 * agent action. The promise is resolved on every close path, including Escape.
 */
/**
 * Dialogs must not strand keyboard or screen-reader users behind an overlay.
 * The first tabbable control receives focus; Tab cycles inside the modal and
 * closing restores focus to the element that opened it.
 */
export function useModalFocus(dialogRef, open) {
  useEffect(() => {
    if (!open) return;
    const origin = document.activeElement;
    let cancelled = false;
    const items = () => [...(dialogRef.current?.querySelectorAll(
      "a[href],button:not(:disabled),input:not(:disabled),textarea:not(:disabled),select:not(:disabled),[tabindex='0']"
    ) || [])].filter(el => el.getClientRects().length>0);
    requestAnimationFrame(() => { if(!cancelled) items()[0]?.focus(); });
    const onKey = event => {
      if (event.key !== "Tab") return;
      const nodes = items();
      if (!nodes.length) { event.preventDefault(); return; }
      const first=nodes[0],last=nodes[nodes.length-1];
      if (event.shiftKey && (document.activeElement===first || !dialogRef.current?.contains(document.activeElement))) {
        event.preventDefault(); last.focus();
      } else if (!event.shiftKey && (document.activeElement===last || !dialogRef.current?.contains(document.activeElement))) {
        event.preventDefault(); first.focus();
      }
    };
    document.addEventListener("keydown",onKey,true);
    return () => {
      cancelled=true;
      document.removeEventListener("keydown",onKey,true);
      requestAnimationFrame(()=>origin?.focus?.());
    };
  },[dialogRef,open]);
}

export function ModeSwitchConfirm() {
  const [request, setRequest] = useState(null);
  const dialogRef = useRef(null);
  useModalFocus(dialogRef,Boolean(request));
  const cancelRef = useRef(null);
  const originRef = useRef(null);
  useEffect(() => {
    const onRequest = event => {
      if (typeof event.detail?.resolve !== "function") return;
      event.detail.handled = true;
      originRef.current = document.activeElement;
      setRequest({ resolve: event.detail.resolve });
    };
    window.addEventListener("dragonzpyder:confirm-mesh-switch", onRequest);
    return () => window.removeEventListener("dragonzpyder:confirm-mesh-switch", onRequest);
  }, []);
  useEffect(() => {
    if (!request) return;
    cancelRef.current?.focus();
    const onKey = event => {
      if (event.key === "Escape") {
        event.preventDefault(); event.stopPropagation();
        request.resolve(false); setRequest(null);
      }
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [request]);
  const choose = decision => {
    request?.resolve(decision);
    setRequest(null);
    requestAnimationFrame(() => originRef.current?.focus?.());
  };
  return request && createPortal(
    <div className="dz-overlay dz-confirm-overlay" onMouseDown={event => {
      if (event.target === event.currentTarget) choose(false);
    }}>
      <section ref={dialogRef} className="dz-confirm-panel" role="alertdialog" aria-modal="true"
        aria-labelledby="dz-confirm-title" aria-describedby="dz-confirm-description">
        <span className="dz-kicker">Before you attach</span>
        <h2 id="dz-confirm-title">Switch to AI Mesh?</h2>
        <p id="dz-confirm-description">Files are currently handled by AI Mesh.
          Switching starts a separate conversation; the Agent conversation and its connected tools won't carry over.
          Your previous Agent conversations remain saved.</p>
        <div className="dz-confirm-actions">
          <button ref={cancelRef} type="button" onClick={() => choose(false)}>Keep Agent chat</button>
          <button type="button" onClick={() => choose(true)}>Switch and attach</button>
        </div>
      </section>
    </div>, document.body
  );
}

/** One keyboard and touch target for showing/hiding the full desktop sidebar. */
export function SidebarToggle() {
  const [expanded, setExpanded] = useState(true);
  useEffect(() => {
    let collapsed = false;
    try { collapsed = localStorage.getItem("dragonzpyder:sidebar-collapsed") === "yes"; } catch {}
    document.documentElement.classList.toggle("dz-sidebar-collapsed", collapsed);
    setExpanded(!collapsed);
  }, []);
  const toggle = () => {
    const next = !expanded;
    setExpanded(next);
    document.documentElement.classList.toggle("dz-sidebar-collapsed", !next);
    try { localStorage.setItem("dragonzpyder:sidebar-collapsed", next ? "no" : "yes"); } catch {}
  };
  return <button className="dz-sidebar-toggle" type="button" onClick={toggle}
    aria-label={expanded ? "Collapse sidebar" : "Expand sidebar"}
    title={expanded ? "Hide sidebar" : "Show sidebar"} aria-expanded={expanded}
    aria-controls="sidebar"><UiIcon name="panel"/></button>;
}

export function CommandPalette() {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const inputRef = useRef(null);
  const dialogRef = useRef(null);
  const previousFocusRef = useRef(null);
  useEffect(() => {
    if (!open) return;
    previousFocusRef.current = document.activeElement;
    const trap = event => {
      if (event.key !== "Tab" || !dialogRef.current) return;
      const nodes = [...dialogRef.current.querySelectorAll("button:not(:disabled),input:not(:disabled),[tabindex='0']")];
      if (!nodes.length) return;
      const first=nodes[0], last=nodes[nodes.length-1];
      if(event.shiftKey && document.activeElement===first) {event.preventDefault(); last.focus();}
      else if(!event.shiftKey && document.activeElement===last) {event.preventDefault(); first.focus();}
    };
    document.addEventListener("keydown",trap,true);
    return () => {document.removeEventListener("keydown",trap,true);previousFocusRef.current?.focus?.();};
  }, [open]);
  useEffect(() => {
    const onShortcut = event => {
      if ((event.metaKey || event.ctrlKey) && !event.shiftKey &&
          (event.key.toLowerCase() === "k" || event.key === "/")) {
        event.preventDefault(); setQuery(""); setOpen(value => !value);
      } else if (event.key === "Escape") {
        setOpen(false);
      }
    };
    const onOpen = () => { setQuery(""); setOpen(true); };
    window.addEventListener("keydown", onShortcut);
    window.addEventListener("dragonzpyder:command-open", onOpen);
    return () => {
      window.removeEventListener("keydown", onShortcut);
      window.removeEventListener("dragonzpyder:command-open", onOpen);
    };
  }, []);
  useEffect(() => { if (open) requestAnimationFrame(() => inputRef.current?.focus()); }, [open]);
  const matching = useMemo(() => {
    const q = query.trim().toLowerCase();
    return COMMANDS.filter(command => !q || [command.title, command.hint, command.words].join(" ").toLowerCase().includes(q));
  }, [query]);
  const choose = command => { setOpen(false); command.run(); };
  return <>
    {open && createPortal(<div className="dz-overlay" onMouseDown={event => { if (event.target === event.currentTarget) setOpen(false); }}>
      <section ref={dialogRef} className="dz-command-panel" role="dialog" aria-modal="true" aria-labelledby="dz-command-title">
        <div className="dz-command-top"><strong id="dz-command-title">What would you like to do?</strong><button type="button" onClick={() => setOpen(false)} aria-label="Close commands">Esc ×</button></div>
        <input ref={inputRef} aria-label="Search DragonZpyder commands" value={query} onChange={event => setQuery(event.target.value)}
          placeholder="Search features, actions, settings…" onKeyDown={event => {
            if (event.key === "Enter" && matching[0]) { event.preventDefault(); choose(matching[0]); }
          }}/>
        <div className="dz-command-results" aria-label="Available commands">
          {matching.length ? matching.map(command =>
            <button type="button" key={command.title} onClick={() => choose(command)}>
              <span>{command.title}</span><small>{command.hint}</small>
            </button>) : <p>No matching actions. Try “camera”, “voice”, or “jobs”.</p>}
        </div>
        <div className="dz-command-foot">Windows: <kbd>Ctrl K</kbd> or <kbd>Ctrl /</kbd> · macOS: <kbd>⌘ K</kbd>. Unavailable services are not presented as working commands.</div>
      </section>
    </div>, document.body)}
  </>;
}

export function ScreenCapture() {
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const video = useRef(null), current = useRef(null), generation = useRef(0);
  const dialogRef = useRef(null);
  useModalFocus(dialogRef,open);
  const stop = useCallback(() => {
    generation.current++;
    current.current?.getTracks().forEach(track => track.stop());
    current.current = null;
    setOpen(false);
  }, []);
  // getDisplayMedia must be invoked directly within the user gesture, not a
  // later React effect; otherwise browsers reject it with InvalidStateError.
  const begin = async () => {
    const request = ++generation.current;
    setError("");
    setOpen(true);
    try {
      if (!navigator.mediaDevices?.getDisplayMedia) throw new Error("unsupported");
      const stream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false });
      if (request !== generation.current) {
        stream.getTracks().forEach(track => track.stop());
        return;
      }
      current.current = stream;
      stream.getVideoTracks()[0]?.addEventListener("ended", stop, { once: true });
      requestAnimationFrame(() => {
        if (video.current) {
          video.current.srcObject = stream;
          video.current.play().catch(() => {});
        } else {
          stream.getTracks().forEach(track => track.stop());
        }
      });
    } catch (cause) {
      if (request === generation.current) setError(cause?.name === "NotAllowedError"
        ? "Screen selection was cancelled or denied." : "Screen capture is unavailable in this browser.");
    }
  };
  useEffect(() => () => { current.current?.getTracks().forEach(track => track.stop()); }, []);
  useEffect(() => {
    if (!open) return;
    const onEscape = event => { if (event.key === "Escape") stop(); };
    window.addEventListener("keydown", onEscape);
    return () => window.removeEventListener("keydown", onEscape);
  }, [open, stop]);
  const capture = async () => {
    const origin=workspaceState;
    const element = video.current, upload = document.getElementById("mesh-upload");
    if (!element?.videoWidth || !upload) { setError("Screen preview is still starting."); return; }
    const canvas = document.createElement("canvas");
    const factor = Math.min(1, 1600 / Math.max(element.videoWidth, element.videoHeight));
    canvas.width = Math.max(1, Math.round(element.videoWidth * factor));
    canvas.height = Math.max(1, Math.round(element.videoHeight * factor));
    canvas.getContext("2d")?.drawImage(element, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise(resolve => canvas.toBlob(resolve, "image/jpeg", 0.8));
    if (!blob) { setError("Unable to capture this screen."); return; }
    if(workspaceState.session!==origin.session||workspaceState.selectionVersion!==origin.selectionVersion){setError("Chat changed. Capture again in the intended chat.");return;}
    const transfer = new DataTransfer();
    transfer.items.add(new File([blob], "screen-capture.jpg", { type: "image/jpeg" }));
    upload.files = transfer.files;
    upload.dispatchEvent(new Event("change", { bubbles: true }));
    stop();
  };
  return <>
    <button id="screen-capture-toggle" type="button" className="dz-menu-action"
      onClick={begin}>
      <span aria-hidden="true">▣</span><span><strong>Capture screen</strong><small>Preview and attach a screenshot</small></span>
    </button>
    {open && createPortal(<div className="dz-overlay dz-screen-overlay" onMouseDown={event => { if (event.target === event.currentTarget) stop(); }}>
      <section ref={dialogRef} className="dz-screen-panel" role="dialog" aria-modal="true" aria-labelledby="dz-screen-title">
        <div className="dz-screen-head"><div><span className="dz-kicker">Local screen preview</span><h2 id="dz-screen-title">Capture your screen</h2></div>
          <button aria-label="Close screen preview" type="button" onClick={stop}>×</button></div>
        <video ref={video} autoPlay muted playsInline />
        {error && <p className="dz-screen-error" role="alert">{error}</p>}
        <p>Only a screenshot you explicitly capture is added to the message. Nothing is sent until you submit; the existing attachment flow switches to AI Mesh.</p>
        <div className="dz-screen-actions"><button type="button" onClick={stop}>Cancel</button>
          <button type="button" onClick={capture} disabled={!!error}>Attach screenshot</button></div>
      </section>
    </div>, document.body)}
  </>;
}

// The picker is a restrictive text-chat preference, never authorization. It
// shares the owner-scoped catalog with the Settings manager and performs GETs.
export function ChatAppScope({disabled=false}) {
  const state=useWorkspaceState(),session=state.session,scope=state.conversationId;
  const [open,setOpen]=useState(false),[query,setQuery]=useState(""),[retry,setRetry]=useState(0);
  const parent=useRef(null),toggle=useRef(null);
  const selected=state.selectedMcpConnections,restrict=state.mcpConnectionMode==="selected_only";
  const catalog=state.mcpCatalog?.session===session?state.mcpCatalog:null;
  const accounts=(catalog?.connections||[]).filter(a=>a.status==="active");
  const ready=catalog?.status==="ready";
  useEffect(()=>{setOpen(false);setQuery("");},[session,scope]);
  useEffect(()=>{
    if(!open||!session)return;
    const controller=new AbortController(),prior=workspaceState.mcpCatalog?.session===session?workspaceState.mcpCatalog:{session,providers:[],connections:[],lastVerifiedAt:null};
    const current=()=>!controller.signal.aborted&&workspaceState.session===session;
    patchWorkspace({mcpCatalog:{...prior,status:"loading",error:""}});
    Promise.all([requestJson("/dz/internal/mcp/providers",{signal:controller.signal}),requestJson("/dz/internal/mcp/connections",{signal:controller.signal})]).then(([p,c])=>{
      const records=normalizeMcpCatalog(p,c);
      if(!current())return;
      patchWorkspace({mcpCatalog:{session,...records,status:"ready",lastVerifiedAt:new Date().toISOString(),error:""}});
    }).catch(()=>{if(current())patchWorkspace({mcpCatalog:{...prior,status:prior.lastVerifiedAt?"stale":"unavailable",error:"Could not verify connected apps."}});});
    return()=>{controller.abort();if(workspaceState.session===session&&workspaceState.mcpCatalog?.status==="loading")patchWorkspace({mcpCatalog:{...prior,status:prior.lastVerifiedAt?"stale":"idle"}});};
  },[open,session,retry]);
  useEffect(()=>{
    if(!open)return;
    const away=e=>{if(!parent.current?.contains(e.target))setOpen(false);};
    const escape=e=>{if(e.key==="Escape"){e.preventDefault();e.stopPropagation();setOpen(false);toggle.current?.focus();}};
    document.addEventListener("pointerdown",away);document.addEventListener("keydown",escape,true);
    return()=>{document.removeEventListener("pointerdown",away);document.removeEventListener("keydown",escape,true);};
  },[open]);
  const choose=(id,value)=>{if(!ready||disabled)return;setMcpSelection(value?[...selected,id]:selected.filter(x=>x!==id));};
  return <div ref={parent} className="dz-chat-app-scope">
    <button ref={toggle} type="button" className="v4-composer-tasks" disabled={disabled} onClick={()=>setOpen(x=>!x)} aria-expanded={open} aria-controls="dz-chat-app-scope-panel" aria-label="Chat app scope" title={restrict?"Only the selected accounts can be considered for this chat":"Relevant authorized apps are available automatically"}><UiIcon name="plug" size={18}/><span>Apps · {restrict?(selected.length?selected.length:"None"):"Auto"}</span></button>
    {open&&<section id="dz-chat-app-scope-panel" className="dz-chat-app-popover" aria-label="Chat app access">
      <strong>Apps for this chat</strong>
      <p>Use relevant authorized apps automatically, or limit this chat to specific accounts. Neither choice changes your permissions.</p>
      <label><input type="radio" name="dz-app-scope" checked={!restrict} disabled={disabled} onChange={()=>setMcpSelection([],{mode:"automatic"})}/> Automatic (recommended)</label>
      <label><input type="radio" name="dz-app-scope" checked={restrict} disabled={disabled} onChange={()=>setMcpSelection([], {mode:"selected_only"})}/> Only chosen apps</label>
      {catalog?.status==="loading"&&<p role="status">Checking connected apps…</p>}
      {["unavailable","stale"].includes(catalog?.status)&&<p role="status">Could not verify the app list. Existing restrictions are kept. <button type="button" onClick={()=>setRetry(n=>n+1)}>Retry</button></p>}
      {restrict&&<><p>{selected.length?selected.length+" selected":"No connected apps will be used for this chat."}</p>{selected.length>0&&<button type="button" onClick={()=>setMcpSelection([])}>Clear chosen apps</button>}{ready&&selected.some(id=>!accounts.some(a=>a.connection_id===id))&&<p role="status">A chosen account is no longer active. Remove it by clearing your choices; this restriction will not broaden automatically.</p>}
        <input type="search" aria-label="Find connected app" placeholder="Find connected app" value={query} onChange={e=>setQuery(e.target.value)}/>
        <div className="dz-chat-app-choices">{accounts.filter(a=>(a.label+" "+providerName(a.provider_id)).toLowerCase().includes(query.toLowerCase())).map(a=><label key={a.connection_id}><input type="checkbox" checked={selected.includes(a.connection_id)} disabled={disabled||!ready||(!selected.includes(a.connection_id)&&selected.length>=10)} onChange={e=>choose(a.connection_id,e.target.checked)}/><span><strong>{a.label&&a.label!==a.provider_id?a.label:providerName(a.provider_id)}</strong><small>{a.automatic_chat?"Read permission enabled":"Automatic read permission off"}</small></span></label>)}</div>
      </>}
      {!restrict&&ready&&<p role="status">{accounts.filter(a=>a.automatic_chat).length} connected account(s) with automatic reads enabled. The server checks relevance and current permission before using them.</p>}
      <a href="/account?section=connected-apps#dz-connections">Manage connected apps in Settings ↗</a>
    </section>}
  </div>;
}

export function QuickAddMenu({ camera, navigateCenter=openCenter }) {
  const state=useWorkspaceState(),session=state.session;
  const [open, setOpen] = useState(false),[query,setQuery]=useState(""),[inventory,setInventory]=useState(null),[loading,setLoading]=useState(false);
  const eligible=Boolean(state.firstParty&&session&&!state.archiveSelected);
  useEffect(()=>{
    setInventory(null);setQuery("");
    if(!open||!eligible)return;
    const controller=new AbortController();setLoading(true);
    const current=()=>!controller.signal.aborted&&workspaceState.session===session;
    Promise.all([requestJson("/dz/internal/mcp/providers",{signal:controller.signal}),requestJson("/dz/internal/mcp/connections",{signal:controller.signal})]).then(([p,c])=>{
      if(!Array.isArray(p?.providers)||!Array.isArray(c?.connections))throw Error("Invalid app inventory");
      if(current())setInventory({session,providers:p.providers.filter(x=>/^[a-z][a-z0-9_-]{1,30}$/.test(x?.provider_id)),connections:c.connections.filter(x=>x?.status==="active"&&typeof x.connection_id==="string"&&/^c[a-f0-9]{30}$/.test(x.connection_id))});
    }).catch(()=>{if(current())setInventory(null);}).finally(()=>{if(current())setLoading(false);});
    return ()=>controller.abort();
  },[open,eligible,session]);
  const providers=inventory?.session===session?inventory.providers:[];
  const accounts=inventory?.session===session?inventory.connections:[];
  const nameOf=providerName;
  const visible=providers.filter(p=>(nameOf(p.provider_id)+" "+p.provider_id+" "+(p.description||"")).toLowerCase().includes(query.trim().toLowerCase())).sort((a,b)=>Number(accounts.some(x=>x.provider_id===b.provider_id))-Number(accounts.some(x=>x.provider_id===a.provider_id)));
  const choose=p=>{
    if(workspaceState.session!==session||!eligible)return;
    const matching=accounts.filter(x=>x.provider_id===p.provider_id);
    setOpen(false);
    if(matching.length===1){
      const id=matching[0].connection_id,selected=workspaceState.selectedMcpConnections;
      if(selected.includes(id)){setMcpSelection(selected.filter(x=>x!==id));return;}
      if(selected.length<10){setMcpSelection([...selected,id]);document.getElementById("message-input")?.focus();return;}
    }
    if(!matches.length){location.assign("/account?section=connected-apps&provider="+encodeURIComponent(p.provider_id)+"#dz-connections");return;}
    navigateCenter("connections",p.provider_id);
  };
  const parent = useRef(null);
  useEffect(() => {
    if (!open) return;
    const away = event => { if (parent.current && !parent.current.contains(event.target)) setOpen(false); };
    const esc = event => { if (event.key === "Escape") setOpen(false); };
    document.addEventListener("pointerdown", away);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("pointerdown", away); document.removeEventListener("keydown", esc); };
  }, [open]);
  return <div ref={parent} className="dz-add-wrap">
    <button type="button" id="dz-add-toggle" className="dz-add-button" title="Add a file, photo, or screen"
      aria-expanded={open} aria-controls="dz-add-menu" aria-haspopup="true"
      onClick={() => setOpen(value => !value)} aria-label="Open attachment and input menu"><UiIcon name="plus"/></button>
    <div className="dz-add-menu" id="dz-add-menu" role="group" aria-label="Input options" hidden={!open}>
      
      <label id="mesh-file-label" className="dz-menu-action" role="button" tabIndex={open ? 0 : -1}
        title="Attach an image or document">
        <span aria-hidden="true">▤</span><span><strong>Add photos &amp; files</strong><small>Upload from your device</small></span>
        <input id="mesh-upload" type="file" multiple
          accept="image/png,image/jpeg,image/webp,.pdf,.docx,.xlsx,.pptx,.txt,.md,.csv,.json,.py,.log,audio/*"
          aria-label="Choose files to attach" onChange={() => setOpen(false)}/>
      </label>
      <button type="button" className="dz-menu-action" onClick={()=>{setOpen(false);navigateCenter("library");}}><span aria-hidden="true"><UiIcon name="file"/></span><span><strong>Add from Library</strong><small>Reuse existing files</small></span></button>
      {camera}
      <ScreenCapture />
      {eligible&&<>
        <button type="button" className="dz-menu-action" onClick={()=>{setOpen(false);navigateCenter("tasks");}}><span aria-hidden="true"><UiIcon name="tasks"/></span><span><strong>Tasks &amp; workflows</strong><small>Manage scheduled and background work</small></span></button>
        <div className="dz-menu-label">Apps · connected first</div>
        <input className="dz-menu-search" type="search" aria-label="Search apps and tools" placeholder="Search apps" value={query} onChange={e=>setQuery(e.target.value)}/>
        <div className="fe15-menu-apps" aria-label="Available apps">{loading?<small className="dz-menu-message" role="status">Loading available apps…</small>:!inventory?<small className="dz-menu-message" role="status">App catalog unavailable. Open Apps to retry.</small>:visible.length===0?<small className="dz-menu-message">No matching apps</small>:visible.map(p=>{
          const matches=accounts.filter(x=>x.provider_id===p.provider_id);
          const selected=matches.length===1&&state.selectedMcpConnections.includes(matches[0].connection_id);
          return <button type="button" key={p.provider_id} className="dz-menu-action dz-provider-option" aria-pressed={matches.length===1?selected:undefined} onClick={()=>choose(p)}>
            <span aria-hidden="true"><ProviderIcon provider={p.provider_id}/></span><span><strong>{nameOf(p.provider_id)}</strong>{typeof p.description==="string"&&p.description&&<small className="dz-provider-description" title={p.description.slice(0,320)}>{p.description.slice(0,160)}</small>}<small className="dz-provider-state">{selected?"Only selected for this chat":matches.length?"Connected · "+(matches.length>1?"Choose account":"limit this chat to this app"):"Connect to use"}</small></span>
          </button>;
        })}</div>
        <a className="dz-menu-action fe15-manage-apps" href="/account?section=connected-apps#dz-connections"><span aria-hidden="true"><UiIcon name="settings"/></span><span><strong>Manage apps</strong><small>Account access and permissions in Settings</small></span></a>
      </>}

    </div>
  </div>;
}

const HUB_SECTIONS = [
  { title: "Conversations", icon: "▣", status: "Available", detail: "Search your saved chats and start a new conversation.", action: focusSearch },
  { title: "Approvals", icon: "◉", status: "Available", detail: "Review actions before DragonZpyder is allowed to execute them.", action: () => act("approvals-top") },
  { title: "Connections", icon: "⌘", status: "Available", detail: "Manage your linked accounts, test connections, and revoke access.", action: () => openCenter("connections") },
  { title: "Personal tools", icon: "✦", status: "Available", detail: "Search the live capability registry for your authorized Personal scope.", action: openPersonalTools },
  { title: "Business workspaces", icon: "▦", status: "Available", detail: "View the workspaces attached to your account.", action: openBusinessWorkspaces },
  { title: "Jobs & automations", icon: "◷", status: "View status", detail: "Read your Personal goals and execution history where the current runtime supports them.", action: () => openCenter("tasks") },
  { title: "Library", icon: "▤", status: "Open", detail: "Browse uploaded and generated files.", action: () => openCenter("library") },
  { title: "Memory", icon: "◈", status: "Open", detail: "Manage your saved memories.", action: () => act("personal-memory-open") },
];

/**
 * Install the current HTTPS origin as a desktop web app in Chromium browsers.
 * Windows Edge can also install from its Apps menu if no prompt is available.
 * No service worker: authenticated requests are never cached for offline use.
 */
export function DesktopInstallAction({ pendingPrompt, consumePrompt }) {
  const [platform, setPlatform] = useState("unknown");
  const [installed, setInstalled] = useState(false);
  const [help, setHelp] = useState("");
  useEffect(() => {
    const os = navigator.userAgentData?.platform || navigator.platform || navigator.userAgent || "";
    setPlatform(/win(dows|32|64)/i.test(os) ? "windows" : "other");
    setInstalled(window.matchMedia("(display-mode: standalone)").matches);
    const done = () => setInstalled(true);
    window.addEventListener("appinstalled", done);
    return () => window.removeEventListener("appinstalled", done);
  }, []);
  const install = async () => {
    if (!pendingPrompt) {
      setHelp("On Windows, open Microsoft Edge ··· → Apps → Install this site as an app. In Chrome, open the browser menu → Cast, save and share → Install page as app (wording varies).");
      return;
    }
    const event = pendingPrompt;
    consumePrompt();
    try {
      await event.prompt();
      const result = await event.userChoice;
      if (result?.outcome !== "accepted") setHelp("Installation cancelled. You can also use your browser’s Install app menu.");
    } catch {
      setHelp("The install prompt could not open. Use your browser's Install app menu instead.");
    }
  };
  if (platform !== "windows") return null;
  return <section className="dz-desktop-install" aria-label="Windows desktop installation">
    <div className="dz-desktop-install-head"><span aria-hidden="true">⊞</span><div>
      <strong>{installed ? "DragonZpyder desktop app" : "DragonZpyder for Windows"}</strong>
      <small>{installed ? "Running in the installed app window" :
        "Use the same chat and tools in an app-style Edge or Chrome window"}</small></div>
    </div>
    {!installed && <button type="button" onClick={install}>
      {pendingPrompt ? "Install desktop app" : "How to install on Windows"} <span aria-hidden="true">↗</span>
    </button>}
    {help && <p className="dz-desktop-install-help" role="status">{help}</p>}
    <p className="dz-desktop-install-note">Requires internet and a supported browser. Not a native .exe or an offline assistant.</p>
  </section>;
}

export function WorkspaceHub() {
  const state=useWorkspaceState();
  const sections=HUB_SECTIONS.map(section=>state.firstParty&&section.title==="Personal tools"?{...section,status:"Settings",detail:"Inspect server-advertised capabilities in account settings."}:state.firstParty&&section.title==="Business workspaces"?{...section,status:"Operly ↗",detail:"Open the independent business workspace."}:section);
  const [open, setOpen] = useState(false);
  const dialogRef = useRef(null);
  useModalFocus(dialogRef,open);
  // Listen from initial page mount; Chrome/Edge may fire before the drawer opens.
  const [pendingPrompt, setPendingPrompt] = useState(null);
  useEffect(() => {
    const handlePrompt = event => { event.preventDefault(); setPendingPrompt(event); };
    window.addEventListener("beforeinstallprompt", handlePrompt);
    return () => window.removeEventListener("beforeinstallprompt", handlePrompt);
  }, []);
  useEffect(() => {
    const show = () => setOpen(true);
    const keys = event => { if (event.key === "Escape") setOpen(false); };
    window.addEventListener("dragonzpyder:workspace-open", show);
    window.addEventListener("keydown", keys);
    return () => { window.removeEventListener("dragonzpyder:workspace-open", show); window.removeEventListener("keydown", keys); };
  }, []);
  return <>
    <button type="button" className="dz-workspace-trigger" id="dz-workspace-trigger" onClick={() => setOpen(true)}>
      <span>◈</span> Explore workspace <span aria-hidden="true">↗</span>
    </button>
    {open && createPortal(<div className="dz-hub-backdrop" onMouseDown={event => { if (event.target === event.currentTarget) setOpen(false); }}>
      <aside ref={dialogRef} className="dz-hub" role="dialog" aria-modal="true" aria-labelledby="dz-hub-title">
        <div className="dz-hub-top"><div><span className="dz-kicker">DragonZpyder / Workspace</span><h2 id="dz-hub-title">Everything, in one place.</h2></div>
          <button type="button" aria-label="Close workspace navigation" onClick={() => setOpen(false)}>×</button></div>
        <p className="dz-hub-lead">The chat stays minimal. Find your tools, jobs, and settings here without filling the conversation screen.</p>
        <div className="dz-hub-list">{sections.map(section => {
          const actionable = !!section.action;
          return <button key={section.title} type="button" className="dz-hub-row"
            disabled={!actionable} onClick={() => { setOpen(false); section.action?.(); }}>
            <span className="dz-hub-icon" aria-hidden="true">{section.icon}</span>
            <span className="dz-hub-rowcopy"><strong>{section.title}</strong><small>{section.detail}</small></span>
            <span className={"dz-hub-status" + (actionable ? " ready" : "")}>{section.status}</span>
          </button>;
        })}</div>
        <DesktopInstallAction pendingPrompt={pendingPrompt} consumePrompt={() => setPendingPrompt(null)} />
        <button type="button" className="dz-hub-command" onClick={() => { setOpen(false); window.dispatchEvent(new Event("dragonzpyder:command-open")); }}>⌘ Search all available commands</button>
      </aside>
    </div>, document.body)}
  </>;
}
