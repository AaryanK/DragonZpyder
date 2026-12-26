// Private, signed control-plane route only. No Computer session or caller command.
import { spawn } from "node:child_process";

const OPS=new Set(["check","oauth","discover","invoke","probe","primitive","interactive","catalog","app_resource","app_catalog","app_read"]);
const MAX_INPUT=128000, MAX_OUTPUT=256000, MAX_APP_OUTPUT=2*1024*1024;
export const MAX_ARTIFACT_INPUT=15*1024*1024;
function inputLimit(operation){
  if(!Object.hasOwn(operation,"artifact_bound"))return MAX_INPUT;
  const grant=operation.grant;
  const bound=operation.artifact_bound;
  const convenience=bound===true && operation.name==="send_message" && grant?.url==="https://gmailmcp.googleapis.com/mcp/v1";
  const generic=Array.isArray(bound) && bound.length>=1 && bound.length<=10 &&
    bound.every(x=>x && Object.keys(x).length===2 && ["base64","utf8"].includes(x.encoding) &&
      Array.isArray(x.path) && x.path.length>=1 && x.path.length<=16 &&
      x.path.every(p=>(typeof p==="string"&&p.length>0&&p.length<=256)||(Number.isInteger(p)&&p>=0&&p<=10000)));
  const policy=operation.payload?.policy;
  const interactive=operation.op==="interactive" &&
    policy?.interactive_form===true && policy?.provider_driven_form===true &&
    !policy.provider_read && !policy.app_view && policy.mode==="sdk_auto" &&
    policy.endpoint===grant?.url && policy.tool===operation.name &&
    policy.issuer==="https://accounts.google.com" &&
    /^https:\/\/[a-z]+mcp\.googleapis\.com\/mcp\/v1$/.test(grant?.url??"") &&
    operation.payload?.connection_id===grant?.provider_id &&
    !Object.hasOwn(operation.payload,"artifact_binding") &&
    Array.isArray(grant?.capabilities) && grant.capabilities.length===1;
  if((!convenience&&!generic) || (operation.op!=="invoke"&&!interactive) ||
     (operation.audience??"model")!=="model" || grant?.sdk_mode!=="sdk_auto" ||
     typeof grant?.url!=="string" || !grant.url.startsWith("https://") || !Array.isArray(grant.capabilities) ||
     !grant.capabilities.includes(operation.name))
    throw Object.assign(new Error("Unreviewed binary MCP operation"),{statusCode:422});
  return MAX_ARTIFACT_INPUT;
}
const outputLimit=operation=>operation?.op==="app_resource"?MAX_APP_OUTPUT:MAX_OUTPUT;
// Match the API's two-operation allowance. Other API processes may share
// this host, so bound admission centrally instead of rejecting normal bursts.
export function createMcpAdmission({capacity=2,maxWaiting=8,waitMs=15000}={}) {
  let active=0;
  const waiting=[];
  function drain(){
    while(active<capacity && waiting.length){
      const next=waiting.shift();
      next.cleanup();
      if(next.response?.destroyed){next.reject(new Error("Request cancelled"));continue;}
      active++;
      next.resolve(releaseSlot());
    }
  }
  function releaseSlot(){
    let released=false;
    return ()=>{
      if(released)return;
      released=true;
      active--;
      drain();
    };
  }
  return async function admit(response){
    if(response?.destroyed)throw new Error("Request cancelled");
    if(active<capacity && waiting.length===0){active++;return releaseSlot();}
    if(waiting.length>=maxWaiting){
      console.warn("DZ_MCP_EXECUTION_HOST_QUEUE_FULL");
      throw Object.assign(new Error("Restricted MCP execution queue full"),{statusCode:503});
    }
    return new Promise((resolve,reject)=>{
      const cancel=(error)=>{
        const index=waiting.indexOf(entry);
        if(index<0)return;
        waiting.splice(index,1);
        entry.cleanup();
        reject(error);
      };
      const abort=()=>cancel(new Error("Request cancelled"));
      const timer=setTimeout(()=>{
        console.warn("DZ_MCP_EXECUTION_HOST_QUEUE_TIMEOUT");
        cancel(Object.assign(new Error("Restricted MCP execution queue timeout"),{statusCode:503}));
      },waitMs);
      const entry={resolve,reject,response,cleanup:()=>{clearTimeout(timer);response?.off("close",abort);}};
      response?.once("close",abort);
      waiting.push(entry);
      drain();
    });
  };
}
// The Computer and the restricted MCP host have independent qualification
// receipts. A pending MCP startup is not authority to run a provider call.
// Bound authenticated waiters and their delay; no request bodies or provider
// data enter readiness diagnostics, and an aborted waiter never dispatches.
export function createMcpStartupGate({check,waitMs=4000,maxWaiting=8}={}){
  if(typeof check!=="function")throw new Error("Missing MCP startup check");
  let state="idle",pending=null,waiting=0;
  function start(){
    if(state!=="idle")return;
    state="starting";
    const started=performance.now();
    pending=Promise.resolve().then(check).then(receipt=>{
      state=receipt?.ok===true&&receipt.value?.ready===true?"ready":"failed";
    },()=>{state="failed";}).finally(()=>{
      console.info("DZ_COMPUTER_STARTUP_STAGE "+JSON.stringify({stage:"mcp_preflight",outcome:state==="ready"?"pass":"failed",duration_ms:Math.round(performance.now()-started)}));
      if(state==="ready")console.info("DZ_MCP_EXECUTION_HOST_READY");
      else console.warn("DZ_MCP_EXECUTION_HOST_PREFLIGHT_FAILED");
    });
  }
  function wait(response){
    if(response?.destroyed)return Promise.resolve(false);
    if(state==="ready")return Promise.resolve(true);
    if(state!=="starting"||waiting>=maxWaiting)return Promise.resolve(false);
    waiting++;
    return new Promise(resolve=>{
      let settled=false;
      const finish=value=>{
        if(settled)return;settled=true;waiting--;clearTimeout(timer);
        response?.off("close",cancel);
        resolve(value&&!response?.destroyed);
      };
      const cancel=()=>finish(false);
      const timer=setTimeout(cancel,waitMs);
      response?.once("close",cancel);
      pending.then(()=>finish(state==="ready"),cancel);
      if(response?.destroyed)cancel();
    });
  }
  return {start,wait,get ready(){return state==="ready";}};
}
const admitMcp=createMcpAdmission();

