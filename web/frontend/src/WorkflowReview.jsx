import React from "react";
import {createPortal} from "react-dom";
import {UiIcon} from "./UiIcon.jsx";
import {useWorkspaceState,workspaceState,setWorkspaceDraft} from "./runtime.jsx";
import {validWorkflowReview,workflowRelativeTiming,workflowPhaseTiming,workflowTimingLabel,workflowRequestPrefix,parseWorkflowRequest} from "./transcript-store.js";


const phaseName=(phases,id)=>{const i=phases.findIndex(p=>p.id===id);return i<0?id:"Step "+(i+1);};
const triggerLabel=type=>({once:"One-time task",recurring:"Repeating task",event:"Event-triggered task"})[type]||"Task";
function WorkflowPhaseSummary({phases}){
  return <ol className="dz-workflow-human-phases">{phases.map((phase,i)=>{
    const after=(phase.depends_on||[]).map(id=>phaseName(phases,id)).join(", "),wait=workflowPhaseTiming(phase);
    const dataParents=[...new Set((phase.tool_chain?.steps||[]).flatMap(s=>Object.values(s.bindings||{})).filter(ref=>ref?.source?.startsWith("phase:")).map(ref=>ref.source.slice(6)))];
    const orderOnly=(phase.depends_on||[]).filter(id=>!dataParents.includes(id));
    return <li key={phase.id||i}><strong>{phase.objective}</strong>
      {after&&<small>After {after}</small>}
      {dataParents.length>0&&<small>Uses actual output from {dataParents.map(id=>phaseName(phases,id)).join(", ")}</small>}
      {orderOnly.length>0&&phase.tool_chain&&<small>Ordering only (no input values from {orderOnly.map(id=>phaseName(phases,id)).join(", ")})</small>}
      {wait?.value>0&&<small>Wait {workflowTimingLabel(wait)} after previous phase</small>}
      {phase.wait_after_dependencies_seconds>0&&<small>Wait {workflowTimingLabel({value:phase.wait_after_dependencies_seconds,unit:"seconds"})} after prerequisites</small>}
      {phase.run_if&&<small>Only if {phaseName(phases,phase.run_if.phase_id)}’s {phase.run_if.path?.length?phase.run_if.path.join("."):"result"} is {phase.run_if.equals?"true":"false"}</small>}
      {phase.expected_answer&&<small>Expected answer: {phase.expected_answer}</small>}
      {phase.required_artifact_names?.length>0&&<small>Required files: {phase.required_artifact_names.join(", ")}</small>}
      {phase.required_input_artifact_names?.length>0&&<small>Required input files: {phase.required_input_artifact_names.join(", ")}</small>}
      {(phase.tool_chain?.steps||[]).filter(s=>s.tool==="workflow_platform_write"&&s.arguments?.capability==="personal.projects.create").map(s=><small key={s.id}>Native action: create private project “{s.arguments?.arguments?.name}”</small>)}
      {(phase.tool_chain?.steps||[]).filter(s=>["generate_image","generate_speech","inspect_image","transcribe_audio"].includes(s.tool)).map(s=><small key={s.id}>Metered media: {({generate_image:"image generation",generate_speech:"speech audio generation",inspect_image:"image observation",transcribe_audio:"audio transcription"})[s.tool]}</small>)}
      {phase.tool_chain?.steps?.length>0&&<small>{phase.tool_chain.steps.length} defined tool step(s){phase.required_tool_steps?.length>0?" · "+phase.required_tool_steps.length+" required successful":""}</small>}
    </li>;
  })}</ol>;
}
export function WorkflowRequestCard({raw,prepared,composer=false,disabled=false}){
  const {graph,attachmentNote}=prepared;
  const [editing,setEditing]=React.useState(null),dialog=React.useRef(null);
  React.useEffect(()=>{if(editing){dialog.current?.showModal();}},[editing]);
  const close=()=>{dialog.current?.close();setEditing(null);};
  const edit=()=>setEditing({raw,origin:{session:workspaceState.session,conversationId:workspaceState.conversationId,selectionVersion:workspaceState.selectionVersion}});
  return <section className={"dz-workflow-request"+(composer?" dz-workflow-request-draft":"")} aria-label={composer?"Prepared workflow request":"Workflow request from builder"} tabIndex={composer?0:undefined}>
    <header><UiIcon name="tasks" size={18}/><strong>{composer?"Ready to request a workflow proposal":"Requested a new workflow proposal"}</strong></header>
    <p className="dz-workflow-request-goal">{graph.objective}</p>
    <p className="dz-workflow-request-timing">{triggerLabel(graph.trigger.type)} · {graph.trigger.detail} · {graph.execution_mode==="dag_v1"?"Dependency-based preview":"Sequential steps"}</p>
    <details className="dz-workflow-request-steps" open={!composer||undefined}><summary>{graph.phases.length} {graph.phases.length===1?"step":"steps"} · review instructions</summary><WorkflowPhaseSummary phases={graph.phases}/></details>
    <small>{composer?"Send this to ask the agent to prepare a proposal. Nothing will be scheduled until you review and confirm the new proposal.":"Workflow builder request format. The exact original message requested review only, not scheduling."}</small>
    {attachmentNote&&<p>{attachmentNote}</p>}
    {composer&&<div className="dz-workflow-request-actions"><button type="button" disabled={disabled} onClick={edit}>Edit workflow</button><button type="button" disabled={disabled} onClick={()=>{setWorkspaceDraft("");requestAnimationFrame(()=>document.getElementById("message-input")?.focus());}}>Clear request</button></div>}
    <details className="dz-workflow-request-exact"><summary>Advanced: exact request sent to the agent</summary><pre>{raw}</pre></details>
    {editing&&createPortal(<dialog ref={dialog} className="dz-workflow-edit-dialog" aria-label="Edit prepared workflow request" onCancel={e=>{e.preventDefault();close();}}><WorkflowGraphDraft record={{kind:graph.trigger.type==="recurring"?"cron":"finite",plan:{...graph},durable_dag_preview_enabled:graph.execution_mode==="dag_v1"}} prepared={graph} origin={editing.origin} replaceRequest={editing.raw} onClose={close} onPrepared={close}/></dialog>,document.body)}
  </section>;
}

