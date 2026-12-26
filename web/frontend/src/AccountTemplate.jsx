import React, {useState,useEffect,useRef,useCallback} from "react";
import {identityRequest as request,patchWorkspace,readMcpPreference,clearMcpSelection} from "./runtime.jsx";
import { NativeMcpCenter } from "./NativeMcpCenter.jsx";
import { WorkspaceCenter } from "./WorkspaceCenter.jsx";
import {clearPersonalDrafts} from "./draft-storage.js";
import { AppearanceSettings } from "./AppearanceSettings.jsx";
import { DiagnosticConsent } from "./DiagnosticConsent.jsx";
import { UiIcon } from "./UiIcon.jsx";
import "./workspace-center.css";

// Layout and copy are the existing DragonZpyder design, now authored as JSX.
// Do not reintroduce the former static HTML templates.
export function AccountTemplate() {
  const [passwordVisible,setPasswordVisible]=useState(false);
  const [connectedAppsView,setConnectedAppsView]=useState(false);
  useEffect(()=>{setConnectedAppsView(new URLSearchParams(location.search).get("section")==="connected-apps");},[]);
  const auth=useAccountController();
  const {mode,busy,profile,notice,loading,show,submit,action,googleRevision,activeRecovery,migrationRecovery,profileName,setProfileName,loginPassword,setLoginPassword,resetEmail,setResetEmail,recoveryEmail}=auth;
  const [avatarFailed,setAvatarFailed]=useState(false);
  useEffect(()=>setAvatarFailed(false),[profile?.id]);
  useEffect(()=>setPasswordVisible(false),[mode]);
  const googleProps={mode,revision:googleRevision,credential:auth.googleCredential,busy};
  const proofGoogle=mode==="migration",signupGoogle=mode==="signup",loginGoogle=mode==="login";
  return (
    <>
      <WorkspaceCenter />
      <style>{`@media(max-width:640px){.dz-account-resource{display:grid!important;grid-template-columns:auto minmax(0,1fr)!important;gap:12px!important}.dz-account-resource>a,.dz-account-resource-action{grid-column:2;justify-self:start;white-space:normal;text-align:left}.dz-account-resource>div{min-width:0;overflow-wrap:anywhere}}.dz-session-loading{padding:24px 0}.dz-session-loading progress{width:100%;accent-color:#f45612}`}</style>

<header className="top"><a href="/" className="brand"><img alt="" src="/brand-icon.png"/>DragonZpyder</a><a className="account-back" href="/app"><UiIcon name="chat" size={18}/> Back to chat</a></header>
<main>
<section className={"account-card"+(mode==="profile"&&!loading?" v4-settings-shell":"")} aria-label="DragonZpyder account">
<a className="dz-auth-brand" href="/" aria-label="DragonZpyder home"><img src="/brand-icon.png" alt="" width="48" height="48"/><span>DragonZpyder</span></a>
<div className={"message"+(notice.error?" error":"")} id="account-message" role="status" aria-live="polite" hidden={!notice.text}>{notice.text}</div>
{!loading&&mode==="unavailable"&&<p><button type="button" onClick={()=>location.reload()}>Retry session check</button></p>}
<div id="account-session-loading" role="status" aria-live="polite" className="dz-session-loading" hidden={!loading}><p>Checking your session…</p><progress aria-label="Checking session"/></div>
<section id="login-panel" className="account-panel" hidden={loading||mode!=="login"}><h2>Sign in</h2><p className="dz-auth-hint">Continue with Google to sign in or create a new DragonZpyder account if needed. By continuing, you agree to our <a href="/terms.html">Terms</a> and <a href="/privacy.html">Privacy notice</a>.</p><GoogleProvider {...googleProps} active={loginGoogle&&!loading} hostId="google-provider" label="Google sign-in"/><button className="submit dz-discord-provider" type="button" disabled={busy} onClick={auth.discordLogin}>Continue with Discord</button><div className="divider">or use your email</div><form id="login-form" onSubmit={e=>submit(e,"login")}>
<label htmlFor="login-email">Email address</label><input id="login-email" type="email" required autoComplete="username"/>
<label htmlFor="login-password">Password</label><div className="dz-password-field"><input id="login-password" value={loginPassword} onChange={e=>setLoginPassword(e.target.value)} type={passwordVisible?"text":"password"} required autoComplete="current-password"/><button type="button" className="dz-password-toggle" aria-controls="login-password" aria-label={passwordVisible?"Hide password":"Show password"} onClick={()=>setPasswordVisible(v=>!v)}>{passwordVisible?"Hide":"Show"}</button></div>
<button className="submit" type="submit" disabled={busy}>Sign in</button></form><p className="links"><button type="button" data-mode="forgot" hidden={!activeRecovery} onClick={()=>show("forgot")}>Forgot password?</button></p></section>
<section id="migration-panel" className="account-panel" hidden={loading||mode!=="migration"}>
<h2>Verify your existing account.</h2><p className="muted">Confirm the sign-in method already attached to your account. This does not sign you in or change your account; activation requires a separate review.</p>
<GoogleProvider {...googleProps} active={proofGoogle&&!loading} hostId="google-provider-migration" label="Google account migration verification"/>
<form id="migration-form" onSubmit={e=>submit(e,"proof")}>
<label htmlFor="migration-email">Email address</label><input id="migration-email" type="email" required maxLength="320" autoComplete="username"/>
<label htmlFor="migration-password">Existing password</label><input id="migration-password" type="password" required maxLength="1024" autoComplete="current-password"/>
<button className="submit" type="submit" disabled={busy}>Verify existing account</button>
</form><p className="links"><a id="migration-recovery-link" href="/account?mode=migration-recovery" hidden={!migrationRecovery}>Recover access using verified email</a><a href="/account">Return to regular account access</a></p>
</section>
<section id="migration-recovery-panel" className="account-panel" hidden={loading||mode!=="migration-recovery"}>
<h2>Recover your existing account.</h2>
<p className="muted">For eligible existing accounts that do not have a password. We send a one-time code to the verified email already on file. Completing recovery does not activate your account.</p>
<form id="migration-recovery-start" onSubmit={e=>submit(e,"migrationStart")}>
<label htmlFor="migration-recovery-email">Email address</label><input id="migration-recovery-email" type="email" required maxLength="320" autoComplete="username"/>
<button className="submit" type="submit" disabled={busy}>Request recovery code</button>
</form>
<form id="migration-recovery-complete" hidden={!recoveryEmail} onSubmit={e=>submit(e,"migrationComplete")}>
<label htmlFor="migration-recovery-code">Recovery code</label><input id="migration-recovery-code" required minLength="43" maxLength="43" autoComplete="one-time-code"/>
<label htmlFor="migration-recovery-password">New password (at least 12 characters)</label><input id="migration-recovery-password" type="password" required minLength="12" maxLength="1024" autoComplete="new-password"/>
<label htmlFor="migration-recovery-confirm">Confirm new password</label><input id="migration-recovery-confirm" type="password" required minLength="12" maxLength="1024" autoComplete="new-password"/>
<button className="submit" type="submit" disabled={busy}>Establish password</button>
</form>
<p className="links"><a href="/account?mode=migration">Return to account verification</a></p>
</section>
<section id="signup-panel" className="account-panel" hidden={loading||mode!=="signup"}><h2>Create account</h2><p className="dz-auth-hint">Continue with Google to sign in or create a new DragonZpyder account if needed. By continuing, you agree to our <a href="/terms.html">Terms</a> and <a href="/privacy.html">Privacy notice</a>.</p><GoogleProvider {...googleProps} active={signupGoogle&&!loading} hostId="google-provider-signup" label="Google signup"/></section>
<section id="forgot-panel" className="account-panel" hidden={loading||mode!=="forgot"}><h2>Reset password</h2><p className="muted">We'll email reset instructions if there's an account using that address.</p><form id="forgot-form" onSubmit={e=>submit(e,"forgot")}>
<label htmlFor="forgot-email">Email address</label><input id="forgot-email" type="email" required autoComplete="email"/>
<button className="submit" type="submit" disabled={busy}>Send reset instructions</button></form><p className="links"><button type="button" data-mode="reset" className={mode==="reset"?"selected":undefined} onClick={()=>show("reset")}>I have a reset code</button><button type="button" data-mode="login" className={mode==="login"?"selected":undefined} onClick={()=>show("login")}>Back to sign in</button></p></section>
<section id="reset-panel" className="account-panel" hidden={loading||mode!=="reset"}><h2>Set a new password</h2><p className="muted">Enter the one-time recovery code sent to your verified email.</p><form id="reset-form" onSubmit={e=>submit(e,"reset")}>
<label htmlFor="reset-email">Email address</label><input id="reset-email" value={resetEmail} onChange={e=>setResetEmail(e.target.value)} type="email" required autoComplete="email"/>
<label htmlFor="reset-code">One-time recovery code</label><input id="reset-code" inputMode="text" minLength={43} maxLength={43} pattern="[A-Za-z0-9_-]{43}" required/>
<label htmlFor="reset-password">New password</label><input id="reset-password" type="password" minLength="12" required autoComplete="new-password"/>
<button className="submit" type="submit" disabled={busy}>Update password</button></form><p className="links"><button type="button" data-mode="login" className={mode==="login"?"selected":undefined} onClick={()=>show("login")}>Back to sign in</button></p></section>
<section id="profile-panel" className="account-panel dz-account-dashboard" hidden={loading||mode!=="profile"}>
<div className="dz-account-heading"><h2>Settings</h2><p>Manage your account, privacy and DragonZpyder experience.</p></div>
{connectedAppsView&&mode==="profile"&&!loading?<section className="dz-account-apps" id="dz-connections" aria-label="Connected apps settings">
<nav className="dz-app-settings-nav" aria-label="Settings navigation"><a href="/account#dz-connections">← All settings</a><a href="/app">Back to chat</a></nav>
<NativeMcpCenter embedded settings onClose={()=>location.assign("/account#dz-connections")}/>
</section>:<div className="v4-settings-layout"><nav className="dz-account-shortcuts" aria-label="Account sections">
<a href="#dz-profile">Profile</a><a href="#dz-appearance">Appearance</a><a href="#dz-capabilities">Capabilities</a><a href="#dz-notifications">Notifications</a><a href="#dz-data">Data &amp; privacy</a><a href="#dz-identities">Sign-in methods</a><a href="/account?section=connected-apps#dz-connections">Connected apps</a><a href="#dz-workspaces">Workspaces</a>
</nav><div className="v4-settings-content">
<section className="dz-account-group" id="dz-profile"><div className="dz-account-group-heading"><div><h3>Profile</h3><p id="profile-email" className="muted small">{profile?.email||""}</p></div><span className="dz-account-symbol dz-account-avatar"><span id="account-profile-fallback" hidden={profile?.avatar_available===true&&!avatarFailed}>{profile?.display_name?.trim().split(/\s+/).slice(0,2).map(p=>Array.from(p)[0]).join("").toUpperCase()||"?"}</span><img id="account-profile-avatar" alt="" src={profile?.avatar_available===true&&!avatarFailed?"/dz/identity/v1/avatar":undefined} hidden={!profile?.avatar_available||avatarFailed} onError={()=>setAvatarFailed(true)} referrerPolicy="no-referrer"/></span></div>
<form id="profile-form" className="dz-account-form" onSubmit={e=>submit(e,"profile")}><label htmlFor="profile-name">Display name</label><input id="profile-name" value={profileName} onChange={e=>setProfileName(e.target.value)} required maxLength="200" autoComplete="name"/><button className="submit" type="submit" disabled={busy}>Save changes</button></form></section>
{mode==="profile"&&<AppearanceSettings ownerId={profile?.id}/>}
{mode==="profile"&&<CapabilitySettings/>}
{mode==="profile"&&<NotificationSettings/>}
<section className="dz-account-group" id="dz-data"><div className="dz-account-group-heading"><div><h3>Data &amp; privacy</h3><p className="muted small">Manage your stored work and explicitly saved memories.</p></div><span className="dz-account-symbol"><UiIcon name="shield"/></span></div><div className="dz-account-resource-list"><div className="dz-account-resource"><span className="dz-account-resource-mark"><UiIcon name="file"/></span><div><strong>Files and revisions</strong><small>Read and download your generated and uploaded artifacts.</small></div><button type="button" className="dz-account-resource-action" onClick={()=>window.dispatchEvent(new CustomEvent("dragonzpyder:center-open",{detail:{page:"library"}}))}>Open library ↗</button></div><div className="dz-account-resource"><span className="dz-account-resource-mark"><UiIcon name="idea"/></span><div><strong>Personal memory</strong><small>Review or remove stored memories and recall consent.</small></div><a href="/app?panel=memory">Manage memory ↗</a></div>{mode==="profile"&&<DiagnosticConsent ownerId={profile?.id}/>}</div><p className="footnote"><a href="/privacy.html">Privacy notice</a> · <a href="/terms.html">Terms of use</a></p></section>
<section className="dz-account-group" id="dz-identities"><div className="dz-account-group-heading"><div><h3>Sign-in methods</h3></div><span className="dz-account-symbol"><UiIcon name="shield"/></span></div>
<div id="linked-identities" className="identity-list">{profile&&<span className="identity">{profile.identity_origin==="operly_import"?"Imported from Operly":profile.identity_origin||"DragonZpyder"}</span>}</div><p className="footnote">Google sign-in does not automatically grant Gmail or Calendar access. Connected services require separate authorization.</p></section>
<section className="dz-account-group" id="dz-connections"><div className="dz-account-group-heading"><div><h3>Connected apps</h3></div><span className="dz-account-symbol"><UiIcon name="plug"/></span></div>
<div className="dz-account-resource-list">
<div className="dz-account-resource"><span className="dz-account-resource-mark"><UiIcon name="plug"/></span><div><strong>Connected apps</strong><small>Connect apps once, review automatic read and change permissions, check access, or disconnect.</small></div><a className="dz-account-resource-action" href="/account?section=connected-apps#dz-connections">Manage connected apps ↗</a></div>
<div className="dz-account-resource"><span className="dz-account-resource-mark"><UiIcon name="tasks"/></span><div><strong>Agent capabilities</strong><small>View supported actions and approvals from the workspace.</small></div><a href="/app">Open workspace ↗</a></div>
</div><p className="footnote">Connections are separate from sign-in.</p></section>
<section className="dz-account-group" id="dz-workspaces"><div className="dz-account-group-heading"><div><h3>Your workspaces</h3></div><span className="dz-account-symbol"><UiIcon name="panel"/></span></div>
<div id="workspace-list" className="dz-account-workspaces"><p className="muted small">Business workspace access is managed separately.</p></div><a className="business-link" href="https://operly.dragonzpyder.xyz/" target="_blank" rel="noopener noreferrer">Open business workspaces ↗</a></section>
<div className="dz-account-footer"><a href="/app">Back to chat</a><button id="account-logout" type="button" disabled={busy} onClick={()=>action("logout")}>Sign out</button></div></div></div>}
</section>
<div className="tabs dz-auth-switch" id="mode-tabs" hidden={loading||!["login","signup"].includes(mode)} role="group" aria-label="Account access"><span id="account-mode-prompt">{mode==="signup"?"Already have an account?":"New to DragonZpyder?"}</span><button type="button" data-mode="login" className={mode==="login"?"selected":undefined} onClick={()=>show("login")}>Sign in</button><button type="button" data-mode="signup" className={mode==="signup"?"selected":undefined} onClick={()=>show("signup")}>Create account</button></div>
</section>
</main>
<footer>© DragonZpyder · <a href="/privacy.html">Privacy</a> · <a href="/terms.html">Terms</a></footer>

    </>
  );
}