export function encodeMcpOperation(operation) {
  if (!operation || typeof operation!=="object" || Array.isArray(operation) || !OPS.has(operation.op))
    throw Object.assign(new Error("Invalid restricted MCP operation"),{statusCode:422});
  const raw=Buffer.from(JSON.stringify(operation));
  if(raw.length>inputLimit(operation))throw Object.assign(new Error("MCP request exceeds bound"),{statusCode:413});
  return raw;
}

export function decodeMcpReceipt(raw,operation) {
  if(!Buffer.isBuffer(raw) || raw.length>outputLimit(operation))throw new Error("Invalid restricted MCP receipt");
  const receipt=JSON.parse(raw.toString("utf8"));
  const categories=new Set("namespace_creation launcher_permission launcher_path_or_mount launcher_version child_import child_rejected unclassified_child_exit wire_validation output_schema structured_missing protocol_rejected header_mismatch unsupported_protocol_version provider_failure unsupported_content result_bound continuation invalid_arguments schema_changed tool_unavailable provider_timeout connection_failure http_auth_denied http_not_found http_rate_limited http_client_error http_server_error http_redirect transport_connect transport_timeout transport_protocol sdk_validation sdk_protocol endpoint_rejected approval_required calendar_events_not_returned".split(" "));
  if(receipt?.ok===false&&categories.has(receipt.error_code)&&Object.keys(receipt).length===2)return {ok:false,error_code:receipt.error_code};
  if(!receipt || receipt.ok!==true || !Object.hasOwn(receipt,"value"))
    throw new Error("Invalid restricted MCP receipt");
  return receipt;
}

