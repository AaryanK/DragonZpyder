// Private, signed control-plane route only. No Computer session or caller command.
import { spawn } from "node:child_process";

const OPS=new Set(["check","oauth","discover","invoke","probe","primitive","interactive","catalog"]);
const MAX_INPUT=128000, MAX_OUTPUT=256000;
let active=false;

export function encodeMcpOperation(operation) {
  if (!operation || typeof operation!=="object" || Array.isArray(operation) || !OPS.has(operation.op))
    throw Object.assign(new Error("Invalid restricted MCP operation"),{statusCode:422});
  const raw=Buffer.from(JSON.stringify(operation));
  if(raw.length>MAX_INPUT)throw Object.assign(new Error("MCP request exceeds bound"),{statusCode:413});
  return raw;
}

export function decodeMcpReceipt(raw) {
  if(!Buffer.isBuffer(raw) || raw.length>MAX_OUTPUT)throw new Error("Invalid restricted MCP receipt");
  const receipt=JSON.parse(raw.toString("utf8"));
  if(!receipt || receipt.ok!==true || !Object.hasOwn(receipt,"value"))
    throw new Error("Invalid restricted MCP receipt");
  return receipt;
}

export async function runMcpOperation(operation,response) {
  const raw=encodeMcpOperation(operation);
  if(active)throw Object.assign(new Error("Restricted MCP execution host busy"),{statusCode:503});
  active=true;
  try {
    return await new Promise((resolve,reject)=>{
      // Explicitly separate this service process from uid 10001 used for all
      // user Computer namespaces. No inherited API/runner environment.
      const child=spawn("/usr/local/bin/python3",["-m","agent_platform.mcp_network_boundary","--runner"],{
        uid:10002,gid:10002,cwd:"/opt/dz-mcp",detached:true,
        env:{PATH:"/usr/local/bin:/usr/bin:/bin",PYTHONPATH:"/opt/dz-mcp",
             PYTHONDONTWRITEBYTECODE:"1",DRAGONZPYDER_MCP_NAMESPACE_ENABLED:"1"},
        stdio:["pipe","pipe","pipe"],
      });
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
      const timer=setTimeout(()=>complete(new Error("Deadline exceeded")),50000);
      response?.once("close",abort);
      child.on("error",error=>complete(error));
      child.stdin.on("error",error=>complete(error));
      child.stdout.on("data",chunk=>{
        if(settled)return;
        total+=chunk.length;
        if(total>MAX_OUTPUT)return complete(new Error("Response limit"));
        chunks.push(chunk);
      });
      // Never log arbitrary provider data or credential material.
      child.stderr.on("data",chunk=>{
        if(diagnostic.length<4096)diagnostic=Buffer.concat([diagnostic,chunk.subarray(0,4096-diagnostic.length)]);
      });
      child.on("close",code=>{
        if(settled)return;
        try {
          if(code!==0){
            const category=diagnostic.toString("utf8").match(/MCP namespace exit stage=(launch|preflight|operation) category=(namespace_creation|launcher_permission|launcher_path_or_mount|launcher_version|child_import|child_rejected|unclassified_child_exit|wire_validation|output_schema|structured_missing|protocol_rejected|provider_failure|unsupported_content|result_bound|continuation|invalid_arguments|schema_changed|tool_unavailable|provider_timeout|connection_failure) code=(-?\d{1,3})/);
            console.warn("DZ_MCP_EXECUTION_HOST_CHILD_FAILED"+(category?" stage="+category[1]+" category="+category[2]+" code="+category[3]:""));
            throw new Error("Child exited");
          }
          complete(null,decodeMcpReceipt(Buffer.concat(chunks)));
        } catch(error){complete(error);}
      });
      child.stdin.end(raw);
    });
  } finally {active=false;}
}