const capabilityLabels={native_chat_enabled:"Personal chat",agent_stream_enabled:"Live execution stream",request_ledger_enabled:"Request recovery",artifacts_enabled:"Files and documents",computer_enabled:"Isolated computer",web_search_enabled:"Web search",media_enabled:"Media generation",voice_enabled:"Native voice",modular_voice_enabled:"Modular voice",openrouter_voice_enabled:"OpenRouter voice",durable_workflows_enabled:"Persistent workflows",goal_management_enabled:"Scheduled goals"};
function CapabilitySettings(){
  const [data,setData]=useState(null),[error,setError]=useState(""),[revision,refresh]=useState(0);
  React.useEffect(()=>{const c=new AbortController();setError("");setData(null);fetch("/dz/v2/personal/status",{credentials:"same-origin",cache:"no-store",signal:c.signal}).then(r=>{if(!r.ok)throw Error("Capability status unavailable");return r.json();}).then(v=>{if(!c.signal.aborted)setData(v);}).catch(e=>{if(!c.signal.aborted)setError(e.message);});return()=>c.abort();},[revision]);
  return <section className="dz-account-group" id="dz-capabilities"><div className="dz-account-group-heading"><div><h3>Agent capabilities</h3><p className="muted small">Actual server-advertised configuration, not proof of successful execution.</p></div><button type="button" className="dz-account-resource-action" onClick={()=>refresh(x=>x+1)}>Refresh</button></div>{error?<p role="alert">{error}</p>:!data?<p role="status">Checking capabilities…</p>:<div className="dz-preference-grid">{Object.entries(capabilityLabels).map(([key,label])=><div className="dz-capability-status" key={key}><strong>{label}</strong><span>{data[key]===true?"Available":data[key]===false?"Unavailable":"Not reported"}</span></div>)}</div>}<p className="footnote">Computer, media and scheduled work still require the appropriate request-level consent.</p></section>;
}
function NotificationSettings(){
  const [cap,setCap]=useState(null),[permission,setPermission]=useState(()=>typeof Notification==="undefined"?"unsupported":Notification.permission),[busy,setBusy]=useState(false),[message,setMessage]=useState("");
  const supported=typeof window!=="undefined"&&"serviceWorker" in navigator&&"PushManager" in window&&typeof Notification!=="undefined";
  const read=async()=>{const r=await fetch("/dz/v2/personal/notifications/push",{credentials:"same-origin",cache:"no-store",redirect:"error"});if(!r.ok)throw Error("Notification configuration unavailable.");const v=await r.json();setCap(v);return v;};
  React.useEffect(()=>{if(supported)read().catch(()=>setCap({available:false}));},[supported]);
  const csrf=()=>{const value=document.cookie.split(";").map(s=>s.trim()).find(s=>s.startsWith("__Host-dz_csrf="));if(!value)throw Error("Sign in again.");return decodeURIComponent(value.slice("__Host-dz_csrf=".length));};
  const enable=async()=>{
    if(busy||!supported||!cap?.available)return;
    setBusy(true);setMessage("");
    try{
      const p=await Notification.requestPermission();setPermission(p);
      if(p!=="granted")throw Error("Notification permission not granted.");
      const key=Uint8Array.from(atob(cap.public_key.replace(/-/g,"+").replace(/_/g,"/")+"=".repeat((4-cap.public_key.length%4)%4)),c=>c.charCodeAt(0));
      const registration=await navigator.serviceWorker.register("/push-sw.js",{scope:"/"});
      const ready=await navigator.serviceWorker.ready;
      if(ready.scope!==registration.scope)throw Error("Unexpected service worker scope.");
      let subscription=await ready.pushManager.getSubscription();
      if(!subscription)subscription=await ready.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:key});
      const r=await fetch("/dz/v2/personal/notifications/push",{method:"POST",credentials:"same-origin",redirect:"error",headers:{"Content-Type":"application/json","X-DZ-CSRF":csrf()},body:JSON.stringify(subscription.toJSON())});
      if(!r.ok||!(await r.json()).registered)throw Error("Server did not confirm registration.");
      setMessage("This browser is registered. Delivery is subject to browser and operating-system settings.");await read();
    }catch(e){setMessage(e.message);}finally{setBusy(false);}
  };
  const disable=async()=>{
    if(busy||!supported)return;setBusy(true);setMessage("");
    try{
      const r=await fetch("/dz/v2/personal/notifications/push",{method:"DELETE",credentials:"same-origin",redirect:"error",headers:{"X-DZ-CSRF":csrf()}});
      if(!r.ok)throw Error("Server revocation not confirmed.");
      const registration=await navigator.serviceWorker.getRegistration("/");const subscription=await registration?.pushManager.getSubscription();await subscription?.unsubscribe();
      setMessage("All browser push registrations revoked for this account.");await read();
    }catch(e){setMessage(e.message);}finally{setBusy(false);}
  };
  return <section className="dz-account-group" id="dz-notifications"><div className="dz-account-group-heading"><div><h3>Notifications</h3><p className="muted small">Generic scheduled-work updates, with no conversation content in push messages.</p></div><span className="dz-account-symbol"><UiIcon name="tasks"/></span></div><p>{!supported?"This browser does not support Web Push.":!cap?"Checking notification service…":cap.available?"Browser permission: "+permission+" · Registered devices: "+cap.registered_devices:"Offline push is not configured on this deployment."}</p><div className="dz-preference-footer"><button type="button" className="dz-account-resource-action" disabled={!supported||!cap?.available||permission==="denied"||busy} onClick={enable}>Enable on this browser</button><button type="button" className="dz-account-resource-action" disabled={!supported||!cap?.available||busy} onClick={disable}>Disable on all browsers</button></div><p role="status">{message}</p><button type="button" className="dz-account-resource-action" onClick={()=>window.dispatchEvent(new CustomEvent("dragonzpyder:center-open",{detail:{page:"tasks"}}))}>View recorded activity ↗</button><p className="footnote">Task outcomes remain in the Activity Center when notification delivery is unavailable.</p></section>;
}


