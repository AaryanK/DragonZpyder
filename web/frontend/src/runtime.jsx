import {diagnosticHttp} from "./frontend-diagnostics.js";
import React, { createContext, useContext } from "react";
import {savePersonalDraft} from "./draft-storage.js";

export const RuntimeContext = createContext({ status: "checking", year: 2026 });
export function RuntimeDot() {
  const { status } = useContext(RuntimeContext);
  return (
    <span id="runtime-dot" className={status === "online" ? "online" : status === "error" ? "error" : ""}
      style={{ display: "inline-block", width: "7px", height: "7px", borderRadius: "50%", background: "#858a81" }}
      aria-hidden="true" />
  );
}
export function RuntimeText() {
  const { status } = useContext(RuntimeContext);
  return <span id="runtime-text" aria-live="polite">
    {status === "online" ? "Operly runtime reachable"
      : status === "error" ? "Runtime status unavailable" : "Checking runtime…"}
  </span>;
}
export function RuntimeYear() {
  const { year } = useContext(RuntimeContext);
  return <span id="year">{year}</span>;
}


// Shared transport for first-party and temporarily retained compatibility adapters.
// Never retry mutations; the request ledger remains the authority for recovery.
export class ApiError extends Error {
  constructor(message,{status=0,code="REQUEST_FAILED",retryable=false,details={}}={}){
    super(message);this.name="ApiError";this.status=status;this.code=code;this.retryable=retryable;this.details=details||{};
  }
}
export function getCookie(name){
  const prefix=name+"=";
  for(const part of document.cookie.split(";")){const value=part.trim();if(value.startsWith(prefix))return decodeURIComponent(value.slice(prefix.length));}
  return null;
}
export function errorDetail(payload,status){
  const detail=payload&&typeof payload==="object"?payload.detail:null;
  if(detail&&typeof detail==="object")return new ApiError(String(detail.message||detail.code||"Request failed ("+status+")"),{status,code:String(detail.code||"HTTP_"+status),retryable:Boolean(detail.retryable),details:detail.details&&typeof detail.details==="object"?detail.details:{}});
  return new ApiError(typeof detail==="string"?detail:"Request failed ("+status+")",{status,code:"HTTP_"+status,retryable:status>=500});
}
export async function requestJson(path,{method="GET",body,csrf=true,csrfToken=null,firstParty=true,allowMissingCsrf=false,signal}={}){
  if(typeof path!=="string"||!path.startsWith("/")||path.startsWith("//")||path.includes("\\"))throw new ApiError("Invalid same-origin API path");
  const upper=method.toUpperCase(),headers={Accept:"application/json"};
  if(firstParty&&upper==="POST"&&path==="/dz/v2/personal/chat"){headers["X-DZ-Client-Surface"]="web";const zone=Intl.DateTimeFormat().resolvedOptions().timeZone;if(zone)headers["X-DZ-Client-Timezone"]=zone;}
  if(body!==undefined)headers["Content-Type"]="application/json";
  if(!["GET","HEAD","OPTIONS"].includes(upper)&&csrf){
    const token=csrfToken||(firstParty?getCookie("__Host-dz_csrf"):getCookie("__Host-operly_csrf")||getCookie("operly_csrf"));
    if(!token&&!allowMissingCsrf)throw new ApiError("Secure session token is missing. Sign in again.",{code:"CSRF_TOKEN_MISSING",status:401});
    headers[firstParty&&path.startsWith("/dz/")?"X-DZ-CSRF":"X-CSRF-Token"]=token||"";
  }
  let response;
  const observedStart=typeof performance!=="undefined"?performance.now():0;
  const observedRequestId=path==="/dz/v2/personal/chat"?body?.request_id:path.match(/^\/dz\/v2\/personal\/requests\/([0-9a-f-]{36})(?:\/delivery-receipt)?$/i)?.[1];
  try{response=await fetch(path,{method:upper,headers,body:body===undefined?undefined:JSON.stringify(body),credentials:"same-origin",redirect:"error",cache:"no-store",signal});}
  catch(error){if(firstParty)diagnosticHttp(path,observedStart,{outcome:error.name==="AbortError"?"cancelled":"failed",category:error.name==="AbortError"?"abort":"network_error",requestId:observedRequestId});if(error.name==="AbortError")throw error;throw new ApiError("Could not reach DragonZpyder: "+error.message,{code:"NETWORK_ERROR",retryable:true});}
  let raw;try{raw=await response.text();}catch(error){if(firstParty)diagnosticHttp(path,observedStart,{status:response.status,outcome:"failed",category:"network_error",requestId:observedRequestId});throw error;}let payload={},parseFailed=false;
  if(raw){try{payload=JSON.parse(raw);}catch{payload={detail:raw};parseFailed=true;}}
  if(firstParty)diagnosticHttp(path,observedStart,{status:response.status,outcome:response.ok&&!parseFailed?"returned":"failed",category:!response.ok?"http_error":parseFailed?"parse_error":undefined,requestId:observedRequestId});
  if(!response.ok)throw errorDetail(payload,response.status);
  return payload;
}
export function identityRequest(path,options={}){
  // Pre-authentication requests have no CSRF cookie yet. The server enforces
  // the corresponding identity endpoint's own origin/challenge requirements.
  return requestJson(path,{...options,firstParty:true,allowMissingCsrf:true});
}


