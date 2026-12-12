// Framework-independent native transcript and public execution evidence store.
// Controller and React consume the same store; transport does not import presentation.
export const validArtifact=f=>f&&typeof f.id==="string"&&/^[a-f0-9-]{36}$/i.test(f.id)&&typeof f.filename==="string";
const publicOutcomes=new Set(["returned","failed","uncertain","approval_required","authorization_required","provider_response"]);
export function executionStepLabel(step){
  if(typeof step.operation==="string"&&/^[A-Za-z0-9_.:-]{1,80}$/.test(step.operation))return step.operation.replace(/[_]+/g," ");
  if(typeof step.name!=="string")return "Tool operation";
  if(step.name==="invoke_tool"||step.name.startsWith("mcp_read_"))return "External read";
  if(step.name==="prepare_mcp_action")return "External action";
  return step.name;
}
export function executionStepStatus(step){
  return ({provider_response:"Provider response received",authorization_required:"Waiting for authorization",approval_required:"Waiting for approval",uncertain:"Outcome uncertain",failed:"Failed",returned:"Returned"})[step.outcome]||({dispatched:"Executing",returned:"Returned",failed:"Failed",unconfirmed:"Outcome uncertain"})[step.status]||"Unknown";
}

// Collapse only contiguous returned calls; do not group dispatch, failed,
 // authorization, uncertainty or external action outcomes.
export function groupExecutionSteps(steps){
  const groups=[];
  for(const step of steps){
    const canGroup=step.status==="returned"&&(!step.outcome||step.outcome==="returned")&&step.name!=="prepare_mcp_action"&&step.name!=="request_app_connection";
    const prev=groups.at(-1);
    if(canGroup&&prev?.canGroup&&prev.name===step.name&&prev.operation===step.operation){
      prev.count++;prev.calls.push(step);
      prev.elapsed_ms=Number.isFinite(prev.elapsed_ms)&&Number.isFinite(step.elapsed_ms)?prev.elapsed_ms+step.elapsed_ms:undefined;
    }else groups.push({...step,count:1,canGroup,calls:[step]});
  }
  return groups;
}

export function createExecutionProgress(prompt,{recorded=false,elapsedMs=null,truncated=false}={}){
  const listeners=new Set(),files=new Map(),steps=new Map();
  let state={started:performance.now(),phase:"Waiting for execution",finished:false,files:[],steps:[],plan:[],model:"",recorded,elapsedMs,truncated},sequence=0;
  const store={snapshot:()=>state,subscribe:fn=>{listeners.add(fn);return()=>listeners.delete(fn);}};
  const publish=patch=>{state={...state,...patch,files:[...files.values()],steps:[...steps.values()]};listeners.forEach(fn=>fn());};
  const file=(info,verified=false)=>{if(validArtifact(info))files.set(info.id,{info,verified:verified||files.get(info.id)?.verified===true});};
  return {store,
    event(event){
      if(state.finished||!event)return;
      if(Number.isInteger(event.sequence)){if(event.sequence<=sequence)return;sequence=event.sequence;}
      if(event.type==="phase"&&typeof event.message==="string")publish({phase:event.message.slice(0,180)});
      else if(event.type==="plan_status"&&Array.isArray(event.items))publish({plan:event.items.filter(x=>x&&typeof x.title==="string"&&["pending","in_progress","completed"].includes(x.status)).slice(0,40)});
      else if(event.type==="tool_status"&&typeof event.id==="string"&&typeof event.name==="string"&&["dispatched","returned","failed"].includes(event.status)&&(steps.has(event.id)||steps.size<200)){const {id,name,status,operation,outcome,elapsed_ms}=event;steps.set(id,{id,name,status,
        ...(typeof operation==="string"&&/^[A-Za-z0-9_.:-]{1,80}$/.test(operation)?{operation}:{}),
        ...(publicOutcomes.has(outcome)?{outcome}:{}),
        ...(Number.isFinite(elapsed_ms)&&elapsed_ms>=0?{elapsed_ms}:{})});publish({});}
      else if(event.type==="artifact_status"&&event.status==="integrity_verified"){file(event.artifact,true);publish({});}
      else if(event.type==="artifact_status"&&event.status==="readback_unconfirmed")publish({phase:"File readback not confirmed"});
    },
    finish(result,error){
      if(state.finished)return;
      for(const info of Array.isArray(result?.artifacts)?result.artifacts:[])file(info,info.integrity_verified===true);
      for(const [id,step] of steps)if(step.status==="dispatched")steps.set(id,{...step,status:"unconfirmed"});
      publish({finished:true,endedAt:performance.now(),model:typeof result?.model_route==="string"?result.model_route.slice(0,100):"",phase:error?"Execution outcome not confirmed":result?.status==="completed"?"Execution returned":result?.status==="incomplete"?"Execution incomplete":"Execution ended"});
    }
  };
}



