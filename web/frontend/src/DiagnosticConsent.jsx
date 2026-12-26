import React,{useEffect,useState} from "react";
import {readDiagnosticConsent,updateDiagnosticConsent,startFrontendDiagnostics,stopFrontendDiagnostics,diagnosticRender} from "./frontend-diagnostics.js";

// Explicit per-account consent. The API—not the switch—decides authority.
export function DiagnosticConsent({ownerId,children}){
 const [value,setValue]=useState(null),[busy,setBusy]=useState(false),[notice,setNotice]=useState("");
 useEffect(()=>{
  let active=true;setValue(null);setNotice("");
  if(!ownerId)return;
  readDiagnosticConsent().then(result=>{
   if(!active)return;
   if(typeof result?.available!=="boolean"||typeof result?.enabled!=="boolean")throw Error("Unconfirmed diagnostics preference");
   setValue(result);
   diagnosticRender({shell:"v4",theme:undefined,nextSurface:"settings"});
   if(result.available&&result.enabled)void startFrontendDiagnostics(ownerId);
  }).catch(()=>{if(active)setValue({available:false,enabled:false});});
  return()=>{active=false;stopFrontendDiagnostics();};
 },[ownerId]);
 async function change(enabled){
  if(!ownerId||busy||(enabled&&value?.available!==true))return;
  setBusy(true);setNotice("");
  try{
   if(!enabled)stopFrontendDiagnostics();
   const result=await updateDiagnosticConsent(enabled);
   if(typeof result?.available!=="boolean"||result?.enabled!==enabled)throw Error("Unconfirmed diagnostics preference");
   setValue(result);
   setNotice(enabled?"Enabled. The next workspace load can send diagnostic observations.":"Disabled. Stored browser diagnostic sessions were removed.");
  }catch{setNotice("The change could not be confirmed. Refresh settings and try again.");}
  finally{setBusy(false);}
 }
 // No full unavailable control when the platform has not enabled diagnostics.
 // Keep the existing privacy/resources layout, visible availability status and
 // the full revocation control even when collection is globally disabled.
 const showControl=value?.available===true||value?.enabled===true;
 return <><div className="dz-account-resource-list">{children}{showControl&&<div className="dz-account-resource"><div><strong>Optional browser diagnostics</strong><small>Share limited render, navigation, timing and error categories with authorized operators for troubleshooting. No messages, typing, full URLs, screenshots or error text. Observations are retained for seven days; disable to remove them. Closing a tab may not deliver its last event.</small>
  <label className="diagnostic-consent-toggle"><input type="checkbox" checked={value.enabled===true} disabled={busy} onChange={e=>void change(e.target.checked)}/> Share browser diagnostics</label>
  {value.available===false&&<small>Collection is disabled by the platform. You can still withdraw consent and remove stored sessions.</small>}
  {notice&&<small role="status">{notice}</small>}</div></div>}</div>
  <p className="footnote"><a href="/privacy.html">Privacy notice</a> · <a href="/terms.html">Terms of use</a>{ownerId&&!showControl&&<span aria-label="Browser diagnostics availability" title={value?"Diagnostics unavailable":"Checking diagnostics preference"}> · {value?"Diagnostics N/A":"Checking…"}</span>}{notice&&!showControl&&<small role="status"> {notice}</small>}</p></>;
}
