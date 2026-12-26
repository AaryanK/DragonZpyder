// Privacy-minimal diagnostics: fixed enums, no payloads, DOM, arbitrary URLs,
// filenames, messages, keypresses, exception text, stack traces or fingerprints.
// Session identity is issued by the authenticated server per document load.
const ROOT="/dz/v2/personal/frontend-diagnostics";
const surfaces=new Set(["chat","tasks","library","connections","memory","projects","activity","computer","customize","approvals","settings"]);
const stages=new Set(["boot","hydrate","render","authenticated","navigation","http","response_applied","request_unconfirmed","runtime_error","pagehide","pageshow"]);
const endpoints=new Set(["runtime_status","identity","chat","chat_stream","history","files","projects","workflows","appearance","memory","connections","approvals","delivery","request_status"]);
const outcomes=new Set(["started","returned","failed","cancelled","unknown","recovered"]);
const categories=new Set(["javascript_error","unhandled_rejection","hydration_recovered","network_error","http_error","parse_error","auth_error","abort","bootstrap_error"]);
const uuid=/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
const MAX_EVENTS=240,BATCH=16;
let state="initial",session=null,owner=null,epoch=0,ordinal=0,prelude=[],queue=[],timer=null,busy=false,installed=false,surface="chat",lastRender="",lost=0;
const inBrowser=()=>typeof window!=="undefined"&&typeof performance!=="undefined";
function ms(max=86400000){return Math.min(max,Math.max(0,Math.round(performance.now())));}
function csrf(){return document.cookie.split(";").map(x=>x.trim()).find(x=>x.startsWith("__Host-dz_csrf="))?.slice("__Host-dz_csrf=".length)||"";}
function request(path,method="GET",body,keepalive=false){
 const headers={Accept:"application/json"};
 if(method!=="GET"){const token=csrf();if(!token)return Promise.reject(new Error("session unavailable"));headers["X-DZ-CSRF"]=decodeURIComponent(token);}
 if(body!==undefined)headers["Content-Type"]="application/json";
 return fetch(ROOT+path,{method,headers,body:body===undefined?undefined:JSON.stringify(body),credentials:"same-origin",cache:"no-store",redirect:"error",keepalive});
}
function cleaned(stage,fields={}){
 if(!stages.has(stage))return null;
 const out={stage,elapsed_ms:ms()};
 for(const [name,set] of Object.entries({surface:surfaces,shell:new Set(["legacy","v4","loading"]),theme:new Set(["light","dark","system"]),endpoint:endpoints,outcome:outcomes,category:categories}))if(set.has(fields[name]))out[name]=fields[name];
 if(Number.isInteger(fields.status_code)&&fields.status_code>=100&&fields.status_code<=599)out.status_code=fields.status_code;
 if(Number.isInteger(fields.duration_ms)&&fields.duration_ms>=0&&fields.duration_ms<=3600000)out.duration_ms=fields.duration_ms;
 if(typeof fields.request_id==="string"&&uuid.test(fields.request_id))out.request_id=fields.request_id;
 return out;
}
function schedule(){if(timer===null&&session&&queue.length)timer=setTimeout(()=>{timer=null;void flush();},2000);}
function enqueue(event){
 if(ordinal>=MAX_EVENTS){lost++;return;}
 queue.push({...event,ordinal:++ordinal});
 if(queue.length>=BATCH&&!busy)void flush();else schedule();
}
export function diagnosticEvent(stage,fields={}){
 if(!inBrowser()||state==="disabled")return;
 const record=cleaned(stage,fields);if(!record)return;
 if(state==="initial"||state==="checking"){
  // Only fixed, bounded application boot/render observations before the
  // authenticated consent lookup. No request IDs or interaction events.
  if(["boot","hydrate","render"].includes(stage)&&prelude.length<8)prelude.push(record);
  return;
 }
 if(state==="active")enqueue(record);
}
export function diagnosticRender({shell,theme,nextSurface}){
 if(!surfaces.has(nextSurface))return;
 const key=shell+"/"+theme+"/"+nextSurface;
 if(key===lastRender)return;
 const previous=surface;lastRender=key;surface=nextSurface;
 diagnosticEvent("render",{surface,shell,theme});
 if(previous!==surface)diagnosticEvent("navigation",{surface,shell,theme,outcome:"returned"});
}
export function initFrontendDiagnostics(route){
 if(!inBrowser()||installed||route!=="app"&&route!=="account")return;
 installed=true;surface=route==="account"?"settings":"chat";
 diagnosticEvent("boot",{surface,outcome:"started"});
 window.addEventListener("error",()=>diagnosticEvent("runtime_error",{surface,category:"javascript_error",outcome:"failed"}));
 window.addEventListener("unhandledrejection",()=>diagnosticEvent("runtime_error",{surface,category:"unhandled_rejection",outcome:"failed"}));
 window.addEventListener("pagehide",()=>{diagnosticEvent("pagehide",{surface,outcome:"unknown"});void flush(true);});
 window.addEventListener("pageshow",e=>{if(e.persisted)diagnosticEvent("pageshow",{surface,outcome:"returned"});});
}
export function stopFrontendDiagnostics(){
 ++epoch;state="disabled";session=null;owner=null;queue=[];prelude=[];ordinal=0;lastRender="";busy=false;
 if(timer!==null)clearTimeout(timer);timer=null;
}
export async function startFrontendDiagnostics(identity){
 if(!installed||!identity||owner===identity||state==="disabled")return;
 if(owner!==null&&owner!==identity){stopFrontendDiagnostics();return;}
 owner=identity;state="checking";
 const expected=++epoch;
 try{
  const consent=await request("/consent");
  const allowed=consent.ok?await consent.json():{};
  if(epoch!==expected)return;
  if(allowed.available!==true||allowed.enabled!==true){stopFrontendDiagnostics();return;}
  const response=await request("/session","POST");
  const data=response.ok?await response.json():{};
  if(epoch!==expected)return;
  if(!uuid.test(data.session_id||"")){stopFrontendDiagnostics();return;}
  session=data.session_id;state="active";ordinal=0;
  const initial=prelude;prelude=[];for(const item of initial)enqueue(item);
  diagnosticEvent("authenticated",{surface,outcome:"returned"});
  schedule();
 }catch{if(epoch===expected)stopFrontendDiagnostics();}
}
async function flush(keepalive=false){
 if(!session||state!=="active"||queue.length===0||busy&&!keepalive)return;
 if(timer!==null)clearTimeout(timer);timer=null;
 const expected=epoch, sid=session;
 // A pagehide may not finish; include queued events in one bounded keepalive.
 // An in-flight batch owns its ordinals; duplicate receipt is harmless.
 const events=queue.splice(0,BATCH);busy=true;
 try{
  const response=await request("/events","POST",{session_id:sid,events},keepalive);
  if(epoch!==expected)return;
  if([401,403,404,429].includes(response.status)){stopFrontendDiagnostics();return;}
  if(!response.ok)lost+=events.length;
  else {const data=await response.json();if(data.limit_reached){stopFrontendDiagnostics();return;}}
 }catch{if(epoch===expected)lost+=events.length;}
 finally{if(epoch===expected){busy=false;schedule();}}
}
export function endpointForPath(path){
 // Parse only known first-party endpoint families locally. Never retain or
 // transmit the original path, query, conversation ID, or filename.
 if(typeof path!=="string")return null;
 const pathname=path.split("?")[0];
 if(pathname==="/dz/status"||pathname==="/dz/v2/personal/status")return "runtime_status";
 if(/^\/dz\/identity\/v1\/(?:me|logout)$/.test(pathname)||pathname==="/dz/v2/personal/session")return "identity";
 if(pathname==="/dz/v2/personal/chat")return "chat";
 if(pathname==="/dz/v2/personal/chat/stream")return "chat_stream";
 if(/^\/dz\/v2\/personal\/requests\/[0-9a-f-]{36}\/delivery-receipt$/.test(pathname))return "delivery";
 if(/^\/dz\/v2\/personal\/requests(?:\/|$)/.test(pathname))return "request_status";
 if(/^\/dz\/v2\/personal\/conversations(?:\/|$)/.test(pathname))return "history";
 if(/^\/dz\/v2\/personal\/files(?:\/|$)/.test(pathname))return "files";
 if(/^\/dz\/v2\/personal\/projects(?:\/|$)/.test(pathname))return "projects";
 if(/^\/dz\/v2\/personal\/(?:goals|workflows|cron-workflows|event-workflows)(?:\/|$)/.test(pathname))return "workflows";
 if(/^\/dz\/v2\/personal\/appearance(?:\/|$)/.test(pathname))return "appearance";
 if(/^\/dz\/v2\/personal\/(?:memory|memory-settings)(?:\/|$)/.test(pathname))return "memory";
 if(/^\/dz\/internal\/mcp\/(?:providers|connections)(?:\/|$)/.test(pathname))return "connections";
 if(/^\/dz\/v2\/personal\/approvals(?:\/|$)/.test(pathname))return "approvals";
 return null;
}
export function diagnosticHttp(path,started,{status,outcome,category,requestId}={}){
 const endpoint=endpointForPath(path);if(!endpoint||!inBrowser())return;
 diagnosticEvent("http",{endpoint,surface,status_code:status,outcome,category,request_id:requestId,duration_ms:Math.min(3600000,Math.max(0,Math.round(performance.now()-started)))});
}
export async function readDiagnosticConsent(){const r=await request("/consent");if(!r.ok)throw Error("Diagnostics unavailable");return r.json();}
export async function updateDiagnosticConsent(enabled){
 const r=await request("/consent","PUT",{enabled});if(!r.ok)throw Error("Diagnostics setting could not be saved");return r.json();
}