// One controller owns account mode, session, profile, pending mutation and
// recovery state. Passwords and provider credentials are never persisted.
function useAccountController(){
  const [mode,setMode]=useState("login"),[loading,setLoading]=useState(true),[busy,setBusy]=useState(false);
  const [profile,setProfile]=useState(null),[profileName,setProfileName]=useState("");
  const [notice,setNotice]=useState({text:"",error:false}),[loginPassword,setLoginPassword]=useState(""),[resetEmail,setResetEmail]=useState("");
  const [activeRecovery,setActiveRecovery]=useState(false),[migrationRecovery,setMigrationRecovery]=useState(false),[migrationEnabled,setMigrationEnabled]=useState(false),[recoveryEmail,setRecoveryEmail]=useState("");
  const [googleRevision,setGoogleRevision]=useState(0),lock=useRef(false),currentMode=useRef("login");
  const report=(text="",error=false)=>setNotice({text:String(text),error});
  const setPage=next=>{currentMode.current=next;setMode(next);setLoginPassword("");};
  const adminNext=()=>new URLSearchParams(location.search).get("next")==="/admin";
  const afterSignIn=async()=>{const p=await request("/dz/identity/v1/me");if(!p?.id)throw Error("Session could not be confirmed.");location.replace(adminNext()?"/admin":"/app");};
  const proof=result=>{if(result?.status!=="awaiting_review"||!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(result.proof_reference||""))throw Error("Verification response unavailable.");report("Verification recorded. No account has been activated. Review reference: "+result.proof_reference);};
  useEffect(()=>{
    const c=new AbortController();const params=new URLSearchParams(location.search);
    const get=path=>request(path,{signal:c.signal});
    const bootstrap=async()=>{
      const requested=params.get("mode");
      if(["migration","migration-recovery"].includes(requested)){
        const gate=await get("/dz/import-proof/status").catch(()=>({enabled:false}));
        if(c.signal.aborted)return;
        const enabled=gate.enabled===true;setMigrationEnabled(enabled);
        const recovery=enabled?(await get("/dz/import-proof/recovery/status").catch(()=>({enabled:false}))).enabled===true:false;
        if(c.signal.aborted)return;setMigrationRecovery(recovery);
        if(enabled&&(requested==="migration"||recovery))setPage(requested);
        else{setPage("unavailable");report("Account migration verification is not available. Return to /account for regular access.",true);}
        setLoading(false);return;
      }
      window.dragonzpyderNativeMode=true;
      window.dispatchEvent(new CustomEvent("dragonzpyder:runtime-mode",{detail:{firstParty:true}}));
      const recovery=(await get("/dz/recovery/status").catch(()=>({enabled:false}))).enabled===true;
      if(c.signal.aborted)return;setActiveRecovery(recovery);
      try{
        const p=await get("/dz/identity/v1/me");if(c.signal.aborted)return;
        if(p?.id){if(adminNext()){location.replace("/admin");return;}
          if(location.pathname==="/login"&&!["forgot","reset"].includes(requested)){location.replace("/app");return;}
          // Share only the server-confirmed identity with account-scoped panels.
          // The MCP API independently rechecks the browser cookie and CSRF.
          patchWorkspace({firstParty:true,routingResolved:true,session:{scope:"personal",accountId:p.id},profile:{id:p.id,displayName:p.display_name||""},...readMcpPreference(p.id),mcpCatalog:null,nativeApprovalSummary:null});
          setProfile(p);setProfileName(p.display_name||"");setPage("profile");setLoading(false);return;}
      }catch(error){if(c.signal.aborted)return;if(![401,403].includes(error.status)){setPage("unavailable");report("Unable to check your session. Refresh this page to try again.",true);setLoading(false);return;}}
      if(location.pathname==="/account"&&!params.has("mode")){location.replace("/login"+(adminNext()?"?next=%2Fadmin":""));return;}
      setPage(["login","signup",...(recovery?["forgot","reset"]:[])].includes(requested)?requested:"login");
      if(params.get("email"))setResetEmail(params.get("email"));
      if(params.get("discord_error"))report(params.get("discord_error"),true);
      else if(adminNext())report("Sign in to access your DragonZpyder admin dashboard.");
      setLoading(false);
    };
    void bootstrap().catch(e=>{if(!c.signal.aborted){setPage("unavailable");report(e.message,true);setLoading(false);}});
    return()=>c.abort();
  },[]);
  function show(next){
    if(lock.current||!["login","signup",...(activeRecovery?["forgot","reset"]:[])].includes(next))return;
    report();setPage(next);
  }
  const run=async(fn)=>{
    if(lock.current)return;lock.current=true;setBusy(true);report();
    try{await fn();}catch(error){report(error?.message||"Something went wrong. Please try again.",true);}
    finally{lock.current=false;setBusy(false);}
  };
  function submit(event,kind){
    event.preventDefault();
    const form=event.currentTarget;
    const allowed={login:"login",proof:"migration",migrationStart:"migration-recovery",migrationComplete:"migration-recovery",forgot:"forgot",reset:"reset",profile:"profile"};
    if(lock.current||loading||mode!==allowed[kind])return;
    const val=id=>String(form.elements.namedItem(id)?.value||"");
    const clear=id=>{const input=form.elements.namedItem(id);if(input)input.value="";};
    void run(async()=>{
      if(kind==="login"){const password=loginPassword;setLoginPassword("");await request("/dz/identity/v1/password/login",{method:"POST",body:{email:val("login-email").trim(),password}});await afterSignIn();}
      else if(kind==="proof"&&migrationEnabled){const password=val("migration-password");clear("migration-password");proof(await request("/dz/identity/v1/import-proof/password",{method:"POST",body:{email:val("migration-email").trim(),password}}));}
      else if(kind==="migrationStart"&&migrationRecovery){const email=val("migration-recovery-email").trim();const result=await request("/dz/identity/v1/import-proof/recovery/start",{method:"POST",body:{email}});if(result.status!=="if_eligible_sent")throw Error("Recovery is unavailable.");setRecoveryEmail(email);report("If this account is eligible, a one-time code has been sent. Check your email.");}
      else if(kind==="migrationComplete"&&migrationRecovery&&recoveryEmail){const password=val("migration-recovery-password");if(password!==val("migration-recovery-confirm"))throw Error("Passwords do not match.");const code=val("migration-recovery-code").trim();["migration-recovery-password","migration-recovery-confirm","migration-recovery-code"].forEach(clear);proof(await request("/dz/identity/v1/import-proof/recovery/complete",{method:"POST",body:{email:recoveryEmail,code,password}}));setRecoveryEmail("");}
      else if(kind==="forgot"&&activeRecovery){const email=val("forgot-email").trim();await request("/dz/identity/v1/recovery/start",{method:"POST",body:{email}});setResetEmail(email);setPage("reset");report("If the account exists, password reset instructions were sent.");}
      else if(kind==="reset"&&activeRecovery){const password=val("reset-password"),code=val("reset-code").trim();clear("reset-password");clear("reset-code");await request("/dz/identity/v1/recovery/complete",{method:"POST",body:{email:resetEmail.trim(),code,password}});setPage("login");report("Password updated. Sign in with your new password.");}
      else if(kind==="profile"&&profile){await request("/dz/identity/v1/me",{method:"PATCH",body:{display_name:profileName.trim()}});const p=await request("/dz/identity/v1/me");if(!p?.id)throw Error("Updated profile could not be confirmed.");setProfile(p);setProfileName(p.display_name||"");report("Your account has been updated.");}
      else throw Error("This account action is unavailable.");
    });
  }
  const googleCredential=useCallback((credential,state,expectedMode)=>{
    if(!credential||!state||currentMode.current!==expectedMode||lock.current)return;
    void run(async()=>{
      try{
        if(expectedMode==="migration"){proof(await request("/dz/identity/v1/import-proof/google/complete",{method:"POST",body:{state,credential}}));}
        else{
          const result=await request("/dz/identity/v1/provider/google/"+(expectedMode==="signup"?"signup":"complete"),{method:"POST",body:{state,credential,continue_with_google:true}});
          if(result?.status==="migration_required"&&result?.authenticated===false){
            location.assign("/account?mode=migration");return;
          }
          if(result?.authenticated!==true)throw Error("Google access could not be confirmed.");
          await afterSignIn();
        }
      }catch(error){setGoogleRevision(v=>v+1);throw error;}
    });
  },[]);
  const discordLogin=()=>{if(currentMode.current!=="login"||lock.current)return;void run(async()=>{
    if(location.origin!=="https://dragonzpyder.xyz"){location.replace("https://dragonzpyder.xyz/login");return;}
    const data=await request("/dz/identity/v1/provider/discord/start",{method:"POST"});
    const url=new URL(data.authorization_url);
    if(url.origin!=="https://discord.com"||url.pathname!=="/oauth2/authorize")throw Error("Invalid Discord authorization URL.");
    location.assign(url.href);
  });};
  const action=kind=>{if(kind==="logout"&&mode==="profile")void run(async()=>{await request("/dz/identity/v1/logout",{method:"POST",body:{}});clearMcpSelection();clearPersonalDrafts();patchWorkspace({session:null,profile:null,selectedMcpConnections:[],mcpConnectionMode:"automatic",mcpCatalog:null,nativeApprovalSummary:null});location.replace("/login");});};
  return {mode,busy,profile,notice,loading,show,submit,action,googleRevision,googleCredential,discordLogin,activeRecovery,migrationRecovery,profileName,setProfileName,loginPassword,setLoginPassword,resetEmail,setResetEmail,recoveryEmail};
}