export async function runMcpOperation(operation,response) {
  const raw=encodeMcpOperation(operation);
  const queuedAt=Date.now();
  const release=await admitMcp(response);
  console.info("DZ_MCP_EXECUTION_HOST_ADMITTED wait_ms="+(Date.now()-queuedAt));
  let childStarted=false;
  try {
    if(response?.destroyed)throw new Error("Request cancelled");
    const remaining=50000-(Date.now()-queuedAt);
    if(remaining<=0)throw new Error("Restricted MCP operation deadline exceeded");
    return await new Promise((resolve,reject)=>{
      // Explicitly separate this service process from uid 10001 used for all
      // user Computer namespaces. No inherited API/runner environment.
      const child=spawn("/usr/local/bin/python3",["-m","agent_platform.mcp_network_boundary","--runner"],{
        uid:10002,gid:10002,cwd:"/opt/dz-mcp",detached:true,
        env:{PATH:"/usr/local/bin:/usr/bin:/bin",PYTHONPATH:"/opt/dz-mcp",
             PYTHONDONTWRITEBYTECODE:"1",DRAGONZPYDER_MCP_NAMESPACE_ENABLED:"1"},
        stdio:["pipe","pipe","pipe"],
      });
      childStarted=true;
      let settled=false,total=0;const chunks=[];
      let diagnostic=Buffer.alloc(0);
      const terminate=()=>{
        if(child.pid)try{process.kill(-child.pid,"SIGKILL");}catch{}
      };
      const complete=(error,value)=>{
        if(settled)return;settled=true;clearTimeout(timer);
        response?.off("close",abort);
        if(error){terminate();reject(new Error("Restricted MCP operation failed"));}
        else resolve(value);
      };
      const abort=()=>complete(new Error("Request cancelled"));
      const timer=setTimeout(()=>complete(new Error("Deadline exceeded")),remaining);
      response?.once("close",abort);
      child.on("error",error=>complete(error));
      child.stdin.on("error",error=>complete(error));
      child.stdout.on("data",chunk=>{
        if(settled)return;
        total+=chunk.length;
        if(total>outputLimit(operation))return complete(new Error("Response limit"));
        chunks.push(chunk);
      });
      // Never log arbitrary provider data or credential material.
      child.stderr.on("data",chunk=>{
        if(diagnostic.length<4096)diagnostic=Buffer.concat([diagnostic,chunk.subarray(0,4096-diagnostic.length)]);
      });
      child.on("close",code=>{
        release();
        if(settled)return;
        try {
          if(code!==0){
            const category=diagnostic.toString("utf8").match(/MCP namespace exit stage=(launch|preflight|operation) category=(namespace_creation|launcher_permission|launcher_path_or_mount|launcher_version|child_import|child_rejected|unclassified_child_exit|wire_validation|output_schema|structured_missing|protocol_rejected|header_mismatch|unsupported_protocol_version|provider_failure|unsupported_content|result_bound|continuation|invalid_arguments|schema_changed|tool_unavailable|provider_timeout|connection_failure|http_auth_denied|http_not_found|http_rate_limited|http_client_error|http_server_error|http_redirect|transport_connect|transport_timeout|transport_protocol|sdk_validation|sdk_protocol|endpoint_rejected|calendar_events_not_returned) code=(-?\d{1,3})/);
            console.warn("DZ_MCP_EXECUTION_HOST_CHILD_FAILED"+(category?" stage="+category[1]+" category="+category[2]+" code="+category[3]:""));
            throw new Error("Child exited");
          }
          complete(null,decodeMcpReceipt(Buffer.concat(chunks),operation));
        } catch(error){complete(error);}
      });
      child.stdin.end(raw);
    });
  } finally {if(!childStarted)release();}
}