// Single browser workspace snapshot. The network controller can update this
// store but cannot render or replace React-owned UI. The server snapshot is
// intentionally anonymous, so prerendering cannot expose account data.
const initialWorkspace=Object.freeze({
  session:null,profile:null,firstParty:false,routingResolved:false,bootstrapComplete:false,
  selectedMcpConnections:[],mcpConnectionMode:"automatic",mcpCatalog:null,workflowSync:null,nativeApprovalSummary:null,nativeCapabilities:{},agentFiles:[],
  conversationId:null,archiveSelected:false,selectionVersion:0,
  conversations:[],historyState:"loading",approvals:[],sending:false,lastRequestId:null,runningRequests:[],recoveredRequests:[],activeRunCount:0,runLimitReached:false,recoveryLocked:false,
  runtime:{mode:null,text:"Checking runtime…"},authError:"",toast:"",
  draft:"",consent:{computer:false,media:false,durable:false},
  meshBusy:false,meshAttachments:false,approvalOpen:false,approvalBusy:null,
  openConversation:null,removeAttachment:null,approve:null,reject:null
});
export let workspaceState=initialWorkspace;
const workspaceListeners=new Set();
export const subscribeWorkspace=fn=>{workspaceListeners.add(fn);return()=>workspaceListeners.delete(fn);};
export function patchWorkspace(patch){
  workspaceState=Object.freeze({...workspaceState,...patch});
  workspaceListeners.forEach(fn=>fn());
  return workspaceState;
}
// Tab-local preferences are not credentials or authorization. Only restore
// against the identity confirmed by the server; the API rechecks every alias.
const mcpSelectionKey="dz.mcp.selection.v2";
const validMcpAliases=ids=>Array.isArray(ids)?[...new Set(ids.filter(x=>typeof x==="string"&&/^c[a-f0-9]{30}$/.test(x)))].slice(0,10):[];
const scopeKey=id=>typeof id==="string"&&/^[0-9a-f-]{36}$/i.test(id)?"native:"+id:"new";
const defaultMcp=()=>({selectedMcpConnections:[],mcpConnectionMode:"automatic"});
function storedMcp(accountId){
  if(typeof accountId!=="string"||!accountId)return null;
  try{
    const item=JSON.parse(sessionStorage.getItem(mcpSelectionKey)||"null");
    return item?.accountId===accountId&&item.scopes&&typeof item.scopes==="object"&&!Array.isArray(item.scopes)?item:{accountId,scopes:{}};
  }catch{return {accountId,scopes:{}};}
}
export function readMcpPreference(accountId,conversationId=null){
  const item=storedMcp(accountId)?.scopes[scopeKey(conversationId)];
  return item?.mode==="selected_only"?{selectedMcpConnections:validMcpAliases(item.ids),mcpConnectionMode:"selected_only"}:defaultMcp();
}
export function readMcpSelection(accountId,conversationId=null){return readMcpPreference(accountId,conversationId).selectedMcpConnections;}
export function clearMcpSelection(){try{sessionStorage.removeItem(mcpSelectionKey);sessionStorage.removeItem("dz.mcp.selection.v1");}catch{}}
export function saveMcpPreference(accountId,conversationId,mode,ids){
  const item=storedMcp(accountId);
  if(!item)return;
  const scope=scopeKey(conversationId),scopes=item.scopes;
  if(mode==="selected_only"){delete scopes[scope];scopes[scope]={mode,ids:validMcpAliases(ids)};}
  else delete scopes[scope];
  try{sessionStorage.setItem(mcpSelectionKey,JSON.stringify(item));}catch{}
}
export function setMcpSelection(ids,{mode="selected_only"}={}){
  const selectedMcpConnections=mode==="selected_only"?validMcpAliases(ids):[];
  const mcpConnectionMode=mode==="selected_only"?"selected_only":"automatic";
  if(workspaceState.firstParty)saveMcpPreference(workspaceState.session?.accountId,workspaceState.conversationId,mcpConnectionMode,selectedMcpConnections);
  patchWorkspace({selectedMcpConnections,mcpConnectionMode});
}
const mcpAliasValid=v=>typeof v==="string"&&/^c[a-f0-9]{30}$/.test(v);
const mcpProviderValid=v=>typeof v==="string"&&/^[a-z][a-z0-9_-]{1,30}$/.test(v);
const mcpScopesOf=v=>Array.isArray(v)?v.filter(x=>typeof x==="string"&&x.length<=160).slice(0,100):null;
export const normalizeMcpCatalog=(p,c)=>{
  if(!Array.isArray(p.providers)||!Array.isArray(c.connections)||p.providers.some(x=>!mcpProviderValid(x?.provider_id))||c.connections.some(x=>!mcpAliasValid(x?.connection_id)||!mcpProviderValid(x.provider_id)||typeof x.status!=="string"))throw Error("Invalid connected apps catalog.");
  return {providers:p.providers.map(x=>({provider_id:x.provider_id,description:typeof x.description==="string"?x.description.slice(0,320):"",requested_scopes:mcpScopesOf(x.requested_scopes),interactive_views:x.interactive_views===true,native_tools:x.native_tools===true})),
    connections:c.connections.map(x=>({connection_id:x.connection_id,provider_id:x.provider_id,label:typeof x.label==="string"?x.label.slice(0,160):"",status:x.status==="active"||x.status==="expired"||x.status==="revoked"?x.status:"unknown",automatic_chat:x.automatic_chat===true,automatic_actions:x.automatic_chat===true&&x.automatic_actions===true,scopes:mcpScopesOf(x.scopes),expires_at:typeof x.expires_at==="string"&&Number.isFinite(Date.parse(x.expires_at))?x.expires_at:null}))};
};
export function useWorkspaceState(){
  return React.useSyncExternalStore(subscribeWorkspace,()=>workspaceState,()=>initialWorkspace);
}
export function setWorkspaceDraft(value){
  const draft=String(value??"").slice(0,12000),s=workspaceState;
  if(s.firstParty&&s.session?.accountId&&!s.archiveSelected&&!window.dragonzpyderMesh?.isActive?.()){
    savePersonalDraft(s.session.accountId,s.conversationId?"native:"+s.conversationId:"new",draft);
  }
  patchWorkspace({draft});
}
export function clearWorkspaceConsent(){patchWorkspace({consent:{computer:false,media:false,durable:false}});}
export function setExecutionStrategy(value){
  const s=workspaceState;
  if(!s.firstParty||!s.session||s.archiveSelected||s.sending||s.nativeCapabilities.adaptive_model_selection_enabled!==true||!["default","economy","speed","quality","personalized","adaptive"].includes(value))return;
  const consent={...s.consent};if(value==="default")delete consent.strategy;else consent.strategy=value;
  patchWorkspace({consent});
}
export function setWorkspaceConsent(key,value){
  const capability={computer:"computer_enabled",media:"media_enabled",durable:"durable_workflows_enabled"}[key];
  const s=workspaceState;
  if(!capability||s.nativeCapabilities[capability]!==true||!s.firstParty||!s.session||s.archiveSelected||s.sending)return;
  patchWorkspace({consent:{...s.consent,[key]:Boolean(value)}});
}