// Layout from declared dependencies; serial plans retain recorded order rather than imply concurrency.
// Plan-level lineage only: a binding/condition declares an input relationship,
// but its presence does not establish that a runtime value was transferred.
export const workflowDependencyKind=(node,parentId)=>{
  const source="phase:"+parentId,chain=node?.tool_chain;
  const matches=ref=>ref&&typeof ref==="object"&&ref.source===source;
  const steps=Array.isArray(chain?.steps)?chain.steps.slice(0,12):[];
  if(matches(chain?.result)||matches(chain?.monitor_key)||steps.some(step=>Object.values(step?.bindings||{}).some(matches)))return "value";
  if(node?.run_if?.phase_id===parentId||matches(chain?.monitor_condition)||steps.some(step=>matches(step?.when)))return "condition";
  return "order";
};
const graphLayout=(nodes,mode,orientation)=>{
  const byId=new Map(nodes.map(n=>[n.id,n])),depths=new Map(),visiting=new Set();
  let invalid=byId.size!==nodes.length;
  const depth=id=>{
    if(depths.has(id))return depths.get(id);
    if(visiting.has(id)||!byId.has(id)){invalid=true;return 0;}
    visiting.add(id);
    const deps=Array.isArray(byId.get(id).depends_on)?byId.get(id).depends_on:[];
    const level=deps.length?1+Math.max(...deps.map(depth)):0;
    visiting.delete(id);depths.set(id,level);return level;
  };
  nodes.forEach(n=>depth(n.id));
  const levels=[];
  nodes.forEach((n,i)=>{const level=mode==="serial"||invalid?i:depths.get(n.id);(levels[level]??=[]).push(n);});
  const nodeHeight=144,nodeWidth=208,rowHeight=182,columnWidth=252,vertical=orientation==="vertical";
  const width=vertical?Math.max(240,...levels.map(row=>row.length*224+16)):Math.max(240,levels.length*columnWidth+16);
  const height=vertical?Math.max(nodeHeight+16,levels.length*rowHeight+16):Math.max(nodeHeight+16,...levels.map(row=>row.length*rowHeight+16));
  const positions=new Map();
  levels.forEach((row,i)=>row.forEach((node,j)=>positions.set(node.id,vertical
      ?{x:(width-row.length*224)/2+j*224+8,y:8+i*rowHeight,level:i}
      :{x:8+i*columnWidth,y:(height-row.length*rowHeight)/2+j*rowHeight+8,level:i})));
  const edges=nodes.flatMap(n=>(Array.isArray(n.depends_on)?n.depends_on:[]).filter(id=>positions.has(id)&&positions.get(id).level<positions.get(n.id).level).map(id=>({from:id,to:n.id,kind:workflowDependencyKind(n,id)})));
  return {positions,width,height,edges,invalid,nodeHeight,nodeWidth};
};
const graphZoom=value=>Math.max(0.05,Math.min(1.6,Math.round(value*100)/100));
export function WorkflowDependencyGraph({nodes,selected,onSelect,onReorder,mode="serial",states,matchingIds}){
  const uid=React.useId().replace(/[^a-zA-Z0-9_-]/g,""),[dragged,setDragged]=React.useState(null),scroller=React.useRef(null),pointer=React.useRef(null),nextScroll=React.useRef(null);
  const [orientation,setOrientation]=React.useState("vertical"),[zoom,setZoom]=React.useState(1),[grabbing,setGrabbing]=React.useState(false);
  const [viewport,setViewport]=React.useState({x:0,y:0,width:0,height:0,left:false,right:false,up:false,down:false});
  const rows=nodes.slice(0,20),{positions,width,height,edges,invalid,nodeHeight,nodeWidth}=graphLayout(rows,mode,orientation);
  const visualState=id=>states?.get(id)?.displayState||states?.get(id)?.state||"unknown";
  const measurePan=React.useCallback(()=>{const el=scroller.current;if(!el)return;const next={x:el.scrollLeft,y:el.scrollTop,width:el.clientWidth,height:el.clientHeight,
    left:el.scrollLeft>1,right:el.scrollLeft<el.scrollWidth-el.clientWidth-1,up:el.scrollTop>1,down:el.scrollTop<el.scrollHeight-el.clientHeight-1};
    setViewport(prev=>Object.keys(next).every(k=>prev[k]===next[k])?prev:next);},[]);
  React.useLayoutEffect(()=>{const el=scroller.current;if(!el)return;if(nextScroll.current){el.scrollLeft=nextScroll.current.left;el.scrollTop=nextScroll.current.top;nextScroll.current=null;}measurePan();},[zoom,width,height,measurePan]);
  React.useEffect(()=>{const el=scroller.current;if(!el)return;const observer=typeof ResizeObserver!=="undefined"?new ResizeObserver(measurePan):null;observer?.observe(el);measurePan();return()=>observer?.disconnect();},[measurePan]);
  const moveDiagram=(dx,dy)=>{scroller.current?.scrollBy({left:dx*224,top:dy*182,behavior:"instant"});measurePan();};
  const applyZoom=next=>{const el=scroller.current;const z=graphZoom(next);if(!el||z===zoom)return;nextScroll.current={left:Math.max(0,(el.scrollLeft+el.clientWidth/2)*z/zoom-el.clientWidth/2),top:Math.max(0,(el.scrollTop+el.clientHeight/2)*z/zoom-el.clientHeight/2)};setZoom(z);};
  const fit=()=>{const el=scroller.current;if(!el)return;const z=graphZoom(Math.floor(Math.min(1,(el.clientWidth-12)/width,(el.clientHeight-12)/height)*100)/100);if(z===zoom){el.scrollTo({left:0,top:0,behavior:"instant"});measurePan();return;}nextScroll.current={left:0,top:0};setZoom(z);};
  const beginPan=e=>{if(e.button!==0||e.pointerType==="touch"||e.target.closest?.(".fe15-graph-node"))return;const el=scroller.current;pointer.current={id:e.pointerId,x:e.clientX,y:e.clientY,left:el.scrollLeft,top:el.scrollTop};el.setPointerCapture?.(e.pointerId);setGrabbing(true);};
  const panMove=e=>{const start=pointer.current,el=scroller.current;if(!start||start.id!==e.pointerId||!el)return;el.scrollLeft=start.left+start.x-e.clientX;el.scrollTop=start.top+start.y-e.clientY;};
  const endPan=e=>{if(pointer.current?.id!==e.pointerId)return;pointer.current=null;setGrabbing(false);};
  const diagramKeys=e=>{if(e.target!==e.currentTarget)return;const direction={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];if(direction){e.preventDefault();moveDiagram(...direction);}else if(e.key==="+"||e.key==="="){e.preventDefault();applyZoom(zoom+.15);}else if(e.key==="-"){e.preventDefault();applyZoom(zoom-.15);}else if(e.key==="Home"){e.preventDefault();fit();}};
  const overflow=viewport.left||viewport.right||viewport.up||viewport.down;
  const vw=Math.min(width,viewport.width/zoom),vh=Math.min(height,viewport.height/zoom);
  return <section className="fe15-dependency-graph fe15-graph-navigation" aria-label="Workflow dependency graph">
    {invalid&&<p role="alert">Some dependency references are missing or cyclic. Showing recorded order; graph is incomplete.</p>}
    {nodes.length>rows.length&&<p role="status">Showing the first {rows.length} nodes. Additional nodes were not drawn.</p>}
    {!rows.length?<p>No workflow steps to draw.</p>:<>
    <div className="fe15-graph-toolbar" aria-label="Diagram controls">
      <div className="fe15-graph-pan" aria-label="Diagram navigation"><button type="button" aria-label="Scroll diagram left" disabled={!viewport.left} onClick={()=>moveDiagram(-1,0)}>←</button><button type="button" aria-label="Scroll diagram right" disabled={!viewport.right} onClick={()=>moveDiagram(1,0)}>→</button><button type="button" aria-label="Scroll diagram up" disabled={!viewport.up} onClick={()=>moveDiagram(0,-1)}>↑</button><button type="button" aria-label="Scroll diagram down" disabled={!viewport.down} onClick={()=>moveDiagram(0,1)}>↓</button></div>
      <div className="fe15-graph-pan" aria-label="Diagram zoom"><button type="button" aria-label="Zoom out" disabled={zoom<=.05} onClick={()=>applyZoom(zoom-.15)}>−</button><output aria-label="Diagram zoom level">{Math.round(zoom*100)}%</output><button type="button" aria-label="Zoom in" disabled={zoom>=1.6} onClick={()=>applyZoom(zoom+.15)}>+</button><button type="button" onClick={fit}>Fit graph</button><button type="button" aria-pressed={orientation==="horizontal"} onClick={()=>{nextScroll.current={left:0,top:0};setOrientation(v=>v==="vertical"?"horizontal":"vertical");}}>Horizontal</button></div>
    </div>
    <div ref={scroller} onScroll={measurePan} onKeyDown={diagramKeys} onPointerDown={beginPan} onPointerMove={panMove} onPointerUp={endPan} onPointerCancel={endPan} onLostPointerCapture={endPan}
      className="fe15-graph-scroll" data-grabbing={grabbing} role="region" tabIndex={0} aria-label="Scrollable dependency diagram">
      <div className="fe15-graph-scale" style={{width:width*zoom,height:height*zoom}}>
      <div className="fe15-graph-canvas" style={{width,height,transform:"scale("+zoom+")"}}>
        <svg className="fe15-graph-edges" width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden="true"><defs><marker id={uid} markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto"><path d="M0 0L7 3.5L0 7Z" fill="context-stroke"/></marker></defs>{edges.map(e=>{const from=positions.get(e.from),to=positions.get(e.to),vertical=orientation==="vertical",mid=vertical?from.y+nodeHeight+(to.y-from.y-nodeHeight)/2:from.x+nodeWidth+(to.x-from.x-nodeWidth)/2;
          const path=vertical?(to.level-from.level>1?`M${from.x+104} ${from.y+nodeHeight} V${from.y+nodeHeight+10} H4 V${to.y-12} H${to.x+104} V${to.y-2}`:`M${from.x+104} ${from.y+nodeHeight} V${mid} H${to.x+104} V${to.y-2}`):(to.level-from.level>1?`M${from.x+nodeWidth} ${from.y+72} H${from.x+nodeWidth+10} V4 H${to.x-12} V${to.y+72} H${to.x-2}`:`M${from.x+nodeWidth} ${from.y+72} H${mid} V${to.y+72} H${to.x-2}`);
          const dest=visualState(e.to),dash=["pending","blocked","skipped","cancelled","unknown","serial_pending"].includes(dest)?"5 4":e.kind==="order"?"2 4":e.kind==="condition"?"8 3 2 3":undefined;
          return <path key={e.from+":"+e.to} data-from={e.from} data-to={e.to} data-edge-kind={e.kind} data-from-state={visualState(e.from)} data-node-state={dest} d={path} fill="none" stroke="var(--fe15-node-color, currentColor)" strokeWidth="2" strokeDasharray={dash} markerEnd={`url(#${uid})`}/>;})}</svg>
        {rows.map((n,i)=>{const position=positions.get(n.id),state=states?.get(n.id),deps=Array.isArray(n.depends_on)?n.depends_on:[];return <div key={n.id} className="fe15-graph-node" data-node-id={n.id} data-level={position.level} data-node-state={visualState(n.id)} data-recorded-state={state?.state||"unknown"} data-selected={selected===n.id} data-match={!matchingIds||matchingIds.has(n.id)} style={{left:position.x,top:position.y,height:nodeHeight}} draggable={Boolean(onReorder)} onDragStart={e=>{if(!onReorder)return;setDragged(n.id);e.dataTransfer.setData("text/plain",n.id);e.dataTransfer.effectAllowed="move";}} onDragEnd={()=>setDragged(null)} onDragOver={e=>{if(onReorder&&dragged){e.preventDefault();e.dataTransfer.dropEffect="move";}}} onDrop={e=>{if(!onReorder||!dragged)return;e.preventDefault();onReorder(dragged,n.id);setDragged(null);}}>
          {onSelect?<button type="button" aria-pressed={selected===n.id} aria-label={state?`${n.title||n.objective||n.id} · ${state.label}`:`Phase ${i+1} · ${n.id} · ${n.title||n.objective||"New phase"} · Edit phase`} onClick={()=>onSelect(n.id)}><small title={n.id}>Step {i+1}</small><strong title={n.title||n.objective||"New phase"}>{n.title||n.objective||"New phase"}</strong>{state&&<span className="fe15-node-status">{state.label}</span>}</button>:<div><small title={n.id}>Step {i+1}</small><strong title={n.title||n.objective||"New phase"}>{n.title||n.objective||"New phase"}</strong>{state&&<span className="fe15-node-status">{state.label}</span>}</div>}
          <small title={deps.map(id=>phaseName(rows,id)).join(", ")}>{deps.length?deps.length+" prerequisite"+(deps.length===1?"":"s"):"No prerequisites"}{n.run_if?" · Conditional":""}</small>
        </div>;})}
      </div></div>
    </div>
    <div className="fe15-graph-footer"><small>Drag background to pan, or use the diagram controls. Keyboard: arrows, +/−, Home to fit.</small>{overflow&&<svg className="fe15-graph-map" role="img" aria-label="Diagram overview and visible area" viewBox={`0 0 ${width} ${height}`}><rect width={width} height={height} fill="transparent"/>{rows.map(n=>{const p=positions.get(n.id);return <rect key={n.id} data-node-state={visualState(n.id)} x={p.x} y={p.y} width={nodeWidth} height={nodeHeight} rx="9" fill="var(--fe15-node-color,currentColor)"/>;})}<rect x={Math.min(width-vw,viewport.x/zoom)} y={Math.min(height-vh,viewport.y/zoom)} width={vw} height={vh} fill="none" stroke="currentColor" strokeWidth="3" vectorEffect="non-scaling-stroke"/></svg>}</div>
    {states&&mode==="dag_v1"&&<ul className="fe15-graph-legend" aria-label="Workflow graph color legend">{[["completed","Completed"],["running","Running"],["waiting","Waiting / approval"],["failed","Failed / blocked"],["pending","Not started / skipped"]].map(([state,label])=><li key={state} data-node-state={state}><span className="fe15-state-dot" aria-hidden="true"/>{label}</li>)}</ul>}
    <small>{mode==="dag_v1"?"Arrows show planned prerequisites: solid value references, dotted order-only, dash-dot conditions. Destination color reflects recorded node status; dashed pending or blocked edges override reference pattern. No edge alone proves data was transferred. Same-level nodes may be independently scheduled.":"Serial execution order. Arrows are declared prerequisites, not proof of parallel execution or actual data transfer."}</small>
    </>}
  </section>;
}
// A graph is a local draft, never a change to a digest-bound server proposal.
export function WorkflowGraphDraft({record,origin,onClose,onPrepared,prepared,replaceRequest}){
  const state=useWorkspaceState();
  const canRequestDag=record.plan.execution_mode==="dag_v1"||record.durable_dag_preview_enabled===true||state.nativeCapabilities.durable_dag_preview_enabled===true;
  const [mode,setMode]=React.useState(record.plan.execution_mode==="dag_v1"?"dag_v1":"serial");
  const [nodes,setNodes]=React.useState(()=>record.plan.phases.map((p,i)=>({id:typeof p.id==="string"?p.id:"phase_"+(i+1),objective:p.objective,depends_on:Array.isArray(p.depends_on)?p.depends_on:[],wait_after_previous_minutes:p.wait_after_previous_minutes||0,wait_after_previous_seconds:p.wait_after_previous_seconds||0,waitUnit:p.wait_after_previous_seconds>0?"seconds":"minutes",chainSource:p.tool_chain?JSON.stringify(p.tool_chain,null,2):"",required_artifact_names:Array.isArray(p.required_artifact_names)?p.required_artifact_names:[],required_input_artifact_names:Array.isArray(p.required_input_artifact_names)?p.required_input_artifact_names:[],expected_answer:typeof p.expected_answer==="string"?p.expected_answer:"",required_tool_steps:Array.isArray(p.required_tool_steps)?p.required_tool_steps:[],wait_after_dependencies_seconds:p.wait_after_dependencies_seconds||0,conditionSource:p.run_if?JSON.stringify(p.run_if,null,2):""})));
  const [objective,setObjective]=React.useState(record.plan.objective);
  const [timing,setTiming]=React.useState(prepared?prepared.trigger.detail:record.kind==="cron"?record.cron.expression_utc+" UTC; "+(record.cron.max_runs===null?"unlimited occurrences":record.cron.max_runs+" runs maximum")+(record.cron.days===null?" until cancelled or authority revoked":" in "+record.cron.days+" days"):record.plan.start_at||workflowTimingLabel(workflowRelativeTiming(record.plan))+" after confirmation");
  const [trigger,setTrigger]=React.useState(prepared?prepared.trigger.type:record.kind==="cron"?"recurring":record.kind==="event"?"event":"once");
  const [error,setError]=React.useState("");
  const [selected,setSelected]=React.useState(nodes[0]?.id);
  const selectedNode=nodes.find(n=>n.id===selected);
  const scope=React.useRef(origin).current;
  const sameScope=s=>Boolean(scope?.session&&s.session===scope.session&&s.conversationId===scope.conversationId&&s.selectionVersion===scope.selectionVersion);
  const active=sameScope(state)&&!state.archiveSelected&&!state.sending&&!state.meshBusy&&!state.runLimitReached&&!state.recoveryLocked;
  const patch=fields=>setNodes(old=>old.map(n=>n.id===selected?{...n,...fields}:n));
  const remove=()=>{setNodes(old=>old.filter(n=>n.id!==selected).map(n=>({...n,depends_on:n.depends_on.filter(id=>id!==selected)})));setSelected(nodes.find(n=>n.id!==selected)?.id);};
  const add=()=>{let i=1;while(nodes.some(n=>n.id==="phase_"+i))i++;const id="phase_"+i;setNodes(old=>[...old,{id,objective:"",depends_on:old.length?[old.at(-1).id]:[],wait_after_previous_minutes:0,wait_after_previous_seconds:0,waitUnit:"minutes",chainSource:"",required_artifact_names:[],required_input_artifact_names:[],expected_answer:"",required_tool_steps:[],wait_after_dependencies_seconds:0,conditionSource:""}]);setSelected(id);};
  const reorder=(from,to)=>{const i=nodes.findIndex(n=>n.id===from),j=nodes.findIndex(n=>n.id===to);if(i<0||j<0||i===j)return;const next=[...nodes];const [node]=next.splice(i,1);next.splice(j,0,node);if(next.some((n,k)=>n.depends_on.some(d=>!next.slice(0,k).some(p=>p.id===d)))){setError("Remove or change dependencies before reordering.");return;}setNodes(next);setError("");};
  const move=offset=>{const i=nodes.findIndex(n=>n.id===selected),j=i+offset;if(j>=0&&j<nodes.length)reorder(selected,nodes[j].id);};
  const parsedCondition=n=>{
    if(!n.conditionSource.trim())return null;
    const condition=JSON.parse(n.conditionSource);
    if(!condition||Object.keys(condition).sort().join(",")!=="equals,path,phase_id"||!n.depends_on.includes(condition.phase_id)||!Array.isArray(condition.path)||condition.path.length>12||!condition.path.every(k=>typeof k==="string"&&k.length>0||Number.isInteger(k)&&k>=0)||typeof condition.equals!=="boolean")throw Error("Condition must reference a declared parent, a JSON path, and true or false.");
    return condition;
  };
  const guidedCondition=(()=>{try{return selectedNode?parsedCondition(selectedNode):null;}catch{return null;}})();
  const editCondition=changes=>{
    const parent=selectedNode?.depends_on[0];if(!parent)return;
    patch({conditionSource:JSON.stringify({...{phase_id:parent,path:[],equals:true},...guidedCondition,...changes},null,2)});
  };
  const pureTools=new Set(["workflow_clock","workflow_value","workflow_compare","workflow_sum","workflow_assert","workflow_table","workflow_dataset","workflow_json","workflow_json_parse","workflow_arithmetic"]);
  const mixedReview=record.plan.execution_mode==="dag_v1"&&record.plan.phases.some(p=>p.tool_chain?.steps.some(s=>!pureTools.has(s.tool)));
  const chainFor=n=>{
    if(!n.chainSource.trim())return null;
    const chain=JSON.parse(n.chainSource);
    if(!chain||!Array.isArray(chain.steps)||chain.steps.length<1||chain.steps.length>12||!chain.steps.every(s=>s&&typeof s.id==="string"&&typeof s.tool==="string")||new Set(chain.steps.map(s=>s.id)).size!==chain.steps.length||!chain.result||typeof chain.result.source!=="string")throw Error("Invalid tool chain in "+n.id);
    if(mode==="dag_v1"&&(chain.monitor_condition!=null||chain.monitor_key!=null||(!mixedReview&&!chain.steps.every(step=>pureTools.has(step.tool)))))throw Error("DAG preview requires pure deterministic tools only.");
    if(!n.required_tool_steps.every(id=>chain.steps.some(s=>s.id===id)))throw Error("Required receipt step is not in the tool chain.");
    return chain;
  };
  function validAdvanced(n){
    try{
      const chain=chainFor(n);
      if(mode==="dag_v1"){parsedCondition(n);return Boolean(chain&&(n.expected_answer.trim()||n.required_tool_steps.length||mixedReview&&n.required_artifact_names.some(x=>x.trim()))&&(mixedReview||!n.required_artifact_names.some(x=>x.trim())&&!n.required_input_artifact_names.some(x=>x.trim()))&&!n.wait_after_previous_minutes&&!n.wait_after_previous_seconds);}
      return !n.conditionSource.trim()&&!n.wait_after_dependencies_seconds;
    }catch{return false;}
  }
  const valid=Boolean(objective.trim()&&timing.trim()&&nodes.length>=1&&nodes.length<=6&&nodes.every((n,i)=>n.objective.trim()&&workflowPhaseTiming(n)!==null&&(i>0||workflowPhaseTiming(n).value===0)&&n.depends_on.length<=5&&new Set(n.depends_on).size===n.depends_on.length&&n.depends_on.every(d=>nodes.slice(0,i).some(p=>p.id===d))&&validAdvanced(n)&&(mode==="serial"||canRequestDag&&trigger==="once"&&Number.isInteger(n.wait_after_dependencies_seconds)&&n.wait_after_dependencies_seconds>=0&&n.wait_after_dependencies_seconds<=604800&&(!n.wait_after_dependencies_seconds||n.depends_on.length>0))));
  const prepare=()=>{
    if(!active||!valid||!sameScope(workspaceState)||workspaceState.sending||workspaceState.archiveSelected)return;
    if(document.getElementById("dictation-toggle")?.getAttribute("aria-pressed")==="true"){setError("Stop dictation before preparing this workflow request.");return;}
    let phases;
    try{phases=nodes.map(({chainSource,expected_answer,waitUnit,conditionSource,wait_after_dependencies_seconds,required_input_artifact_names,...n})=>{const tool_chain=chainFor({...n,chainSource});return {...n,...(mode==="dag_v1"?{wait_after_previous_seconds:0,wait_after_previous_minutes:0,wait_after_dependencies_seconds,run_if:parsedCondition({...n,conditionSource})}:{}),required_artifact_names:n.required_artifact_names.map(x=>x.trim()).filter(Boolean),...(required_input_artifact_names.some(x=>x.trim())?{required_input_artifact_names:required_input_artifact_names.map(x=>x.trim()).filter(Boolean)}:{}),expected_answer:expected_answer.trim()||null,...(tool_chain?{tool_chain}:{})};});}catch(e){setError("Correct the deterministic chain or condition JSON: "+e.message);return;}
    const message=workflowRequestPrefix+JSON.stringify({objective,execution_mode:mode,trigger:{type:trigger,detail:timing},phases},null,2);
    if(message.length>12000){setError("Draft is too long for the composer. Shorten the phase instructions.");return;}
    if(workspaceState.draft?.trim()&&workspaceState.draft!==replaceRequest&&!window.confirm("Replace your current unsent chat draft?"))return;
    setWorkspaceDraft(message);if(onPrepared)onPrepared();else onClose();requestAnimationFrame(()=>document.querySelector(".dz-workflow-request-draft")?.focus());
  };
  return <section className="fe15-workflow-editor" aria-label="Workflow graph editor">
    <p>Describe what you want in ordinary words. This is a draft; the agent must validate a new proposal for your review before anything is scheduled.</p>{!sameScope(state)&&<p role="alert">The originating chat changed. Close these edits and open a workflow draft in the intended chat.</p>}
    <label>Workflow objective<textarea maxLength={4000} value={objective} onChange={e=>setObjective(e.target.value)}/></label>
    <label>Trigger type<select value={trigger} onChange={e=>setTrigger(e.target.value)}><option value="once">One time / delayed</option><option value="recurring">Recurring schedule</option><option value="event">Supported event trigger</option></select></label><label>Schedule or timing<input maxLength={200} value={timing} onChange={e=>setTiming(e.target.value)}/></label>
    <p>Drag phases to reorder, or use the keyboard-accessible move controls. Lines show declared dependencies. The server validates capability and scheduling support. Set the first phase timing using the schedule, not a wait after a previous phase.</p>
    <label>Execution mode<select value={mode} onChange={e=>setMode(e.target.value)}><option value="serial">Sequential phases</option>{canRequestDag&&<option value="dag_v1">Dependency-based deterministic preview</option>}</select></label>
    {mode==="dag_v1"&&<p role="note">Request a one-time dependency-based workflow using deterministic, pure tool chains only (workflow clock, value, compare, sum, assert, table and dataset). General agent, Computer, connector and recurring parallel execution are not supported by this preview. Server validation is required; no execution is implied.</p>}
    <WorkflowDependencyGraph mode={mode} nodes={nodes.map(n=>({...n,run_if:n.conditionSource.trim()?true:null}))} selected={selected} onSelect={id=>{setSelected(id);setError("");}} onReorder={reorder}/>
    {selectedNode&&<fieldset><legend>Edit selected phase</legend><label>Phase instructions<textarea maxLength={2000} value={selectedNode.objective} onChange={e=>patch({objective:e.target.value})}/></label>{mode==="serial"?<><label>Wait after previous phase<input type="number" min="0" max={selectedNode.waitUnit==="seconds"?604800:10080} step="1" value={selectedNode.waitUnit==="seconds"?selectedNode.wait_after_previous_seconds:selectedNode.wait_after_previous_minutes} onChange={e=>{const value=e.target.value===""?0:Number(e.target.value);patch(selectedNode.waitUnit==="seconds"?{wait_after_previous_seconds:value,wait_after_previous_minutes:0}:{wait_after_previous_minutes:value,wait_after_previous_seconds:0});}}/></label><label>Wait unit<select value={selectedNode.waitUnit} onChange={e=>{const unit=e.target.value;const seconds=(selectedNode.wait_after_previous_seconds||0)+(selectedNode.wait_after_previous_minutes||0)*60;if(unit==="minutes"&&seconds%60!==0){setError("This delay cannot be represented as whole minutes. Keep seconds or edit the delay first.");return;}setError("");patch({waitUnit:unit,wait_after_previous_seconds:unit==="seconds"?seconds:0,wait_after_previous_minutes:unit==="minutes"?seconds/60:0});}}><option value="minutes">Minutes</option><option value="seconds">Seconds</option></select></label></>:<><label>Wait after prerequisites finish (seconds)<input type="number" min="0" max="604800" step="1" value={selectedNode.wait_after_dependencies_seconds} onChange={e=>patch({wait_after_dependencies_seconds:Number(e.target.value)})}/></label><fieldset><legend>Optional condition</legend><label><input type="checkbox" checked={Boolean(selectedNode.conditionSource.trim())} disabled={!selectedNode.depends_on.length&&!selectedNode.conditionSource.trim()} onChange={e=>e.target.checked?editCondition({}):patch({conditionSource:""})}/> Only run this step when an earlier step returns a matching value</label>{!selectedNode.depends_on.length&&<p>Choose a prerequisite step below to add a condition.</p>}{guidedCondition&&<><label>Check result from<select value={guidedCondition.phase_id} onChange={e=>editCondition({phase_id:e.target.value})}>{selectedNode.depends_on.map(id=><option key={id} value={id}>{phaseName(nodes,id)}: {nodes.find(n=>n.id===id)?.objective}</option>)}</select></label><label>Result field (optional)<input key={selectedNode.id+":"+JSON.stringify(guidedCondition.path)} defaultValue={guidedCondition.path.map(String).join(".")} onBlur={e=>{if(e.target.value!==guidedCondition.path.map(String).join("."))editCondition({path:e.target.value?e.target.value.split(".").map(v=>/^0$|^[1-9][0-9]*$/.test(v)?Number(v):v).filter(v=>v!==""):[]});}} placeholder="matched"/></label><label>Run when the value is<select value={String(guidedCondition.equals)} onChange={e=>editCondition({equals:e.target.value==="true"})}><option value="true">True</option><option value="false">False</option></select></label></>}{selectedNode.conditionSource.trim()&&!guidedCondition&&<p role="alert">The exact condition is invalid. Correct it in advanced settings or turn off the condition.</p>}<details><summary>Advanced exact branch condition</summary><label>Optional branch condition JSON<textarea spellCheck={false} maxLength={1000} placeholder={'{"phase_id":"phase_1","path":["matched"],"equals":true}'} value={selectedNode.conditionSource} onChange={e=>patch({conditionSource:e.target.value})}/></label></details><p>A non-matching condition skips the branch; failed prerequisites block dependent work. Leave the result field empty to test the entire boolean result.</p></fieldset></>}
    <label>Required output filenames (one per line)<textarea maxLength={1000} value={selectedNode.required_artifact_names.join("\n")} onChange={e=>patch({required_artifact_names:e.target.value.split("\n").slice(0,5)})}/></label><label>Required input filenames (one per line)<textarea maxLength={1000} value={selectedNode.required_input_artifact_names.join("\n")} onChange={e=>patch({required_input_artifact_names:e.target.value.split("\n").slice(0,5)})}/></label><label>Expected answer<textarea maxLength={2000} value={selectedNode.expected_answer} onChange={e=>patch({expected_answer:e.target.value})}/></label><label>Required successful tool step IDs (one per line)<textarea maxLength={1000} value={selectedNode.required_tool_steps.join("\n")} onChange={e=>patch({required_tool_steps:e.target.value.split("\n").map(x=>x.trim()).filter(Boolean).slice(0,12)})}/></label><details><summary>Advanced deterministic tool chain{mode==="dag_v1"?" (required for this preview)":""}</summary><p>Optional exact tool, arguments, bindings, conditions and result references. The server reviews capabilities and permissions before scheduling.</p><label>Tool chain JSON<textarea spellCheck={false} maxLength={8000} value={selectedNode.chainSource} onChange={e=>patch({chainSource:e.target.value})}/></label></details><div>Dependencies {nodes.slice(0,nodes.findIndex(n=>n.id===selected)).map(n=><label key={n.id}><input type="checkbox" checked={selectedNode.depends_on.includes(n.id)} onChange={e=>patch({depends_on:e.target.checked?[...selectedNode.depends_on,n.id]:selectedNode.depends_on.filter(id=>id!==n.id)})}/> {phaseName(nodes,n.id)}: {n.objective}</label>)}</div>
    <div className="dz-workflow-review-actions"><button type="button" onClick={()=>move(-1)} disabled={nodes[0].id===selected}>Move earlier</button><button type="button" onClick={()=>move(1)} disabled={nodes.at(-1).id===selected}>Move later</button><button type="button" onClick={remove} disabled={nodes.length===1}>Remove phase</button></div></fieldset>}
    <p>{!valid?"Complete instructions and valid dependencies before preparing. DAG preview requires pure tool chains, acceptance checks (expected answer or required successful steps), no files or serial waits; clear incompatible fields in the other mode before switching.":""}</p><div className="dz-workflow-review-actions"><button type="button" disabled={nodes.length>=6} onClick={add}>Add phase</button><button type="button" disabled={!active||!valid} onClick={prepare}>Prepare revised proposal in chat</button><button type="button" onClick={onClose}>Cancel edits</button></div>{error&&<p role="alert">{error}</p>}
  </section>;
}
export function WorkflowReview({row,origin,latest}){
  const state=useWorkspaceState();
  const [dismissed,setDismissed]=React.useState(false),[editing,setEditing]=React.useState(false),[error,setError]=React.useState(""),[now,setNow]=React.useState(Date.now);
  const lock=React.useRef(false);
  React.useEffect(()=>{const timer=setInterval(()=>setNow(Date.now()),1000);return()=>clearInterval(timer);},[]);
  const record=row.workflowDraft;
  if(!origin||!validWorkflowReview(record,row.widgetRequestId,origin.conversationId))return null;
  const plan=record.plan,expired=Date.parse(record.expires_at)<=now;
  const revisionPending=Boolean(parseWorkflowRequest(state.draft));
  const eligible=latest&&!revisionPending&&!expired&&!dismissed&&!state.sending&&!state.meshBusy&&!state.runLimitReached&&!state.recoveryLocked&&state.nativeCapabilities.automatic_tools_enabled===true&&state.nativeCapabilities.request_ledger_enabled===true&&state.nativeCapabilities.agent_stream_enabled===true&&typeof state.confirmWorkflowReview==="function";
  const confirm=()=>{
    if(lock.current||!eligible)return;
    lock.current=true;
    const result=state.confirmWorkflowReview(row.id,origin);
    if(!result?.ok){lock.current=false;setError(result?.message||"Confirmation unavailable.");}
  };
  const timing=record.kind==="cron"?record.cron.expression_utc+" (UTC), "+(record.cron.max_runs===null?"unlimited occurrences":"up to "+record.cron.max_runs+" occurrences")+(record.cron.days===null?" until cancelled or authority revoked":" within "+record.cron.days+" days"):plan.start_at?new Date(plan.start_at).toLocaleString():workflowTimingLabel(workflowRelativeTiming(plan))+" after confirmation";
  return <section className="dz-workflow-review" aria-label="Review workflow proposal">
    <header><UiIcon name="tasks" size={20}/><strong>{record.kind==="cron"?"Review recurring task":"Review scheduled task"}</strong></header>
    <p>Proposal only — nothing has been scheduled by this review.</p>{plan.execution_mode==="dag_v1"&&<p>Dependency-based workflow. Reviewed tool chains run only within the approved scope; execution is not yet recorded.</p>}
    <h3>{plan.objective}</h3>
    <dl><dt>Timing</dt><dd>{timing}</dd><dt>Review expires</dt><dd>{new Date(record.expires_at).toLocaleString()}</dd><dt>Delivery</dt><dd>This conversation</dd><dt>Scope</dt><dd>{plan.attachment_ids.length} selected attachments · {plan.mcp_connection_ids.length} selected app connections · Computer {plan.allow_computer?"allowed":"not requested"} · Metered media {plan.allow_media?"allowed":"not requested"}</dd></dl>
    {!editing&&<WorkflowDependencyGraph mode={plan.execution_mode==="dag_v1"?"dag_v1":"serial"} nodes={plan.phases}/>}
    <WorkflowPhaseSummary phases={plan.phases}/>{plan.phases.flatMap((phase,i)=>(phase.tool_chain?.steps||[]).filter(step=>step.tool==="appearance_update").map(step=><details key={i+":"+step.id} open><summary>Step {i+1}: Account appearance change</summary><dl>{Object.entries(step.arguments?.patch||{}).map(([key,value])=><React.Fragment key={key}><dt>{key.replace(/([A-Z])/g," $1").replaceAll("_"," ")}</dt><dd>{typeof value==="object"?JSON.stringify(value):String(value)}</dd></React.Fragment>)}</dl></details>))}{revisionPending&&<p role="status">A revised request is prepared in the composer. Send it for a new review or clear it before confirming this older proposal.</p>}
    {latest&&!expired&&!dismissed&&<button type="button" disabled={!eligible||editing} onClick={()=>setEditing(true)}>Edit workflow graph</button>}{editing&&<WorkflowGraphDraft record={record} origin={origin} onClose={()=>setEditing(false)}/>}
    <details><summary>Full frozen plan and permissions</summary><pre>{JSON.stringify({kind:record.kind,plan,cron:record.cron,expires_at:record.expires_at},null,2)}</pre></details>
    {error&&<p role="alert">{error}</p>}
    {dismissed?<p role="status">Review dismissed locally. No confirmation was sent.</p>:expired?<p role="status">This proposal expired. Ask for a new review.</p>:!latest?<p>Historical proposal. Check subsequent messages for its outcome.</p>:<div className="dz-workflow-review-actions"><button type="button" disabled={!eligible||editing} onClick={confirm}>Confirm schedule</button><button type="button" disabled={state.sending} onClick={()=>setDismissed(true)}>Dismiss review</button></div>}
  </section>;
}
