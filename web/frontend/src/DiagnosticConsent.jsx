import React,{useEffect,useState} from "react";
import {readDiagnosticConsent,updateDiagnosticConsent,startFrontendDiagnostics,stopFrontendDiagnostics,diagnosticRender} from "./frontend-diagnostics.js";

// Explicit per-account consent. The API—not the switch—decides authority.
export function DiagnosticConsent({ownerId}){
 const [value,setValue]=useState(null),[busy,setBusy]=useState(false),[notice,setNotice]=useState("");
 useEffect(()=>{
  let active=true;setValue(null);setNotice("");
  if(!ownerId)return;
  readDiagnosticConsent().then(result=>{
   if(!active)return;setValue(result);
   diagnosticRender({shell:"v4",theme:undefined,nextSurface:"settings"});
   if(result.available&&result.enabled)void startFrontendDiagnostics(ownerId);
  }).catch(()=>{if(active)setValue({available:false,enabled:false});});
  return()=>{active=false;stopFrontendDiagnostics();};
 },[ownerId]);
 async function change(enabled){
  setBusy(true);setNotice("");
  try{
   if(!enabled)stopFrontendDiagnostics();
   const result=await updateDiagnosticConsent(enabled);setValue(result);
   setNotice(enabled?"Enabled. The next workspace load can send diagnostic observations.":"Disabled. Stored browser diagnostic sessions were removed.");
  }catch{setNotice("The change could not be confirmed. Refresh settings and try again.");}
  finally{setBusy(false);}
 }
 return <div className="dz-account-resource"><div><strong>Optional browser diagnostics</strong><small>Share limited render, navigation, timing and error categories with authorized operators for troubleshooting. No messages, typing, full URLs, screenshots or error text. Observations are retained for seven days; disable to remove them. Closing a tab may not deliver its last event.</small>
 {(value?.available||value?.enabled)?<label><input type="checkbox" checked={value.enabled===true} disabled={busy} onChange={e=>void change(e.target.checked)}/> Share browser diagnostics</label>:<small>{value?"Unavailable or disabled by the platform.":"Checking diagnostics preference…"}</small>}{notice&&<small role="status">{notice}</small>}</div></div>;
}