let googleScriptPromise;
function googleSdk(){
  if(window.google?.accounts?.id)return Promise.resolve(window.google.accounts.id);
  if(!googleScriptPromise)googleScriptPromise=new Promise((resolve,reject)=>{
    const script=document.createElement("script");script.src="https://accounts.google.com/gsi/client";script.async=true;script.defer=true;
    script.onload=()=>window.google?.accounts?.id?resolve(window.google.accounts.id):reject(Error("Google SDK unavailable"));
    script.onerror=()=>{script.remove();reject(Error("Google SDK unavailable"));};document.head.append(script);
  }).catch(error=>{googleScriptPromise=null;throw error;});
  return googleScriptPromise;
}
// The external identity SDK owns only its ref-bound button container.
function GoogleProvider({active,mode,revision,credential,busy,hostId,label}){
  const host=useRef(null),[status,setStatus]=useState("idle"),[retry,setRetry]=useState(0);
  useEffect(()=>{
    if(!active)return;
    const c=new AbortController();setStatus("loading");let sdk=null;const node=host.current;
    (async()=>{
      try{
        const g=await request(mode==="migration"?"/dz/identity/v1/import-proof/google/start":"/dz/identity/v1/provider/google/start",{method:"POST",signal:c.signal});
        if(c.signal.aborted)return;if(!g?.client_id||!g?.nonce||!g?.state)throw Error("Google challenge unavailable");
        sdk=await googleSdk();if(c.signal.aborted||!node)return;
        sdk.initialize({client_id:g.client_id,nonce:g.nonce,callback:result=>{if(!c.signal.aborted)credential(String(result?.credential||""),g.state,mode);},auto_select:false,cancel_on_tap_outside:true});
        node.replaceChildren();sdk.renderButton(node,{theme:"outline",size:"large",text:"continue_with",shape:"rectangular",width:Math.min(400,Math.max(200,Math.floor(node.clientWidth||300)))});
        setStatus("ready");
      }catch(e){if(!c.signal.aborted)setStatus("error");}
    })();
    return()=>{c.abort();node?.replaceChildren();sdk?.cancel?.();};
  },[active,mode,revision,retry,credential]);
  return <><div ref={host} id={hostId} className="google-provider" aria-label={label} hidden={!active||status!=="ready"} aria-disabled={busy}/>{active&&mode==="signup"&&<p id="signup-provider-status" className="dz-signup-status" role="status" hidden={status==="ready"}>{status==="error"?"Google sign-up is temporarily unavailable.":"Connecting to Google…"}</p>}{active&&status==="error"&&mode!=="login"&&<button id={mode==="signup"?"retry-google-signup":undefined} className="dz-auth-retry" type="button" disabled={busy} onClick={()=>setRetry(v=>v+1)}>Try again</button>}</>;
}
