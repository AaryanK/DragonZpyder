import {diagnosticEvent,diagnosticHttp,startFrontendDiagnostics,stopFrontendDiagnostics} from "./frontend-diagnostics.js";
import {ApiError,getCookie,errorDetail,requestJson,workspaceState as state,patchWorkspace,setWorkspaceDraft,clearWorkspaceConsent,readMcpPreference,saveMcpPreference,clearMcpSelection,subscribeWorkspace} from "./runtime.jsx";
import {clearRememberedWidgets} from "./WidgetState.jsx";
import {readPersonalDraft,savePersonalDraft,clearPersonalDrafts} from "./draft-storage.js";
import { createExecutionProgress, restoreExecutionProgress, getTranscriptSnapshot, validWorkflowReview, parseWorkflowRequest, validMcpAppResults, clearTranscript, setTranscriptVisibility, setTranscriptFiles, setTranscriptNotice, addTranscriptRow, appendWorkflowResults, applyMcpActionUpdates, retainTranscript, restoreTranscript, releaseTranscript } from "./transcript-store.js";

// Browser transport orchestration. React owns the workspace presentation.
// Initialize only after the workspace has mounted, never during prerender.
let activeController=null;
export function startWorkspaceController(){
if(activeController)return activeController;
const lifetime=new AbortController();
const listen=(target,type,fn,options={})=>target.addEventListener(type,fn,{...options,signal:lifetime.signal});
const $=id=>document.getElementById(id);
const messages=$("messages"),chatMain=$("chat-main"),messageInput=$("message-input");
const composerWrap=document.querySelector(".composer-wrap");
const MAX_RECOVERED=128; // local recovery index, never a submission limit
const runs=new Map(),recovered=new Map(),drafts=new Map();
let legacyBusy=false,legacyRequestId=null,draftScope="new:0",recoveryView=null,historyLoadingVersion=null;
// Passive hydration may only choose a conversation while the user has not
// claimed the composer. New chat is an actual selection, even with no ID.
let initialSelectionClaimed=false,explicitFresh=false;
const claimSelection=()=>{initialSelectionClaimed=true;};
const hasComposerIntent=()=>Boolean(state.draft||state.agentFiles.length||state.meshAttachments||state.mcpConnectionMode==="selected_only"||Object.values(state.consent).some(Boolean));
const unsubscribeIntent=subscribeWorkspace(()=>{if(hasComposerIntent())claimSelection();});
const autoSelectionAllowed=()=>!initialSelectionClaimed&&!hasComposerIntent()&&!state.sending&&!lifetime.signal.aborted;
const validRequestId=id=>typeof id==="string"&&/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(id);
// A user-clicked Web history link is a locator, never authority. Only the
// current authenticated owner's native list and message endpoint are used.
const urlParams=new URLSearchParams(location.search);
const deepConversation=urlParams.get("conversation"),deepMessage=urlParams.get("message");
let pendingHistoryLink=urlParams.getAll("conversation").length===1&&validRequestId(deepConversation)
  &&urlParams.getAll("message").length<=1&&(!deepMessage||validRequestId(deepMessage))
  ? {conversationId:deepConversation.toLowerCase(),messageId:deepMessage?.toLowerCase()||null}:null;
const viewingRun=run=>Boolean(run&&state.session===run.session&&state.selectionVersion===run.viewVersion);
const liveRuns=()=>[...runs.values()].filter(run=>!run.finished&&run.session===state.session);
const parallelAvailable=()=>state.firstParty&&state.nativeCapabilities.request_ledger_enabled===true&&state.nativeCapabilities.agent_stream_enabled===true;
const selectedRun=()=>[...runs.values()].find(viewingRun);
const selectedRecovery=()=>[...recovered.values()].find(item=>item.session===state.session&&((item.conversationId&&!state.archiveSelected&&state.conversationId===item.conversationId)||recoveryView?.id===item.id&&recoveryView.version===state.selectionVersion));
function syncRunIndicator(){
  const active=liveRuns(),selected=selectedRun(),recovery=selectedRecovery();
  const limited=!parallelAvailable()&&active.length>0;
  patchWorkspace({
    runningRequests:[...runs.values()].filter(run=>run.session===state.session).map(run=>({id:run.id,conversationId:run.conversationId,title:run.title,viewing:viewingRun(run),finished:run.finished===true})),
    recoveredRequests:[...recovered.values()].filter(item=>item.session===state.session).map(item=>({id:item.id,title:item.title,status:item.status})),
    activeRunCount:active.length,runLimitReached:limited,
    sending:legacyBusy||Boolean(selected&&!selected.finished),recoveryLocked:Boolean(recovery),
    lastRequestId:selected?.id||legacyRequestId||recovery?.id||null
  });
}
function discardRun(run){
  if(run&&runs.get(run.id)===run){runs.delete(run.id);releaseTranscript(run.transcript);}
  syncRunIndicator();
}
function discardAllRuns(){
  for(const run of runs.values())releaseTranscript(run.transcript);
  runs.clear();recovered.clear();drafts.clear();legacyBusy=false;legacyRequestId=null;recoveryView=null;draftScope="new:0";
  syncRunIndicator();
}
function switchDraftScope(scope){
  if(!state.sending&&!state.archiveSelected){
    if(state.draft||state.agentFiles.length||Object.values(state.consent).some(Boolean)){
      drafts.set(draftScope,{draft:state.draft,agentFiles:[...state.agentFiles],consent:{...state.consent}});
      if(drafts.size>30)drafts.delete(drafts.keys().next().value);
    }else drafts.delete(draftScope);
  }
  draftScope=scope;
  const next=drafts.get(scope);
  clearCapabilityConsent();
  // Memory takes precedence; storage only recovers editable native text.
  const recoveredText=state.firstParty&&state.session?.accountId&&!next?readPersonalDraft(state.session.accountId,scope):"";
  patchWorkspace({draft:next?.draft??recoveredText,agentFiles:next?.agentFiles||[],consent:next?.consent||{computer:false,media:false,durable:false}});
}
function bindRunConversation(run,id){
  if(!run||!validRequestId(id)||run.conversationId&&run.conversationId!==id)return;
  const oldScope=run.scope;
  run.conversationId=id;run.scope="native:"+id;
  if(oldScope!==run.scope&&drafts.has(oldScope)){drafts.set(run.scope,drafts.get(oldScope));drafts.delete(oldScope);}
  if(oldScope!==run.scope&&run.mcpPreference)saveMcpPreference(run.session?.accountId,id,run.mcpPreference.mcpConnectionMode,run.mcpPreference.selectedMcpConnections);
  if(viewingRun(run)){draftScope=run.scope;patchWorkspace({conversationId:id,...(run.mcpPreference||readMcpPreference(run.session?.accountId,id))});}
  syncRunIndicator();
}
function returnToRunning(id){
  const run=runs.get(id);
  if(!run||state.session!==run.session||legacyBusy)return;
  claimSelection();
  switchDraftScope(run.scope);
  const version=state.selectionVersion+1;run.viewVersion=version;
  recoveryView=null;
  patchWorkspace({selectionVersion:version,conversationId:run.conversationId,...(run.conversationId?readMcpPreference(run.session?.accountId,run.conversationId):run.mcpPreference||readMcpPreference(run.session?.accountId)),sidebarOpen:false,welcomeVisible:false});
  setArchiveMode(false);restoreTranscript(run.transcript);syncRunIndicator();
  scrollToBottom(true);
  if(run.finished)discardRun(run);
  autoSizeInput();
}
function clearCapabilityConsent(){clearWorkspaceConsent();const menu=$("dz-tools-menu");if(menu)menu.open=false;}

function sessionCsrf(){
  return state.firstParty?getCookie("__Host-dz_csrf"):getCookie("__Host-operly_csrf")||getCookie("operly_csrf")||null;
}
function api(path,options={}){
  return requestJson(path,{...options,firstParty:state.firstParty});
}

// Best effort, authenticated and rate-limited locally; never send error
// strings, paths, user content or session identifiers.
let lastClientActivity=Object.create(null);
let clientActivitySession=null;
function clientActivity(event){
  if(!state.firstParty||!state.session)return;
  if(clientActivitySession!==state.session){clientActivitySession=state.session;lastClientActivity=Object.create(null);}
  const now=performance.now();
  if(lastClientActivity[event]!==undefined&&now-lastClientActivity[event]<1000)return;
  lastClientActivity[event]=now;
  void api("/dz/v2/personal/client-activity",{method:"POST",body:{surface:"browser",event}}).catch(()=>{});
}
listen(window,"error",()=>clientActivity("client_error"));
listen(window,"unhandledrejection",()=>clientActivity("client_error"));

function setRuntimeStatus(mode,text){patchWorkspace({runtime:{mode,text}});}
function showToast(message,timeout=4200){
  patchWorkspace({toast:String(message||"")});
  clearTimeout(showToast.timer);showToast.timer=setTimeout(()=>patchWorkspace({toast:""}),timeout);
}
// Credentials belong to the account route, never a fallback form.
function showAuth(error=""){
  patchWorkspace({profileMenuOpen:false});
  if(!error&&state.routingResolved){window.location.replace("/login");return;}
  patchWorkspace({authError:error||"Unable to check your session. Please retry."});
}
function hideAuth(){patchWorkspace({authError:""});}
function setSession(session){
  const previous=state.session,changed=previous!==session;
  if(changed){
    clearRememberedWidgets();
    // A changed authenticated identity invalidates all selection-owned async
    // work, transcripts and unsent attachments before the new owner is exposed.
    if(previous){
      stopFrontendDiagnostics();
      discardAllRuns();historyLoadingVersion=null;
      patchWorkspace({selectionVersion:state.selectionVersion+1,conversationId:null,archiveSelected:false,conversations:[],historyState:"loading",draft:"",agentFiles:[],approvals:[]});
      clearCapabilityConsent();showEmptyState();
      explicitFresh=false;
    }
  }
  const fresh=changed&&explicitFresh;
  if(fresh&&session?.accountId){
    savePersonalDraft(session.accountId,"new","");
    saveMcpPreference(session.accountId,null,"automatic",[]);
  }
  patchWorkspace({session,profile:session?{displayName:session.displayName||"",avatarAvailable:session.avatarAvailable===true}:null,...(changed?{...readMcpPreference(state.firstParty?session?.accountId:null,state.conversationId),mcpCatalog:null,workflowSync:null,nativeApprovalSummary:null}:{})});
  if(!session){clearMcpSelection();discardAllRuns();patchWorkspace({draft:"",agentFiles:[],lastRequestId:null,selectedMcpConnections:[],mcpConnectionMode:"automatic",approvals:[],sending:false});clearCapabilityConsent();clearTrackedExecution();}
  else if(changed&&state.firstParty&&session.accountId&&!fresh&&!state.draft){
    // Restore only once the native identity endpoint confirmed the owner.
    patchWorkspace({draft:readPersonalDraft(session.accountId,"new")});
  }
  setArchiveMode(state.archiveSelected);
}

async function ensurePersonalSession() {
  if (state.firstParty) {
    const result = await api("/dz/v2/personal/session", { csrf: false });
    // Restore explicit app preferences only after the real identity lookup.
    // A failed optional profile lookup leaves core chat usable without restoration.
    const profile = await api("/dz/identity/v1/me", { csrf: false }).catch(()=>null);
    const session = { device: "DragonZpyder", scope: "personal", accountId:typeof profile?.id==="string"?profile.id:null, nativeChatEnabled: result.native_chat_enabled !== false, voiceEnabled: result.voice_enabled === true || result.voice_agent_enabled === true, voiceAgentEnabled: result.voice_agent_enabled === true };
    if(lifetime.signal.aborted)return null;
    setSession(session);
    if(profile)patchWorkspace({profile:{id:session.accountId,displayName:typeof profile.display_name==="string"?profile.display_name:"",avatarAvailable:profile.avatar_available===true}});
    return session;
  }
  const rows = await api("/api/auth/sessions", { csrf: false });
  if (!Array.isArray(rows)) throw new ApiError("Operly returned an invalid session response.", { code: "INVALID_SESSION_RESPONSE" });
  let current = rows.find((row) => row && row.current);
  if (!current) throw new ApiError("No active session.", { code: "SESSION_INVALID", status: 401 });

  if (current.scope !== "personal") {
    await api("/api/auth/personal-scope", { method: "POST", body: {} });
    const refreshed = await api("/api/auth/sessions", { csrf: false });
    current = Array.isArray(refreshed) ? refreshed.find((row) => row && row.current) : null;
  }
  if (!current || current.scope !== "personal") {
    throw new ApiError("DragonZpyder could not establish Personal-only authority.", { code: "PERSONAL_SCOPE_REQUIRED" });
  }
  if(lifetime.signal.aborted)return null;
  setSession(current);
  return current;
}

async function bootstrapAuth() {
  setRuntimeStatus(null, "Checking connection…");
  try {
    // This flag comes from our own Web service. If native cutover is on,
    // never fall back to Operly when the DragonZpyder API is unavailable.
    const routing = await api("/dz/status", { csrf: false });
    patchWorkspace({firstParty:routing.web_cutover_enabled===true||routing.native_session_present===true,routingResolved:true});
    // Optional capabilities must never prevent the existing native text login.
    // A failed capability lookup leaves every new capability disabled.
    patchWorkspace({nativeCapabilities:{}});
    if(state.firstParty){
      try{patchWorkspace({nativeCapabilities:await api("/dz/v2/personal/status",{csrf:false})});}catch{}
    }

    window.dragonzpyderNativeMode = state.firstParty;
    window.dispatchEvent(new CustomEvent("dragonzpyder:runtime-mode", { detail: { firstParty: state.firstParty } }));
    await ensurePersonalSession();
    if(lifetime.signal.aborted)return;
    if(state.firstParty&&state.nativeCapabilities.frontend_diagnostics_enabled===true&&state.session?.accountId)void startFrontendDiagnostics(state.session.accountId);
    else stopFrontendDiagnostics();

    hideAuth();
    if (state.firstParty && state.session.nativeChatEnabled === false) {
      setRuntimeStatus("error", "Chat isn't available for this account");
      patchWorkspace({historyState:"unavailable"});
      
      return;
    }
    setRuntimeStatus("online", "Chat ready");
    // Release the presentation gate when the initial authorized conversation
    // selection has settled; an independent approvals feed must not delay paint.
    const history=loadConversations({ restoreLatest: true, passive: true }).finally(()=>{
      if(!lifetime.signal.aborted)patchWorkspace({bootstrapComplete:true});
    });
    await Promise.all([history, refreshApprovals()]);
    if(lifetime.signal.aborted||!state.session)return;
    if(state.firstParty&&state.nativeCapabilities.request_ledger_enabled===true)void restoreTrackedExecution();
    if(state.firstParty&&(state.nativeCapabilities.goal_management_enabled===true||state.nativeCapabilities.durable_workflows_enabled===true||state.nativeCapabilities.request_ledger_enabled===true))startWorkflowWatch();
  } catch (error) {
    if(lifetime.signal.aborted)return;
    setSession(null);
    if (error instanceof ApiError && [401, 403, 404].includes(error.status)) {
      setRuntimeStatus(null, "Sign in required");
      showAuth();
      return;
    }
    setRuntimeStatus("error", "Chat unavailable");
    showAuth(error.message || "DragonZpyder runtime is unavailable.");
  } finally {
    if(!lifetime.signal.aborted)patchWorkspace({bootstrapComplete:true});
  }
}

function showMessages(){
  patchWorkspace({welcomeVisible:false});
  setTranscriptVisibility(true);
}
function showEmptyState(){
  followingLatest=true;patchWorkspace({showJumpLatest:false,welcomeVisible:true});
  clearTranscript();
}
function appendMessage(role,content,options={}){
  showMessages();
  const row=addTranscriptRow(role,content,{...options,approval:options.approvalId?openApprovals:options.approval});
  scrollToBottom(role==="user"&&!options.restoring);
  return row;
}

// Stay attached to the latest turn only while the reader is near the bottom.
// Reading earlier responses must not be interrupted by asynchronous updates.
let followingLatest = true;
let lastProgrammaticScroll = false;
const atLatest = () => chatMain.scrollHeight - chatMain.scrollTop - chatMain.clientHeight < 120;
const updateLatestControl = () => {
  const showJumpLatest=!followingLatest&&messages.classList.contains("active");
  if(Boolean(state.showJumpLatest)!==showJumpLatest)patchWorkspace({showJumpLatest});
};
listen(chatMain,"scroll", () => {
  if (lastProgrammaticScroll) return;
  followingLatest = atLatest();
  updateLatestControl();
}, { passive: true });
function scrollToBottom(force = false) {
  if (!force && !followingLatest) { updateLatestControl(); return; }
  requestAnimationFrame(() => {
    lastProgrammaticScroll = true;
    chatMain.scrollTop = chatMain.scrollHeight;
    followingLatest = true;
    updateLatestControl();
    requestAnimationFrame(() => { lastProgrammaticScroll = false; });
  });
}

// Keep the final message above the floating composer, even when a long draft,
// attachments, or mobile viewport changes alter its height.
function syncComposerClearance() {
  if (!composerWrap) return;
  const height = Math.ceil(composerWrap.getBoundingClientRect().height);
  if (!height) return;
  document.documentElement.style.setProperty("--dz-composer-height", `${height}px`);
  if (followingLatest) scrollToBottom();
}
const resizeObserver=composerWrap&&typeof ResizeObserver!=="undefined"?new ResizeObserver(syncComposerClearance):null;
resizeObserver?.observe(composerWrap);
listen(window,"resize",syncComposerClearance);
requestAnimationFrame(syncComposerClearance);

function clearConversationSelection({passive=false}={}) {
  if(legacyBusy)return;
  if(!passive){claimSelection();explicitFresh=true;}
  const version=state.selectionVersion+1;
  // Explicit New chat starts a fresh draft; earlier unsent native chats remain scoped.
  if(state.firstParty&&state.session?.accountId)savePersonalDraft(state.session.accountId,"new","");
  switchDraftScope("new:"+version);recoveryView=null;
  patchWorkspace({selectionVersion:version});
  saveMcpPreference(state.session?.accountId,null,"automatic",[]);
  patchWorkspace({conversationId:null,selectedMcpConnections:[],mcpConnectionMode:"automatic"});
  setArchiveMode(false);syncRunIndicator();
  
  showEmptyState();
  if(window.dragonzpyderMesh?.isActive())window.dragonzpyderMesh.clear();
  messageInput.focus();
  patchWorkspace({sidebarOpen:false});
}

function setArchiveMode(active) {
  patchWorkspace({archiveSelected:active});
  syncComposerAction();
}

let historyLoadVersion=0,titleRefreshEpoch=0;
async function renameCurrentConversation(id,title){
  const session=state.session;
  if(!state.firstParty||!session||state.archiveSelected||state.conversationId!==id)throw Error("Conversation changed.");
  // Invalidate any in-flight title poll before the manual rename begins.
  titleRefreshEpoch++;
  const receipt=await api("/dz/v2/personal/conversations/"+encodeURIComponent(id),{method:"PATCH",body:{title}});
  if(receipt?.id!==id||typeof receipt.title!=="string")throw Error("Rename outcome not confirmed.");
  if(state.session===session){
    patchWorkspace({conversations:state.conversations.map(c=>!c.archived&&c.id===id?{...c,title:receipt.title}:c)});
    await loadConversations();
  }
  return receipt;
}

// Optional title generation happens after the primary response is persisted.
// Refresh only the owner-scoped live list, never the archive or active transcript.
async function refreshGeneratedTitle(session,id,initialTitle){
  const epoch=titleRefreshEpoch;
  for(const delay of [1500,3000,7000]){
    await new Promise(resolve=>setTimeout(resolve,delay));
    if(state.session!==session||!state.firstParty||titleRefreshEpoch!==epoch)return;
    const current=state.conversations.find(item=>item.id===id&&!item.archived);
    if(!current||current.title!==initialTitle)return;
    try{
      const rows=await api("/dz/v2/personal/conversations",{csrf:false});
      if(state.session!==session||titleRefreshEpoch!==epoch||state.conversations.find(item=>item.id===id&&!item.archived)?.title!==initialTitle)return;
      const updated=rows.conversations?.find(item=>item.id===id);
      if(typeof updated?.title==="string"&&updated.title!==initialTitle){
        patchWorkspace({conversations:state.conversations.map(item=>item.id===id&&!item.archived?{...item,title:updated.title}:item)});
        for(const run of runs.values())if(run.session===session&&run.conversationId===id)run.title=updated.title;
        syncRunIndicator();
        return;
      }
    }catch(error){return;}
  }
}

async function loadConversations({ restoreLatest = false, passive = false } = {}) {
  const session = state.session,loadVersion=++historyLoadVersion,viewVersion=state.selectionVersion;
  patchWorkspace({historyState:"loading"});
  
  try {
    const rows = await api(state.firstParty
      ? "/dz/v2/personal/conversations" : "/api/personal-agent/conversations", { csrf: false });
    if (!session || state.session !== session || loadVersion!==historyLoadVersion || lifetime.signal.aborted) return;
    patchWorkspace({conversations:state.firstParty?(Array.isArray(rows.conversations)?rows.conversations:[]):(Array.isArray(rows)?rows:[])});
    if (state.firstParty) {
      const live = state.conversations;
      for(const run of runs.values()){
        const canonical=live.find(item=>item.id===run.conversationId);
        if(run.session===session&&typeof canonical?.title==="string")run.title=canonical.title;
      }
      syncRunIndicator();
      try {
        const archived = [];
        let offset = 0;
        // Bound the work and reject non-advancing pagination.
        for (let page = 0; page < 101; page++) {
          const result = await api("/dz/v2/personal/archive/conversations?offset=" + offset, { csrf: false });
          if (!Array.isArray(result.conversations)) throw Error("Invalid archive response");
          archived.push(...result.conversations.map(item => ({ ...item, archived: true })));
          if (result.next_offset == null) break;
          if (result.next_offset !== offset + 100 || page === 100) throw Error("Archive page limit reached");
          offset = result.next_offset;
        }
        if (state.session !== session || loadVersion!==historyLoadVersion || lifetime.signal.aborted) return;
        patchWorkspace({conversations:[...live,...archived]});
      } catch (error) {
        if (state.session !== session || loadVersion!==historyLoadVersion || lifetime.signal.aborted) return;
        if (error.status === 401) return showAuth();
        if (error.status !== 404) showToast("Archived history unavailable. Live chats are unaffected.", 5000);
      }
    }
    if (state.session !== session || loadVersion!==historyLoadVersion || lifetime.signal.aborted) return;
    patchWorkspace({historyState:"ready"});
    
    // Initial authentication populates the sidebar but otherwise leaves a
    // blank message pane. Restore the newest authorized Personal conversation.
    // Ordinary post-send refreshes must not change the current selection.
    if(restoreLatest&&state.firstParty&&pendingHistoryLink&&state.selectionVersion===viewVersion&&!state.conversationId&&!state.sending){
      // An explicit deep link takes precedence over restoring the youngest
      // chat or a saved draft. switchDraftScope preserves the previous draft.
      const {conversationId,messageId}=pendingHistoryLink;pendingHistoryLink=null;
      let candidate=state.conversations.find(c=>validRequestId(c.id)&&c.id.toLowerCase()===conversationId);
      if(!candidate){
        try{
          const location=await api("/dz/v2/personal/conversations/"+encodeURIComponent(conversationId)+"/locator",{csrf:false});
          if(state.session!==session||loadVersion!==historyLoadVersion||state.selectionVersion!==viewVersion||state.conversationId||state.sending||lifetime.signal.aborted)return;
          if(location?.id!==conversationId||typeof location.title!=="string"||typeof location.updated_at!=="string")throw Error("Invalid conversation locator");
          candidate={id:location.id,title:location.title,updated_at:location.updated_at};
          patchWorkspace({conversations:[candidate,...state.conversations]});
        }catch(error){
          if(state.session!==session||loadVersion!==historyLoadVersion||state.selectionVersion!==viewVersion||lifetime.signal.aborted)return;
          if(error?.status===401)return showAuth();
          const message=error?.status===404?"This conversation is not available to your current account. Search your chats again.":"Conversation link could not be verified. Retry the link or search your chats.";
          showMessages();setTranscriptNotice(message);return;
        }
      }
      if(candidate&&state.session===session&&state.selectionVersion===viewVersion&&!state.conversationId&&!state.sending){
        await openConversation(conversationId,{passive,archived:Boolean(candidate.archived),messageId:candidate.archived?null:messageId});
        if(candidate.archived&&messageId)showToast("Opened read-only archive; exact message highlighting unavailable.",5000);
      }
    }else if(restoreLatest&&state.selectionVersion===viewVersion&&!state.conversationId&&!hasComposerIntent()&&(!passive||autoSelectionAllowed())&&state.conversations.length){
      await openConversation(state.conversations[0].id,{archived:Boolean(state.conversations[0].archived),passive});
    }
  } catch (error) {
    if (state.session !== session || loadVersion!==historyLoadVersion || lifetime.signal.aborted) return;
    if (error instanceof ApiError && error.status === 401) return showAuth();
    patchWorkspace({historyState:"error"});
    
    console.warn("Could not load conversations", error);
  }
}

async function openConversation(id, { archived = false, passive = false, messageId = null } = {}) {
  if (!id || !state.session || legacyBusy || (archived && !state.firstParty)) return;
  const session=state.session;
  if(!passive){claimSelection();explicitFresh=false;}
  clientActivity("conversation_opened");
  const run=!archived&&[...runs.values()].find(item=>item.session===state.session&&item.conversationId===id);
  if(run){returnToRunning(run.id);return;}
  switchDraftScope((archived?"archive:":"native:")+id);recoveryView=null;
  const version=state.selectionVersion+1;patchWorkspace({selectionVersion:version});
  setArchiveMode(archived);
  if(window.dragonzpyderMesh?.isActive())window.dragonzpyderMesh.disable();
  patchWorkspace({conversationId:id,...readMcpPreference(archived?null:state.session?.accountId,id)});syncRunIndicator();
  
  patchWorkspace({sidebarOpen:false});
  showMessages();
  clearTranscript({visible:true,archived});
  const pending = archived?null:appendMessage("assistant", "", { pending: true });
  historyLoadingVersion=version;
  try {
    if (archived) {
      let offset = 0;
      for (let page = 0; page < 1000; page++) {
        const rows = await api(`/dz/v2/personal/archive/conversations/${encodeURIComponent(id)}/messages?offset=${offset}`, { csrf: false });
        if (version !== state.selectionVersion || state.session!==session || lifetime.signal.aborted) return;
        if (!Array.isArray(rows.messages) || rows.archived !== true) throw Error("Invalid archive response");
        for (const row of rows.messages) {
          if (!["user", "assistant"].includes(row.role)) continue;
          // Archived content is text only, not executable or interpreted markup.
          addTranscriptRow(row.role,row.content||"",{plain:true,restoring:true});
        }
        if (rows.next_offset == null) { scrollToBottom(true); return; }
        if (rows.next_offset !== offset + 10) throw Error("Invalid archive pagination");
        offset = rows.next_offset;
      }
      throw Error("Archive display limit reached");
    }
    const rows = await api(state.firstParty
      ? `/dz/v2/personal/conversations/${encodeURIComponent(id)}/messages`
      : `/api/personal-agent/conversations/${encodeURIComponent(id)}/messages`, { csrf: false });
    if (version !== state.selectionVersion || state.session!==session || lifetime.signal.aborted) return;
    clearTranscript({visible:true});
    const history = state.firstParty ? rows.messages : rows;
    const target=state.firstParty&&validRequestId(messageId)&&Array.isArray(history)&&history.filter(row=>row.role==="user"&&typeof row.content==="string"&&row.content.trim().length>0&&row.message_id===messageId).length===1?messageId:null;
    for (const row of Array.isArray(history) ? history : []) {
      if (row.role !== "user" && row.role !== "assistant") continue;
      if(typeof row.content!=="string"||!row.content.trim())continue;
      appendMessage(row.role === "user" ? "user" : "assistant", row.content, { restoring: true, historyNavigateMatch:Boolean(target&&row.role==="user"&&row.message_id===target), sourceHashes:state.firstParty?row.source_hashes:undefined,widgetRequestId:state.firstParty&&validRequestId(row.widget_request_id)?row.widget_request_id:undefined,receipts:state.firstParty?row.execution_receipts:undefined,progress:state.firstParty&&row.role==="assistant"?restoreExecutionProgress(row.recorded_progress):undefined,artifacts:state.firstParty&&Array.isArray(row.artifacts)?row.artifacts:[],mcpConnectionRequest:state.firstParty?row.mcp_connection_request:undefined,workflowDraft:state.firstParty?row.workflow_draft:undefined,mcpAppResults:state.firstParty&&validRequestId(row.widget_request_id)&&row.recovered_response!==true?validMcpAppResults(row.mcp_app_results):[],workspaceCards:state.firstParty&&validRequestId(row.widget_request_id)&&row.recovered_response!==true?row.workspace_cards:[],recoveredResponse:state.firstParty&&row.recovered_response===true,continuationAvailable:state.firstParty&&row.continuation_available===true,recoveryRequiresReconciliation:row.recovery_requires_reconciliation===true });
    }
    if(state.firstParty&&Array.isArray(rows.artifacts)&&rows.artifacts.length){
      setTranscriptFiles(rows.artifacts);
    }
    if(state.firstParty){appendWorkflowResults(rows.workflow_results,id);applyMcpActionUpdates(rows.mcp_action_updates,id);}
    if(target){
      requestAnimationFrame(()=>requestAnimationFrame(()=>{
        if(state.session!==session||state.selectionVersion!==version||state.conversationId!==id)return;
        const selected=document.querySelector('[data-history-match="true"]');
        if(selected){followingLatest=false;selected.scrollIntoView({block:"center"});selected.focus({preventScroll:true});updateLatestControl();}
      }));
    }else{
      scrollToBottom(true);
      if(messageId)showToast("Conversation opened; the matching message is not in the available transcript.",5000);
    }
  } catch (error) {
    if (version !== state.selectionVersion || state.session!==session || lifetime.signal.aborted) return;
    if (archived) {
      setTranscriptNotice("Archive could not be fully loaded.");
    } else {
      pending.update({content:error.message,error:true,pending:false});
    }
  }finally{if(historyLoadingVersion===version)historyLoadingVersion=null;}
}

// Only a bounded native response receipt, never model prose or a supplied URL,
// may request navigation. The caller additionally fences the live session,
// active conversation and visible document before applying it.
function nativeNavigationPath(result,requestId){
  if(result?.dispatch!=="dragonzpyder_first_party"||result.request_id!==requestId||
    result.status!=="completed"||result.error_code||!Array.isArray(result.platform_receipts))return null;
  const items=result.platform_receipts.filter(r=>r?.capability==="personal.surface.open");
  if(items.length!==1)return null;
  const r=items[0];
  if(r.request_id!==requestId||r.status!=="navigation_requested"||r.effect_certainty!=="not_applicable"||
    Object.keys(r).length!==5)return null;
  const targets={settings:"/account",memory:"/app?panel=memory",connections:"/app?panel=connections",approvals:"/app?panel=approvals",library:"/app?panel=library",tasks:"/app?panel=tasks",projects:"/app?panel=projects",activity:"/app?panel=activity",computer:"/app?panel=computer",customize:"/app?panel=customize"};
  return typeof r.target==="string"&&Object.hasOwn(targets,r.target)?targets[r.target]:null;
}
// File references are evidence from an authenticated foreground read, not generated output.
function nativeFileReference(result,requestId){
  if(result?.dispatch!=="dragonzpyder_first_party"||result.request_id!==requestId||result.error_code||
     !Array.isArray(result.platform_receipts))return [];
  const rows=result.platform_receipts.filter(r=>r?.capability==="personal.files.open"&&r.request_id===requestId&&r.status==="read_verified"&&r.effect_certainty==="not_applicable");
  if(rows.length!==1)return [];
  const file=rows[0].file;
  if(!file||!validRequestId(file.id)||typeof file.filename!=="string"||file.filename.length>180||
     !["upload","generated"].includes(file.direction)||!Number.isSafeInteger(file.size)||file.size<1||
     file.size>1048576||!(/^[a-f0-9]{64}$/).test(file.sha256)||file.integrity_verified!==true)return [];
  return [file];
}
function nativeProjectDeletionReference(result,requestId){
  if(result?.dispatch!=="dragonzpyder_first_party"||result.request_id!==requestId||result.status!=="completed"||result.error_code||!Array.isArray(result.platform_receipts))return null;
  const rows=result.platform_receipts.filter(r=>r?.capability==="personal.projects.deletion_preview"&&r.request_id===requestId&&r.status==="review_available"&&r.effect_certainty==="not_applicable");
  if(rows.length!==1)return null;
  const p=rows[0].project;
  return p&&validRequestId(p.id)&&typeof p.name==="string"&&p.name.length>=1&&p.name.length<=80?{id:p.id,name:p.name}:null;
}
function nativeLifecycleReference(result,requestId,capability){
  if(result?.dispatch!=="dragonzpyder_first_party"||result.request_id!==requestId||result.status!=="completed"||result.error_code||!Array.isArray(result.platform_receipts))return null;
  const rows=result.platform_receipts.filter(r=>r?.capability===capability&&r.request_id===requestId&&r.status==="review_available"&&r.effect_certainty==="not_applicable");
  if(rows.length!==1)return null;
  const r=rows[0], digest=x=>typeof x==="string"&&/^[a-f0-9]{64}$/.test(x);
  if(capability==="personal.files.cleanup_review"){
    if(!Array.isArray(r.files)||r.files.length>20||!r.files.every(f=>validRequestId(f?.id)&&typeof f.filename==="string"&&f.filename.length<=180&&Number.isSafeInteger(f.size)&&f.size>=0&&digest(f.sha256)&&["upload","generated"].includes(f.direction))||new Set(r.files.map(f=>f.id)).size!==r.files.length)return null;
    if(!r.usage||!["files","bytes","file_limit","byte_limit"].every(k=>Number.isSafeInteger(r.usage[k])&&r.usage[k]>=0)||typeof r.more_available!=="boolean")return null;
    return {files:r.files,usage:r.usage,more:r.more_available};
  }
  if(!["connect","disconnect"].includes(r.action)||!["googlepeople","googlegmail","googledrive","googledocs","googlesheets","googleslides","googlecalendar","googletasks","googlechat"].includes(r.provider)||!Array.isArray(r.accounts)||r.accounts.length>100||!r.accounts.every(a=>typeof a?.connection_id==="string"&&/^c[a-f0-9]{30}$/.test(a.connection_id)&&a.provider_id===r.provider&&a.status==="active"&&typeof a.label==="string"&&a.label.length<=180&&digest(a.review_digest)&&Array.isArray(a.scopes)&&a.scopes.length<=40&&a.scopes.every(x=>typeof x==="string"&&x.length<=256)))return null;
  return {action:r.action,provider:r.provider,accounts:r.accounts};
}
function runtimeMessage(result) {
  if (!result || typeof result !== "object") return "No valid result was returned; outcome unconfirmed.";
  return String(result.message || result.result?.message || result.output || "No final answer was returned; outcome unconfirmed.");
}

function removeAttachment(file){
  if(state.sending||state.archiveSelected||!state.session)return;
  patchWorkspace({agentFiles:state.agentFiles.filter(x=>x!==file)});
}
// Opening the picker is intent too; a native picker can remain open while
// identity/history hydration resolves, before any File objects exist.
listen(document,"click",event=>{
  if(event.target.closest?.("#mesh-upload"))claimSelection();
},{capture:true});
window.dragonzpyderQueueAgentFiles=(files)=>{
  if(!state.firstParty)return false;
  if(state.sending||state.archiveSelected||!state.session||!state.nativeCapabilities.artifacts_enabled){
    showToast("Native file attachments are unavailable for this request.");return true;
  }
  for(const file of Array.from(files||[])){
    if(state.agentFiles.length>=5){showToast("Attach at most five files.");break;}
    if(!(file instanceof File)||!file.size||file.size>10*1024*1024){
      showToast("Each attachment must be between 1 byte and 10 MiB.");continue;
    }
    claimSelection();patchWorkspace({agentFiles:[...state.agentFiles,file]});
  }
  return true;
};

window.dragonzpyderQueueLibraryFile=(file)=>{
  if(!state.firstParty||!state.session||state.sending||state.archiveSelected||state.nativeCapabilities.artifacts_enabled!==true)return false;
  if(!validRequestId(file?.id)||typeof file.filename!=="string"||!file.filename||!Number.isSafeInteger(file.size)||file.size<1||file.size>10*1024*1024){showToast("This file cannot be attached.");return false;}
  if(state.agentFiles.length>=5){showToast("Attach at most five files.");return false;}
  if(state.agentFiles.some(item=>item.artifactId===file.id))return false;
  claimSelection();patchWorkspace({agentFiles:[...state.agentFiles,{artifactId:file.id,name:file.filename,size:file.size}]});
  return true;
};

async function uploadAgentFiles(files,session){
  const ids=[];
  for(const file of files){
    if(state.session!==session)throw Error("Session changed before file upload.");
    // Existing artifact IDs are verified against the authenticated owner by the server.
    if(validRequestId(file.artifactId)){ids.push(file.artifactId);continue;}
    const csrf=sessionCsrf();
    if(!csrf)throw new ApiError("Sign in again before uploading files.",{status:401});
    const response=await fetch("/dz/v2/personal/files?filename="+encodeURIComponent(file.name),{
      method:"POST",credentials:"same-origin",redirect:"error",
      headers:{"Content-Type":file.type||"application/octet-stream","X-DZ-CSRF":csrf},body:file
    });
    const info=await response.json();
    if(state.session!==session)throw Error("Session changed during file upload.");
    if(!response.ok)throw errorDetail(info,response.status);
    if(typeof info.id!=="string"||!/^[a-f0-9-]{36}$/.test(info.id))throw Error("Invalid attachment receipt.");
    ids.push(info.id);
  }
  return ids;
}

const trackedExecutionKey="dz-v3-active-request";
function trackedExecutions(){
  try{
    const raw=sessionStorage.getItem(trackedExecutionKey)||"";
    if(validRequestId(raw))return [raw]; // Previous client format.
    const values=JSON.parse(raw||"[]");
    return Array.isArray(values)?[...new Set(values.filter(validRequestId))].slice(-MAX_RECOVERED):[];
  }catch{return [];}
}
function trackExecution(id){
  try{
    const values=trackedExecutions();
    // A bounded browser history is not the authoritative request ledger.
    // Never turn a stale recovery entry into a global send restriction.
    sessionStorage.setItem(trackedExecutionKey,JSON.stringify([...new Set([...values,id])].slice(-MAX_RECOVERED)));
  }catch(error){
    // Private browsing may deny storage; active in-page state still works.
    // Server-side request identity still protects retries.
  }
}
function clearTrackedExecution(id){
  try{
    const remaining=id?trackedExecutions().filter(value=>value!==id):[];
    if(remaining.length)sessionStorage.setItem(trackedExecutionKey,JSON.stringify(remaining));else sessionStorage.removeItem(trackedExecutionKey);
  }catch{}
}
function noteRecovery(id,saved,session,viewVersion=null){
  recovered.set(id,{id,session,conversationId:validRequestId(saved.conversation_id)?saved.conversation_id:null,
    status:String(saved.status||"unknown"),receipt:saved.scheduling_receipt||null,title:(saved.scheduling_receipt?"Schedule recorded · ":"Unresolved request ")+id.slice(0,8),events:Array.isArray(saved.progress_events)?saved.progress_events:[]});
  if(viewVersion!==null)recoveryView={id,version:viewVersion};
  syncRunIndicator();
}
async function openRecoveredRequest(id,{passive=false}={}){
  const item=recovered.get(id),session=state.session;
  if(!item||item.session!==session||legacyBusy)return;
  const opening=item.conversationId?openConversation(item.conversationId,{passive}):(clearConversationSelection({passive}),null);
  const version=state.selectionVersion;
  await opening;
  if(state.session!==session||state.selectionVersion!==version||state.sending)return;
  if(item.conversationId&&state.conversationId!==item.conversationId)return;
  recoveryView={id,version};syncRunIndicator();
  const host=appendMessage("assistant",item.receipt?"Previous scheduling action is recorded. The original response remains unconfirmed.":"Previous request recovered. You can keep chatting; do not repeat an unconfirmed action.");
  const projection=createExecutionProgress("");
  host.update({progress:projection,recovery:()=>checkRequestRecovery(id)});
  for(const event of item.events)projection.event(event);
  projection.finish(null,true);
}
async function restoreTrackedExecution(){
  const ids=trackedExecutions(),session=state.session,version=state.selectionVersion;
  if(!ids.length||!session)return;
  for(const id of ids){
    try{
      const saved=await api("/dz/v2/personal/requests/"+encodeURIComponent(id),{csrf:false});
      if(state.session!==session||lifetime.signal.aborted)return;
      if(saved.status==="completed"&&saved.response){clearTrackedExecution(id);showToast("Recovered completed request. Open its conversation for the result.");continue;}
      noteRecovery(id,saved,session);
    }catch(error){if(state.session!==session||lifetime.signal.aborted)return;if(error.status===404||error.status===401)clearTrackedExecution(id);else noteRecovery(id,{status:"unknown"},session);}
  }
  syncRunIndicator();
  if(ids.length===1&&recovered.has(ids[0])&&state.session===session&&state.selectionVersion===version&&autoSelectionAllowed())await openRecoveredRequest(ids[0],{passive:true});
  else if(recovered.size)showToast("Previous requests are unresolved. You can continue chatting without repeating those actions.",6000);
}
async function checkRequestRecovery(id){
  const session=state.session,version=state.selectionVersion;
  try{
    const saved=await api("/dz/v2/personal/requests/"+encodeURIComponent(id),{csrf:false});
    if(state.session!==session)return "Session changed.";
    if(saved.status==="completed"&&saved.response){
      const current=selectedRecovery()?.id===id;
      clearTrackedExecution(id);recovered.delete(id);if(recoveryView?.id===id)recoveryView=null;syncRunIndicator();
      if(current&&state.selectionVersion===version&&!state.sending&&validRequestId(saved.conversation_id))await openConversation(saved.conversation_id);
    }else noteRecovery(id,saved,session);
    return "Recorded state: "+String(saved.status||"unknown")+(saved.scheduling_receipt?" · "+saved.scheduling_receipt.kind+" "+saved.scheduling_receipt.id+" is recorded ("+saved.scheduling_receipt.state+"). Do not repeat scheduling.":"");
  }catch(error){
    if(error.status===404&&state.session===session){clearTrackedExecution(id);recovered.delete(id);if(recoveryView?.id===id)recoveryView=null;syncRunIndicator();}
    return error.status===404?"Request not found; no outcome confirmed.":"Status unavailable. Do not automatically resend.";
  }
}
let workflowWatchTimer=null,workflowRefreshGeneration=0;
async function refreshConversationWorkflowResults(session){
  const id=state.conversationId,version=state.selectionVersion;
  if(!session||state.session!==session||!id||!state.firstParty||state.archiveSelected||state.sending||historyLoadingVersion===version||window.dragonzpyderMesh?.isActive())return false;
  const generation=++workflowRefreshGeneration;
  const current=()=>generation===workflowRefreshGeneration&&state.session===session&&state.conversationId===id&&state.selectionVersion===version&&!state.archiveSelected&&!state.sending&&historyLoadingVersion!==version&&!window.dragonzpyderMesh?.isActive();
  try{
    const saved=await api("/dz/v2/personal/conversations/"+encodeURIComponent(id)+"/workflow-results",{csrf:false});
    if(!current())return false;
    if(!Array.isArray(saved.workflow_results)||(saved.mcp_action_updates!==undefined&&!Array.isArray(saved.mcp_action_updates)))throw Error("Invalid workflow result response.");
    const workflowChanges=appendWorkflowResults(saved.workflow_results,id);
    const actionChanges=applyMcpActionUpdates(saved.mcp_action_updates,id);
    patchWorkspace({workflowSync:{conversationId:id,selectionVersion:version,state:"current",checkedAt:new Date().toISOString()}});
    if(workflowChanges||actionChanges)scrollToBottom();
    return true;
  }catch{
    if(current()){
      const previous=state.workflowSync;
      patchWorkspace({workflowSync:{conversationId:id,selectionVersion:version,state:"stale",checkedAt:previous?.conversationId===id?previous.checkedAt:null}});
    }
    return false;
  }
}
function startWorkflowWatch(){
  if(workflowWatchTimer)clearInterval(workflowWatchTimer);
  const session=state.session;
  let baseline=null,busy=false,timer=null;
  const poll=async()=>{
    if(state.session!==session||!session||!state.firstParty){if(timer)clearInterval(timer);if(workflowWatchTimer===timer)workflowWatchTimer=null;return;}
    if(busy||document.visibilityState!=="visible")return;
    busy=true;
    try{
      const [workflows,goals]=await Promise.allSettled([api("/dz/v2/personal/workflows",{csrf:false}),api("/dz/v2/personal/goals",{csrf:false})]);
      if(state.session!==session)return;
      const items=[...(Array.isArray(workflows.value?.workflows)?workflows.value.workflows:[]),...(Array.isArray(goals.value?.goals)?goals.value.goals:[])];
      const next=new Map(baseline||[]);for(const item of items)if(typeof item.goal_id==="string")next.set(item.goal_id,item.state);
      if(baseline)for(const item of items){
        const previous=baseline.get(item.goal_id);
        if(previous&&previous!==item.state&&["completed","blocked","uncertain","cancelled"].includes(item.state)){
          showToast("Workflow "+String(item.state)+": "+String(item.objective||item.conversation_title||"Scheduled work").slice(0,100),6000);
          window.dispatchEvent(new CustomEvent("dragonzpyder:workflow-change",{detail:{goalId:item.goal_id,state:item.state}}));
        }
      }
      baseline=next;
      await refreshConversationWorkflowResults(session);
      // Recover selected request automatically without resubmission. Other
      // conversations remain usable and the server ledger remains authoritative.
      const recovery=selectedRecovery();
      if(recovery&&!state.sending&&state.session===session)await checkRequestRecovery(recovery.id);
    }catch{}finally{busy=false;}
  };
  timer=setInterval(poll,15000);workflowWatchTimer=timer;void poll();
}
async function recoverNativeRequest(requestId,onEvent,session=state.session){
  const deadline=Date.now()+30000;
  do {
    try{
      if(!session||state.session!==session)break;
      const saved=await api("/dz/v2/personal/requests/"+encodeURIComponent(requestId),{csrf:false});
      if(state.session!==session)break;
      if(validRequestId(saved.conversation_id))onEvent?.({type:"request_identity",request_id:requestId,conversation_id:saved.conversation_id});
      for(const event of Array.isArray(saved.progress_events)?saved.progress_events:[])onEvent?.(event);
      if(saved.status==="completed"&&saved.response){for(const event of Array.isArray(saved.response.progress_events)?saved.response.progress_events:[])onEvent?.(event);return saved.response;}
      if(saved.status!=="accepted")break;
      onEvent?.({type:"phase",message:saved.cancel_requested?"Stop requested; awaiting settlement":"Reconnecting to accepted request"});
    }catch{break;}
    await new Promise(resolve=>setTimeout(resolve,1500));
  }while(Date.now()<deadline);
  throw new ApiError("Execution outcome unconfirmed. Check request status before resending.",{
    code:"execution_outcome_uncertain",retryable:false});
}

async function streamNativeRequest(body,requestId,onEvent,session){
  const observedStart=performance.now();let observedHttp=false;
  try{
    if(state.session!==session)throw Error("Session changed before execution.");
    const csrf=sessionCsrf();
    if(!csrf)throw new ApiError("Sign in again.",{status:401});
    const response=await fetch("/dz/v2/personal/chat/stream",{
      method:"POST",credentials:"same-origin",redirect:"error",
      headers:{"Content-Type":"application/json","Accept":"text/event-stream","X-DZ-CSRF":csrf,"X-DZ-Client-Surface":"web","X-DZ-Client-Timezone":Intl.DateTimeFormat().resolvedOptions().timeZone||""},
      body:JSON.stringify(body)
    });
    diagnosticHttp("/dz/v2/personal/chat/stream",observedStart,{status:response.status,outcome:response.ok?"returned":"failed",category:response.ok?undefined:"http_error",requestId});observedHttp=true;
    if(!response.ok){
      const payload=await response.json();
      if([400,401,403,404,422,429].includes(response.status))throw errorDetail(payload,response.status);
      return await recoverNativeRequest(requestId,onEvent,session);
    }
    if(!response.body||!response.headers.get("content-type")?.includes("text/event-stream"))
      return await recoverNativeRequest(requestId,onEvent,session);
    const reader=response.body.getReader(),decoder=new TextDecoder();
    let buffer="";
    try{
      for(;;){
        const {done,value}=await reader.read();
        if(done)break;
        buffer+=decoder.decode(value,{stream:true});
        if(buffer.length>1_000_000)throw Error("Invalid agent event size");
        let index;
        while((index=buffer.indexOf("\n\n"))>=0){
          const frame=buffer.slice(0,index);buffer=buffer.slice(index+2);
          const line=frame.split("\n").find(x=>x.startsWith("data: "));
          if(!line)continue;
          const event=JSON.parse(line.slice(6));
          if(event.type==="done"&&event.response)return event.response;
          if(event.type==="error")return await recoverNativeRequest(requestId,onEvent,session);
          onEvent?.(event);
        }
      }
    }finally{try{await reader.cancel();}catch{}}
  }catch(error){
    if(!observedHttp&&state.session===session)diagnosticHttp("/dz/v2/personal/chat/stream",observedStart,{outcome:"failed",category:"network_error",requestId});
    if(error instanceof ApiError&&[400,401,403,404,422,429].includes(error.status))throw error;
    if(error instanceof ApiError&&error.code==="execution_outcome_uncertain")throw error;
  }
  return await recoverNativeRequest(requestId,onEvent,session);
}

async function submitViaClientAdapter(message,requestId,{files=[],allowComputer=false,allowMedia=false,allowDurable=false,workflowConfirmation=false,resumeRequestId, resumeIncompleteRequestId,onEvent,session,conversationId,executionStrategy,mcpPreference}={}){
  const body={message},capabilities=state.nativeCapabilities;
  if(state.session!==session)throw Error("Session changed before execution.");
  if(conversationId)body.conversation_id=conversationId;
  if(state.firstParty){
    if(resumeRequestId)body.resume_request_id=resumeRequestId;
    if(!resumeRequestId&&!resumeIncompleteRequestId&&!workflowConfirmation&&capabilities.adaptive_model_selection_enabled===true&&["economy","speed","quality","personalized","adaptive"].includes(executionStrategy))body.execution_strategy=executionStrategy;
    if(!resumeRequestId&&!resumeIncompleteRequestId&&!workflowConfirmation&&mcpPreference?.mcpConnectionMode==="selected_only"){
      body.mcp_connection_ids=[...mcpPreference.selectedMcpConnections];body.mcp_connection_mode="selected_only";
    }
    if(capabilities.request_ledger_enabled)body.request_id=requestId;
    if(resumeIncompleteRequestId){
      if(!validRequestId(resumeIncompleteRequestId)||!conversationId||!body.request_id)throw Error("Invalid continuation identity");
      body.resume_incomplete_request_id=resumeIncompleteRequestId;
    }
    if(body.request_id&&capabilities.agent_stream_enabled&&capabilities.automatic_tools_enabled===true)body.automatic_tools=true;
    if(files.length)body.attachment_ids=await uploadAgentFiles(files,session);
    if(state.session!==session)throw Error("Session changed before execution.");
    if(allowComputer){
      if(!capabilities.computer_enabled||!body.request_id||!capabilities.agent_stream_enabled)
        throw new ApiError("Isolated computer execution unavailable.",{status:503});
      body.allow_computer=true;
    }
    if(allowMedia){if(!body.request_id||!capabilities.media_enabled)throw new ApiError("Media execution unavailable",{status:503});body.allow_media=true;}
    if(allowDurable){if(!body.request_id||!capabilities.durable_workflows_enabled)throw new ApiError("Durable workflows unavailable",{status:503});body.allow_durable=true;}
    if(body.request_id&&capabilities.agent_stream_enabled)
      return await streamNativeRequest(body,requestId,onEvent,session);
    try{return await api("/dz/v2/personal/chat",{method:"POST",body});}
    catch(error){
      if(body.request_id&&(error.status===0||error.status===409||error.status>=500))
        return await recoverNativeRequest(requestId,onEvent,session);
      throw error;
    }
  }
  return await api("/api/personal-agent/chat",{method:"POST",body});
}

async function sendMessage(message, { companion = false, fromComposer = false, workflowConfirmation = false, resumeRequestId, resumeIncompleteRequestId, continuationId } = {}) {
  if (state.archiveSelected) { showToast("Start a new chat to continue.", 4000); return; }
  const voiceBinding=window.dragonzpyderVoiceBinding?.();
  if(!companion&&voiceBinding?.session===state.session&&state.session&&
      (voiceBinding.conversationId??null)===(state.conversationId??null)){
    showToast("This conversation has an active voice session. Speak to continue it, or end voice before submitting text.");
    return;
  }
  const selectedFiles=state.firstParty&&fromComposer?[...state.agentFiles]:[];
  const automatic=state.nativeCapabilities.automatic_tools_enabled===true&&state.nativeCapabilities.request_ledger_enabled===true&&state.nativeCapabilities.agent_stream_enabled===true;
  const allowComputer=Boolean(!automatic&&state.firstParty&&fromComposer&&state.consent.computer&&state.nativeCapabilities.computer_enabled===true);
  const allowMedia=Boolean(!automatic&&state.firstParty&&fromComposer&&state.consent.media&&state.nativeCapabilities.media_enabled===true);
  const allowDurable=Boolean(state.firstParty&&fromComposer&&state.consent.durable&&state.nativeCapabilities.durable_workflows_enabled===true&&(!automatic||state.nativeCapabilities.automatic_workflow_selection!==true));
  const clean = String(message || "").trim() || (selectedFiles.length?"Inspect the attached files.":"");
  if(!clean)return;
  const allowNavigation=state.firstParty&&!companion;
  if(state.sending||state.runLimitReached||legacyBusy||(!allowNavigation&&liveRuns().length)||(!parallelAvailable()&&liveRuns().length)){
    if(companion)throw Error("Personal agent is busy");
    showToast("This conversation is busy or parallel execution is unavailable.");return;
  }
  if (!state.session) { showAuth(); if (companion) throw Error("Sign in first"); return; }

  if (state.firstParty && state.session.nativeChatEnabled === false) {
    showToast("Signed in, but native chat is not enabled yet.", 5000);
    return;
  }
  claimSelection();
  const requestSession=state.session;
  const requestConversation=state.conversationId;
  const requestConsent={...state.consent};
  const mcpPreference={mcpConnectionMode:state.mcpConnectionMode,selectedMcpConnections:[...state.selectedMcpConnections]};
  const executionStrategy=fromComposer&&!companion?requestConsent.strategy:undefined;
  const requestScope=draftScope;
  if(allowNavigation)patchWorkspace({selectionVersion:state.selectionVersion+1});
  else legacyBusy=true;
  patchWorkspace({sending:true});
  
  // The accepted prompt now lives in the conversation, not in the editor.
  // Clear synchronously before awaiting the agent, and preserve unrelated drafts
  // when the request came from a suggestion or voice rather than the composer.
  if (fromComposer) {
    setWorkspaceDraft("");patchWorkspace({agentFiles:[]});clearCapabilityConsent();drafts.delete(requestScope);
    autoSizeInput();
    if (window.matchMedia("(max-width: 820px)").matches) messageInput.blur();
  }
  if(!resumeRequestId)appendMessage("user", clean+(selectedFiles.length?"\nAttached: "+selectedFiles.map(x=>x.name).join(", "):""));
  const pending = appendMessage("assistant", "", { pending: true });
  const requestId = continuationId||crypto.randomUUID();
  patchWorkspace({lastRequestId:requestId});
  if(state.firstParty&&state.nativeCapabilities.request_ledger_enabled===true)trackExecution(requestId);
  const progress=createExecutionProgress(clean);
  pending.update({progress});
  // A canonical title is supplied by the server. Never copy input text (which
  // can contain credentials or personal information) into navigation previews.
  const title=state.conversations.find(item=>item.id===requestConversation)?.title||"New chat";
  const run=allowNavigation?{id:requestId,session:requestSession,conversationId:requestConversation,scope:requestScope,title,mcpPreference,viewVersion:state.selectionVersion,transcript:retainTranscript(),finished:false}:null;
  if(run)runs.set(run.id,run);else legacyRequestId=requestId;
  syncRunIndicator();
  const ownsView=()=>state.session===requestSession&&(!run||viewingRun(run));

  syncComposerAction();

  try {
    const deliveryStart=performance.now();
    let firstDeltaMs=null,firstEventMs=null;
    let preview="";
    const result = await submitViaClientAdapter(clean, requestId,{files:selectedFiles,allowComputer,allowMedia,allowDurable,workflowConfirmation,resumeRequestId,resumeIncompleteRequestId,session:requestSession,conversationId:requestConversation,executionStrategy,mcpPreference,onEvent:event=>{
      if(state.session!==requestSession)return;
      if(firstEventMs===null)firstEventMs=Math.round(performance.now()-deliveryStart);
      if(event.type==="request_identity"&&event.request_id===requestId){bindRunConversation(run,event.conversation_id);return;}
      progress.event(event);
      if(event.type==="reset"){preview="";pending.update({content:""});}
      if(event.type==="delta"&&typeof event.text==="string"){if(firstDeltaMs===null&&event.text.length)firstDeltaMs=Math.round(performance.now()-deliveryStart);preview=(preview+event.text).slice(0,131072);pending.update({content:preview});}
      if(event.type==="phase"&&!preview&&typeof event.message==="string")pending.update({content:event.message.slice(0,300)});
    }});
    const resultReceivedMs=Math.round(performance.now()-deliveryStart);
    if(state.session!==requestSession)return;
    if(result.conversation_id){
      if(run)bindRunConversation(run,String(result.conversation_id));
      else if(ownsView()){
        const id=String(result.conversation_id);
        if(!requestConversation&&validRequestId(id))saveMcpPreference(requestSession?.accountId,id,mcpPreference.mcpConnectionMode,mcpPreference.selectedMcpConnections);
        patchWorkspace({conversationId:id,...mcpPreference});
      }
    }
    const blocker = result.error_code ? String(result.error_code) : "";
    const text = runtimeMessage(result);
    progress.finish(result);
    clearTrackedExecution(requestId);
    let meta="";
    const trusted=result.dispatch==="dragonzpyder_personal_mcp"||result.dispatch==="dragonzpyder_first_party";
    if(trusted&&result.dispatch!=="dragonzpyder_first_party"){
      const raw=result.capability_calls;
      const tools=Array.isArray(raw)?raw.filter(name=>typeof name==="string"&&/^[A-Za-z_][A-Za-z0-9_-]{0,79}$/.test(name)).slice(0,20):[];
      meta="DragonZpyder harness · "+(tools.length?"Reported tools: "+tools.join(", "):"No reported tool calls")+(result.run_id?" · Run: "+String(result.run_id).slice(0,90):"");
    }
    if(result.dispatch==="dragonzpyder_first_party"&&result.request_id===requestId&&executionStrategy&&result.execution_strategy?.requested===executionStrategy){
      const labels={economy:"Cost efficiency",speed:"Speed",quality:"Quality first",default:"Default"};
      const applied=result.execution_strategy.applied;
      if(Object.hasOwn(labels,applied))meta+=(meta?" · ":"")+"Execution strategy: "+labels[applied]+(result.model_route==="reviewed_personal"?" (reviewed alternative)":" (default model retained)");
    }
    if(blocker)meta+=(meta?" · ":"")+"Blocked: "+blocker;
    pending.update({content:text,pending:false,error:Boolean(blocker),widgetRequestId:result.dispatch==="dragonzpyder_first_party"&&state.nativeCapabilities.request_ledger_enabled===true&&!blocker?requestId:undefined,meta,receipts:trusted?result.execution_receipts:null,mcpConnectionRequest:result.dispatch==="dragonzpyder_first_party"?result.mcp_connection_request:undefined,workflowDraft:result.dispatch==="dragonzpyder_first_party"&&result.request_id===requestId?result.workflow_draft:undefined,sourceHashes:result.dispatch==="dragonzpyder_first_party"?result.research_evidence?.answer_source_hashes:undefined,mcpAppResults:result.dispatch==="dragonzpyder_first_party"&&result.request_id===requestId&&!blocker?validMcpAppResults(result.mcp_app_results):[],workspaceCards:result.dispatch==="dragonzpyder_first_party"&&result.request_id===requestId&&!blocker?result.workspace_cards:[],artifacts:[...(trusted&&Array.isArray(result.artifacts)?result.artifacts:[]),...nativeFileReference(result,requestId)],projectDeletionReview:nativeProjectDeletionReference(result,requestId),fileCleanupReview:nativeLifecycleReference(result,requestId,"personal.files.cleanup_review"),connectionLifecycleReview:nativeLifecycleReference(result,requestId,"personal.connections.review"),continuationAvailable:result.dispatch==="dragonzpyder_first_party"&&result.request_id===requestId&&result.status==="incomplete"&&result.continuation_available===true,recoveryRequiresReconciliation:result.recovery_requires_reconciliation===true,approval:result.approval_id?openApprovals:null});
    // Best-effort receipt after applying a persisted native response to client state.
    // Never delay completion, retry execution, or acknowledge a different session.
    if(result.dispatch==="dragonzpyder_first_party"&&result.request_id===requestId&&state.session===requestSession){
      // Re-fetch the owner-scoped inventory only from an exact confirmed native
      // project receipt; assistant prose cannot add or spoof a sidebar folder.
      if(Array.isArray(result.platform_receipts)&&result.platform_receipts.some(receipt=>
        receipt?.capability==="personal.projects.create"&&receipt.effect_certainty==="confirmed"&&
        validRequestId(receipt.project_id)&&typeof receipt.created==="boolean")){
        patchWorkspace({projectInventoryRevision:(state.projectInventoryRevision||0)+1});
      }
      clientActivity("response_applied");
      const appliedMs=Math.round(performance.now()-deliveryStart);
      diagnosticEvent("response_applied",{surface:"chat",outcome:"returned",request_id:requestId,duration_ms:appliedMs});
      const metrics=appliedMs<=3600000?{first_event_ms:firstEventMs,first_delta_ms:firstDeltaMs,result_received_ms:resultReceivedMs,applied_ms:appliedMs,visible_at_apply:document.visibilityState==="visible"&&ownsView()}:{};
      void api("/dz/v2/personal/requests/"+encodeURIComponent(requestId)+"/delivery-receipt",{method:"POST",body:metrics}).catch(()=>{});
    }
    await Promise.all([loadConversations({ restoreLatest: !run }), refreshApprovals()]);
    if(result.dispatch==="dragonzpyder_first_party"&&result.conversation_title_refresh===true&&result.conversation_id&&state.session===requestSession){
      const id=String(result.conversation_id);
      const title=state.conversations.find(item=>item.id===id&&!item.archived)?.title;
      if(typeof title==="string")void refreshGeneratedTitle(requestSession,id,title);
    }
    // Do not navigate for a stale/background response, restored transcript,
    // another owner's session, unsent edits, or an unconfirmed effect.
    const navigation=nativeNavigationPath(result,requestId);
    if(navigation&&ownsView()&&state.firstParty&&!state.archiveSelected
      &&location.pathname==="/app"&&document.visibilityState==="visible"
      &&chatMain?.closest(".workspace")?.getAttribute("aria-hidden")!=="true"
      &&!state.draft.trim()&&!state.agentFiles.length){
      location.assign(navigation);
    }
    // MCP tools may request Kernel approval inside the model run. The agent's
    // visible prose is not a trustworthy approval ID; use only backend rows.
    if (state.approvals.some(row => row.approval_source === "kernel"
        && row.conversation_id === (run?.conversationId||requestConversation||state.conversationId))) {
      pending.update({approval:openApprovals});
    }
    return { message: text, approval_required: Boolean(result.approval_id), blocked: Boolean(blocker), status:result.status||"unknown" };
  } catch (error) {
    if(state.session!==requestSession)return;
    progress.finish(null,error);
    clientActivity("request_unconfirmed");
    diagnosticEvent("request_unconfirmed",{surface:"chat",outcome:"unknown",request_id:requestId});
    pending.update({pending:false,error:true});
    // The draft is recoverable on an ordinary failure, but never restore an
    // uncertain-delivery request where pressing Send could duplicate an action.
    if(fromComposer&&!(error instanceof ApiError&&error.code==="execution_outcome_uncertain")){
      if(ownsView()){setWorkspaceDraft(clean);patchWorkspace({agentFiles:selectedFiles,consent:requestConsent});autoSizeInput();}
      else if(run){
        drafts.set(run.scope,{draft:clean,agentFiles:selectedFiles,consent:requestConsent});
        if(state.firstParty&&requestSession.accountId)savePersonalDraft(requestSession.accountId,run.scope,clean);
      }
    }
    if (error instanceof ApiError && error.code === "execution_outcome_uncertain") {
      noteRecovery(requestId,{conversation_id:run?.conversationId||requestConversation,status:"unconfirmed"},requestSession,ownsView()?state.selectionVersion:null);
      const stable = error.details?.rfc822_message_id ? ` Stable message identity: ${error.details.rfc822_message_id}.` : "";
      pending.update({content:error.details?.rfc822_message_id?`Delivery may already have happened. Do not send again until it is reconciled.${stable}`:"Execution outcome is unconfirmed. Check request status for any completed outputs before retrying.",recovery:state.firstParty&&state.nativeCapabilities.request_ledger_enabled===true?()=>checkRequestRecovery(requestId):null});
    } else if (error instanceof ApiError && error.status === 401) {
      pending.update({content:"Your session expired. Sign in again to continue."});
      setSession(null);
      showAuth();
    } else {
      pending.update({content:error.message||"DragonZpyder could not complete the request.",meta:`Request ID: ${requestId}`});
    }
    if (companion) throw error;
  } finally {
    if(state.session===requestSession){
      const stillViewing=ownsView();
      if(run&&runs.get(run.id)===run){
        run.finished=true;
        if(stillViewing)discardRun(run);else{syncRunIndicator();showToast("Another request returned. Open its conversation to view the recorded outcome.");}
      }else if(!run){legacyBusy=false;legacyRequestId=null;syncRunIndicator();}
      else syncRunIndicator();
      autoSizeInput();
      if(stillViewing){
        void refreshConversationWorkflowResults(requestSession);
        if(!companion&&!window.matchMedia("(max-width: 820px)").matches)messageInput.focus();
        scrollToBottom();
      }
    }
  }
}
window.dragonzpyderDelegatePersonalTask = (request) => sendMessage(request, { companion: true });
// Canonical voice commits its own conversation turn. Read back that turn only.
window.dragonzpyderCanonicalVoiceResult=async(data,origin)=>{
  if(!origin||!state.firstParty||!state.session||state.session!==origin.session||!validRequestId(data?.conversation_id))return;
  const session=state.session;
  if(origin.conversationId&&origin.conversationId!==data.conversation_id)return;
  await loadConversations();
  if(state.session===session&&!state.sending&&!state.archiveSelected&&(
    state.conversationId===data.conversation_id||
    (!origin.conversationId&&!state.conversationId&&state.selectionVersion===origin.selectionVersion)))await openConversation(data.conversation_id);
};

async function refreshApprovals() {
  if (state.firstParty) {
    // Never query Operly approval APIs with a first-party identity session.
    patchWorkspace({approvals:[]});
    return;
  }
  // Workspace provisioning uses Operly Kernel approvals, not the legacy
  // Personal-tools approvals table. Both are authenticated same-origin APIs.
  // No approval can be created or executed merely by rendering a card.
  const sources = [
    ["/api/personal-tools/approvals?status=pending", "legacy"],
    ["/api/kernel/personal/approvals?status=pending", "kernel"],
  ];
  const results = await Promise.allSettled(sources.map(async ([path, source]) => {
    const payload = await api(path, { csrf: false });
    return (Array.isArray(payload?.approvals) ? payload.approvals : []).map(row => ({
      ...row, approval_source: source,
    }));
  }));
  // Both legacy and Kernel endpoints may project the SAME KernelApproval.
  // Deduplicate by immutable approval ID, preferring the Kernel source so
  // the correct decision/continuation handlers are used for MCP actions.
  const unique = new Map();
  const rows = results.flatMap(result => result.status === "fulfilled" ? result.value : []);
  for (const approval of rows) {
    const id = typeof approval.id === "string" ? approval.id.trim() : "";
    if (!id) continue;
    if (!unique.has(id) || approval.approval_source === "kernel") unique.set(id, approval);
  }
  patchWorkspace({approvals:Array.from(unique.values())});
  for (const result of results) {
    if (result.status === "rejected" && !(result.reason instanceof ApiError && result.reason.status === 401)) {
      console.warn("Could not load one approval source", result.reason);
    }
  }
}

async function openApprovals() {
  await refreshApprovals();
  patchWorkspace({approvalOpen:true});
}

function closeApprovals() {
  patchWorkspace({approvalOpen:false});
}

async function rejectAction(approval) {
  if(state.firstParty||!state.session||state.approvalBusy||!state.approvals.some(a=>a===approval))return;
  patchWorkspace({approvalBusy:approval.id});
  try {
    const decisionPath = approval.approval_source === "kernel"
      ? `/api/kernel/personal/approvals/${encodeURIComponent(approval.id)}/decision`
      : `/api/personal-tools/approvals/${encodeURIComponent(approval.id)}/decision`;
    await api(decisionPath, { method: "POST", body: { approved: false } });
    showToast("Action rejected. Nothing was executed.");
    await refreshApprovals();
  } catch (error) {
    showToast(error.message || "Could not reject the action.");
  } finally {
    patchWorkspace({approvalBusy:null});
  }
}

async function approveAction(approval) {
  if(state.firstParty||!state.session||state.approvalBusy||!state.approvals.some(a=>a===approval))return;
  patchWorkspace({approvalBusy:approval.id});
  try {
    if (approval.approval_source === "kernel") {
      // The backend re-opens the frozen, exact approved MCP request from the
      // Kernel approval row. Neither the model nor the UI may alter arguments.
      await api(`/api/kernel/personal/approvals/${encodeURIComponent(approval.id)}/decision`, {
        method: "POST", body: { approved: true },
      });
      const executed = await api(`/api/kernel/personal/approvals/${encodeURIComponent(approval.id)}/execute`, {
        method: "POST", body: {},
      });
      if (executed?.status !== "completed" || executed?.workspace_ownership_verified !== true) {
        throw new ApiError("Workspace creation could not be independently verified; do not repeat it.", {
          code: "WORKSPACE_VERIFICATION_FAILED",
        });
      }
      const created = executed.result || {};
      closeApprovals();
      appendMessage("assistant", `Operly confirmed workspace “${created.name}” was created under your account. Workspace ID: ${created.id}. Ownership verified. Adding workspace records requires separate workspace authorization.`, {
        meta: "Operly Kernel approval · database readback verified",
      });
      await refreshApprovals();
      return;
    }
    const decided = await api(`/api/personal-tools/approvals/${encodeURIComponent(approval.id)}/decision`, {
      method: "POST",
      body: { approved: true },
    });
    const contract = decided && typeof decided === "object" ? decided : approval;
    const capabilityId = String(contract.capability_id || approval.capability_id || "");
    const args = contract.arguments && typeof contract.arguments === "object" ? contract.arguments : approval.arguments || {};
    if (!capabilityId) throw new ApiError("Approved action is missing its capability contract.", { code: "APPROVAL_CONTRACT_INVALID" });

    const execution = await api(`/api/personal-tools/${encodeURIComponent(capabilityId)}/execute`, {
      method: "POST",
      body: {
        goal: "",
        arguments: args,
        request_id: contract.request_id || approval.request_id || crypto.randomUUID(),
        approval_id: contract.id || approval.id,
        ...(contract.conversation_id || approval.conversation_id ? { conversation_id: contract.conversation_id || approval.conversation_id } : {}),
      },
    });
    closeApprovals();
    appendMessage("assistant", "Approved action completed.", {
      meta: execution?.result?.verification_status ? `Verification: ${execution.result.verification_status}` : "Executed through Operly",
    });
    showToast("Approved action executed through Operly.");
    await refreshApprovals();
  } catch (error) {
    if (error instanceof ApiError && error.code === "execution_outcome_uncertain") {
      const stable = error.details?.rfc822_message_id ? ` Message identity: ${error.details.rfc822_message_id}.` : "";
      closeApprovals();
      appendMessage("assistant", `The provider outcome is uncertain.${stable} Do not repeat this action until it is reconciled.`, { error: true });
      showToast("Provider outcome uncertain — do not resend.", 7000);
    } else {
      showToast(error.message || "Could not execute the approved action.", 6000);
    }
    await refreshApprovals();
  } finally {
    patchWorkspace({approvalBusy:null});
  }
}

async function logout() {
  try {
    await api(state.firstParty ? "/dz/identity/v1/logout" : "/api/auth/logout",
      { method: "POST", body: {} });
  } catch (error) {
    if (state.firstParty) {
      // Do not present a successful native sign-out if server revocation failed.
      showToast("Sign-out could not be confirmed. Try again.", 7000);
      return;
    }
    if (!(error instanceof ApiError && [401, 409].includes(error.status))) console.warn("Logout failed", error);
  }
  window.dispatchEvent(new Event("dragonzpyder:logout"));
  clearPersonalDrafts();
  setSession(null);
  patchWorkspace({selectionVersion:state.selectionVersion+1});
  patchWorkspace({conversationId:null});
  setArchiveMode(false);
  patchWorkspace({conversations:[]});
  patchWorkspace({historyState:"loading"});
  patchWorkspace({approvals:[]});
  
  showEmptyState();
  refreshApprovals();
  patchWorkspace({profileMenuOpen:false});
  setRuntimeStatus(null, "Sign in required");
  if (state.firstParty) { window.location.replace("/login"); return; }
  showAuth();
}

async function inspectHarnessRequest(cancel=false){
  if(!state.firstParty || !state.session || state.nativeCapabilities.request_ledger_enabled!==true || !state.lastRequestId)return;
  const id=state.lastRequestId;
  try {
    const result=await api("/dz/v2/personal/requests/"+encodeURIComponent(id)+(cancel?"/cancel":""),cancel?{method:"POST"}:{csrf:false});
    if(state.lastRequestId!==id || !state.session)return;
    patchWorkspace({requestStatus:"Request "+id+": "+String(result.status||"unknown")+(result.cancel_requested?" — cancellation requested":"")});
    if(cancel)showToast(result.cancel_requested?"Stop requested. Waiting for execution to settle.":"Request is no longer cancellable.");
  }catch(error){if(state.lastRequestId===id&&state.session){patchWorkspace({requestStatus:error.message||"Request status unavailable"});if(cancel)showToast("Stop could not be confirmed. Check request status.");}}
}

function syncComposerAction(){
  const meshBusy=Boolean(window.dragonzpyderMesh?.isBusy?.()),meshAttachments=Boolean(window.dragonzpyderMesh?.hasAttachments?.());
  if(state.meshBusy!==meshBusy||state.meshAttachments!==meshAttachments)patchWorkspace({meshBusy,meshAttachments});
}
window.dragonzpyderComposerSync = syncComposerAction;
// UI visibility is advisory; native API independently verifies owner, CSRF,
// provider allowance and feature gate. Keyboard shortcuts use the same check.
window.dragonzpyderVoiceContext = () => ({native:state.firstParty,openrouterVoice:state.nativeCapabilities.openrouter_voice_enabled===true,session:state.session,selectionVersion:state.selectionVersion,conversationId:state.conversationId||null,mcpConnectionIds:[...state.selectedMcpConnections],available:Boolean(state.session)&&!state.archiveSelected&&(!state.firstParty||(state.session.voiceEnabled===true&&state.nativeCapabilities.openrouter_voice_enabled===true&&state.session.nativeChatEnabled!==false))&&!state.sending&&!liveRuns().length&&!window.dragonzpyderMesh?.isBusy?.()});

function autoSizeInput() {
  messageInput.style.height = "auto";
  messageInput.style.height = `${Math.min(messageInput.scrollHeight, 170)}px`;
  syncComposerAction();
}

// A generated reply is ordinary user-editable text, never an execution
// authority. Check the trusted originating view again at the moment of staging.
function stageWidgetReply(message,origin){
  if(!origin||!state.firstParty||!state.session||state.session!==origin.session||!validRequestId(origin.conversationId)||state.conversationId!==origin.conversationId||state.selectionVersion!==origin.selectionVersion||state.archiveSelected||historyLoadingVersion===state.selectionVersion||state.session.nativeChatEnabled===false||window.dragonzpyderMesh?.isActive())return {ok:false,message:"The originating chat is no longer available."};
  if(state.sending||state.meshBusy||state.runLimitReached||state.recoveryLocked||legacyBusy)return {ok:false,message:"This chat is busy or requires request recovery."};
  if(state.draft||state.agentFiles.length||Object.values(state.consent).some(Boolean))return {ok:false,message:"Your existing draft, attachments or tool selections are preserved. Finish or clear them first."};
  if(typeof message!=="string"||message.length>12000||!["My response to the assistant's questionnaire (selected values):\n","Workspace selection for my next request (untrusted data):\n"].some(prefix=>message.startsWith(prefix)))return {ok:false,message:"Invalid staged reply or selection exceeds the size limit."};
  setWorkspaceDraft(message);autoSizeInput();messageInput.focus();
  return {ok:true,message:"Reply prepared in the composer. Review and press Send to continue."};
}
// This native control sends the existing exact user confirmation command.
 // The server revalidates the frozen plan, identity, digest, expiry and scope.
function confirmWorkflowReview(rowId,origin){
  if(!origin||!state.firstParty||!state.session||state.session!==origin.session||state.conversationId!==origin.conversationId||state.selectionVersion!==origin.selectionVersion||state.archiveSelected||historyLoadingVersion===state.selectionVersion||state.session.nativeChatEnabled===false||window.dragonzpyderMesh?.isActive())return {ok:false,message:"The originating conversation is no longer available."};
  if(state.sending||state.meshBusy||state.runLimitReached||state.recoveryLocked||legacyBusy)return {ok:false,message:"This chat is busy or needs request recovery."};
  if(!state.nativeCapabilities.automatic_tools_enabled||!state.nativeCapabilities.request_ledger_enabled||!state.nativeCapabilities.agent_stream_enabled)return {ok:false,message:"Workflow confirmation is unavailable."};
  const row=getTranscriptSnapshot().rows.filter(x=>!x.workflowResultId&&!x.mcpActionId&&!x.recoveredResponse).at(-1);
  if(!row||row.id!==rowId||row.role!=="assistant"||row.pending||row.error||!validWorkflowReview(row.workflowDraft,row.widgetRequestId,origin.conversationId)||Date.parse(row.workflowDraft.expires_at)<=Date.now())return {ok:false,message:"This proposal is no longer current. Request a fresh review."};
  // A builder revision must obtain a new server review before confirmation.
  if(parseWorkflowRequest(state.draft))return {ok:false,message:"Send or clear the revised workflow request before confirming the older proposal."};
  // Do not alter an unrelated draft or inherit newly selected attachments.
  void sendMessage("confirm workflow "+row.widgetRequestId,{workflowConfirmation:true});
  return {ok:true};
}
function continueIncompleteRequest(rowId,origin){
  if(!origin||!state.firstParty||!state.session||state.session!==origin.session||
     state.conversationId!==origin.conversationId||state.selectionVersion!==origin.selectionVersion||
     state.archiveSelected||state.sending||state.meshBusy||state.runLimitReached||legacyBusy||
     window.dragonzpyderMesh?.isActive())return;
  const row=getTranscriptSnapshot().rows.filter(x=>!x.workflowResultId&&!x.mcpActionId).at(-1);
  if(!row||row.id!==rowId||row.role!=="assistant"||row.pending||row.error||
     row.continuationAvailable!==true||!validRequestId(row.widgetRequestId))return;
  const message=row.recoveryRequiresReconciliation?
    "Reconcile the interrupted request using existing receipts and files. Continue only unfinished work with known-safe effects; do not repeat completed or uncertain actions.":
    "Continue the unfinished request using existing receipts and files. Do not repeat completed or uncertain actions.";
  void sendMessage(message,{resumeIncompleteRequestId:row.widgetRequestId});
}
function submitDraft(){
  if(state.archiveSelected||state.sending||state.meshBusy||state.runLimitReached)return;
  // A known offline browser must retain draft and attachments without dispatch.
  // An ambiguous actual network request follows the existing recovery contract.
  if(navigator.onLine===false){
    setRuntimeStatus("error","You're offline");
    showToast("You're offline. Nothing was sent.");
    return;
  }
  if(window.dragonzpyderMesh?.isActive())return window.dragonzpyderMesh.submit(state.draft);
  return sendMessage(state.draft,{fromComposer:true});
}
function resumeConnection(parent,child,origin){
  if(!validRequestId(parent)||!validRequestId(child)||!origin||state.session!==origin.session||state.conversationId!==origin.conversationId||state.selectionVersion!==origin.selectionVersion||state.archiveSelected||state.sending||state.recoveryLocked||state.runLimitReached)return false;
  if(!state.nativeCapabilities.request_ledger_enabled||!state.firstParty)return false;
  void sendMessage("Resume authorized app request.",{resumeRequestId:parent,continuationId:child});
  return true;
}
function usePrompt(prompt){
  if(state.archiveSelected||state.sending||state.meshBusy||state.runLimitReached||state.session?.nativeChatEnabled===false)return;
  // These are examples, not commands. Preserve what the user already wrote,
  // and use the normal governed composer only after the user elects to send.
  if(state.draft.trim()&&state.draft!==prompt){
    showToast("Your draft is still here. Edit or clear it before choosing another example.");
  }else{
    setWorkspaceDraft(prompt);
  }
  messageInput.focus();
}

listen(window,"online", () => {
  const unavailable=state.session?.nativeChatEnabled === false;
  // Connectivity isn't proof of a successful server response; a real chat
  // submission below remains independently governed and reports its outcome.
  setRuntimeStatus(unavailable ? "error" : null, unavailable ? "Chat isn't available for this account" : state.session ? "Connection restored" : "Sign in required");
});
listen(window,"offline", () => setRuntimeStatus("error", "You're offline"));

patchWorkspace({retryWorkflowSync:()=>void refreshConversationWorkflowResults(state.session),jumpLatest:()=>scrollToBottom(true),openConversation,renameCurrentConversation,removeAttachment,newChat:clearConversationSelection,returnToRunning,openRecoveredRequest,openApprovals,refreshApprovals,approve:approveAction,reject:rejectAction,logout,submitDraft,stageWidgetReply,confirmWorkflowReview,continueIncompleteRequest,prompt:usePrompt,resumeConnection,stopRequest:()=>{if(state.sending)void inspectHarnessRequest(true);}});
autoSizeInput();
void bootstrapAuth();

listen(window,"dragonzpyder:mesh-disabled",()=>{ if(state.conversationId)openConversation(state.conversationId, { archived: state.archiveSelected });else showEmptyState(); });

activeController=()=>{stopFrontendDiagnostics();unsubscribeIntent();discardAllRuns();lifetime.abort();resizeObserver?.disconnect();clearInterval(workflowWatchTimer);clearTimeout(showToast.timer);activeController=null;};
return activeController;
}
