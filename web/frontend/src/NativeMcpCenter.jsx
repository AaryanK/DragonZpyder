import React, { useCallback, useEffect, useRef, useState } from "react";
import { useModalFocus } from "./WorkspaceControls.jsx";
import { UiIcon, ProviderIcon, providerName } from "./UiIcon.jsx";
import { NativeGoals } from "./NativeGoals.jsx";
import {McpActionReview} from "./McpActionReview.jsx";
import { createPortal } from "react-dom";
import { NativeFileLibrary } from "./NativeFileLibrary.jsx";
import {McpAppPicker} from "./McpAppHost.jsx";
import {NativeMcpWorkspace} from "./NativeMcpWorkspace.jsx";
export { ReadOnlyArtifactPreview, supportsArtifactPreview } from "./NativeFileLibrary.jsx";
import { useWorkspaceState,workspaceState,patchWorkspace,requestJson,setMcpSelection } from "./runtime.jsx";

/** Browser UI for DragonZpyder's own OAuth MCP store. No bearer credentials
 * enter React. Agent tools use only the explicitly selected opaque aliases.
 */
async function nativeRequest(path,options={}){
  if(!path.startsWith("/dz/internal/mcp/"))throw Error("Invalid MCP request");
  try{return await requestJson(path,{...options,firstParty:true});}
  catch(e){
    if(e.name==="AbortError")throw e;
    throw Error(e.status===404?"Connected apps are not available for this request. Core chat is still available.":e.status===401?"Your session expired. Sign in again to manage connected apps.":e.status===503?"Connected apps are temporarily unavailable. Try refreshing.":e.message||"Connection request failed.");
  }
}
const aliasValid=v=>typeof v==="string"&&/^c[a-f0-9]{30}$/.test(v);
const providerValid=v=>typeof v==="string"&&/^[a-z][a-z0-9_-]{1,30}$/.test(v);
const scopesOf=v=>Array.isArray(v)?v.filter(x=>typeof x==="string"&&x.length<=160).slice(0,100):null;
const cleanCatalog=(p,c)=>{
  if(!Array.isArray(p.providers)||!Array.isArray(c.connections)||p.providers.some(x=>!providerValid(x?.provider_id))||c.connections.some(x=>!aliasValid(x?.connection_id)||!providerValid(x.provider_id)||typeof x.status!=="string"))throw Error("Invalid connected apps catalog.");
  return {providers:p.providers.map(x=>({provider_id:x.provider_id,description:typeof x.description==="string"?x.description.slice(0,320):"",requested_scopes:scopesOf(x.requested_scopes),interactive_views:x.interactive_views===true,native_tools:x.native_tools===true})),
    connections:c.connections.map(x=>({connection_id:x.connection_id,provider_id:x.provider_id,label:typeof x.label==="string"?x.label.slice(0,160):"",status:x.status==="active"||x.status==="expired"||x.status==="revoked"?x.status:"unknown",automatic_chat:x.automatic_chat===true,automatic_actions:x.automatic_chat===true&&x.automatic_actions===true,scopes:scopesOf(x.scopes),expires_at:typeof x.expires_at==="string"&&Number.isFinite(Date.parse(x.expires_at))?x.expires_at:null}))};
};
// Exact reviewed Google OAuth permissions. Unknown permissions are not selectable;
// do not infer read access from a substring or request an entire provider grant.
const googleScopePrefix="https://www.googleapis.com/auth/";
const googleScopeInfo=Object.freeze({
  "gmail.readonly":[false,"Read email, drafts, labels and settings"],
  "gmail.compose":[true,"Create, edit and send drafts or email"],
  "gmail.modify":[true,"Read and change email, labels and inbox state (including trash)"],
  "gmail.settings.basic":[true,"Read and change basic Gmail settings"],
  "drive.readonly":[false,"View and download your Drive files"],
  "drive.file":[true,"Create files and access or edit files used with this app"],
  "documents.readonly":[false,"View Google documents"],
  "documents":[true,"View, create, edit and delete Google documents"],
  "spreadsheets.readonly":[false,"View Google spreadsheets"],
  "spreadsheets":[true,"View, create, edit and delete Google spreadsheets"],
  "presentations.readonly":[false,"View Google presentations"],
  "presentations":[true,"View, create, edit and delete Google presentations"],
  "calendar.calendarlist.readonly":[false,"View calendars you subscribe to"],
  "calendar.events.freebusy":[false,"View your availability"],
  "calendar.events.readonly":[false,"View events on your calendars"],
  "calendar.events":[true,"View and edit events on your calendars"],
  "directory.readonly":[false,"View your organization's directory"],
  "userinfo.profile":[false,"View basic profile information"],
  "contacts.readonly":[false,"View your contacts"],
  "tasks.readonly":[false,"View your tasks and task lists"],
  "tasks":[true,"Create, edit, organize and delete your tasks"],
  "chat.spaces.readonly":[false,"View Chat spaces"],
  "chat.memberships.readonly":[false,"View Chat space members"],
  "chat.messages.readonly":[false,"View Chat messages"],
  "chat.messages.create":[true,"Create and send Chat messages"],
  "chat.users.readstate":[true,"View and change your Chat read state"],
  "chat.users.spacesettings":[true,"View and change your Chat space notification settings"]
});
const googleAppDescription=Object.freeze({
  googlegmail:"Find messages and catch up on email.",googledrive:"Find and work with your files.",googledocs:"Read and work on documents.",
  googlesheets:"Analyze and work with spreadsheets.",googleslides:"Read and work on presentations.",googlecalendar:"Check availability and appointments.",
  googlepeople:"Find contacts and profiles.",googletasks:"View and organize your to-do lists.",googlechat:"Find conversations and messages."
});
const scopeName=scope=>scope.startsWith(googleScopePrefix)?scope.slice(googleScopePrefix.length):scope;
const scopeInfo=scope=>scope.startsWith(googleScopePrefix)&&Object.hasOwn(googleScopeInfo,scopeName(scope))?googleScopeInfo[scopeName(scope)]:null;
const googleProvider=id=>Object.hasOwn(googleAppDescription,id);
const knownGoogleScopes=p=>(p.requested_scopes||[]).filter(scope=>scopeInfo(scope)!==null);
const readGoogleScopes=p=>knownGoogleScopes(p).filter(scope=>!scopeInfo(scope)[0]);
const writeGoogleScopes=p=>knownGoogleScopes(p).filter(scope=>scopeInfo(scope)[0]);
const hasGoogleWrite=scopes=>scopes.some(scope=>scopeInfo(scope)?.[0]===true);
// Compare the server's authorization URL against the exact reviewed request.
// A mismatched or broadened redirect never opens the Google consent screen.
const googleAuthorizationMatches=(url,scopes)=>{
  if(url.origin!=="https://accounts.google.com"||url.username||url.password||url.searchParams.getAll("scope").length!==1)return false;
  const requested=(url.searchParams.get("scope")||"").trim().split(/\s+/).filter(Boolean);
  return requested.length===scopes.length&&new Set(requested).size===requested.length&&requested.every(scope=>scopes.includes(scope));
};

