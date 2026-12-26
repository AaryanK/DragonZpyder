import React,{useEffect,useRef,useState} from "react";
import {requestJson} from "./runtime.jsx";
import {applyUiPreferences,readUiPreferences,rememberBootTheme} from "./ui-preferences.js";
import {fontIds,fontChoice} from "./FontCatalog.js";
import {validTaskProfiles,sameTaskProfiles,changeTaskProfile} from "./adaptive-workspace-policy.js";

// Authoritative account snapshots are never stored in the device-wide localStorage.
// The only style values accepted here are enumerations, bounded numbers and hex colors.
export const defaultAppearance=Object.freeze({theme:"light",accent:null,ambient:null,glow:100,font:"system",fontScale:100,density:"comfortable",navPosition:"auto",sidebarWidth:265,cornerRadius:20,glassBlur:18,messageWidth:800,navLabels:true,workspacePreset:"auto",locale:"en",adaptiveSuggestions:true,adaptiveLearning:false,adaptiveTaskDiscovery:false,taskWorkspaceProfiles:Object.freeze({})});
const enums={theme:["light","dark","system"],font:fontIds,density:["comfortable","compact","spacious"],navPosition:["auto","left","top","bottom"],workspacePreset:["auto","chat","research","documents","development","apps"],locale:["en","es","ar","ne","hi","ru"]};
const feedbackCategories=["research","documents","development","apps","authoring","analysis","engineering","business","learning","spatial"];
const limits={glow:[0,150],fontScale:[85,125],sidebarWidth:[210,340],cornerRadius:[12,32],glassBlur:[0,32],messageWidth:[600,1100]};
export function validateSnapshot(raw){
 if(!raw||!Number.isSafeInteger(raw.revision)||raw.revision<0||!raw.preferences||typeof raw.preferences!=="object"||Array.isArray(raw.preferences))throw Error("Invalid appearance receipt");
 const p=raw.preferences,out={};
 for(const [key,def] of Object.entries(defaultAppearance)){
  const v=Object.hasOwn(p,key)?p[key]:def;
  if(enums[key]&&!enums[key].includes(v))throw Error("Invalid "+key);
  if(limits[key]&&(!Number.isInteger(v)||v<limits[key][0]||v>limits[key][1]))throw Error("Invalid "+key);
  if(["accent","ambient"].includes(key)&&v!==null&&(typeof v!=="string"||!/^#[0-9a-f]{6}$/i.test(v)))throw Error("Invalid color");
  if(["navLabels","adaptiveSuggestions","adaptiveLearning","adaptiveTaskDiscovery"].includes(key)&&typeof v!=="boolean")throw Error("Invalid navigation labels");
  if(key==="taskWorkspaceProfiles"&&!validTaskProfiles(v))throw Error("Invalid task workspace profiles");
  out[key]=v;
 }
 const feedback={};
 if(out.adaptiveLearning)for(const key of feedbackCategories){
  const v=raw.adaptive_feedback?.[key];
  if(v&&["accepted","dismissed"].every(k=>Number.isInteger(v[k])&&v[k]>=0&&v[k]<=20))feedback[key]={accepted:v.accepted,dismissed:v.dismissed};
 }
 return {revision:raw.revision,preferences:out,feedback};
}
function apply(p){
 const root=document.documentElement;
 const local=readUiPreferences();
 const theme=p.theme==="system"?(matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"):p.theme;
 applyUiPreferences({...local,theme,density:p.density==="compact"?"compact":"comfortable"});
 rememberBootTheme(theme);
 root.style.setProperty("--dz-account-font",fontChoice(p.font).stack);
 root.dataset.dzLocale=p.locale;
 root.dataset.v4Appearance="true";root.dataset.v4Nav=p.navPosition;root.dataset.v4Font=p.font;root.dataset.v4Density=p.density;root.dataset.v4Labels=String(p.navLabels);
 for(const [key,value] of Object.entries({"--v4-pref-accent":p.accent,"--v4-pref-ambient":p.ambient,"--v4-pref-glow":String(p.glow/100),"--v4-pref-font-scale":String(p.fontScale/100),"--v4-pref-sidebar":p.sidebarWidth+"px","--v4-pref-radius":p.cornerRadius+"px","--v4-pref-blur":p.glassBlur+"px","--v4-pref-message-width":p.messageWidth+"px"})){
  if(value===null)root.style.removeProperty(key);else root.style.setProperty(key,value);
 }
 return theme;
}
function clear(){
 const root=document.documentElement;
 root.style.removeProperty("--dz-account-font");
 delete root.dataset.dzLocale;
 for(const key of ["v4Appearance","v4Nav","v4Font","v4Density","v4Labels"])delete root.dataset[key];
 for(const key of ["accent","ambient","glow","font-scale","sidebar","radius","blur","message-width"])root.style.removeProperty("--v4-pref-"+key);
 rememberBootTheme(null);
 applyUiPreferences(readUiPreferences());
}
const route="/dz/v2/personal/appearance";
export function useProductAppearance(sessionKey){
 const [receipt,setReceipt]=useState(null),[error,setError]=useState(""),[pending,setPending]=useState(false),[effectiveTheme,setEffectiveTheme]=useState("light");
 const active=useRef(null);
 useEffect(()=>{
  setReceipt(null);setError("");setPending(false);
  if(!sessionKey)return;
  const c=new AbortController(),ctx={c,current:null,writing:false,sessionKey};active.current=ctx;
  const accept=raw=>{const next=validateSnapshot(raw);if(c.signal.aborted||active.current!==ctx||ctx.current&&next.revision<=ctx.current.revision)return;ctx.current=next;setReceipt(next);setEffectiveTheme(apply(next.preferences));};
  ctx.accept=accept;
  const refresh=async()=>{if(ctx.writing||c.signal.aborted)return;try{const raw=await requestJson(route,{signal:c.signal});if(!c.signal.aborted&&active.current===ctx){accept(raw);setError("");}}catch(e){if(!c.signal.aborted&&active.current===ctx)setError(e.message);}};
  ctx.refresh=refresh;void refresh();
  const timer=setInterval(()=>{if(document.visibilityState==="visible")void refresh();},5000);
  const onVisible=()=>{if(document.visibilityState==="visible")void refresh();};
  const media=matchMedia("(prefers-color-scheme: dark)"),onTheme=()=>{if(ctx.current)setEffectiveTheme(apply(ctx.current.preferences));};
  document.addEventListener("visibilitychange",onVisible);window.addEventListener("focus",onVisible);media.addEventListener("change",onTheme);
  return()=>{c.abort();clearInterval(timer);document.removeEventListener("visibilitychange",onVisible);window.removeEventListener("focus",onVisible);media.removeEventListener("change",onTheme);if(active.current===ctx){active.current=null;clear();}};
 },[sessionKey]);
 async function update(patch,expectedRevision){
  const ctx=active.current;
  if(!ctx?.current||ctx.writing)return false;
  if(expectedRevision!==undefined&&expectedRevision!==ctx.current.revision){setError("Appearance changed. Load latest preferences.");return false;}
  ctx.writing=true;setPending(true);setError("");
  try{
   const prior=ctx.current;
   const raw=await requestJson(route,{method:"PATCH",body:{expected_revision:expectedRevision??prior.revision,patch},signal:ctx.c.signal});
   if(ctx.c.signal.aborted||active.current!==ctx)return false;
   const next=validateSnapshot(raw);
   if(Object.hasOwn(patch,"taskWorkspaceProfiles")){
    if(!sameTaskProfiles(next.preferences.taskWorkspaceProfiles,patch.taskWorkspaceProfiles)||next.revision<prior.revision||(!sameTaskProfiles(prior.preferences.taskWorkspaceProfiles,patch.taskWorkspaceProfiles)&&next.revision!==prior.revision+1))throw Error("Task workspace profile save not confirmed; reload preferences.");
   }
   ctx.accept(raw);return true;
  }
  catch(e){if(!ctx.c.signal.aborted&&active.current===ctx){setError(e.message);if(e.status===409||Object.hasOwn(patch,"taskWorkspaceProfiles")){ctx.writing=false;void ctx.refresh();}}return false;}
  finally{if(active.current===ctx&&!ctx.c.signal.aborted){ctx.writing=false;setPending(false);}}
 }
 async function feedback(preset,choice){
  const ctx=active.current;
  if(!ctx?.current?.preferences?.adaptiveLearning||ctx.writing)return false;
  if(preset&&(!feedbackCategories.includes(preset)||!["accepted","dismissed"].includes(choice)))return false;
  // Serialize account preference and explicit feedback changes through the
  // existing owner-scoped controller; never silently retry an uncertain write.
  ctx.writing=true;setPending(true);setError("");
  try{
   const prior=ctx.current;
   const raw=await requestJson(route+"/feedback",{method:preset?"POST":"DELETE",...(preset?{body:{preset,choice}}:{}),signal:ctx.c.signal});
   if(active.current!==ctx||ctx.c.signal.aborted)return false;
   const next=validateSnapshot(raw);
   if(!next.preferences.adaptiveLearning||next.revision<prior.revision)throw Error("Layout feedback receipt not confirmed.");
   if(preset){
    const old=prior.feedback[preset]||{accepted:0,dismissed:0},expected={...old};
    if(expected.accepted+expected.dismissed>=20){expected.accepted=Math.floor(expected.accepted/2);expected.dismissed=Math.floor(expected.dismissed/2);}
    expected[choice]++;
    if(next.revision!==prior.revision+1||next.feedback[preset]?.accepted!==expected.accepted||next.feedback[preset]?.dismissed!==expected.dismissed)throw Error("Layout feedback receipt changed; read latest account preferences.");
   }else if(Object.keys(next.feedback).length||next.revision!==prior.revision+(Object.keys(prior.feedback).length?1:0))throw Error("Feedback removal not confirmed.");
   ctx.accept(raw);return true;
  }catch(e){if(active.current===ctx&&!ctx.c.signal.aborted)setError(e.message||"Layout feedback not confirmed; refresh account preferences.");return false;}
  finally{if(active.current===ctx&&!ctx.c.signal.aborted){ctx.writing=false;setPending(false);void ctx.refresh();}}
 }
 async function setTaskProfile(task,layout,expectedRevision){
  const ctx=active.current;
  if(!ctx?.current||ctx.writing||expectedRevision!==ctx.current.revision)return false;
  const next=changeTaskProfile(ctx.current.preferences.taskWorkspaceProfiles,task,layout);
  if(!next)return false;
  return update({taskWorkspaceProfiles:next},expectedRevision);
 }
 function reapply(){const ctx=active.current;if(ctx?.current)setEffectiveTheme(apply(ctx.current.preferences));}
 return {receipt:active.current?.sessionKey===sessionKey?receipt:null,error,pending,update,effectiveTheme,reapply,feedback,setTaskProfile};
}