export function restoreExecutionProgress(record){
  if(!record||!Array.isArray(record.events)||!["completed","incomplete"].includes(record.status)||record.events.length>512)return undefined;
  const progress=createExecutionProgress("",{recorded:true,elapsedMs:Number.isFinite(record.elapsed_ms)&&record.elapsed_ms>=0?record.elapsed_ms:null,truncated:record.truncated===true});
  for(const event of record.events)if(event&&["tool_status","plan_status"].includes(event.type))progress.event(event);
  progress.finish({status:record.status});
  return progress;
}

export const initialTranscript={rows:[],visible:false,mesh:false,archived:false,files:[],notice:""};
let transcript=initialTranscript,transcriptSequence=0;
const transcriptListeners=new Set(),retainedTranscripts=new Set();
export function retainTranscript(){const handle={snapshot:transcript};retainedTranscripts.add(handle);return handle;}
export function restoreTranscript(handle){if(retainedTranscripts.has(handle))publishTranscript(handle.snapshot);}
export function releaseTranscript(handle){retainedTranscripts.delete(handle);}
export const subscribeTranscript=fn=>{transcriptListeners.add(fn);return()=>transcriptListeners.delete(fn);};
function publishTranscript(patch){
  transcript={...transcript,...patch};
  transcriptListeners.forEach(fn=>fn());
}
export function clearTranscript({visible=false,archived=false}={}){
  publishTranscript({rows:[],visible,archived,files:[],notice:""});
}
export function setTranscriptVisibility(visible){publishTranscript({visible});}
export function setTranscriptMesh(mesh){publishTranscript({mesh});}
export function setTranscriptFiles(files){publishTranscript({files:Array.isArray(files)?files.filter(validArtifact).slice(0,100):[]});}
export function setTranscriptNotice(notice){publishTranscript({notice:String(notice||"")});}
export function appendWorkflowResults(receipts,conversationId){
  if(!Array.isArray(receipts))return 0;
  const seen=new Set(transcript.rows.map(row=>row.workflowResultId).filter(Boolean));
  let count=0;
  for(const item of receipts){
    if(item?.conversation_id!==conversationId||typeof item.id!=="string"||!/^workflow-result:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}:(?:failure:)?\d+$/i.test(item.id)||seen.has(item.id)||typeof item.content!=="string"||!item.content.trim())continue;
    seen.add(item.id);
    const time=typeof item.created_at==="string"?new Date(item.created_at):null;
    const stamp=time&&Number.isFinite(time.getTime())?time.toLocaleString():"";
    addTranscriptRow("assistant",item.content,{workflowResultId:item.id,
      error:/^workflow-result:[0-9a-f-]{36}:failure:/i.test(item.id),
      meta:(/^workflow-result:[0-9a-f-]{36}:failure:/i.test(item.id)?"Background workflow · needs attention":"Background workflow")+(item.objective?" · "+String(item.objective).slice(0,100):"")+(stamp?" · "+stamp:""),
      artifacts:Array.isArray(item.artifacts)?item.artifacts.filter(validArtifact):[],restoring:true});
    count++;
  }
  return count;
}
export function applyMcpActionUpdates(updates,conversationId){
  if(!Array.isArray(updates))return 0;
  const labels={pending:"Awaiting your approval in Connected Apps.",executing:"Approved action is executing.",completed:"The MCP provider returned a response. The external effect has not been independently verified.",cancelled:"Action cancelled.",expired:"Action approval expired.",rejected:"Action rejected.",uncertain:"Action outcome is uncertain. Do not retry automatically."};
  let count=0;
  for(const item of updates.slice(0,175)){
    if(item?.conversation_id!==conversationId||typeof item.action_id!=="string"||!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(item.action_id)||!Object.hasOwn(labels,item.state))continue;
    const old=transcript.rows.find(row=>row.mcpActionId===item.action_id);
    const content=labels[item.state];
    const mcpRequestId=typeof item.request_id==="string"&&/^[0-9a-f-]{36}$/i.test(item.request_id)?item.request_id:undefined;
    if(old?.mcpActionState===item.state)continue;
    if(old)publishTranscript({rows:transcript.rows.map(row=>row.id===old.id?{...row,content,mcpActionState:item.state,mcpRequestId}:row)});
    else addTranscriptRow("assistant",content,{mcpActionId:item.action_id,mcpActionState:item.state,mcpRequestId,meta:"MCP action · "+item.action_id.slice(0,8),restoring:true});
    count++;
  }
  return count;
}
export function addTranscriptRow(role,content,options={}){
  const id=++transcriptSequence;
  publishTranscript({visible:true,rows:[...transcript.rows,{id,role,content:String(content||""),...options}]});
  return {id,update(patch){
    const updateRows=rows=>rows.map(row=>row.id===id?{...row,...patch}:row);
    for(const handle of retainedTranscripts)if(handle.snapshot.rows.some(row=>row.id===id))handle.snapshot={...handle.snapshot,rows:updateRows(handle.snapshot.rows)};
    if(transcript.rows.some(row=>row.id===id))publishTranscript({rows:updateRows(transcript.rows)});
  }};
}

export const getTranscriptSnapshot=()=>transcript;
export const getInitialTranscriptSnapshot=()=>initialTranscript;