function GooglePermissionChoice({provider,selected,mode,scopes,disabled,onSelect,onMode,onScope}){
  const id=provider.provider_id,name=providerName(id);
  const available=knownGoogleScopes(provider),writeScopes=writeGoogleScopes(provider),readScopes=readGoogleScopes(provider);
  const scopeControl=scope=><label className="dz-google-permission" key={scope}>
    <input type="checkbox" disabled={disabled} checked={scopes.includes(scope)} onChange={e=>onScope(scope,e.target.checked)}/>
    <span><strong>{scopeInfo(scope)[1]}</strong><code>{scopeName(scope)}</code></span>
  </label>;
  return <article className={"dz-google-service"+(selected?" is-selected":"")} data-workspace-provider={id}>
    <label className="dz-google-service-label">
      <ProviderIcon provider={id} size={32}/>
      <span className="dz-google-service-copy"><strong>{name}</strong><small>{googleAppDescription[id]}</small></span>
      <input type="checkbox" aria-label={name} disabled={disabled||!readScopes.length} checked={selected} onChange={e=>onSelect(e.target.checked)}/>
    </label>
    {!readScopes.length&&<p className="dz-google-hint">Read access is not currently available.</p>}
    {selected&&<div className="dz-google-service-config">
      <fieldset className="dz-google-intent"><legend>What can DragonZpyder do?</legend>
        <label><input type="radio" name={"access-"+id} checked={mode==="read"} disabled={disabled} onChange={()=>onMode("read")}/><span><strong>Read only</strong><small>Find and review information, not change it.</small></span></label>
        {writeScopes.length>0&&<label><input type="radio" name={"access-"+id} checked={mode==="write"} disabled={disabled} onChange={()=>onMode("write")}/><span><strong>Read and make requested changes</strong><small>Choose the specific permissions below.</small></span></label>}
      </fieldset>
      {mode==="write"&&<fieldset className="dz-google-scope-list"><legend>Choose additional permissions</legend>{writeScopes.map(scopeControl)}
        {!hasGoogleWrite(scopes)&&<p className="dz-google-hint">No additional permissions selected. Access remains read only.</p>}
      </fieldset>}
      <details className="dz-google-scope-details"><summary>Advanced: exact read permissions ({scopes.filter(s=>scopeInfo(s)?.[0]===false).length})</summary>
        <fieldset className="dz-google-scope-list"><legend>Read permissions</legend>{readScopes.map(scopeControl)}</fieldset>
      </details>
      {available.length!==(provider.requested_scopes||[]).length&&<p className="dz-google-hint">Unrecognized permissions are not requested.</p>}
      {!scopes.length&&<p className="dz-google-hint" role="status">Select at least one permission to continue.</p>}
    </div>}
  </article>;
}

const catalogFor=session=>workspaceState.mcpCatalog?.session===session?workspaceState.mcpCatalog:{session,providers:[],connections:[],status:"idle",lastVerifiedAt:null,error:""};
const statusLabel=status=>({active:"Connected",expired:"Expired",revoked:"Revoked",unknown:"Unknown status"})[status]||"Unknown status";
function ScopeDetails({scopes,requested=false}){
  if(scopes===null)return <small>Scope details unavailable.</small>;
  return <details className="dz-app-scopes"><summary>{requested?"Requested scopes":"Granted scopes"}</summary>{scopes.length?<ul>{scopes.map((scope,i)=><li key={i}>{scopeInfo(scope)&&<span>{scopeInfo(scope)[1]}<br/></span>}<code>{scope}</code></li>)}</ul>:<p>No scope strings were reported. This does not imply unrestricted or absent access.</p>}</details>;
}

// A stored OAuth connection is not proof of usable tools. Only run this
// explicit, owner-triggered metadata probe; never fetch private provider data.
const readinessMessages=Object.freeze({
  mcp_account_unavailable:"This app connection is unavailable. Refresh your connected apps.",
  mcp_connection_revoked:"This app's permission was revoked. Connect it again if you still want to use it.",
  mcp_reconnect_required:"This app's authorization is no longer usable. Connect it again to restore access.",
  mcp_policy_denied:"This request is not permitted by the current access policy.",
  mcp_consent_denied:"Your current permission does not allow automatic use. Review the read-access setting.",
  mcp_scope_mismatch:"The granted permissions do not cover this check. Review the app permissions.",
  mcp_token_refresh_failed:"We couldn't refresh the app's authorization. Try checking again later.",
  mcp_schema_rejected:"The app did not provide a usable tool description. Try checking again later.",
  mcp_catalog_denied:"This tool is not in the approved app catalog.",
  mcp_no_reviewed_read:"No reviewed read tool is available to verify for this connection.",
  mcp_capability_probe_unavailable:"We couldn't verify access right now. Try again later.",
  permission_denied:"The access check was denied, but the exact reason was not recorded."
});
function ConnectionReadiness({account,session,disabled,onReconnect}){
  const [result,setResult]=useState(null),[checking,setChecking]=useState(false);
  const current=useRef(null);
  useEffect(()=>()=>{current.current?.abort();current.current=null;},[]);
  const check=async()=>{
    if(disabled||checking||account.status!=="active"||workspaceState.session!==session)return;
    current.current?.abort();
    const ctrl=new AbortController();current.current=ctrl;setChecking(true);setResult(null);
    const live=()=>current.current===ctrl&&!ctrl.signal.aborted&&workspaceState.session===session;
    try{
      const receipt=await nativeRequest("/dz/internal/mcp/connections/"+encodeURIComponent(account.connection_id)+"/readiness",{method:"POST",body:{},signal:ctrl.signal});
      if(!live())return;
      if(receipt.connection_id!==account.connection_id||receipt.provider_id!==account.provider_id||receipt.check!=="reviewed_read_schema"||receipt.executed!==false||receipt.automatic_chat!==account.automatic_chat||!["ready","failed","unknown"].includes(receipt.status))throw Error("Invalid access check");
      const code=Object.hasOwn(readinessMessages,receipt.error_code)?receipt.error_code:null;
      setResult({status:receipt.status,errorCode:code,reconnect:receipt.reconnect_required===true&&["mcp_connection_revoked","mcp_reconnect_required"].includes(code),checkedAt:new Date().toLocaleTimeString()});
    }catch(e){if(live())setResult({status:"unknown",errorCode:"mcp_capability_probe_unavailable",reconnect:false});}
    finally{if(live()){current.current=null;setChecking(false);}}
  };
  const message=checking?"Checking one approved read tool…":!result?"Tool access not checked.":result.status==="ready"?"One reviewed read tool description verified. No app data was read.":readinessMessages[result.errorCode]||"Couldn't verify app access. The reason is unknown.";
  return <section aria-label={providerName(account.provider_id)+" access check"}>
    <p role="status">{message}{result?.checkedAt&&<small> · Checked at {result.checkedAt}</small>}</p>
    {result?.status==="ready"&&!account.automatic_chat&&<small>Automatic reads are off; this check does not enable them.</small>}
    <button type="button" className="dz-center-small-button" disabled={disabled||checking} onClick={()=>void check()}>{checking?"Checking…":result?"Check again":"Check tool access"}</button>
    {result?.reconnect&&onReconnect&&<><small>You can replace this unusable authorization. Disconnecting will require fresh permission for any linked work.</small><button type="button" className="dz-center-small-button" disabled={disabled||checking} onClick={onReconnect}>Reconnect this app</button></>}
  </section>;
}

