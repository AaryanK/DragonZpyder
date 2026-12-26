// Framework-independent native transcript and public execution evidence store.
// Controller and React consume the same store; transport does not import presentation.
export const validArtifact=f=>f&&typeof f.id==="string"&&/^[a-f0-9-]{36}$/i.test(f.id)&&typeof f.filename==="string";
// Accept proposals only from response metadata associated with an exact request.
const workflowId=v=>typeof v==="string"&&/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/.test(v);
const boundedInt=(v,min,max)=>Number.isInteger(v)&&v>=min&&v<=max;
export function workflowRelativeTiming(plan){
  const minutes=plan?.start_after_minutes,seconds=plan?.start_after_seconds;
  if(seconds!=null)return boundedInt(seconds,1,86400)&&minutes===1?{value:seconds,unit:"seconds"}:null;
  return boundedInt(minutes,1,1440)?{value:minutes,unit:"minutes"}:null;
}
export function workflowPhaseTiming(phase){
  const minutes=phase?.wait_after_previous_minutes??0,seconds=phase?.wait_after_previous_seconds??0;
  if(!boundedInt(minutes,0,10080)||!boundedInt(seconds,0,604800)||(minutes&&seconds))return null;
  return seconds?{value:seconds,unit:"seconds"}:{value:minutes,unit:"minutes"};
}
export function workflowTimingLabel(timing){
  if(!timing)return "Timing unavailable";
  const {value,unit}=timing;
  return value+" "+(value===1?unit.slice(0,-1):unit);
}
// A display projection of the exact generated request. No new authority,
// hidden transport or replacement text: the original remains the chat payload
// and is available verbatim in disclosure, including historical messages.
export const workflowRequestPrefix="Prepare a NEW workflow proposal for review, without scheduling or modifying an existing proposal or registered workflow. Use this graph and trigger; re-evaluate all available tool contracts, bindings, output acceptance and current permissions. Do not assume previously authorized scope is reusable.\n";
export function parseWorkflowRequest(raw){
  if(typeof raw!=="string"||raw.length>15000||!raw.startsWith(workflowRequestPrefix))return null;
  const body=raw.slice(workflowRequestPrefix.length),suffixAt=body.indexOf("\nAttached: ");
  const encoded=suffixAt<0?body:body.slice(0,suffixAt);
  try{
    const graph=JSON.parse(encoded),keys=Object.keys(graph||{}).sort().join(",");
    if(keys!=="execution_mode,objective,phases,trigger"||JSON.stringify(graph,null,2)!==encoded||typeof graph.objective!=="string"||!graph.objective.trim()||graph.objective.length>4000||!["serial","dag_v1"].includes(graph.execution_mode)||!graph.trigger||Object.keys(graph.trigger).sort().join(",")!=="detail,type"||!["once","recurring","event"].includes(graph.trigger.type)||typeof graph.trigger.detail!=="string"||!graph.trigger.detail.trim()||graph.trigger.detail.length>200||!Array.isArray(graph.phases)||!graph.phases.length||graph.phases.length>6)return null;
    const seen=new Set();
    for(const phase of graph.phases){
      if(!phase||typeof phase.id!=="string"||!/^[a-z][a-z0-9_]{0,39}$/.test(phase.id)||seen.has(phase.id)||typeof phase.objective!=="string"||!phase.objective.trim()||phase.objective.length>2000||!Array.isArray(phase.depends_on)||phase.depends_on.some(id=>!seen.has(id))||!workflowPhaseTiming(phase)||!Array.isArray(phase.required_artifact_names)||!phase.required_artifact_names.every(x=>typeof x==="string")||!Array.isArray(phase.required_tool_steps)||!phase.required_tool_steps.every(x=>typeof x==="string")||!(phase.expected_answer==null||typeof phase.expected_answer==="string"))return null;
      if(phase.run_if!=null&&(!phase.depends_on.includes(phase.run_if.phase_id)||!Array.isArray(phase.run_if.path)||!phase.run_if.path.every(v=>typeof v==="string"||Number.isInteger(v))||typeof phase.run_if.equals!=="boolean"))return null;
      if(phase.wait_after_dependencies_seconds!=null&&(!Number.isInteger(phase.wait_after_dependencies_seconds)||phase.wait_after_dependencies_seconds<0||phase.wait_after_dependencies_seconds>604800))return null;
      seen.add(phase.id);
    }
    return {graph,attachmentNote:suffixAt<0?"":body.slice(suffixAt+1)};
  }catch{return null;}
}
export function validWorkflowReview(record,requestId,conversationId){
  if(!record||!["finite","cron"].includes(record.kind)||!workflowId(requestId)||!workflowId(conversationId))return false;
  const plan=record.plan;
  if(!plan||plan.request_id!==requestId||plan.conversation_id!==conversationId||typeof plan.objective!=="string"||!plan.objective.trim()||plan.objective.length>4000||!Array.isArray(plan.phases)||!plan.phases.length||plan.phases.length>20||!plan.phases.every(p=>p&&typeof p.objective==="string"&&p.objective.length<=2000))return false;
  if(!Array.isArray(plan.attachment_ids)||!Array.isArray(plan.mcp_connection_ids)||typeof plan.allow_computer!=="boolean"||typeof record.expires_at!=="string"||!Number.isFinite(Date.parse(record.expires_at)))return false;
  if(record.kind==="cron"&&(!record.cron||typeof record.cron.expression_utc!=="string"||!(record.cron.max_runs===null||(Number.isInteger(record.cron.max_runs)&&record.cron.max_runs>0))||!(record.cron.days===null||(Number.isInteger(record.cron.days)&&record.cron.days>0))))return false;
  if(record.kind==="finite"){
    if(plan.start_at){
      if(typeof plan.start_at!=="string"||!Number.isFinite(Date.parse(plan.start_at))||plan.start_after_seconds!=null||plan.start_after_minutes!==1)return false;
    }else if(!workflowRelativeTiming(plan))return false;
  }
  if(!plan.phases.every((p,i)=>{const timing=workflowPhaseTiming(p);return timing!==null&&(i>0||timing.value===0);}))return false;
  if(plan.execution_mode!=null&&!["serial","dag_v1"].includes(plan.execution_mode))return false;
  if(plan.execution_mode==="dag_v1"){
    if(record.kind!=="finite"||plan.allow_appearance)return false;
    // Mixed plans are independently validated by the server before it creates
    // trusted response metadata. A client merely checks shape and frozen pins;
    // it does not grant any capability or authorize a scheduler invocation.
    const pure=new Set(["workflow_clock","workflow_value","workflow_compare","workflow_sum","workflow_assert","workflow_table","workflow_dataset","workflow_json","workflow_json_parse","workflow_arithmetic"]);
    const allSteps=plan.phases.flatMap(p=>Array.isArray(p.tool_chain?.steps)?p.tool_chain.steps:[]);
    if(allSteps.some(s=>!s||typeof s.tool!=="string"||!/^[A-Za-z_][A-Za-z0-9_-]{0,79}$/.test(s.tool)))return false;
    const names=new Set(allSteps.map(s=>s.tool));
    const mixed=[...names].some(n=>!pure.has(n));
    if(!mixed&&(plan.allow_computer||plan.allow_media||plan.mcp_connection_ids.length||plan.attachment_ids.length))return false;
    if(mixed){
      const pins=plan.capability_contracts;
      if(!pins||typeof pins!=="object"||Array.isArray(pins)||Object.keys(pins).length!==names.size||[...names].some(n=>!Object.hasOwn(pins,n)||!/^([a-f0-9]{64})$/.test(pins[n])))return false;
      const mcp=new Set(["describe_tool","invoke_tool","invoke_workflow_mcp_action"]);
      const aliases=new Set(allSteps.filter(s=>mcp.has(s.tool)).map(s=>s.arguments?.provider_id));
      if([...aliases].some(a=>typeof a!=="string"||!/^c[a-f0-9]{30}$/.test(a))||aliases.size!==plan.mcp_connection_ids.length||!plan.mcp_connection_ids.every(a=>aliases.has(a))||new Set(plan.mcp_connection_ids).size!==aliases.size)return false;
      if(plan.allow_computer!==[...names].some(n=>n.startsWith("computer_")))return false;
      if(Boolean(plan.allow_media)!==[...names].some(n=>["inspect_image","transcribe_audio","generate_image","generate_speech"].includes(n)))return false;
      if(plan.attachment_ids.length>5||new Set(plan.attachment_ids).size!==plan.attachment_ids.length||!plan.attachment_ids.every(workflowId))return false;
    }
    const seen=new Set();
    for(const p of plan.phases){
      const deps=p.depends_on??[],wait=p.wait_after_dependencies_seconds??0,condition=p.run_if;
      if(typeof p.id!=="string"||!/^[a-z][a-z0-9_]{0,39}$/.test(p.id)||seen.has(p.id)||!Array.isArray(deps)||deps.length>5||new Set(deps).size!==deps.length||deps.some(id=>!seen.has(id))||!boundedInt(wait,0,604800)||wait&&!deps.length||workflowPhaseTiming(p).value!==0)return false;
      if(condition!=null&&(!condition||typeof condition!=="object"||!deps.includes(condition.phase_id)||!Array.isArray(condition.path)||condition.path.length>12||condition.path.some(k=>!(typeof k==="string"&&k.length||Number.isInteger(k)&&k>=0))||typeof condition.equals!=="boolean"))return false;
      if(!p.tool_chain||!Array.isArray(p.tool_chain.steps)||!p.tool_chain.steps.length||!p.tool_chain.result||!mixed&&Array.isArray(p.required_artifact_names)&&p.required_artifact_names.length)return false;
      const inputs=p.required_input_artifact_names??[];
      if(!Array.isArray(inputs)||inputs.length>5||new Set(inputs).size!==inputs.length||inputs.some(name=>typeof name!=="string"||!name.trim()||name.length>180)||!mixed&&inputs.length)return false;
      seen.add(p.id);
    }
  }
  return typeof record.digest==="string"&&/^[a-f0-9]{64}$/.test(record.digest);
}
export function validMcpAppResults(value){
  if(!Array.isArray(value))return [];
  const object=v=>v!==null&&typeof v==="object"&&!Array.isArray(v);
  const sha=v=>typeof v==="string"&&/^[a-f0-9]{64}$/.test(v);
  const seen=new Set(),records=[];
  for(const x of value.slice(0,2)){try{if(!object(x)||!workflowId(x.id)||seen.has(x.id)||!/^c[a-f0-9]{30}$/.test(x.account_id)||!/^[A-Za-z0-9_.:-]{1,160}$/.test(x.tool_name)||!sha(x.resource_id_sha256)||!sha(x.result_sha256)||!object(x.arguments)||!object(x.result)||x.result.isError===true||!Array.isArray(x.result.content)||!x.result.content.every(c=>object(c)&&c.type==="text"&&typeof c.text==="string")||Object.hasOwn(x.result,"structuredContent")&&!object(x.result.structuredContent))continue;
    const record={id:x.id,account_id:x.account_id,tool_name:x.tool_name,resource_id_sha256:x.resource_id_sha256,result_sha256:x.result_sha256,arguments:x.arguments,result:{content:x.result.content.map(c=>({type:"text",text:c.text})),...(Object.hasOwn(x.result,"structuredContent")?{structuredContent:x.result.structuredContent}:{})}};
    if(new TextEncoder().encode(JSON.stringify(record)).length<=48000){records.push(record);seen.add(x.id);}
  }catch{}}
  return records;
}
const publicOutcomes=new Set(["returned","failed","uncertain","approval_required","authorization_required","provider_response"]);
// UI vocabulary maps recorded tool names, never assistant prose or guessed results.
const activityLabels = Object.freeze({
  write_todos:["Planning the task","plan"], task:["Delegating work","tasks"],
  search_tools:["Finding tools","search"], describe_tool:["Reading tool capabilities","tools"],
  search_apps:["Finding connected apps","search"], list_app_tools:["Listing app tools","plug"],
  discover_mcp_actions:["Discovering connected app tools","plug"], describe_mcp_action:["Reading app capabilities","plug"],
  invoke_tool:["Using connected app","plug"], prepare_mcp_action:["Preparing external action","shield"],
  get_mcp_action_status:["Checking external action","shield"], request_app_connection:["Connecting an app","plug"],
  web_search:["Searching the web","globe"], web_fetch:["Reading a web source","globe"],
  computer_shell:["Running a computer command","computer"], computer_python:["Running Python","computer"],
  computer_read_file:["Reading a workspace file","file"], computer_write_file:["Writing a workspace file","file"],
  computer_list_files:["Listing workspace files","folder"], computer_search_files:["Searching workspace files","search"],
  computer_import_attachment:["Importing an attachment","file"], computer_inspect_attachment:["Inspecting an attachment","file"],
  computer_read_pdf_page:["Reading a PDF page","file"], computer_publish_file:["Publishing a file","file"],
  inspect_attachment:["Inspecting an attachment","file"], create_document_artifact:["Creating a document","file"],
  create_spreadsheet_artifact:["Creating a spreadsheet","file"], create_text_artifact:["Creating a file","file"],
  read_file:["Reading a file","file"], write_file:["Writing a file","file"], edit_file:["Editing a file","edit"],
  ls:["Listing files","folder"], glob:["Finding files","search"], grep:["Searching file contents","search"],
  eval:["Running a calculation","activity"], appearance_get:["Reading appearance settings","settings"],
  appearance_update:["Updating appearance","settings"], memory_search:["Searching memory","search"],
  user_chat_rename:["Renaming the conversation","edit"], surface_web_describe:["Preparing interactive presentation","panel"]
});
export function executionStepPresentation(step){
  const name=typeof step.name==="string"?step.name:"";
  const mapped=Object.hasOwn(activityLabels,name)?activityLabels[name]:null;
  const external=name.startsWith("mcp_read_")||["invoke_tool","prepare_mcp_action","get_mcp_action_status"].includes(name);
  const icon=mapped?.[1]||(external?"plug":name.startsWith("workflow_")?"tasks":"tools");
  // Operation names come from validated server receipts. Do not display opaque alias suffixes.
  if(typeof step.operation==="string"&&/^[A-Za-z0-9_.:-]{1,80}$/.test(step.operation)&&!/^mcp_read_/.test(step.operation)){
    return {label:step.operation.replace(/[_]+/g," "),icon};
  }
  if(mapped)return {label:mapped[0],icon};
  if(name.startsWith("mcp_read_"))return {label:"Reading from connected app",icon};
  if(name.startsWith("workflow_"))return {label:"Working with a workflow",icon};
  return {label:"Using a tool",icon};
}
export function executionStepLabel(step){return executionStepPresentation(step).label;}
export function executionStepStatus(step){
  return ({provider_response:"Provider response received",authorization_required:"Waiting for authorization",approval_required:"Waiting for approval",uncertain:"Outcome uncertain",failed:"Failed",returned:"Returned"})[step.outcome]||({dispatched:"Executing",returned:"Returned",failed:"Failed",unconfirmed:"Outcome uncertain"})[step.status]||"Unknown";
}
export function executionStepNeedsAttention(step){
  return step.status==="failed"||step.status==="unconfirmed"||["failed","uncertain","approval_required","authorization_required"].includes(step.outcome);
}
// Aggregate successful routine calls by exact recorded identity across intervening calls.
// Preserve separate actions, provider responses, failures, authorizations and in-flight steps.
export function groupExecutionSteps(steps){
  const groups=[],byKey=new Map();
  for(const step of steps){
    const canGroup=step.status==="returned"&&(!step.outcome||step.outcome==="returned")&&!["prepare_mcp_action","request_app_connection","get_mcp_action_status"].includes(step.name);
    const key=JSON.stringify([step.name,step.operation??null]);
    const prev=canGroup?byKey.get(key):null;
    if(prev){
      prev.count++;prev.calls.push(step);
      prev.elapsed_ms=Number.isFinite(prev.elapsed_ms)&&Number.isFinite(step.elapsed_ms)?prev.elapsed_ms+step.elapsed_ms:undefined;
    }else{
      const item={...step,count:1,canGroup,calls:[step]};
      groups.push(item);if(canGroup)byKey.set(key,item);
    }
  }
  return groups;
}
export function summarizeExecutionSteps(steps,limit=6){
  const groups=groupExecutionSteps(steps);
  const attention=steps.filter(executionStepNeedsAttention).length;
  const running=steps.filter(step=>step.status==="dispatched").length;
  const priority=groups.filter(step=>executionStepNeedsAttention(step)||step.status==="dispatched");
  const routine=groups.filter(step=>!priority.includes(step));
  const shown=new Set([...priority,...routine.slice().reverse()].slice(0,limit));
  return {groups,visible:groups.filter(step=>shown.has(step)),hidden:groups.length-shown.size,attention,running};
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
    const mcpResumeId=typeof item.resume_id==="string"&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(item.resume_id)?item.resume_id:undefined;
    if(old?.mcpActionState===item.state&&old?.mcpResumeId===mcpResumeId)continue;
    if(old)publishTranscript({rows:transcript.rows.map(row=>row.id===old.id?{...row,content,mcpActionState:item.state,mcpRequestId,mcpResumeId}:row)});
    else addTranscriptRow("assistant",content,{mcpActionId:item.action_id,mcpActionState:item.state,mcpRequestId,mcpResumeId,meta:"MCP action · "+item.action_id.slice(0,8),restoring:true});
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
