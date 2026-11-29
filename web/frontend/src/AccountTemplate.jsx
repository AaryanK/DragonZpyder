import React, {useState} from "react";
import { WorkspaceCenter } from "./WorkspaceCenter.jsx";
import { AppearanceSettings } from "./AppearanceSettings.jsx";
import { UiIcon } from "./UiIcon.jsx";
import "./workspace-center.css";

// Layout and copy are the existing DragonZpyder design, now authored as JSX.
// Do not reintroduce the former static HTML templates.
export function AccountTemplate() {
  const [passwordVisible,setPasswordVisible]=useState(false);
  return (
    <>
      <WorkspaceCenter />
      <style>{`@media(max-width:640px){.dz-account-resource{display:grid!important;grid-template-columns:auto minmax(0,1fr)!important;gap:12px!important}.dz-account-resource>a,.dz-account-resource-action{grid-column:2;justify-self:start;white-space:normal;text-align:left}.dz-account-resource>div{min-width:0;overflow-wrap:anywhere}}.dz-session-loading{padding:24px 0}.dz-session-loading progress{width:100%;accent-color:#f45612}`}</style>

<header className="top"><a href="/" className="brand"><img alt="" src="/brand-icon.png"/>DragonZpyder</a><a className="account-back" href="/app"><UiIcon name="chat" size={18}/> Back to chat</a></header>
<main>
<section className="account-card" aria-label="DragonZpyder account">
<a className="dz-auth-brand" href="/" aria-label="DragonZpyder home"><img src="/brand-icon.png" alt="" width="48" height="48"/><span>DragonZpyder</span></a>
<div className="message" id="account-message" role="status" aria-live="polite" hidden></div>
<div id="account-session-loading" role="status" aria-live="polite" className="dz-session-loading"><p>Checking your session…</p><progress aria-label="Checking session"/></div>
<section id="login-panel" className="account-panel" hidden><h2>Sign in</h2><div id="google-provider" className="google-provider" aria-label="Google sign-in" hidden></div><div className="divider">or use your email</div><form id="login-form">
<label htmlFor="login-email">Email address</label><input id="login-email" type="email" required autoComplete="username"/>
<label htmlFor="login-password">Password</label><div className="dz-password-field"><input id="login-password" type={passwordVisible?"text":"password"} required autoComplete="current-password"/><button type="button" className="dz-password-toggle" aria-controls="login-password" aria-label={passwordVisible?"Hide password":"Show password"} onClick={()=>setPasswordVisible(v=>!v)}>{passwordVisible?"Hide":"Show"}</button></div>
<button className="submit" type="submit">Sign in</button></form><p className="links"><button type="button" data-mode="forgot" hidden>Forgot password?</button></p></section>
<section id="migration-panel" className="account-panel" hidden>
<h2>Verify your existing account.</h2><p className="muted">Confirm the sign-in method already attached to your account. This does not sign you in or change your account; activation requires a separate review.</p>
<div id="google-provider-migration" className="google-provider" aria-label="Google account migration verification" hidden></div>
<form id="migration-form">
<label htmlFor="migration-email">Email address</label><input id="migration-email" type="email" required maxLength="320" autoComplete="username"/>
<label htmlFor="migration-password">Existing password</label><input id="migration-password" type="password" required maxLength="1024" autoComplete="current-password"/>
<button className="submit" type="submit">Verify existing account</button>
</form><p className="links"><a id="migration-recovery-link" href="/account?mode=migration-recovery" hidden>Recover access using verified email</a><a href="/account">Return to regular account access</a></p>
</section>
<section id="migration-recovery-panel" className="account-panel" hidden>
<h2>Recover your existing account.</h2>
<p className="muted">For eligible existing accounts that do not have a password. We send a one-time code to the verified email already on file. Completing recovery does not activate your account.</p>
<form id="migration-recovery-start">
<label htmlFor="migration-recovery-email">Email address</label><input id="migration-recovery-email" type="email" required maxLength="320" autoComplete="username"/>
<button className="submit" type="submit">Request recovery code</button>
</form>
<form id="migration-recovery-complete" hidden>
<label htmlFor="migration-recovery-code">Recovery code</label><input id="migration-recovery-code" required minLength="43" maxLength="43" autoComplete="one-time-code"/>
<label htmlFor="migration-recovery-password">New password (at least 12 characters)</label><input id="migration-recovery-password" type="password" required minLength="12" maxLength="1024" autoComplete="new-password"/>
<label htmlFor="migration-recovery-confirm">Confirm new password</label><input id="migration-recovery-confirm" type="password" required minLength="12" maxLength="1024" autoComplete="new-password"/>
<button className="submit" type="submit">Establish password</button>
</form>
<p className="links"><a href="/account?mode=migration">Return to account verification</a></p>
</section>
<section id="signup-panel" className="account-panel" hidden><h2>Create account</h2><p className="dz-auth-hint">Use your Google account to get started.</p><div id="google-provider-signup" className="google-provider" aria-label="Google signup" hidden></div><p id="signup-provider-status" className="dz-signup-status" role="status">Connecting to Google…</p><button id="retry-google-signup" className="dz-auth-retry" type="button" hidden>Try again</button></section>
<section id="forgot-panel" className="account-panel" hidden><h2>Reset password</h2><p className="muted">We'll email reset instructions if there's an account using that address.</p><form id="forgot-form">
<label htmlFor="forgot-email">Email address</label><input id="forgot-email" type="email" required autoComplete="email"/>
<button className="submit" type="submit">Send reset instructions</button></form><p className="links"><button type="button" data-mode="reset">I have a reset code</button><button type="button" data-mode="login">Back to sign in</button></p></section>
<section id="reset-panel" className="account-panel" hidden><h2>Set a new password</h2><p className="muted">Use the six-digit code from your password-reset email.</p><form id="reset-form">
<label htmlFor="reset-email">Email address</label><input id="reset-email" type="email" required autoComplete="email"/>
<label htmlFor="reset-code">Reset code</label><input id="reset-code" inputMode="numeric" maxLength="6" pattern="[0-9]{6}" required/>
<label htmlFor="reset-password">New password</label><input id="reset-password" type="password" minLength="12" required autoComplete="new-password"/>
<button className="submit" type="submit">Update password</button></form><p className="links"><button type="button" data-mode="login">Back to sign in</button></p></section>
<section id="profile-panel" className="account-panel dz-account-dashboard" hidden>
<div className="dz-account-heading"><h2>Settings</h2></div>
<nav className="dz-account-shortcuts" aria-label="Account sections">
<a href="#dz-profile">Profile</a><a href="#dz-appearance">Appearance</a><a href="#dz-identities">Sign-in methods</a><a href="#dz-connections">Connections</a><a href="#dz-workspaces">Workspaces</a><a href="#dz-capabilities">Capabilities</a><a href="#dz-notifications">Notifications</a><a href="#dz-data">Data &amp; privacy</a>
</nav>
<section className="dz-account-group" id="dz-profile"><div className="dz-account-group-heading"><div><h3>Profile</h3><p id="profile-email" className="muted small"></p></div><span className="dz-account-symbol dz-account-avatar"><span id="account-profile-fallback"><UiIcon name="user"/></span><img id="account-profile-avatar" alt="" hidden referrerPolicy="no-referrer"/></span></div>
<form id="profile-form" className="dz-account-form"><label htmlFor="profile-name">Display name</label><input id="profile-name" required maxLength="200" autoComplete="name"/><button className="submit" type="submit">Save changes</button></form></section>
<AppearanceSettings/>
<CapabilitySettings/>
<NotificationSettings/>
<section className="dz-account-group" id="dz-data"><div className="dz-account-group-heading"><div><h3>Data &amp; privacy</h3><p className="muted small">Manage your stored work and explicitly saved memories.</p></div><span className="dz-account-symbol"><UiIcon name="shield"/></span></div><div className="dz-account-resource-list"><div className="dz-account-resource"><span className="dz-account-resource-mark"><UiIcon name="file"/></span><div><strong>Files and revisions</strong><small>Read and download your generated and uploaded artifacts.</small></div><button type="button" className="dz-account-resource-action" onClick={()=>window.dispatchEvent(new CustomEvent("dragonzpyder:center-open",{detail:{page:"library"}}))}>Open library ↗</button></div><div className="dz-account-resource"><span className="dz-account-resource-mark"><UiIcon name="idea"/></span><div><strong>Personal memory</strong><small>Review or remove stored memories and recall consent.</small></div><a href="/app?panel=memory">Manage memory ↗</a></div></div><p className="footnote"><a href="/privacy.html">Privacy notice</a> · <a href="/terms.html">Terms of use</a></p></section>
<section className="dz-account-group" id="dz-identities"><div className="dz-account-group-heading"><div><h3>Sign-in methods</h3></div><span className="dz-account-symbol"><UiIcon name="shield"/></span></div>
<div id="linked-identities" className="identity-list"></div><p className="footnote">Google sign-in does not automatically grant Gmail or Calendar access. Connected services require separate authorization.</p></section>
<section className="dz-account-group" id="dz-connections"><div className="dz-account-group-heading"><div><h3>Connections &amp; tools</h3></div><span className="dz-account-symbol"><UiIcon name="plug"/></span></div>
<div className="dz-account-resource-list">
<div className="dz-account-resource"><span className="dz-account-resource-mark"><UiIcon name="plug"/></span><div><strong>Connected services</strong><small>Manage authorized apps and tools.</small></div><button className="dz-account-resource-action" type="button" onClick={() => window.dispatchEvent(new CustomEvent("dragonzpyder:center-open", { detail: { page: "connections" } }))}>Manage connections ↗</button></div>
<div className="dz-account-resource"><span className="dz-account-resource-mark"><UiIcon name="tasks"/></span><div><strong>Agent capabilities</strong><small>View supported actions and approvals from the workspace.</small></div><a href="/app">Open workspace ↗</a></div>
</div><p className="footnote">Connections are separate from sign-in.</p></section>
<section className="dz-account-group" id="dz-workspaces"><div className="dz-account-group-heading"><div><h3>Your workspaces</h3></div><span className="dz-account-symbol"><UiIcon name="panel"/></span></div>
<div id="workspace-list" className="dz-account-workspaces"></div><a className="business-link" href="https://operly.dragonzpyder.xyz/" target="_blank" rel="noopener noreferrer">Open business workspaces ↗</a></section>
<div className="dz-account-footer"><a href="/app">Back to chat</a><button id="account-logout" type="button">Sign out</button></div>
</section>
<div className="tabs dz-auth-switch" id="mode-tabs" hidden role="group" aria-label="Account access"><span id="account-mode-prompt">New to DragonZpyder?</span><button type="button" data-mode="login" className="selected">Sign in</button><button type="button" data-mode="signup">Create account</button></div>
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