/** Provider-owned installation selection is separate from our stored OAuth consent. */
function GitHubSetup({accountId,session,onReady}){
  const [status,setStatus]=useState(null),[checking,setChecking]=useState(true);
  const current=useRef(null);
  const refresh=useCallback(async()=>{
    current.current?.abort();
    const controller=new AbortController();current.current=controller;
    setChecking(true);
    const live=()=>current.current===controller&&!controller.signal.aborted&&workspaceState.session===session;
    try{
      const result=await nativeRequest("/dz/internal/mcp/connections/"+encodeURIComponent(accountId)+"/github-setup",{signal:controller.signal});
      if(!live())return;
      if(result.connection_id!==accountId||result.provider_id!=="github"||!["ready","installation_required","repository_access_required","unknown"].includes(result.status))throw Error("Invalid GitHub setup status");
      let installUrl=null;
      try{const u=new URL(result.installation_url);if(u.origin==="https://github.com"&&!u.username&&!u.password&&!u.search&&!u.hash&&/^\/apps\/[a-z0-9-]+\/installations\/new$/.test(u.pathname))installUrl=u.href;}catch{}
      setStatus({...result,installation_url:installUrl});
    }catch(e){if(live())setStatus({status:"unknown"});}
    finally{if(live())setChecking(false);}
  },[accountId,session]);
  useEffect(()=>{
    setStatus(null);void refresh();
    const focus=()=>void refresh();
    window.addEventListener("focus",focus);
    return ()=>{window.removeEventListener("focus",focus);current.current?.abort();current.current=null;};
  },[refresh]);
  const value=status?.status;
  return <section aria-label="GitHub repository access" className="dz-center-row-body">
    <small role="status">{checking?"Checking GitHub repository access…":value==="ready"?"Repository access verified":value==="installation_required"?"GitHub authorized — app installation required":value==="repository_access_required"?"GitHub installed — repository access required":"GitHub repository access unverified"}</small>
    {!checking&&value!=="ready"&&<><p>GitHub controls which repositories this account may access. Install the app or configure repository access on GitHub, then return here.</p>
      {status?.installation_url&&value==="installation_required"&&<a href={status.installation_url} target="_blank" rel="noopener noreferrer">Install GitHub App</a>}
      <a href="https://github.com/settings/installations" target="_blank" rel="noopener noreferrer">Manage GitHub installations and repositories</a></>}
    <button type="button" disabled={checking} onClick={()=>void refresh()}>Check repository access</button>
    {!checking&&value==="ready"&&onReady&&<button type="button" onClick={onReady}>Continue in chat</button>}
  </section>;
}

// Inline control receives only a server-projected connector requirement.
export function McpConnectionInline({request,origin,parentRequestId}){
  const s=useWorkspaceState();
  const [busy,setBusy]=useState(false),[note,setNote]=useState(""),[githubAlias,setGithubAlias]=useState(null);
  const [googleDraft,setGoogleDraft]=useState(null),[googleDraftMode,setGoogleDraftMode]=useState("read"),[googleDraftScopes,setGoogleDraftScopes]=useState([]);
  const guard=useRef(null);
  const provider=request?.provider_id,mode=request?.mode,alias=request?.connection_id;
  const resume=()=>workspaceState.resumeConnection?.(parentRequestId,request?.resume_id,origin)===true;
  const valid=providerValid(provider)&&(mode==="connect"&&!alias||mode==="enable"&&aliasValid(alias));
  const current=()=>Boolean(origin&&workspaceState.session===origin.session&&workspaceState.conversationId===origin.conversationId&&workspaceState.selectionVersion===origin.selectionVersion&&!workspaceState.archiveSelected);
  useEffect(()=>{
    setGoogleDraft(null);setGoogleDraftMode("read");setGoogleDraftScopes([]);
    return ()=>guard.current?.abort();
  },[origin?.session,origin?.conversationId,origin?.selectionVersion,provider,mode,alias]);
  const googleConnect=mode==="connect"&&googleProvider(provider);
  const inlineScopes=googleDraft?(googleDraftMode==="write"?knownGoogleScopes(googleDraft):readGoogleScopes(googleDraft)).filter(scope=>googleDraftScopes.includes(scope)):[];
  const prepareGoogle=async()=>{
    if(!googleConnect||!valid||!current()||busy||s.sending||guard.current&&!guard.current.signal.aborted)return;
    const controller=new AbortController();guard.current=controller;setBusy(true);setNote("");
    try{
      const [p,c]=await Promise.all([nativeRequest("/dz/internal/mcp/providers",{signal:controller.signal}),nativeRequest("/dz/internal/mcp/connections",{signal:controller.signal})]);
      if(controller.signal.aborted||!current())return;
      const safe=cleanCatalog(p,c),entry=safe.providers.find(x=>x.provider_id===provider);
      if(!entry||!readGoogleScopes(entry).length)throw Error("Read access to this app is not currently available.");
      if(safe.connections.some(a=>a.provider_id===provider&&a.status==="active"))throw Error("An account is already connected. Review access in Connected Apps.");
      setGoogleDraft(entry);setGoogleDraftMode("read");setGoogleDraftScopes(readGoogleScopes(entry));
    }catch(e){if(!controller.signal.aborted&&current())setNote(e.message||"Could not load app permissions.");}
    finally{if(guard.current===controller){guard.current=null;if(current())setBusy(false);}}
  };
  async function connect(){
    if(!valid||!current()||guard.current&&!guard.current.signal.aborted||s.sending||googleConnect&&!inlineScopes.length)return;
    const actions=googleConnect?hasGoogleWrite(inlineScopes):true;
    const popup=mode==="connect"?window.open("about:blank","_blank","popup,width=540,height=700"):null;
    if(mode==="connect"&&!popup){setNote("Allow the sign-in window, then try again.");return;}
    if(popup)try{popup.opener=null;}catch{}
    const controller=new AbortController();guard.current=controller;
    const signal=controller.signal;
    const live=()=>!signal.aborted&&current();
    setBusy(true);setNote("");
    try{
      const [p,c]=await Promise.all([nativeRequest("/dz/internal/mcp/providers",{signal}),nativeRequest("/dz/internal/mcp/connections",{signal})]);
      if(!live())return;
      const catalog=cleanCatalog(p,c);
      if(!catalog.providers.some(x=>x.provider_id===provider))throw Error("This provider is no longer available.");
      let accounts=catalog.connections.filter(x=>x.provider_id===provider&&x.status==="active");
      if(mode==="enable"){
        if(!accounts.some(x=>x.connection_id===alias))throw Error("The requested account is no longer connected.");
        const result=await nativeRequest("/dz/internal/mcp/connections/"+encodeURIComponent(alias)+"/automatic-chat",{method:"POST",body:{enabled:true,actions:true},signal});
        if(result.automatic_chat!==true||result.automatic_actions!==true)throw Error("Account access was not confirmed.");
      }else{
        if(googleConnect&&accounts.length)throw Error("An account is already connected. Review access in Connected Apps.");
        if(accounts.length===1&&accounts[0].automatic_chat&&accounts[0].automatic_actions){
          if(provider==="github"){setGithubAlias(accounts[0].connection_id);setNote("Verify repository access before continuing.");return;}
          if(!resume())setNote("Account already authorized. The original request cannot be resumed here.");
          return;
        }
        if(accounts.length)throw Error("An active account already exists. Use Connected Apps to select or enable it.");
        if(googleConnect&&!inlineScopes.every(scope=>knownGoogleScopes(catalog.providers.find(x=>x.provider_id===provider)).includes(scope)))throw Error("App permissions changed. Review the current catalog before continuing.");
        const start=await nativeRequest("/dz/internal/mcp/connections/"+encodeURIComponent(provider)+"/start",{method:"POST",body:{label:"",automatic_chat:true,automatic_actions:actions,...(googleConnect?{requested_scopes:inlineScopes}:{})},signal});
        if(!live())return;
        const url=new URL(start.authorization_url);
        if(url.protocol!=="https:"||url.username||url.password||googleConnect&&!googleAuthorizationMatches(url,inlineScopes))throw Error("Invalid provider authorization URL.");
        popup.location.replace(url.href);
        setNote("Complete sign-in and grant access in the provider window.");
        let connected=false;
        for(let i=0;i<120&&live();i++){
          await new Promise(resolve=>setTimeout(resolve,2500));
          if(!live())return;
          const result=await nativeRequest("/dz/internal/mcp/connections",{signal});
          accounts=cleanCatalog(p,result).connections.filter(x=>x.provider_id===provider&&x.status==="active");
          if(accounts.length===1&&accounts[0].automatic_chat&&accounts[0].automatic_actions===actions&&(!googleConnect||Array.isArray(accounts[0].scopes)&&accounts[0].scopes.length&&accounts[0].scopes.every(scope=>inlineScopes.includes(scope)))){connected=true;break;}
          if(accounts.length>1)throw Error("Multiple accounts connected. Select the intended one in Connected Apps.");
        }
        if(!connected)throw Error("Connection not confirmed. Check Connected Apps before trying again.");
      }
      if(!live())return;
      if(provider==="github"){
        const id=mode==="enable"?alias:accounts[0]?.connection_id;
        if(!aliasValid(id))throw Error("GitHub account not confirmed.");
        setGithubAlias(id);
        setNote("GitHub account saved. Verify repository access before continuing.");
        return;
      }
      // The original objective and previous receipts remain in the same
      // conversation. Start a fresh authorized turn; do not replay the old request.
      if(popup)try{popup.close();}catch{}
      setNote("Access confirmed. Continuing in this conversation.");
      if(!resume())setNote("Access confirmed. The original request cannot be resumed here; send a new task explicitly.");
    }catch(error){
      if(live())setNote(error.message||"Connection was not confirmed.");
    }finally{
      if(popup)try{popup.close();}catch{}
      if(guard.current===controller){guard.current=null;if(live())setBusy(false);}
    }
  }
  if(!valid||!origin)return null;
  return <section className="approval-inline" aria-label="Connect app to continue">
    <b>{mode==="connect"?"Connect ":"Enable access to "}{providerName(provider)}</b>
    {googleConnect?<><p>Choose what DragonZpyder can access. No additional changes are enabled unless you select them. Google confirms the permissions separately.</p>
      {googleDraft?<div className="dz-google-setup"><GooglePermissionChoice provider={googleDraft} selected={true} mode={googleDraftMode} scopes={inlineScopes}
        disabled={busy||s.sending||s.recoveryLocked} onSelect={()=>{setGoogleDraft(null);setGoogleDraftScopes([]);setGoogleDraftMode("read");}}
        onMode={next=>{setGoogleDraftMode(next);setGoogleDraftScopes(inlineScopes.filter(scope=>scopeInfo(scope)?.[0]===false));}}
        onScope={(scope,checked)=>setGoogleDraftScopes(checked?[...new Set([...inlineScopes,scope])]:inlineScopes.filter(s=>s!==scope))}/>
        <p>{hasGoogleWrite(inlineScopes)?"Selected read and change permissions":"Read-only permissions"} · {inlineScopes.length} selected</p>
        <button type="button" className="approve-btn" disabled={busy||s.sending||s.recoveryLocked||!inlineScopes.length} onClick={()=>void connect()}>{busy?"Checking connection…":"Continue to Google"}</button></div>:
        <button type="button" className="approve-btn" disabled={busy||s.sending||s.recoveryLocked} onClick={()=>void prepareGoogle()}>{busy?"Loading permissions…":"Review app permissions"}</button>}</>:
      <><p>Authorize this account once for requested foreground reads and writes, including live-discovered tools within provider permissions. You can revoke access in Connected Apps. Explicit provider review requirements still apply.</p>
      <button type="button" className="approve-btn" disabled={busy||s.sending||s.recoveryLocked} onClick={()=>void connect()}>{busy?"Checking connection…":mode==="connect"?"Connect and continue":"Enable and continue"}</button></>}
    {note&&<p role="status">{note}</p>}
    {githubAlias&&current()&&<GitHubSetup key={githubAlias} accountId={githubAlias} session={origin.session} onReady={()=>{
      if(current()&&!resume())setNote("Access confirmed. The original request cannot be resumed here; send a new task explicitly.");
    }}/>}
  </section>;
}

export function NativeMcpCenter({ onClose, page = "connections", embedded=false, initialProvider="" }) {
  const [activePage,setActivePage]=useState(["tasks","library","activity"].includes(page)?page:"connections");
  const dialogRef=useRef(null);
  useModalFocus(dialogRef,!embedded);
  useEffect(()=>setActivePage(["tasks","library","activity"].includes(page)?page:"connections"),[page]);
  const workspace=useWorkspaceState(),session=workspace.session;
  const catalog=workspace.mcpCatalog?.session===session?workspace.mcpCatalog:null;
  const providers=catalog?.providers||[],connections=catalog?.connections||[];
  const selection=workspace.selectedMcpConnections;
  const [busy,setBusy]=useState(false),[localError,setError]=useState(""),[success,setSuccess]=useState("");
  const [googleModes,setGoogleModes]=useState({}),[googleSelected,setGoogleSelected]=useState({}),[googleScopes,setGoogleScopes]=useState({});
  const [reviewGoogle,setReviewGoogle]=useState(false);
  const reviewGoogleRef=useRef(null);
  useEffect(()=>{if(reviewGoogle)reviewGoogleRef.current?.focus();},[reviewGoogle]);
  const googleMode=p=>googleModes[p.provider_id]||"read";
  // Derive from both current catalog and chosen intent at the submission boundary.
  const selectedScopes=p=>{
    const allowed=googleMode(p)==="write"?knownGoogleScopes(p):readGoogleScopes(p);
    const chosen=googleScopes[p.provider_id]??readGoogleScopes(p);
    return allowed.filter(scope=>chosen.includes(scope));
  };
  const selectGoogle=(p,checked)=>{
    setReviewGoogle(false);
    setGoogleSelected(old=>({...old,[p.provider_id]:checked}));
    // Deselecting discards draft write consent; a fresh choice starts read-only.
    setGoogleModes(old=>({...old,[p.provider_id]:"read"}));
    setGoogleScopes(old=>({...old,[p.provider_id]:readGoogleScopes(p)}));
  };
  const setGoogleMode=(p,mode)=>{
    setReviewGoogle(false);
    setGoogleModes(old=>({...old,[p.provider_id]:mode}));
    setGoogleScopes(old=>({...old,[p.provider_id]:selectedScopes(p).filter(s=>scopeInfo(s)?.[0]===false)}));
  };
  const setGoogleScope=(p,scope,checked)=>{
    if(!(googleMode(p)==="write"?knownGoogleScopes(p):readGoogleScopes(p)).includes(scope))return;
    setReviewGoogle(false);
    setGoogleScopes(old=>({...old,[p.provider_id]:checked?[...new Set([...selectedScopes(p),scope])]:selectedScopes(p).filter(s=>s!==scope)}));
  };
  const workspaceProviders=providers.filter(p=>googleProvider(p.provider_id)&&!connections.some(a=>a.provider_id===p.provider_id&&a.status==="active"));
  const [appQuery,setAppQuery]=useState(()=>{const p=initialProvider||new URLSearchParams(location.search).get("provider");return providerValid(p)?p:"";});
  const read=useRef(null),mounted=useRef(false),mutation=useRef(null);
  const live=()=>Boolean(session&&workspaceState.session===session&&workspaceState.firstParty);
  const ready=catalog?.status==="ready";
  const stale=catalog?.status==="stale";
  const error=localError||catalog?.error||"";
  const appMatch=(...values)=>values.some(value=>typeof value==="string"&&value.toLowerCase().includes(appQuery.trim().toLowerCase()));
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
  useEffect(()=>{mutation.current=null;setError("");setSuccess("");setGoogleSelected({});setGoogleModes({});setGoogleScopes({});setReviewGoogle(false);},[session]);

  const refresh=useCallback(async()=>{
    if(!session||workspaceState.session!==session||!workspaceState.firstParty)return;
    read.current?.abort();
    const controller=new AbortController();read.current=controller;
    const prior=catalogFor(session);
    const current=()=>read.current===controller&&!controller.signal.aborted&&workspaceState.session===session&&workspaceState.firstParty;
    setBusy(true);setError("");
    patchWorkspace({mcpCatalog:{...prior,status:"loading",error:""}});
    try{
      const [p,c]=await Promise.all([
        nativeRequest("/dz/internal/mcp/providers",{signal:controller.signal}),
        nativeRequest("/dz/internal/mcp/connections",{signal:controller.signal}),
      ]);
      const records=cleanCatalog(p,c);
      if(!current())return;
      const active=new Set(records.connections.filter(x=>x.status==="active").map(x=>x.connection_id));
      setMcpSelection(workspaceState.selectedMcpConnections.filter(id=>active.has(id)));
      patchWorkspace({mcpCatalog:{session,...records,status:"ready",lastVerifiedAt:new Date().toISOString(),error:""}});
    }catch(e){
      if(current())patchWorkspace({mcpCatalog:{...prior,status:prior.lastVerifiedAt?"stale":"unavailable",error:e.message||"Could not read DragonZpyder connections."}});
    }finally{
      if(read.current===controller){read.current=null;if(mounted.current)setBusy(false);}
    }
  },[session]);
  useEffect(()=>{
    if(activePage==="connections")void refresh();
    return ()=>{
      if(!read.current)return;
      read.current.abort();read.current=null;
      if(workspaceState.session===session&&workspaceState.mcpCatalog?.status==="loading"){
        const prior=catalogFor(session);
        patchWorkspace({mcpCatalog:{...prior,status:prior.lastVerifiedAt?"stale":"idle"}});
      }
    };
  },[refresh,activePage,session]);
  const invalidateMutation=()=>{if(!live())return;const prior=catalogFor(session);patchWorkspace({mcpCatalog:{...prior,status:prior.lastVerifiedAt?"stale":"unavailable",error:"Change not confirmed. Refresh accounts before acting again."}});};
  const connect=async(provider,actions=true)=>{
    if(busy||mutation.current||!live()||!ready||!providers.some(p=>p.provider_id===provider))return;
    mutation.current=session;setBusy(true);setError("");setSuccess("");
    try{
      const response=await nativeRequest("/dz/internal/mcp/connections/"+encodeURIComponent(provider)+"/start",{method:"POST",body:{label:"",automatic_chat:true,automatic_actions:actions}});
      let url;try{url=new URL(response.authorization_url);}catch{throw Error("OAuth provider did not supply an approved authorization link.");}
      if(url.protocol!=="https:"||url.username||url.password)throw Error("OAuth provider did not supply an approved authorization link.");
      if(live()&&mounted.current)window.location.assign(url.href);
    }catch(e){invalidateMutation();if(live()&&mounted.current){setError(e.message);setBusy(false);}if(mutation.current===session)mutation.current=null;}
  };
  const stageWorkspaceReconnect=provider=>{
    // Reauthorization is explicit and scoped to this service; never carry a
    // previous batch selection into a reconnect.
    setReviewGoogle(false);setGoogleSelected({[provider]:true});
    setGoogleModes(old=>({...old,[provider]:"read"}));
    setGoogleScopes(old=>{const next={...old};delete next[provider];return next;});
    requestAnimationFrame(()=>{
      const target=dialogRef.current?.querySelector('[data-workspace-provider="'+provider+'"] input');
      target?.focus();
      target?.scrollIntoView({block:"center"});
    });
  };
  const prepareWorkspaceReconnect=provider=>{
    if(busy||mutation.current||!live()||!ready||!workspaceProviders.some(p=>p.provider_id===provider))return;
    stageWorkspaceReconnect(provider);
  };
  const googleQueue=workspaceProviders.filter(p=>googleSelected[p.provider_id]).map(p=>({id:p.provider_id,scopes:selectedScopes(p),actions:hasGoogleWrite(selectedScopes(p))}));
  const canReviewGoogle=googleQueue.length>0&&googleQueue.every(entry=>entry.scopes.length>0);
  const connectWorkspace=async()=>{
    if(busy||mutation.current||!live()||!ready||!reviewGoogle)return;
    const queue=googleQueue;
    if(!queue.length||queue.some(p=>!p.scopes.length))return;
    const popup=window.open("about:blank","_blank","popup,width=540,height=700");
    if(!popup){setError("Allow the authorization popup to continue.");return;}
    try{popup.opener=null;}catch{}
    mutation.current=session;setBusy(true);setError("");setSuccess("");
    let done=0;
    try{
      for(const entry of queue){
        if(!live()||!mounted.current||popup.closed)throw Error("Workspace authorization interrupted.");
        const current=await nativeRequest("/dz/internal/mcp/connections");
        if(current.connections.some(a=>a.provider_id===entry.id&&a.status==="active"))throw Error("An account is already connected. Refresh before continuing.");
        const start=await nativeRequest("/dz/internal/mcp/connections/"+encodeURIComponent(entry.id)+"/start",{method:"POST",body:{label:"",automatic_chat:true,automatic_actions:entry.actions,requested_scopes:entry.scopes}});
        const url=new URL(start.authorization_url);
        if(!googleAuthorizationMatches(url,entry.scopes))throw Error("Invalid Google authorization URL.");
        if(!live()||popup.closed)throw Error("Workspace authorization interrupted.");
        popup.location.replace(url.href);
        setSuccess("Authorize "+providerName(entry.id)+" in the Google window ("+(done+1)+" of "+queue.length+").");
        let confirmed=false;
        for(let i=0;i<120&&live()&&mounted.current&&!popup.closed;i++){
          await new Promise(resolve=>setTimeout(resolve,2500));
          if(!live()||popup.closed)break;
          const result=await nativeRequest("/dz/internal/mcp/connections");
          const matches=result.connections.filter(a=>a.provider_id===entry.id&&a.status==="active");
          if(matches.length>1)throw Error("Multiple accounts returned; select the intended account.");
          if(matches.length===1&&matches[0].automatic_chat===true&&matches[0].automatic_actions===entry.actions&&Array.isArray(matches[0].scopes)&&matches[0].scopes.length&&matches[0].scopes.every(x=>entry.scopes.includes(x))){confirmed=true;break;}
        }
        if(!confirmed)throw Error("Authorization not confirmed for "+providerName(entry.id)+". Completed connections are retained.");
        done++;setGoogleSelected(old=>({...old,[entry.id]:false}));
      }
      setReviewGoogle(false);setSuccess(done+" Workspace services connected. Review their granted permissions below.");
    }catch(e){if(live()&&mounted.current)setError(e.message||"Workspace authorization stopped.");}
    finally{
      try{popup.close();}catch{}
      if(mutation.current===session)mutation.current=null;
      if(live()&&mounted.current){setBusy(false);await refresh();}
    }
  };
  const setAutomatic=async(account,enabled,actions)=>{
    if(busy||mutation.current||!live()||!ready||account.status!=="active")return;
    if(actions===true&&googleProvider(account.provider_id)&&!hasGoogleWrite(account.scopes||[]))return;
    mutation.current=session;setBusy(true);setError("");setSuccess("");
    try{
      const receipt=await nativeRequest("/dz/internal/mcp/connections/"+encodeURIComponent(account.connection_id)+"/automatic-chat",{method:"POST",body:{enabled,...(typeof actions==="boolean"?{actions}: {})}});
      if(receipt.automatic_chat!==enabled||(typeof actions==="boolean"&&receipt.automatic_actions!==(enabled&&actions)))throw Error("Automatic chat access was not confirmed.");
      if(!live())return;
      const prior=catalogFor(session);
      patchWorkspace({mcpCatalog:{...prior,connections:prior.connections.map(x=>x.connection_id===account.connection_id?{...x,automatic_chat:enabled,automatic_actions:enabled&&(typeof actions==="boolean"?actions:x.automatic_actions)}:x)}});
      if(mounted.current)setSuccess(!enabled?"Automatic chat access disabled.":actions?"Foreground writes enabled for user-requested routine operations.": "Chat may use this account for relevant reviewed reads.");
    }catch(e){invalidateMutation();if(live()&&mounted.current)setError("Change not confirmed. Refresh accounts before acting again. "+(e.message||""));}
    finally{if(mutation.current===session)mutation.current=null;if(mounted.current)setBusy(false);}
  };
  const disconnect=async(connection,reconnect=false)=>{
    const confirmation=reconnect?"Disconnect this unusable authorization before reconnecting? Linked tasks and workflows may need fresh permission. You will review the new permissions separately.":"Disconnect this MCP account? This revokes its authorization for future Agent work.";
    if(busy||mutation.current||!live()||!ready||connection.status!=="active"||!window.confirm(confirmation))return;
    mutation.current=session;setBusy(true);setError("");setSuccess("");
    try{
      const receipt=await nativeRequest("/dz/internal/mcp/connections/"+encodeURIComponent(connection.connection_id),{method:"DELETE"});
      if(receipt.disconnected!==true)throw Error("Disconnection not confirmed. Refresh before trying again.");
      if(!live())return;
      // A confirmed local revocation is authoritative even if refresh fails.
      const prior=catalogFor(session);
      setMcpSelection(workspaceState.selectedMcpConnections.filter(id=>id!==connection.connection_id));
      patchWorkspace({mcpCatalog:{...prior,connections:prior.connections.map(x=>x.connection_id===connection.connection_id?{...x,status:"revoked"}:x)}});
      if(mounted.current){
        setSuccess("Disconnected locally; future tool calls are no longer authorized.");await refresh();
        if(reconnect&&live()&&mounted.current&&catalogFor(session).status==="ready"&&!catalogFor(session).connections.some(a=>a.provider_id===connection.provider_id&&a.status==="active"))stageWorkspaceReconnect(connection.provider_id);
      }
    }catch(e){invalidateMutation();if(live()&&mounted.current)setError("Change not confirmed. Refresh accounts before acting again. "+(e.message||""));}
    finally{if(mutation.current===session)mutation.current=null;if(mounted.current)setBusy(false);}
  };
  const toggle=(id,checked)=>{
    if(!live()||!ready||busy||!connections.some(x=>x.connection_id===id&&x.status==="active"))return;
    const selected=workspaceState.selectedMcpConnections;
    if(checked&&selected.length>=10&&!selected.includes(id))return;
    setMcpSelection(checked?[...new Set([...selected,id])]:selected.filter(x=>x!==id));
  };
  const content=<section ref={dialogRef} className={"dz-center-shell"+(embedded?" v4-embedded-center":"")} role={embedded?"region":"dialog"} aria-modal={embedded?undefined:true}
      aria-label={activePage==="library"?"DragonZpyder file library":["tasks","activity"].includes(activePage)?"DragonZpyder Personal goals":"DragonZpyder MCP connections"}>
      {!embedded&&<aside className="dz-center-rail">
        <div className="dz-center-brand"><img src="/brand-icon.png" alt="" width="32" height="32"/><strong>DragonZpyder</strong></div>
        <p className="dz-center-rail-caption">PERSONAL WORKSPACE</p>
        <nav aria-label="Personal capabilities"><button className={activePage==="connections"?"selected":""} aria-current={activePage==="connections"?"page":undefined} type="button" onClick={()=>setActivePage("connections")}><UiIcon name="plug"/> Connected tools</button><button className={activePage==="tasks"?"selected":""} aria-current={activePage==="tasks"?"page":undefined} type="button" onClick={()=>setActivePage("tasks")}><UiIcon name="tasks"/> Tasks &amp; goals</button><button className={activePage==="library"?"selected":""} aria-current={activePage==="library"?"page":undefined} type="button" onClick={()=>setActivePage("library")}><UiIcon name="file"/> Library</button><button type="button" onClick={()=>{const memory=document.getElementById("personal-memory-open");if(memory){onClose();requestAnimationFrame(()=>memory.click());}else location.assign("/app?panel=memory");}}><UiIcon name="idea"/> Personal memory</button><a href="/account"><UiIcon name="user"/> Settings</a></nav>
        <div className="dz-center-rail-foot">External services are optional.</div>
      </aside>}
      <div className="dz-center-content">
        <header className="dz-center-top"><strong>{activePage==="library"?"Files":activePage==="tasks"?(embedded?"Tasks":"Activity"):activePage==="activity"?"Activity":embedded?"Apps":"Connections & tools"}</strong><button type="button" onClick={onClose} aria-label="Close capability center"><UiIcon name="close"/> {embedded?"Back to chat":"Close"}</button></header>
        <div className="dz-center-body">
          {activePage==="library"?<NativeFileLibrary onClose={onClose} dashboard={embedded}/>:["tasks","activity"].includes(activePage)?<NativeGoals dashboard={embedded} activityOnly={activePage==="activity"} onNewTask={embedded?onClose:undefined}/>:<div className={"dz-center-stack"+(embedded?" v4-apps-page":"")}><div className="dz-center-intro"><h2>Connected apps</h2><p>Connect the apps you use every day. Choose what DragonZpyder can read or change when you ask. Google and other app providers control the permissions they grant; automatic chat access cannot expand those permissions. Background work and some actions require separate approval.</p></div>
          {embedded&&<><div className="dz-center-search"><UiIcon name="search"/><input type="search" aria-label="Search apps" placeholder="Search connected accounts or providers" value={appQuery} onChange={e=>setAppQuery(e.target.value)}/></div>{(ready||stale)&&<div className="v4-stat-grid"><article><small>Connected accounts</small><strong>{connections.filter(x=>x.status==="active").length}</strong></article><article><small>Selected for chat</small><strong>{selection.length}</strong></article><article><small>Reviewed providers</small><strong>{providers.length}</strong></article></div>}</>}
          {!session&&<p role="status">A confirmed signed-in DragonZpyder session is required to load connected apps.</p>}
          {session&&!workspace.firstParty&&<p role="alert">Connected apps require a first-party DragonZpyder session.</p>}
          {error&&<div className="dz-center-error" role="alert">{error}</div>}
          {stale&&<p role="status">Last verified accounts are shown. Your selections are preserved; refresh to verify current connection status.</p>}
          {stale&&catalog.lastVerifiedAt&&<p className="dz-center-fineprint">Last verified: {new Date(catalog.lastVerifiedAt).toLocaleString()}</p>}
          {success && <p role="status">{success}</p>}
          {!["connections","tasks","library","activity"].includes(page) && <p>Other legacy workspace controls are not
            available in first-party mode. Business operations remain inside
            the linked provider's explicit MCP permissions.</p>}
          {ready&&<NativeMcpWorkspace accounts={connections.filter(a=>a.status==="active"&&providers.some(p=>p.provider_id===a.provider_id&&p.native_tools))} session={session} scope={workspace.conversationId}/>}
          <div className="dz-center-section-header">
            <h3>Connected to your workspace</h3>
            <button type="button" disabled={busy} onClick={() => void refresh()}>Refresh</button>
          </div>
          {busy&&<p role="status">Checking connections…</p>}{ready&&!busy&&connections.length === 0 && <p>No connected MCP accounts. You can still
            use DragonZpyder's core agent without an Operly account.</p>}
          <div className={embedded?"v4-app-grid":"dz-center-list"}>{connections.filter(account=>!embedded||appMatch(account.label,account.provider_id,providerName(account.provider_id))).sort((a,b)=>embedded?Number(googleProvider(b.provider_id))-Number(googleProvider(a.provider_id)):0).map((account,index,listed) => <React.Fragment key={account.connection_id}>{embedded&&(index===0||googleProvider(account.provider_id)!==googleProvider(listed[index-1].provider_id))&&<h4 className="fe15-app-group">{googleProvider(account.provider_id)?"Google Workspace":"Other connected services"}</h4>}<div className={"dz-center-row"+(embedded?" v4-app-card":"")}>
            <div className={embedded?"v4-app-symbol":"dz-center-provider-symbol"}><ProviderIcon provider={account.provider_id}/>{embedded&&<span>{statusLabel(account.status)}</span>}</div>
            <div className="dz-center-row-body">
              <strong className="fe15-app-name">{providerName(account.provider_id)}</strong>
              <label className="fe15-permission"><input type="checkbox" aria-label={account.label||providerName(account.provider_id)} disabled={busy||!ready||account.status!=="active"||(!selection.includes(account.connection_id)&&selection.length>=10)}
                checked={selection.includes(account.connection_id)}
                onChange={e=>toggle(account.connection_id,e.target.checked)}/>
                {" "} Select for this chat</label>
              <small>{account.label&&account.label!==providerName(account.provider_id)&&account.label!==account.provider_id?account.label+" · ":""}{statusLabel(account.status)}{account.status==="active"?(account.automatic_chat?" · Automatic chat reads enabled":" · Manual access only"):""}</small>
              {account.status==="active"&&<label className="fe15-permission"><input type="checkbox" aria-label={"Allow automatic chat reads for "+(account.label||account.provider_id)} checked={account.automatic_chat} disabled={busy||!ready} onChange={e=>void setAutomatic(account,e.target.checked)}/> Read relevant app data</label>}
              {account.status==="active"&&<label className="fe15-permission"><input type="checkbox" aria-label={"Allow foreground writes for "+(account.label||account.provider_id)} checked={account.automatic_actions} disabled={busy||!ready||googleProvider(account.provider_id)&&!account.automatic_actions&&!hasGoogleWrite(account.scopes||[])} onChange={e=>void setAutomatic(account,e.target.checked||account.automatic_chat,e.target.checked)}/> Make requested changes</label>}
              {account.status==="active"&&googleProvider(account.provider_id)&&!hasGoogleWrite(account.scopes||[])&&<small>Current Google permissions do not grant reviewed change access. Enabling chat access cannot expand Google permissions.</small>}
              {ready&&account.status==="active"&&<ConnectionReadiness key={session+":"+account.connection_id+":"+account.automatic_chat} account={account} session={session} disabled={busy||!ready} onReconnect={googleProvider(account.provider_id)&&providers.some(p=>p.provider_id===account.provider_id)?()=>void disconnect(account,true):null}/>}
              <ScopeDetails scopes={account.scopes}/>
              {ready&&account.status==="active"&&providers.some(p=>p.provider_id===account.provider_id&&p.interactive_views)&&<McpAppPicker key={account.connection_id} alias={account.connection_id} session={session}/> }
              {ready&&account.status==="active"&&account.provider_id==="github"&&<GitHubSetup key={session+":"+account.connection_id} accountId={account.connection_id} session={session}/> }
              {account.expires_at&&<details className="fe15-diagnostics"><summary>Connection details</summary><small>Recorded access-token expiry: {new Date(account.expires_at).toLocaleString()}</small></details>}
            </div>
            {account.status==="active"?<button className="dz-center-small-button" type="button" disabled={busy||!ready} onClick={()=>void disconnect(account)}>Disconnect</button>:
              providers.some(p=>p.provider_id===account.provider_id)&&(!googleProvider(account.provider_id)||workspaceProviders.some(p=>p.provider_id===account.provider_id))&&<button className="dz-center-small-button" type="button" disabled={busy||!ready} onClick={()=>googleProvider(account.provider_id)?prepareWorkspaceReconnect(account.provider_id):void connect(account.provider_id)}>Reconnect (new authorization)</button>}
          </div></React.Fragment>)}</div>
          {workspaceProviders.length>0&&<section className="dz-google-setup" aria-label="Google Workspace setup">
            <header><h3>Connect Google Workspace</h3><p>Choose just the apps you need. Read-only is the default; you decide which changes, if any, DragonZpyder can make when you ask.</p></header>
            <div className="dz-google-services">{workspaceProviders.filter(p=>!embedded||appMatch(p.provider_id,providerName(p.provider_id),p.description)||googleSelected[p.provider_id]).map(p=>
              <GooglePermissionChoice key={p.provider_id} provider={p} selected={googleSelected[p.provider_id]===true}
                mode={googleMode(p)} scopes={selectedScopes(p)} disabled={busy||!ready}
                onSelect={checked=>selectGoogle(p,checked)} onMode={mode=>setGoogleMode(p,mode)}
                onScope={(scope,checked)=>setGoogleScope(p,scope,checked)}/>)}</div>
            {reviewGoogle&&canReviewGoogle?<section className="dz-google-review" aria-label="Review Google permissions" tabIndex={-1} ref={reviewGoogleRef}>
              <h4>Review your access</h4><p>Only these services and permissions will be requested. Google will ask you to confirm each service in a separate consent screen, using the same window. You may grant fewer permissions on Google. No background work is authorized.</p>
              {googleQueue.map(entry=><div className="dz-google-review-item" key={entry.id}><strong>{providerName(entry.id)} · {entry.actions?"Selected changes":"Read only"}</strong><ul>{entry.scopes.map(scope=><li key={scope}>{scopeInfo(scope)[1]} <code>{scopeName(scope)}</code></li>)}</ul></div>)}
              <div className="dz-google-actions"><button className="dz-center-small-button" type="button" disabled={busy} onClick={()=>setReviewGoogle(false)}>Edit permissions</button>
                <button className="dz-google-primary" type="button" disabled={busy||!ready} onClick={()=>void connectWorkspace()}>Continue to Google</button></div>
            </section>:<div className="dz-google-actions"><span role="status">{googleQueue.length===0?"No services selected":googleQueue.length+" service"+(googleQueue.length===1?"":"s")+" selected"}</span>
              <button className="dz-google-primary" type="button" disabled={busy||!ready||!canReviewGoogle} onClick={()=>setReviewGoogle(true)}>Review selected permissions</button></div>}
          </section>}
          <div className="dz-center-section-header"><h3>Available apps</h3></div><p className="dz-center-fineprint">Connecting authorizes reviewed and live-discovered tools for your foreground requests, within the permissions you grant at the provider. You can disable either after connecting. It does not authorize background writes.</p>
          {ready&&!busy&&providers.length === 0 && <p>No reviewed OAuth providers are enabled
            for this deployment.</p>}
          <div className={embedded?"v4-app-grid":"dz-center-list"}>{providers.filter(p=>!googleProvider(p.provider_id)&&(!embedded||appMatch(p.provider_id,p.description,providerName(p.provider_id)))&&!connections.some(a=>a.provider_id===p.provider_id&&a.status==="active")).map(p => <div className={"dz-center-row"+(embedded?" v4-app-card":"")} key={p.provider_id}>
            <div className={embedded?"v4-app-symbol":"dz-center-provider-symbol"}><ProviderIcon provider={p.provider_id}/>{embedded&&<span>Available</span>}</div>
            <div className="dz-center-row-body"><strong>{providerName(p.provider_id)}</strong>
              <small>{p.description || "MCP provider"}</small><ScopeDetails scopes={p.requested_scopes} requested/>
              </div>
            <button className="dz-center-small-button" type="button" disabled={busy||!ready} onClick={() => void connect(p.provider_id)}>Connect</button>
          </div>)}</div>
          {embedded&&!busy&&!error&&appQuery.trim()&&!connections.some(x=>appMatch(x.label,x.provider_id,providerName(x.provider_id)))&&!providers.some(x=>appMatch(x.provider_id,x.description,providerName(x.provider_id)))&&<p role="status">No matching accounts or providers.</p>}
          <McpActionReview/>
          <p className="dz-center-fineprint">Read-only capabilities require a reviewed tool
            policy. Mutating business actions require independent authorization
            and approval. Connecting does not grant all provider permissions.</p></div>}
        </div>
      </div>
    </section>;
  return embedded?content:createPortal(<div className="dz-center-scrim" onMouseDown={e=>{if(e.target===e.currentTarget)onClose();}}>{content}</div>,document.body);
}
