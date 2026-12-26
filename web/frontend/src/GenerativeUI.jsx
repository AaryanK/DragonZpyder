import React from "react";
import {AppearanceEditor} from "./AppearanceSettings.jsx";
import {BudgetWorkspace} from "./BudgetWorkspace.jsx";
import {validBudgetWorkspace} from "./budget-state.js";
import {useWorkspaceState,workspaceState,requestJson} from "./runtime.jsx";
import {marked} from "marked";
import {validDeskLayout,validApplicationLayout,normalizeProposalLayout,componentId,DESK_COMPONENTS,deskTree,bindingKey,projectRecordedDataset,deriveNumericDataset,buildDatasetArguments,datasetMatrix,aggregateDatasetComparison,responseBoundLayout,layoutBindings} from "./workspace-layout.js";
import {useSharedWorksheet,saveWorkspaceBatch} from "./workspace-state.js";
import {widgetContract,canDockWidget} from "./component-contracts.js";
import {LiveRecords,validLiveSource} from "./LiveRecords.jsx";
import {useRememberedWidget,RememberWidget} from "./WidgetState.jsx";
import {McpActionReview} from "./McpActionReview.jsx";
import {ReadOnlyArtifactPreview,ArtifactPreviewWorkspace,ArtifactEditorWorkspace,supportsArtifactPreview,supportsArtifactEditing} from "./NativeFileLibrary.jsx";
import {McpRecordedResult} from "./McpAppHost.jsx";
import {NativeMcpToolWidget} from "./NativeMcpWorkspace.jsx";
import {nativeAlias,nativeToolName} from "./native-mcp-controls.js";
import {executionStepLabel,executionStepStatus,validMcpAppResults,getTranscriptSnapshot} from "./transcript-store.js";

// Only complete top-level, explicitly labeled code fences are candidates.
// No generated HTML, URLs, scripts, expressions, arbitrary styles or server actions.
const object=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
const exact=(x,keys)=>object(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const label=(x,max=120)=>typeof x==="string"&&x.trim().length>0&&x.length<=max;
const bounded=(x,min,max)=>Array.isArray(x)&&x.length>=min&&x.length<=max;
const number=x=>typeof x==="number"&&Number.isFinite(x)&&Math.abs(x)<=1e12;
const nonnegative=x=>number(x)&&x>=0;
const point=(x,check)=>exact(x,["label","value"])&&label(x.label)&&check(x.value);
const range=x=>exact(x,["label","type","min","max","step","initial"])&&label(x.label)&&x.type==="range"&&[x.min,x.max,x.step,x.initial].every(number)&&x.min<x.max&&x.step>0&&x.step<=x.max-x.min&&x.initial>=x.min&&x.initial<=x.max&&Math.abs((x.initial-x.min)/x.step-Math.round((x.initial-x.min)/x.step))<=1e-7;
const field=x=>{
  if(!object(x)||!label(x.label))return false;
  if(x.type==="range")return range(x);
  if(x.type==="choice")return exact(x,["label","type","options","initial"])&&bounded(x.options,2,8)&&x.options.every(v=>label(v,80))&&new Set(x.options).size===x.options.length&&x.options.includes(x.initial);
  if(x.type==="toggle")return exact(x,["label","type","initial"])&&typeof x.initial==="boolean";
  if(x.type==="text")return exact(x,["label","type","initial"])&&typeof x.initial==="string"&&x.initial.length<=160;
  return false;
};
const calculationInput=x=>exact(x,["label","initial"])&&label(x.label)&&number(x.initial);
const operations=["sum","product","difference","ratio","percent_change"];
const statuses=["pending","active","completed","blocked"];
const v1Types=["metrics","bar","checklist"];

const applicationTypes=["workspace_application","workspace_application_auto"];
function validApplication(x){
 if(!exact(x,["version","type","title","layout","datasets","components"])||!bounded(x.components,1,8)||!bounded(x.datasets,0,4))return false;
 const ids=x.components.map(c=>c?.id),ds=x.datasets;
 if(!validApplicationLayout(x.layout,ids)||!ds.every(d=>exact(d,["id","title","kind","items"])&&typeof d.id==="string"&&/^d_[a-z][a-z0-9_]{0,23}$/.test(d.id)&&label(d.title)&&["numeric","tasks","text","toggle"].includes(d.kind)&&bounded(d.items,2,24)&&d.items.every(i=>point(i,d.kind==="tasks"?v=>[0,1,2].includes(v):d.kind==="text"?v=>typeof v==="string"&&v.length<=500:d.kind==="toggle"?v=>[0,1].includes(v):number))&&new Set(d.items.map(i=>i.label)).size===d.items.length)||new Set(ds.map(d=>d.id)).size!==ds.length)return false;
 return x.components.every(c=>{
  if(!componentId(c.id)||!label(c.title))return false;
  if(exact(c,["id","title","widget"]))return validGenerativeUI(c.widget,true,1)&&canDockWidget(c.widget);
  if(exact(c,["id","title","dataset","view","result_id","path","label_key","value_key"])||exact(c,["id","title","dataset","view","result_id","path","label_key","value_key","input_argument"])){
   return ((c.view==="import"&&!Object.hasOwn(c,"input_argument"))||(c.view==="exchange"&&bindingKey(c.input_argument)))&&ds.some(d=>d.id===c.dataset)&&typeof c.result_id==="string"&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(c.result_id)&&Array.isArray(c.path)&&c.path.length<=8&&c.path.every(bindingKey)&&bindingKey(c.label_key)&&bindingKey(c.value_key)&&c.label_key!==c.value_key;
  }
  if(exact(c,["id","title","datasets","view"])&&c.view==="matrix"){
   const columns=Array.isArray(c.datasets)?c.datasets.map(id=>ds.find(d=>d.id===id)):[];
   return columns.length>=2&&columns.length<=4&&columns.every(Boolean)&&new Set(c.datasets).size===columns.length&&!!datasetMatrix(columns,columns.map(d=>d.items.map(i=>String(i.value))));
  }
  if(exact(c,["id","title","datasets","view","operation"])){
   return ["compare","analysis"].includes(c.view)&&Array.isArray(c.datasets)&&c.datasets.length===2&&new Set(c.datasets).size===2&&c.datasets.every(id=>ds.some(d=>d.id===id&&d.kind==="numeric"))&&["sum","difference","ratio","profit_margin"].includes(c.operation);
  }
  if(!exact(c,["id","title","dataset","view"]))return false;
  const d=ds.find(d=>d.id===c.dataset);
  return !!d&&(d.kind==="tasks"?["board","progress"]:d.kind==="text"?["editor","records"]:d.kind==="toggle"?["checklist","progress"]:["grid","line","bar","total"]).includes(c.view);
 });
}
// Adapt an already validated standalone GenUI block into the same native
// workspace. This is a client projection, not a second serialized schema.
// The widget keeps the original response index and nested state paths.
export function resolveWorkspaceApplication(data){
 if(!validGenerativeUI(data))return null;
 if(applicationTypes.includes(data.type))return data;
 if(!canDockWidget(data))return null;
 return {version:7,type:"workspace_application",title:data.title,layout:{panels:[{id:"chat",size:2},{id:"c_widget",size:3}]},datasets:[],components:[{id:"c_widget",title:data.title,widget:data}],originalWidget:true};
}
export function bindApplicationLayout(data,index,requestId){
 const app=resolveWorkspaceApplication(data);
 if(!app||!Number.isInteger(index)||index<0||index>63||typeof requestId!=="string"||!/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(requestId))return null;
 const layout={...app.layout,application:{request_id:requestId,widget_index:index}};
 return validDeskLayout(layout)?layout:null;
}

// Composable local science UI: a bounded numeric AST, never eval/Function,
// markup, URL, external resource, dynamic property lookup or backend actions.
const scienceOps=Object.freeze({add:[2,(a,b)=>a+b],sub:[2,(a,b)=>a-b],mul:[2,(a,b)=>a*b],div:[2,(a,b)=>a/b],pow:[2,Math.pow],min:[2,Math.min],max:[2,Math.max],sin:[1,Math.sin],cos:[1,Math.cos],tan:[1,Math.tan],sqrt:[1,Math.sqrt],abs:[1,Math.abs],exp:[1,Math.exp],ln:[1,Math.log],log10:[1,Math.log10],neg:[1,a=>-a],floor:[1,Math.floor],ceil:[1,Math.ceil],round:[1,Math.round],mod:[2,(a,b)=>a%b],atan2:[2,Math.atan2],asin:[1,Math.asin],acos:[1,Math.acos],atan:[1,Math.atan],sinh:[1,Math.sinh],cosh:[1,Math.cosh],tanh:[1,Math.tanh],cbrt:[1,Math.cbrt],log:[2,(a,b)=>Math.log(a)/Math.log(b)],hypot:[2,Math.hypot],sign:[1,Math.sign],lt:[2,(a,b)=>Number(a<b)],lte:[2,(a,b)=>Number(a<=b)],gt:[2,(a,b)=>Number(a>b)],gte:[2,(a,b)=>Number(a>=b)],eq:[2,(a,b)=>Number(a===b)],and:[2,(a,b)=>Number(Boolean(a)&&Boolean(b))],or:[2,(a,b)=>Number(Boolean(a)||Boolean(b))],not:[1,a=>Number(!a)],if:[3,null],derivative:[2,null],integral:[3,null],sum:[3,null],product:[3,null]});
const sciColors=Object.freeze({ink:"currentColor",muted:"#94a3b8",blue:"#3b82f6",teal:"#0d9488",green:"#16a34a",orange:"#ea580c",red:"#dc2626",purple:"#8b5cf6",yellow:"#ca8a04"});
const sciColor=c=>typeof c==="string"&&Object.hasOwn(sciColors,c);
const sciID=s=>typeof s==="string"&&/^[a-z][a-z0-9_]{0,19}$/.test(s)&&!["x","pi","e","constructor","prototype"].includes(s);
const sciInterval=x=>bounded(x,2,2)&&x.every(number)&&x[0]<x[1]&&x[1]-x[0]<=1e12;
function validScience(x){
 if(!exact(x,["version","type","title","controls","columns","panels"])||![1,2].includes(x.columns)||!bounded(x.controls,0,6)||!bounded(x.panels,1,6))return false;
 if(!x.controls.every(c=>exact(c,["id","label","min","max","step","initial","unit"])&&sciID(c.id)&&label(c.label)&&typeof c.unit==="string"&&c.unit.length<=32&&[c.min,c.max,c.step,c.initial].every(number)&&c.max>c.min&&c.step>0&&c.step<=c.max-c.min&&(c.max-c.min)/c.step<=10000&&c.initial>=c.min&&c.initial<=c.max&&Math.abs((c.initial-c.min)/c.step-Math.round((c.initial-c.min)/c.step))<=1e-6)||new Set(x.controls.map(c=>c.id)).size!==x.controls.length)return false;
 const names=new Set(["pi","e",...x.controls.map(c=>c.id)]);
 let nodes=0;
 function expr(v,plot=false,depth=0){
  if(++nodes>1200||depth>10)return false;
  if(number(v))return true;
  if(typeof v==="string")return names.has(v)||(plot&&v==="x");
  if(!Array.isArray(v)||typeof v[0]!=="string"||!Object.hasOwn(scienceOps,v[0]))return false;
  const op=v[0];
  if(v.length!==scienceOps[op][0]+1)return false;
  // Calculus and finite series bind x inside their function body; limits
  // are evaluated in the enclosing scope. Work is bounded by the evaluator.
  if(["derivative","integral","sum","product"].includes(op))return expr(v[1],true,depth+1)&&v.slice(2).every(z=>expr(z,plot,depth+1));
  return v.slice(1).every(z=>expr(z,plot,depth+1));
 }
 function shape(v){
  if(!object(v)||!sciColor(v.color))return false;
  const fields={line:["x1","y1","x2","y2"],arrow:["x1","y1","x2","y2"],rect:["x","y","w","h"],circle:["x","y","r"],text:["x","y"]};
  if(v.kind==="handle")return exact(v,["kind","color","x","y"])&&v.x!==v.y&&x.controls.some(c=>c.id===v.x)&&x.controls.some(c=>c.id===v.y);
  if(v.kind==="polyline")return exact(v,["kind","color","points"])&&bounded(v.points,2,40)&&v.points.every(p=>bounded(p,2,2)&&p.every(z=>expr(z)));
  if(typeof v.kind!=="string"||!Object.hasOwn(fields,v.kind))return false;
  return exact(v,["kind","color",...fields[v.kind],...(v.kind==="text"?["text"]:[])])&&fields[v.kind].every(k=>expr(v[k]))&&(v.kind!=="text"||label(v.text,160));
 }
 return x.panels.every(p=>{
  if(!object(p)||!label(p.title))return false;
  if(p.kind==="scene")return exact(p,["kind","title","width","height","shapes"])&&Number.isInteger(p.width)&&p.width>=100&&p.width<=1000&&Number.isInteger(p.height)&&p.height>=80&&p.height<=700&&bounded(p.shapes,1,60)&&p.shapes.every(shape);
  if(p.kind==="plot")return exact(p,["kind","title","xLabel","yLabel","domain","range","series"])&&label(p.xLabel)&&label(p.yLabel)&&sciInterval(p.domain)&&(p.range===null||sciInterval(p.range))&&bounded(p.series,1,4)&&p.series.every(q=>exact(q,["label","color","expr"])&&label(q.label)&&sciColor(q.color)&&expr(q.expr,true));
  if(p.kind==="value")return exact(p,["kind","title","expr","unit"])&&typeof p.unit==="string"&&p.unit.length<=32&&expr(p.expr);
  if(p.kind==="text")return exact(p,["kind","title","body"])&&label(p.body,1000);
  if(p.kind==="decision")return exact(p,["kind","title","cases","otherwise"])&&bounded(p.cases,1,4)&&p.cases.every(c=>exact(c,["when","text"])&&expr(c.when)&&label(c.text,500))&&label(p.otherwise,500);
  return false;
 });
}
function sciEval(v,env,budget={left:20000}){
 if(--budget.left<0)return NaN;
 if(typeof v==="number")return v;
 if(typeof v==="string")return Object.hasOwn(env,v)?env[v]:NaN;
 const [op,...args]=v;
 const calc=(z,scope=env)=>sciEval(z,scope,budget);
 if(op==="if"){const c=calc(args[0]);return Number.isFinite(c)?calc(args[c?1:2]):NaN;}
 if(["derivative","integral","sum","product"].includes(op)){
  const lo=calc(args[1]),hi=op==="derivative"?lo:calc(args[2]);
  if(!Number.isFinite(lo)||!Number.isFinite(hi))return NaN;
  const at=x=>calc(args[0],{...env,x});
  if(op==="derivative"){
   const h=Math.max(1e-6,Math.abs(lo)*1e-5);
   const r=(at(lo+h)-at(lo-h))/(2*h);return number(r)?r:NaN;
  }
  if(op==="integral"){
   const n=64,h=(hi-lo)/n;let value=at(lo)+at(hi);
   for(let k=1;k<n&&Number.isFinite(value)&&budget.left>0;k++)value+=(k%2?4:2)*at(lo+k*h);
   const r=value*h/3;return budget.left>0&&number(r)?r:NaN;
  }
  if(!Number.isInteger(lo)||!Number.isInteger(hi)||hi<lo||hi-lo>256)return NaN;
  let r=op==="sum"?0:1;
  for(let k=lo;k<=hi;k++){const value=at(k);r=op==="sum"?r+value:r*value;if(!number(r)||budget.left<=0)return NaN;}
  return r;
 }
 const a=args.map(z=>calc(z));
 if(a.some(n=>!Number.isFinite(n)))return NaN;
 const result=scienceOps[op][1](...a);
 return number(result)?result:NaN;
}
function ScienceFormula({expr}){
 // Native MathML constructed from the validated expression, no raw HTML.
 function node(v){
  if(typeof v==="number")return <mn>{v}</mn>;
  if(typeof v==="string")return <mi>{v==="pi"?"π":v}</mi>;
  const [op,a,b,c]=v;
  if(op==="div")return <mfrac>{node(a)}{node(b)}</mfrac>;
  if(op==="pow")return <msup>{node(a)}{node(b)}</msup>;
  if(op==="sqrt")return <msqrt>{node(a)}</msqrt>;
  if(op==="neg")return <mrow><mo>−</mo>{node(a)}</mrow>;
  if(op==="integral"||op==="sum"||op==="product")return <mrow><munderover><mo>{{integral:"∫",sum:"∑",product:"∏"}[op]}</mo>{node(b)}{node(c)}</munderover>{node(a)}{op==="integral"&&<><mi>d</mi><mi>x</mi></>}</mrow>;
  if(op==="derivative")return <mrow><mfrac><mi>d</mi><mrow><mi>d</mi><mi>x</mi></mrow></mfrac><mo>(</mo>{node(a)}<mo>)</mo><mo> at </mo>{node(b)}</mrow>;
  if(["add","sub","mul"].includes(op))return <mrow><mo>(</mo>{node(a)}<mo>{{add:"+",sub:"−",mul:"×"}[op]}</mo>{node(b)}<mo>)</mo></mrow>;
  return <mrow><mi>{op}</mi><mo>(</mo>{node(a)}{b!==undefined&&<><mo>,</mo>{node(b)}</>}{c!==undefined&&<><mo>,</mo>{node(c)}</>}<mo>)</mo></mrow>;
 }
 // React supports native MathML tags and creates their correct namespace.
 return <math xmlns="http://www.w3.org/1998/Math/MathML">{node(expr)}</math>;
}
function ScienceScene({panel,env,controls,setValues}){
 const id=React.useId().replace(/[^a-zA-Z0-9_-]/g,"");
 const xy=v=>sciEval(v,env);
 return <svg viewBox={"0 0 "+panel.width+" "+panel.height} width="100%" style={{display:"block",maxHeight:420}} role="img" aria-label={panel.title+" diagram"}>
  <defs>{Object.entries(sciColors).map(([name,c])=><marker key={name} id={id+name} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 Z" fill={c}/></marker>)}</defs>
  {panel.shapes.map((s,i)=>{
   const color=sciColors[s.color];
   const coords=Object.fromEntries(Object.keys(s).filter(k=>!["kind","color","text","points"].includes(k)).map(k=>[k,xy(s[k])]));
   if(Object.values(coords).some(v=>!Number.isFinite(v)||Math.abs(v)>1e5))return null;
   if(s.kind==="handle"){
    const apply=e=>{const svg=e.currentTarget.ownerSVGElement,ctm=svg?.getScreenCTM();if(!ctm)return;const p=svg.createSVGPoint();p.x=e.clientX;p.y=e.clientY;let local;try{local=p.matrixTransform(ctm.inverse());}catch{return;}
      setValues(old=>{const next={...old};for(const [key,value] of [[s.x,local.x],[s.y,local.y]]){const c=controls.find(v=>v.id===key);next[key]=Math.max(c.min,Math.min(c.max,Number((c.min+Math.round((value-c.min)/c.step)*c.step).toPrecision(12))));}return next;});};
    return <circle key={i} cx={coords.x} cy={coords.y} r="9" fill={color} stroke="currentColor" strokeWidth="1.5" style={{cursor:"grab",touchAction:"none"}} onPointerDown={e=>{e.currentTarget.setPointerCapture(e.pointerId);apply(e);}} onPointerMove={e=>{if(e.currentTarget.hasPointerCapture(e.pointerId))apply(e);}}><title>Drag point; equivalent sliders available</title></circle>;
   }
   if(s.kind==="line"||s.kind==="arrow")return <line key={i} {...coords} stroke={color} strokeWidth="2.5" strokeLinecap="round" markerEnd={s.kind==="arrow"?"url(#"+id+s.color+")":undefined}/>;
   if(s.kind==="rect")return coords.w>=0&&coords.h>=0?<rect key={i} x={coords.x} y={coords.y} width={coords.w} height={coords.h} rx="4" stroke={color} fill={color} fillOpacity=".14" strokeWidth="1.5"/>:null;
   if(s.kind==="circle")return coords.r>=0?<circle key={i} cx={coords.x} cy={coords.y} r={coords.r} fill={color} fillOpacity=".16" stroke={color} strokeWidth="1.5"/>:null;
   if(s.kind==="text")return <text key={i} x={coords.x} y={coords.y} fill={color} fontSize="13" textAnchor="middle">{s.text}</text>;
   const pts=s.points.map(p=>p.map(xy));
   return pts.every(p=>p.every(v=>Number.isFinite(v)&&Math.abs(v)<=1e5))?<polyline key={i} points={pts.map(p=>p.join(",")).join(" ")} fill="none" stroke={color} strokeWidth="2"/>:null;
  })}
 </svg>;
}
function SciencePlot({panel,env}){
 const clip=React.useId().replace(/[^a-zA-Z0-9_-]/g,"");
 const [xmin,xmax]=panel.domain;
 const envKey=JSON.stringify(env);
 const samples=React.useMemo(()=>panel.series.map(s=>{const budget={left:150000};return Array.from({length:181},(_,i)=>{const x=xmin+(xmax-xmin)*i/180;return [x,sciEval(s.expr,{...env,x},budget)];});}),[panel,envKey]);
 const ys=samples.flat().map(p=>p[1]).filter(Number.isFinite);
 const [ymin,ymax]=panel.range||(ys.length?[Math.min(...ys),Math.max(...ys)]:[-1,1]);
 const span=ymax-ymin||Math.max(1,Math.abs(ymin)*.1);
 const lo=ymax===ymin?ymin-span/2:ymin,hi=ymax===ymin?ymax+span/2:ymax;
 const sx=x=>66+(x-xmin)/(xmax-xmin)*386,sy=y=>184-(y-lo)/(hi-lo)*160;
 const [inspect,setInspect]=React.useState(90);
 const x=xmin+(xmax-xmin)*inspect/180;
 return <><svg viewBox="0 0 470 228" width="100%" style={{display:"block",maxHeight:330}} role="img" aria-label={panel.title+" function plot"}>
 <defs><clipPath id={clip}><rect x="66" y="24" width="386" height="160"/></clipPath></defs>
 {[0,1,2,3,4].map(i=>{const yy=lo+(hi-lo)*i/4,xx=xmin+(xmax-xmin)*i/4;return <g key={i} fill="currentColor" fontSize="10"><line x1="66" x2="452" y1={sy(yy)} y2={sy(yy)} stroke="currentColor" opacity=".13"/><text x="60" y={sy(yy)+3} textAnchor="end">{format(yy)}</text><text x={sx(xx)} y="200" textAnchor="middle">{format(xx)}</text></g>;})}
 <line x1="66" y1="184" x2="452" y2="184" stroke="currentColor" opacity=".5"/><line x1="66" y1="24" x2="66" y2="184" stroke="currentColor" opacity=".5"/>
 <text x="260" y="222" textAnchor="middle" fontSize="11" fill="currentColor">{panel.xLabel}</text><text x="12" y="104" transform="rotate(-90 12 104)" textAnchor="middle" fontSize="11" fill="currentColor">{panel.yLabel}</text>
 <g clipPath={"url(#"+clip+")"}>{samples.map((pts,i)=>{
 let path="",last=null;
 for(const [px,py] of pts){if(!Number.isFinite(py)||Math.abs((py-lo)/(hi-lo))>100){last=null;continue;}
 const join=last!==null&&Math.abs(py-last)<(hi-lo)*1.5;
 path+=(join?"L":"M")+sx(px).toFixed(2)+" "+sy(py).toFixed(2)+" ";last=py;}
 return <path key={i} d={path} stroke={sciColors[panel.series[i].color]} strokeWidth="2" fill="none" strokeLinejoin="round"/>;
 })}<line x1={sx(x)} x2={sx(x)} y1="24" y2="184" stroke="currentColor" opacity=".4" strokeDasharray="4 4"/>{samples.map((pts,i)=>Number.isFinite(pts[inspect][1])?<circle key={i} cx={sx(x)} cy={sy(pts[inspect][1])} r="3.5" fill={sciColors[panel.series[i].color]}/>:null)}</g>
 </svg><label style={{display:"block"}}>Inspect {panel.xLabel}: {format(x)}<input aria-label={"Inspect "+panel.xLabel} type="range" min="0" max="180" step="1" value={inspect} onChange={e=>setInspect(Number(e.target.value))} style={{display:"block",width:"100%"}}/></label>
 {samples.some(pts=>pts.some(p=>!Number.isFinite(p[1])))&&<p className="v4-generated-caption">Undefined, out-of-range or computation-limited samples are omitted.</p>}
 <div className="v4-generated-metrics">{panel.series.map((q,i)=><div key={i}><span style={{color:sciColors[q.color]}}>● </span>{q.label}: <ScienceFormula expr={q.expr}/> = <strong>{format(samples[i][inspect][1])}</strong></div>)}</div></>;
}
function ScienceDecision({panel,env}){
 let result=panel.otherwise;
 for(const c of panel.cases){
  const v=sciEval(c.when,env);
  if(!Number.isFinite(v)){result="Recommendation unavailable: a scenario condition is undefined.";break;}
  if(v!==0){result=c.text;break;}
 }
 return <><p role="status">{result}</p><small>Conditional scenario guidance, not a verified prediction or external action.</small></>;
}
function ScienceView({data,origin,path}){
 const initial=()=>Object.fromEntries(data.controls.map(c=>[c.id,c.initial]));
 const schema={version:7,type:"scientific_parameters",title:data.title,controls:data.controls,items:data.controls.map(c=>({label:c.id,value:c.initial}))};
 const validateValues=rows=>rows.length===data.controls.length&&rows.every((v,i)=>{const c=data.controls[i],n=Number(v);return typeof v==="string"&&v.trim()!==""&&Number.isFinite(n)&&n>=c.min-1e-9&&n<=c.max+1e-9&&Math.abs((n-c.min)/c.step-Math.round((n-c.min)/c.step))<=1e-6;});
 const saved=useSharedWorksheet(schema,data.controls.length?origin:undefined,path,{validateValues});
 const unpack=rows=>Object.fromEntries(data.controls.map((c,i)=>[c.id,Number(rows[i])]));
 const values=unpack(saved.values);
 const setValues=next=>saved.setValues(old=>{const updated=typeof next==="function"?next(unpack(old)):next;return data.controls.map(c=>String(updated[c.id]));});
 const {clockActive:playing,clockOwned,toggleClock,stopClock}=saved;
 const time=data.controls.find(c=>c.id==="t");
 React.useEffect(()=>{
  if(!clockOwned||!time)return;
  const interval=setInterval(()=>setValues(old=>{const stepIndex=Math.round((old.t-time.min)/time.step)+1,next=time.min+stepIndex*time.step;return {...old,t:next>time.max+1e-9?time.min:Number(next.toPrecision(12))};}),100);
  return ()=>clearInterval(interval);
 },[clockOwned,time]);
 const env={pi:Math.PI,e:Math.E,...values};
 return <><div>{data.controls.map(c=><label key={c.id} style={{display:"block",margin:"8px 0"}}>{c.label} <strong>{format(values[c.id])} {c.unit}</strong><input aria-label={c.label} type="range" min={c.min} max={c.max} step={c.step} value={values[c.id]} onChange={e=>{if(c.id==="t")stopClock();setValues(old=>({...old,[c.id]:Number(e.target.value)}));}} style={{display:"block",width:"100%"}}/></label>)}
 {!!data.controls.length&&<div style={{display:"flex",gap:8,flexWrap:"wrap"}}><button type="button" onClick={()=>{stopClock();setValues(initial());}}>Reset parameters</button>{time&&<button type="button" aria-pressed={playing} onClick={toggleClock}>{playing?"Pause animation":"Play animation"}</button>}</div>}</div>
 <div className={"v4-generated-layout v4-generated-cols-"+data.columns}>{data.panels.map((p,i)=><section key={i} className="v4-generated-ui v4-generated-nested" aria-label={p.title}><h3>{p.title}</h3>{p.kind==="scene"?<ScienceScene panel={p} env={env} controls={data.controls} setValues={setValues}/>:p.kind==="plot"?<SciencePlot panel={p} env={env}/>:p.kind==="value"?<><ScienceFormula expr={p.expr}/><p><output aria-label={p.title} style={{fontSize:"1.35rem",fontWeight:600}}>{format(sciEval(p.expr,env))} {p.unit}</output></p></>:p.kind==="decision"?<ScienceDecision panel={p} env={env}/>:<p>{p.body}</p>}</section>)}</div>
 {!!data.controls.length&&<><div className="dz-sheet-actions"><span role="status">{saved.status} · simulation parameters only</span><button type="button" disabled={!saved.canSave||playing} onClick={saved.save}>Save parameters</button><button type="button" disabled={!saved.canReload} onClick={()=>{stopClock();saved.reload();}}>Reload saved parameters</button></div><DatasetConflictRecovery state={saved} labels={data.controls.map(c=>c.label)}/><p className="v4-generated-caption">Changes are local until explicitly saved to this conversation; no external record changes.</p></>}</>;
}


// A single data-driven renderer for categorical, numeric and distribution charts.
// Data and format are declarative; the renderer owns axes, controls and styles.
const chartKinds=["line","area","bar","stacked_bar","scatter","histogram","donut"];
const chartPalette=["#2877b5","#d97706","#25865a","#9666c6","#be4567","#0d9488"];
function validChart(d){
 if(!exact(d,["version","type","title","kind","xLabel","yLabel","series"])||!chartKinds.includes(d.kind)||!label(d.xLabel,80)||!label(d.yLabel,80)||!bounded(d.series,1,6))return false;
 const cat=["bar","stacked_bar","donut"].includes(d.kind);
 if((d.kind==="donut"||d.kind==="histogram")&&d.series.length!==1)return false;
 if(!d.series.every(s=>exact(s,["label","points"])&&label(s.label,80)&&bounded(s.points,1,100)&&s.points.every(p=>exact(p,["x","y"])&&(cat?label(p.x,80):number(p.x))&&number(p.y)&&(!["donut","stacked_bar"].includes(d.kind)||p.y>=0))))return false;
 if(new Set(d.series.map(s=>s.label)).size!==d.series.length)return false;
 if(cat&&d.series.some(s=>new Set(s.points.map(p=>p.x)).size!==s.points.length))return false;
 if(d.kind==="stacked_bar"&&d.series.some(s=>s.points.length!==d.series[0].points.length||s.points.some((p,i)=>p.x!==d.series[0].points[i].x)))return false;
 if(d.kind==="donut"&&!d.series[0].points.some(p=>p.y>0))return false;
 if(d.kind==="histogram"&&(d.series[0].points.length<2||d.series[0].points.some((p,i,a)=>p.y<0||i>0&&(p.x<=a[i-1].x||Math.abs((p.x-a[i-1].x)-(a[1].x-a[0].x))>1e-7*Math.max(1,Math.abs(a[1].x-a[0].x))))))return false;
 if(["line","area"].includes(d.kind)&&d.series.some(s=>s.points.length<2||s.points.some((p,i,a)=>i>0&&p.x<=a[i-1].x)))return false;
 return d.series.reduce((n,s)=>n+s.points.length,0)<=240;
}
function NativeChart({data,origin,path}){
 const {value,setValue}=useRememberedWidget({origin,path,data,initial:{hidden:[],selected:""},enabled:false,shareLive:true,valid:v=>object(v)&&Array.isArray(v.hidden)&&v.hidden.length<data.series.length&&new Set(v.hidden).size===v.hidden.length&&v.hidden.every(i=>Number.isInteger(i)&&i>=0&&i<data.series.length)&&typeof v.selected==="string"});
 const {hidden,selected}=value;
 const setSelected=selected=>setValue(old=>({...old,selected}));
 const active=data.series.map((s,i)=>({...s,index:i})).filter(s=>!hidden.includes(s.index));
 const cat=["bar","stacked_bar","donut"].includes(data.kind);
 const rows=data.series.flatMap((s,i)=>s.points.map((p,j)=>({series:s.label,index:i,id:i+":"+j,x:p.x,y:p.y})));
 const all=active.flatMap(s=>s.points);
 const cats=[...new Set(data.series.flatMap(s=>s.points.map(p=>p.x)))];
 const bar=["bar","stacked_bar","histogram"].includes(data.kind);
 const zero=bar||data.kind==="area";
 const bw=data.kind==="histogram"?data.series[0].points[1].x-data.series[0].points[0].x:0;
 const xmin=cat?0:Math.min(...all.map(p=>p.x))-bw/2,xmax=cat?cats.length:Math.max(...all.map(p=>p.x))+bw/2;
 const stacks=data.kind==="stacked_bar"?cats.map(c=>active.reduce((n,s)=>n+(s.points.find(p=>p.x===c)?.y||0),0)):[];
 let ymin=Math.min(...all.map(p=>p.y),...(zero?[0]:[])),ymax=Math.max(...all.map(p=>p.y),...stacks,...(zero?[0]:[]));
 if(ymin===ymax){const p=Math.max(Math.abs(ymax)*.1,1);ymin-=p;ymax+=p;}
 else if(!zero){const p=(ymax-ymin)*.05;ymin-=p;ymax+=p;}
 const sx=x=>66+(x-xmin)/(xmax-xmin||1)*386,sy=y=>184-(y-ymin)/(ymax-ymin)*160;
 const ci=x=>cats.indexOf(x),dx=386/Math.max(cats.length,1);
 const fmt=v=>new Intl.NumberFormat(undefined,{maximumSignificantDigits:5}).format(v);
 const chosen=rows.find(r=>r.id===selected&&!hidden.includes(r.index));
 const zeroY=sy(Math.max(ymin,Math.min(ymax,0)));
 if(data.kind==="donut")return <Donut items={data.series[0].points.map(p=>({label:p.x,value:p.y}))}/>;
 const xTicks=cat?cats.map((v,i)=>[v,sx(i+.5)]).filter((_,i)=>i%Math.ceil(cats.length/7)===0):Array.from({length:5},(_,i)=>[fmt(xmin+(xmax-xmin)*i/4),sx(xmin+(xmax-xmin)*i/4)]);
 return <><div style={{display:"flex",flexWrap:"wrap",gap:8}}>{data.series.map((s,i)=><button key={i} type="button" aria-pressed={!hidden.includes(i)} disabled={!hidden.includes(i)&&active.length===1} onClick={()=>{setValue(old=>({hidden:old.hidden.includes(i)?old.hidden.filter(n=>n!==i):old.hidden.length<data.series.length-1?[...old.hidden,i]:old.hidden,selected:""}));}}><span style={{color:chartPalette[i]}}>● </span>{s.label}</button>)}</div>
 <svg viewBox="0 0 470 228" width="100%" role="img" aria-label={data.title+" "+data.kind+" chart"} style={{display:"block",maxHeight:340}}>
 {Array.from({length:5},(_,i)=>{const y=ymin+(ymax-ymin)*i/4;return <g key={i} fill="currentColor" fontSize="10"><line x1="66" x2="452" y1={sy(y)} y2={sy(y)} stroke="currentColor" opacity=".13"/><text x="60" y={sy(y)+3} textAnchor="end">{fmt(y)}</text></g>;})}
 <line x1="66" x2="452" y1={zeroY} y2={zeroY} stroke="currentColor" opacity=".5"/><line x1="66" x2="66" y1="24" y2="184" stroke="currentColor" opacity=".5"/>
 {xTicks.map(([t,x],i)=><text key={i} x={x} y="200" textAnchor="middle" fontSize="10" fill="currentColor">{String(t).slice(0,12)}</text>)}
 <text x="260" y="222" textAnchor="middle" fontSize="11" fill="currentColor">{data.xLabel}</text><text x="12" y="104" transform="rotate(-90 12 104)" textAnchor="middle" fontSize="11" fill="currentColor">{data.yLabel}</text>
 {active.map((s,k)=>{
 const color=chartPalette[s.index];
 const pts=s.points.map(p=>[sx(cat?ci(p.x)+.5:p.x),sy(p.y)]);
 return <g key={s.index}>
 {data.kind==="area"&&<polygon fill={color} fillOpacity=".13" points={[[pts[0][0],zeroY],...pts,[pts.at(-1)[0],zeroY]].map(p=>p.join(",")).join(" ")}/>}
 {["line","area"].includes(data.kind)&&<polyline points={pts.map(p=>p.join(",")).join(" ")} stroke={color} strokeWidth="2" fill="none"/>}
 {s.points.map((p,j)=>{const id=s.index+":"+j,on=selected===id,px=pts[j][0],py=pts[j][1];const attrs={onPointerEnter:()=>setSelected(id),onClick:()=>setSelected(id)};
 const tip=<title>{s.label}: {p.x}, {format(p.y)}</title>;
 if(bar){
 const stacked=data.kind==="stacked_bar",base=stacked?active.slice(0,k).reduce((n,a)=>n+(a.points.find(z=>z.x===p.x)?.y||0),0):0;
 const w=data.kind==="histogram"?Math.max(1,386*bw/(xmax-xmin)*.93):Math.max(1,dx*.76/(stacked?1:active.length));
 const x=px-(data.kind==="histogram"||stacked?w/2:dx*.38-k*w);
 return <rect key={id} {...attrs} x={x} y={Math.min(sy(base),sy(base+p.y))} width={w} height={Math.max(0,Math.abs(sy(base)-sy(base+p.y)))} fill={color} opacity={on?1:.82}>{tip}</rect>;
 }
 return <circle key={id} {...attrs} cx={px} cy={py} r={on?6:3.5} fill={color}>{tip}</circle>;
 })}
 </g>;})}
 </svg><label>Inspect point <select aria-label="Inspect chart point" value={chosen?selected:""} onChange={e=>setSelected(e.target.value)}><option value="">Select a value</option>{rows.filter(r=>!hidden.includes(r.index)).map(r=><option key={r.id} value={r.id}>{r.series} · {r.x}</option>)}</select></label>
 {chosen&&<p role="status">{chosen.series}: {chosen.x} · {format(chosen.y)} {data.yLabel}</p>}
 <details className="v4-generated-details"><summary>View data values</summary><DataTable columns={["Series",data.xLabel,data.yLabel]} rows={rows.map(r=>[r.series,r.x,r.y])}/></details></>;
}

export function validGenerativeUI(x,nested=false,depth=nested?1:0){
  if(depth>3||!object(x)||!label(x.title)||!widgetContract(x.type)?.versions.includes(x.version))return false;
  if(x.version===7){
    if(x.type==="scientific_view")return validScience(x);
    if(x.type==="budget_workspace")return depth<=2&&validBudgetWorkspace(x);
    if(x.type==="chart")return validChart(x);
    if(["workspace_layout","workspace_layout_auto"].includes(x.type))return !nested&&exact(x,["version","type","title","layout"])&&!responseBoundLayout(x.layout)&&validDeskLayout(x.layout);
    if(x.type==="workspace_layout_rearrange")return !nested&&exact(x,["version","type","title","layout"])&&responseBoundLayout(x.layout)&&validDeskLayout(x.layout);
    if(applicationTypes.includes(x.type))return !nested&&validApplication(x);
    if(x.type==="app_result")return exact(x,["version","type","title","result_id"])&&typeof x.result_id==="string"&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(x.result_id);
    if(x.type==="native_mcp_tool")return exact(x,["version","type","title","account_id","tool_name"])&&nativeAlias(x.account_id)&&nativeToolName(x.tool_name);
    if(x.type==="workspace_object")return exact(x,["version","type","title","object_id"])&&typeof x.object_id==="string"&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(x.object_id);
    if(x.type==="workspace_sheet")return exact(x,["version","type","title","items"])&&bounded(x.items,2,24)&&x.items.every(i=>point(i,number))&&new Set(x.items.map(i=>i.label)).size===x.items.length;
    if(x.type==="appearance_editor")return !nested&&(exact(x,["version","type","title"])||exact(x,["version","type","title","preset"])&&["readable","calm","dark","light","developer","developer_light"].includes(x.preset));
    if(x.type==="tabs")return exact(x,["version","type","title","tabs"])&&bounded(x.tabs,2,6)&&new Set(x.tabs.map(t=>t?.label)).size===x.tabs.length&&x.tabs.every(t=>exact(t,["label","child"])&&label(t.label,80)&&validGenerativeUI(t.child,true,depth+1)&&t.child.version<=x.version);
    if(x.type==="data_grid")return exact(x,["version","type","title","columns","rows"])&&bounded(x.columns,1,8)&&x.columns.every(v=>label(v,80))&&new Set(x.columns).size===x.columns.length&&bounded(x.rows,1,80)&&x.rows.every(r=>Array.isArray(r)&&r.length===x.columns.length&&r.every(v=>number(v)||typeof v==="string"&&v.length<=240));
    if(x.type==="multi_line")return exact(x,["version","type","title","labels","series","unit"])&&bounded(x.labels,2,40)&&x.labels.every(v=>label(v,80))&&label(x.unit,40)&&bounded(x.series,2,5)&&new Set(x.series.map(s=>s?.label)).size===x.series.length&&x.series.every(s=>exact(s,["label","values"])&&label(s.label,80)&&Array.isArray(s.values)&&s.values.length===x.labels.length&&s.values.every(number));
    if(x.type==="artifact_preview")return exact(x,["version","type","title","artifact_id"])&&typeof x.artifact_id==="string"&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(x.artifact_id);
    if(x.type==="text")return exact(x,["version","type","title","body"])&&label(x.body,1600);
    if(x.type==="scatter")return exact(x,["version","type","title","xLabel","yLabel","points"])&&label(x.xLabel)&&label(x.yLabel)&&bounded(x.points,2,100)&&x.points.every(p=>exact(p,["x","y","label"])&&number(p.x)&&number(p.y)&&label(p.label));
    if(x.type==="progress")return exact(x,["version","type","title","value","maximum","unit"])&&nonnegative(x.value)&&number(x.maximum)&&x.maximum>0&&x.value<=x.maximum&&label(x.unit,32);
  }
  if(x.version===1&&!v1Types.includes(x.type))return false;
  if(v1Types.includes(x.type)){
    if(!exact(x,["version","type","title","items"])||!bounded(x.items,1,12))return false;
    if(x.type==="metrics")return x.items.length<=6&&x.items.every(i=>point(i,v=>label(v,80)));
    if(x.type==="bar")return x.items.every(i=>point(i,nonnegative));
    return x.items.every(i=>exact(i,["label"])&&label(i.label,240));
  }
  if(x.version===1)return false;
  if(x.type==="execution_records")return x.version===6&&exact(x,["version","type","title"]);
  if(x.type==="action_review")return x.version===5&&!nested&&exact(x,["version","type","title"]);
  if(x.type==="live_records")return x.version===4&&exact(x,["version","type","title","source"])&&validLiveSource(x.source);
  if(x.type==="reply_form")return x.version===3&&exact(x,["version","type","title","fields"])&&bounded(x.fields,1,6)&&x.fields.every(field)&&new Set(x.fields.map(f=>f.label)).size===x.fields.length;
  if(x.type==="reply_choices")return x.version===3&&exact(x,["version","type","title","options"])&&bounded(x.options,2,6)&&x.options.every(v=>label(v,120))&&new Set(x.options).size===x.options.length;
  if(x.type==="reply_checklist")return x.version===3&&exact(x,["version","type","title","items"])&&bounded(x.items,1,12)&&x.items.every(i=>exact(i,["label"])&&label(i.label,240))&&new Set(x.items.map(i=>i.label)).size===x.items.length;
  if(x.type==="table")return exact(x,["version","type","title","columns","rows"])&&bounded(x.columns,1,6)&&x.columns.every(v=>label(v,80))&&bounded(x.rows,1,20)&&x.rows.every(row=>Array.isArray(row)&&row.length===x.columns.length&&row.every(v=>number(v)||typeof v==="string"&&v.length<=240));
  if(x.type==="line")return (exact(x,["version","type","title","items"])||(x.version===7&&exact(x,["version","type","title","items","unit","xLabel"])&&label(x.unit,40)&&label(x.xLabel,80)))&&bounded(x.items,2,24)&&x.items.every(i=>point(i,number));
  if(x.type==="donut")return exact(x,["version","type","title","items"])&&bounded(x.items,2,8)&&x.items.every(i=>point(i,nonnegative))&&x.items.some(i=>i.value>0);
  if(x.type==="timeline")return exact(x,["version","type","title","items"])&&bounded(x.items,1,12)&&x.items.every(i=>exact(i,["label","detail","status"])&&label(i.label)&&label(i.detail,320)&&statuses.includes(i.status));
  if(x.type==="cards"||x.type==="accordion")return exact(x,["version","type","title","items"])&&bounded(x.items,1,8)&&x.items.every(i=>exact(i,["label","detail"])&&label(i.label)&&label(i.detail,400));
  if(x.type==="form")return exact(x,["version","type","title","fields"])&&bounded(x.fields,1,6)&&x.fields.every(field)&&new Set(x.fields.map(f=>f.label)).size===x.fields.length;
  if(x.type==="calculator")return exact(x,["version","type","title","operation","inputs","resultLabel"])&&operations.includes(x.operation)&&label(x.resultLabel)&&bounded(x.inputs,2,["sum","product"].includes(x.operation)?4:2)&&x.inputs.every(calculationInput)&&new Set(x.inputs.map(i=>i.label)).size===x.inputs.length;
  if(x.type==="layout")return (x.version===7||!nested)&&exact(x,["version","type","title","columns","children"])&&[1,2].includes(x.columns)&&bounded(x.children,1,x.version===7?8:4)&&x.children.every(i=>validGenerativeUI(i,true,depth+1)&&i.version<=x.version);
  return false;
}

const previewTypes=new Set(["metrics","bar","table","line","donut","timeline","cards","text","scatter","progress","multi_line"]);
// Charge for data density and nested children, retaining byte and depth bounds.
const renderCost=d=>1+(d.type==="budget_workspace"?10:0)+(d.type==="chart"?Math.ceil(d.series.reduce((n,s)=>n+s.points.length,0)/8):0)+(d.type==="scientific_view"?d.panels.reduce((n,p)=>n+2+(p.kind==="scene"?Math.ceil(p.shapes.length/8):p.kind==="plot"?p.series.length*2:0),0)+d.controls.length:0)+(d.type==="appearance_editor"?8:0)+Math.ceil(Math.max(d.items?.length||0,d.rows?.length||0,d.fields?.length||0,d.points?.length||0,d.options?.length||0,d.inputs?.length||0,d.type==="multi_line"?d.labels.length*d.series.length:0)/8)+(applicationTypes.includes(d.type)?d.components.reduce((n,c)=>n+(c.widget?renderCost(c.widget):1),0)+d.datasets.reduce((n,x)=>n+Math.ceil(x.items.length/8),0):0)+(d.type==="layout"?d.children.reduce((n,c)=>n+renderCost(c),0):d.type==="tabs"?d.tabs.reduce((n,t)=>n+renderCost(t.child),0):0);
const responseRenderBudget=64;
const previewSafe=d=>previewTypes.has(d.type)||d.type==="layout"&&d.children.every(previewSafe);
const recoveryTypes=new Set(["bar","line","donut","scatter","multi_line","table","data_grid","metrics","text","timeline","cards","accordion","progress","scientific_view","chart"]);
export function extractGenerativeUI(input,{preview=false,recovery=false}={}){
  // Preserve the top-level token order; use only reviewed, bounded JSON.
  const original=String(input||"");
  const fallback=source=>({markdown:source,widgets:[],parts:[{kind:"markdown",text:source}]});
  if(original.length>131072)return fallback(original);
  const source=original.replace(/\r\n?/g,"\n");
  let tokens;
  try{tokens=marked.lexer(source);}catch{return fallback(source);}
  if(!tokens||tokens.map(t=>t.raw||"").join("")!==source)return fallback(source);
  const widgets=[],parts=[];
  let pendingMarkdown="",accepted=0,usedBudget=0;
  const flush=()=>{
    if(pendingMarkdown.trim())parts.push({kind:"markdown",text:pendingMarkdown});
    pendingMarkdown="";
  };
  for(const t of tokens){
    if(t.type!=="code"||t.lang!=="dz-ui"||typeof t.text!=="string"||t.text.length>8192||!/^ {0,3}\x60{3}dz-ui[ \t]*\n/.test(t.raw)){
      pendingMarkdown+=t.raw;continue;
    }
    // Never mount an incomplete fence. During streaming, show a neutral
    // placeholder rather than displaying the model's unfinished JSON payload.
    if(!/\n {0,3}\x60{3}[ \t]*(?:\n[ \t]*)*$/.test(t.raw)){
      if(preview){flush();parts.push({kind:"pending",text:"Preparing visual preview…"});}
      else pendingMarkdown+=t.raw;
      continue;
    }
    let data;
    try{data=JSON.parse(t.text);}catch{pendingMarkdown+=t.raw;continue;}
    if(data?.version===7&&["workspace_layout","workspace_layout_auto",...applicationTypes].includes(data.type)){
      const ids=applicationTypes.includes(data.type)?(Array.isArray(data.components)?data.components.map(c=>c?.id):[]):null;
      data={...data,layout:normalizeProposalLayout(data.layout,ids)};
    }
    if(!validGenerativeUI(data)||usedBudget+renderCost(data)>responseRenderBudget){pendingMarkdown+=t.raw;continue;}
    if(recovery&&!recoveryTypes.has(data.type)){continue;}
    usedBudget+=renderCost(data);
    const index=accepted++;
    flush();
    if(preview&&!previewSafe(data)){
      parts.push({kind:"pending",text:"Interactive or recorded panel will appear with the final response."});
      continue;
    }
    widgets.push(data);parts.push({kind:"widget",data,index});
  }
  flush();
  const markdown=parts.filter(p=>p.kind==="markdown").map(p=>p.text).join("\n\n");
  // Reference-style definitions are document-scoped. Preserve the original
  // combined Markdown rendering when a lexer reports such definitions rather
  // than breaking links across independently rendered prose sections.
  if(Object.keys(tokens.links||{}).length&&parts.some(p=>p.kind!=="markdown")){
    return {markdown,widgets,parts:[...(markdown.trim()?[{kind:"markdown",text:markdown}]:[]),...parts.filter(p=>p.kind!=="markdown")]};
  }
  return {markdown,widgets,parts};
}
const format=v=>Number.isFinite(v)?new Intl.NumberFormat(undefined,{maximumSignificantDigits:9}).format(v):"Unavailable";

function Checklist({data,origin,path}){
  const items=data.items;
  const remembered=useRememberedWidget({origin,path,data,initial:[],valid:v=>Array.isArray(v)&&v.length<=items.length&&new Set(v).size===v.length&&v.every(n=>Number.isInteger(n)&&n>=0&&n<items.length)});
  const checked=remembered.value,setChecked=remembered.setValue;
  return <><p className="v4-generated-caption">{checked.length} of {items.length} checked · local to this view</p>
    {items.map((item,i)=><label key={i} className="v4-generated-check"><input type="checkbox" checked={checked.includes(i)} onChange={e=>setChecked(old=>e.target.checked?[...old,i]:old.filter(x=>x!==i))}/><span>{item.label}</span></label>)}<RememberWidget state={remembered}/></>;
}
function Metrics({items}){
  return <div className="v4-generated-metrics">{items.map((item,i)=><article key={i}><small>{item.label}</small><strong>{item.value}</strong></article>)}</div>;
}
function Bars({items}){
  const max=Math.max(...items.map(i=>i.value))||1;
  const [selected,setSelected]=React.useState(null);
  return <><div className="v4-generated-chart-axis" aria-hidden="true"><span>0</span><span>{format(max/2)}</span><span>{format(max)}</span></div>
    <div className="v4-generated-bars">{items.map((item,i)=><div key={i} className="v4-generated-bar"><div><span>{item.label}</span><strong>{format(item.value)}</strong></div><meter min={0} max={max} value={item.value} aria-label={item.label}/><button type="button" className="dz-chart-value-button" aria-pressed={selected===i} onClick={()=>setSelected(old=>old===i?null:i)}>{selected===i?"Hide details":"Inspect value"}</button></div>)}</div>
    {selected!==null&&items[selected]&&<p role="status" className="v4-generated-caption">{items[selected].label}: {format(items[selected].value)} · {format(items[selected].value/max*100)}% of displayed maximum</p>}
    <Values items={items}/></>;
}
function DataTable({columns,rows}){
  return <div className="v4-generated-table-scroll" tabIndex={0} role="region" aria-label="Scrollable data table"><table><thead><tr>{columns.map((c,i)=><th scope="col" key={i}>{c}</th>)}</tr></thead><tbody>{rows.map((row,i)=><tr key={i}>{row.map((cell,j)=><td key={j}>{typeof cell==="number"?String(cell):cell}</td>)}</tr>)}</tbody></table></div>;
}
function DataGrid({data,origin,path}){
  // Transient view state is shared only by mounted copies of the same exact
  // response. Never expose RememberWidget here: search text is not saved.
  const {value,setValue}=useRememberedWidget({origin,path,data,initial:{query:"",sort:null},enabled:false,shareLive:true,valid:v=>object(v)&&typeof v.query==="string"&&v.query.length<=160&&(v.sort===null||(object(v.sort)&&Number.isInteger(v.sort.column)&&v.sort.column>=0&&v.sort.column<data.columns.length&&[1,-1].includes(v.sort.dir)))});
  const {query,sort}=value;
  const setQuery=query=>setValue(old=>({...old,query}));
  const setSort=fn=>setValue(old=>({...old,sort:fn(old.sort)}));
  const needle=query.trim().toLocaleLowerCase();
  const rows=data.rows.map((cells,index)=>({cells,index})).filter(r=>!needle||r.cells.some(v=>String(v).toLocaleLowerCase().includes(needle)));
  const compare=(a,b)=>typeof a==="number"&&typeof b==="number"?a-b:String(a).localeCompare(String(b),undefined,{numeric:true,sensitivity:"base"});
  if(sort)rows.sort((a,b)=>sort.dir*compare(a.cells[sort.column],b.cells[sort.column])||a.index-b.index);
  return <div className="v4-data-grid"><label>Filter rows<input type="search" value={query} maxLength={160} onChange={e=>setQuery(e.target.value)} placeholder="Search table"/></label><p role="status">{rows.length} of {data.rows.length} rows</p>
    <div className="v4-generated-table-scroll" tabIndex={0} role="region" aria-label="Scrollable data grid"><table><thead><tr>{data.columns.map((c,i)=><th key={i} scope="col" aria-sort={sort?.column===i?(sort.dir===1?"ascending":"descending"):"none"}><button type="button" onClick={()=>setSort(s=>({column:i,dir:s?.column===i?-s.dir:1}))}>{c}{sort?.column===i?(sort.dir===1?" ↑":" ↓"):""}</button></th>)}</tr></thead><tbody>{rows.map(r=><tr key={r.index}>{r.cells.map((v,i)=><td key={i}>{String(v)}</td>)}</tr>)}</tbody></table>{!rows.length&&<p>No matching rows.</p>}</div><button type="button" onClick={()=>setValue({query:"",sort:null})}>Reset table</button></div>;
}
function MultiLine({data}){
  const all=data.series.flatMap(s=>s.values),lo=Math.min(...all),hi=Math.max(...all),span=hi-lo||1;
  const colors=["#2877b5","#d97706","#25865a","#9666c6","#be4567"],dashes=["","6 3","2 3","10 3 2 3","1 3"];
  const xy=(v,i)=>[24+i/(data.labels.length-1)*272,lo===hi?75:132-(v-lo)/span*112];
  return <><p className="v4-generated-caption">{data.unit} · {format(lo)} to {format(hi)} · ordered equally spaced labels</p>
    <svg className="v4-generated-line" viewBox="0 0 320 150" role="img" aria-label="Multi-series line chart; exact data in the table">
    {[20,76,132].map(y=><line key={y} className="v4-generated-gridline" x1="24" x2="296" y1={y} y2={y}/>)}
    {data.series.map((s,n)=><g key={n}><polyline points={s.values.map((v,i)=>xy(v,i).join(",")).join(" ")} stroke={colors[n]} strokeDasharray={dashes[n]} fill="none" strokeWidth="2.5" strokeLinejoin="round"/><title>{s.label}</title></g>)}</svg>
    <div className="v4-generated-chart-labels"><span>{data.labels[0]}</span><span>{data.labels.at(-1)}</span></div>
    <div className="v4-multi-line-legend">{data.series.map((s,i)=><span key={i}><svg width="26" height="12" aria-hidden="true"><line x1="1" y1="6" x2="25" y2="6" stroke={colors[i]} strokeDasharray={dashes[i]} strokeWidth="3"/></svg>{s.label}</span>)}</div>
    <details className="v4-generated-details"><summary>View data values</summary><DataTable columns={["Label",...data.series.map(s=>s.label)]} rows={data.labels.map((label,i)=>[label,...data.series.map(s=>s.values[i])])}/></details></>;
}
// Only visited, purely local tabs remain mounted when hidden. Do not keep
// provider views, artifact viewers or animation/computation clocks running
// in an inactive tab merely to retain presentation state.
const retainedLocalTypes=new Set(["budget_workspace","metrics","bar","checklist","table","line","donut","timeline","cards","accordion","form","calculator","data_grid","multi_line","text","scatter","progress","chart"]);
function retainInactiveWidget(d){
 if(d.type==="layout")return d.children.every(retainInactiveWidget);
 if(d.type==="tabs")return d.tabs.every(t=>retainInactiveWidget(t.child));
 return retainedLocalTypes.has(d.type);
}
function WidgetTabs({data,onStage,origin,onNavigate,path,evidence}){
  const id=React.useId(),refs=React.useRef([]);
  // Selection is view state, not a persisted application edit or an action.
  const {value:selected,setValue:setSelected}=useRememberedWidget({origin,path,data,initial:0,enabled:false,shareLive:true,valid:v=>Number.isInteger(v)&&v>=0&&v<data.tabs.length});
  const [visited,setVisited]=React.useState(()=>[selected]);
  React.useEffect(()=>{setVisited(old=>old.includes(selected)?old:[...old,selected]);},[selected]);
  function keys(e,i){
    const last=data.tabs.length-1;
    const next=e.key==="ArrowRight"?(i+1)%data.tabs.length:e.key==="ArrowLeft"?(i+last)%data.tabs.length:e.key==="Home"?0:e.key==="End"?last:null;
    if(next!==null){e.preventDefault();setSelected(next);refs.current[next]?.focus();}
  }
  return <div className="v4-widget-tabs"><div role="tablist" aria-label={data.title+" tabs"}>{data.tabs.map((t,i)=><button type="button" ref={el=>{refs.current[i]=el;}} role="tab" key={i} id={id+"-tab-"+i} aria-selected={i===selected} aria-controls={id+"-panel-"+i} tabIndex={i===selected?0:-1} onKeyDown={e=>keys(e,i)} onClick={()=>setSelected(i)}>{t.label}</button>)}</div>
    {data.tabs.map((t,i)=><div key={i} role="tabpanel" id={id+"-panel-"+i} aria-labelledby={id+"-tab-"+i} hidden={selected!==i}>{(selected===i||(visited.includes(i)&&retainInactiveWidget(t.child)))&&<GenerativeUI data={t.child} nested onStage={onStage} origin={origin} onNavigate={onNavigate} path={path+"."+i} evidence={evidence}/>}</div>)}</div>;
}
function Values({items}){
  return <details className="v4-generated-details"><summary>View data values</summary><DataTable columns={["Label","Value"]} rows={items.map(i=>[i.label,i.value])}/></details>;
}
function Line({items,unit="",xLabel=""}){
  const low=Math.min(...items.map(i=>i.value)),high=Math.max(...items.map(i=>i.value));
  const pad=high===low?Math.max(1,Math.abs(high)*.1):(high-low)*.1;
  const lo=low-pad,hi=high+pad,span=hi-lo;
  const sx=i=>58+i/(items.length-1)*394,sy=v=>178-(v-lo)/span*154;
  const xy=items.map((i,n)=>[sx(n),sy(i.value)]);
  const [selected,setSelected]=React.useState(null);
  const ticks=[0,1,2,3,4].map(n=>lo+span*n/4);
  const indices=[...new Set(Array.from({length:Math.min(items.length,6)},(_,i)=>Math.round(i*(items.length-1)/(Math.min(items.length,6)-1))))];
  return <><svg className="v4-generated-line" viewBox="0 0 470 224" width="100%" style={{display:"block",maxHeight:340}} role="img" aria-label={"Line chart"+(unit?" ("+unit+")":"")+"; exact values in the data table"}>
    {ticks.map((v,i)=><g key={i} fontSize="10" fill="currentColor"><line x1="58" x2="452" y1={sy(v)} y2={sy(v)} stroke="currentColor" opacity=".14"/><text x="52" y={sy(v)+3} textAnchor="end">{new Intl.NumberFormat(undefined,{maximumSignificantDigits:4}).format(v)}</text></g>)}
    <line x1="58" x2="58" y1="24" y2="178" stroke="currentColor" opacity=".4"/><line x1="58" x2="452" y1="178" y2="178" stroke="currentColor" opacity=".4"/>
    {unit&&<text x="58" y="13" fontSize="11" fill="currentColor">{unit}</text>}
    {indices.map(i=><text key={i} x={sx(i)} y="196" textAnchor="middle" fontSize="10" fill="currentColor">{items[i].label.length>14?items[i].label.slice(0,13)+"…":items[i].label}</text>)}
    {xLabel&&<text x="255" y="218" textAnchor="middle" fontSize="11" fill="currentColor">{xLabel}</text>}
    <polyline className="v4-generated-series" points={xy.map(p=>p.join(",")).join(" ")} fill="none" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round"/>
    {xy.map(([cx,cy],n)=><circle className="v4-generated-point" key={n} cx={cx} cy={cy} r={selected===n?6:3.5} onPointerEnter={()=>setSelected(n)} onClick={()=>setSelected(n)}><title>{items[n].label}: {format(items[n].value)} {unit}</title></circle>)}
    {selected!==null&&items[selected]&&<line x1={sx(selected)} x2={sx(selected)} y1="24" y2="178" stroke="currentColor" opacity=".25" strokeDasharray="4 4"/>}
  </svg><label style={{display:"block"}}>Inspect data point <select aria-label="Inspect data point" value={selected===null?"":selected} onChange={e=>setSelected(e.target.value===""?null:Number(e.target.value))}><option value="">Select a value</option>{items.map((p,i)=><option key={i} value={i}>{p.label}</option>)}</select></label>
  {selected!==null&&items[selected]&&<p role="status">{items[selected].label}: <strong>{format(items[selected].value)} {unit}</strong></p>}<Values items={items}/></>;
}
function WorkspaceSheet({data,origin,path}){
  const state=useSharedWorksheet(data,origin,path),{values,setValues,status,canSave,save,canReload,reload}=state;
  const parsed=values.map(v=>v.trim()!==""&&Number.isFinite(Number(v))&&Math.abs(Number(v))<=1e12?Number(v):null);
  const valid=parsed.every(v=>v!==null);
  const items=data.items.map((item,i)=>({label:item.label,value:parsed[i]}));
  return <div className="dz-reactive-sheet">
    <div className="dz-sheet-chart">{valid?<Line items={items}/>:<p role="status">Enter valid numeric values to update the chart.</p>}</div>
    <table aria-label="Editable worksheet"><thead><tr><th>Label</th><th>Value</th></tr></thead><tbody>{data.items.map((item,i)=><tr key={i}><th scope="row">{item.label}</th><td><input type="number" step="any" min="-1000000000000" max="1000000000000" aria-label={item.label+" value"} value={values[i]} onChange={e=>setValues(old=>old.map((v,j)=>i===j?e.target.value.slice(0,32):v))}/></td></tr>)}</tbody><tfoot><tr><th scope="row">Total</th><td><output aria-label="Worksheet total" aria-live="polite">{valid?format(parsed.reduce((a,b)=>a+b,0)):"Unavailable"}</output></td></tr></tfoot></table>
    <div className="dz-sheet-actions"><span role="status">{status} · not a workbook file</span><button type="button" disabled={!canSave} onClick={save}>Save worksheet values</button><button type="button" disabled={!canReload} onClick={reload}>Reload saved values</button><button type="button" onClick={()=>setValues(data.items.map(i=>String(i.value)))}>Reset worksheet</button></div><DatasetConflictRecovery state={state} labels={data.items.map(i=>i.label)}/>
  </div>;
}
function Scatter({data}){
  const {points,xLabel,yLabel}=data;
  const xmin=Math.min(...points.map(p=>p.x)),xmax=Math.max(...points.map(p=>p.x));
  const ymin=Math.min(...points.map(p=>p.y)),ymax=Math.max(...points.map(p=>p.y));
  const sx=x=>xmin===xmax?160:30+260*(x-xmin)/(xmax-xmin);
  const sy=y=>ymin===ymax?75:130-110*(y-ymin)/(ymax-ymin);
  return <><div className="v4-generated-chart-axis"><span>{yLabel}: {format(ymin)} to {format(ymax)}</span></div>
    <svg className="v4-generated-line" viewBox="0 0 320 150" role="img" aria-label={xLabel+" versus "+yLabel+" scatter plot; exact data below"}>
      {[20,75,130].map(y=><line key={y} className="v4-generated-gridline" x1="30" x2="290" y1={y} y2={y}/>)}
      <line className="v4-generated-gridline" x1="30" x2="30" y1="20" y2="130"/>
      {points.map((p,i)=><circle key={i} className="v4-generated-point" cx={sx(p.x)} cy={sy(p.y)} r="3.5"><title>{p.label}: {format(p.x)}, {format(p.y)}</title></circle>)}
    </svg><div className="v4-generated-chart-labels"><span>{format(xmin)}</span><span>{xLabel}</span><span>{format(xmax)}</span></div>
    <details className="v4-generated-details"><summary>View data values</summary><DataTable columns={["Label",xLabel,yLabel]} rows={points.map(p=>[p.label,p.x,p.y])}/></details></>;
}
function DataProgress({data}){
  return <><p>{format(data.value)} / {format(data.maximum)} {data.unit}</p><progress aria-label={data.title} value={data.value} max={data.maximum}/></>;
}
function Donut({items}){
  const total=items.reduce((sum,i)=>sum+i.value,0);
  let offset=0;
  return <><div className="v4-generated-donut">
    <svg viewBox="0 0 120 120" role="img" aria-label="Part-to-whole chart; exact values and percentages listed beside it">
      <circle className="v4-generated-donut-track" cx="60" cy="60" r="42" fill="none" strokeWidth="17"/>
      {items.map((i,n)=>{const length=i.value/total*100,start=offset;offset+=length;return <circle key={n} className={"v4-generated-segment v4-generated-color-"+n} cx="60" cy="60" r="42" pathLength="100" fill="none" strokeWidth="17" strokeDasharray={length+" "+(100-length)} strokeDashoffset={-start} transform="rotate(-90 60 60)"><title>{i.label}: {format(i.value)}</title></circle>})}
    </svg><div className="v4-generated-legend">{items.map((i,n)=><div key={n}><i className={"v4-generated-swatch v4-generated-color-"+n} aria-hidden="true"/><span>{i.label}</span><strong>{format(i.value)} · {(i.value/total*100).toFixed(1)}%</strong></div>)}</div></div><p className="v4-generated-caption">Total: {format(total)}</p></>;
}
function Timeline({items}){
  return <ol className="v4-generated-timeline">{items.map((i,n)=><li key={n}><span className="v4-generated-step" data-status={i.status}>{n+1}</span><div><strong>{i.label}</strong><small>{i.status}</small><p>{i.detail}</p></div></li>)}</ol>;
}
function Cards({items}){
  return <div className="v4-generated-cards">{items.map((i,n)=><article key={n}><strong>{i.label}</strong><p>{i.detail}</p></article>)}</div>;
}
function Accordion({items}){
  return <div className="v4-generated-accordion">{items.map((i,n)=><details key={n}><summary>{i.label}</summary><p>{i.detail}</p></details>)}</div>;
}
// Reply widgets expose only their visible, validated field values. The host
// prepares a normal editable chat draft; no model-supplied destination,
// hidden command, approval, callback, or automatic submission is accepted.
function replyValue(f,v){
  if(f.type==="text")return typeof v==="string"&&v.length<=160;
  if(f.type==="choice")return f.options.includes(v);
  if(f.type==="toggle")return typeof v==="boolean";
  return number(v)&&v>=f.min&&v<=f.max&&Math.abs((v-f.min)/f.step-Math.round((v-f.min)/f.step))<=1e-7;
}
export function prepareWidgetReply(data,values){
  if(!validGenerativeUI(data)||data.version!==3)return null;
  let answers;
  if(data.type==="reply_form"&&Array.isArray(values)&&values.length===data.fields.length&&data.fields.every((f,i)=>replyValue(f,values[i])))answers=data.fields.map((f,i)=>({label:f.label,value:values[i]}));
  else if(data.type==="reply_choices"&&data.options.includes(values))answers=[{label:"Selected option",value:values}];
  else if(data.type==="reply_checklist"&&Array.isArray(values)&&values.length===data.items.length&&values.every(v=>typeof v==="boolean"))answers=data.items.map((f,i)=>({label:f.label,value:values[i]}));
  else return null;
  // Visible JSON data only; encode control/bidi characters in the draft.
  // The fixed prefix cannot be an exact privileged confirmation command.
  const body=JSON.stringify({title:data.title,answers},null,2).replace(/[\u007f-\u009f\u200b-\u200f\u202a-\u202e\u2060-\u206f]/g,ch=>"\\u"+ch.charCodeAt(0).toString(16).padStart(4,"0"));
  const message="My response to the assistant's questionnaire (selected values):\n"+body;
  return message.length<=12000?message:null;
}
function StageReply({data,values,onStage}){
  const [notice,setNotice]=React.useState("");
  const message=prepareWidgetReply(data,values);
  return <div className="v4-generated-reply">
    <p className="v4-generated-caption">{onStage?"Review your selections in the chat composer, then press Send yourself. No external action is authorized by this widget.":"Reply preparation is unavailable in this view."}</p>
    <button type="button" disabled={!onStage||!message} onClick={()=>{const result=onStage?.(message);setNotice(result?.message||"Could not prepare a reply.");}}>Review reply in composer</button>
    {notice&&<p role="status" className="v4-generated-caption">{notice}</p>}
  </div>;
}
function ReplyChoices({data,onStage,origin,path}){
  const remembered=useRememberedWidget({origin,path,data,initial:null,valid:v=>data.options.includes(v)});
  const selected=remembered.value,setSelected=remembered.setValue;
  return <div className="v4-generated-form"><div className="v4-generated-choice-group" role="group" aria-label="Select an option">{data.options.map(o=><button type="button" key={o} aria-pressed={selected===o} onClick={()=>setSelected(o)}>{o}</button>)}</div><StageReply data={data} values={selected} onStage={onStage}/><RememberWidget state={remembered}/></div>;
}
function ReplyChecklist({data,onStage,origin,path}){
  const remembered=useRememberedWidget({origin,path,data,initial:data.items.map(()=>false),valid:v=>Array.isArray(v)&&v.length===data.items.length&&v.every(x=>typeof x==="boolean")});
  const values=remembered.value,setValues=remembered.setValue;
  return <div className="v4-generated-form">{data.items.map((i,n)=><label key={n} className="v4-generated-check"><input type="checkbox" checked={values[n]} onChange={e=>setValues(old=>old.map((v,k)=>k===n?e.target.checked:v))}/><span>{i.label}</span></label>)}<StageReply data={data} values={values} onStage={onStage}/><RememberWidget state={remembered}/></div>;
}
function LocalForm({data,onStage,origin,path}){
  const fields=data.fields,reply=data.type==="reply_form";
  const remembered=useRememberedWidget({origin,path,data,initial:fields.map(f=>f.initial),enabled:fields.every(f=>f.type!=="text"),shareLive:!reply||fields.every(f=>f.type!=="text"),valid:v=>Array.isArray(v)&&v.length===fields.length&&fields.every((f,i)=>f.type!=="text"&&replyValue(f,v[i]))});
  const values=remembered.value,setValues=remembered.setValue;
  const change=(i,v)=>setValues(old=>old.map((x,n)=>n===i?v:x));
  return <div className="v4-generated-form"><p className="v4-generated-caption">{reply?"Adjust the visible answers; review before sending. Do not enter secrets.":"Local inputs only. Values are not sent automatically; do not enter secrets."}</p>
    {fields.map((f,i)=><label key={i} className="v4-generated-field"><span>{f.label}</span>
      {f.type==="choice"?<select value={values[i]} onChange={e=>change(i,e.target.value)}>{f.options.map(o=><option key={o}>{o}</option>)}</select>:f.type==="range"?<><input type="range" min={f.min} max={f.max} step={f.step} value={values[i]} onChange={e=>change(i,Number(e.target.value))}/><output>{format(values[i])}</output></>:f.type==="toggle"?<input type="checkbox" checked={values[i]} onChange={e=>change(i,e.target.checked)}/>:<input type="text" maxLength={160} value={values[i]} onChange={e=>change(i,e.target.value)}/>}
    </label>)}<button type="button" onClick={()=>setValues(fields.map(f=>f.initial))}>Reset inputs</button>{reply&&<StageReply data={data} values={values} onStage={onStage}/>}<RememberWidget state={remembered}/></div>;
}
function calculate(op,values){
  if(values.some(v=>v===""||!number(Number(v))))return null;
  const a=values.map(Number);
  let result;
  if(op==="sum")result=a.reduce((x,y)=>x+y,0);
  else if(op==="product")result=a.reduce((x,y)=>x*y,1);
  else if(op==="difference")result=a[0]-a[1];
  else if(op==="ratio")result=a[1]===0?NaN:a[0]/a[1];
  else if(op==="percent_change")result=a[0]===0?NaN:(a[1]-a[0])/Math.abs(a[0])*100;
  return Number.isFinite(result)?result:null;
}
function Calculator({data,origin,path}){
  const remembered=useRememberedWidget({origin,path,data,initial:data.inputs.map(i=>String(i.initial)),valid:v=>Array.isArray(v)&&v.length===data.inputs.length&&v.every(x=>typeof x==="string"&&x.length<=64&&x.trim()!==""&&number(Number(x)))});
  const values=remembered.value,setValues=remembered.setValue;
  const result=calculate(data.operation,values);
  const meaning={sum:"Sum of inputs",product:"Product of inputs",difference:"First minus second",ratio:"First divided by second",percent_change:"(Second − first) / absolute first × 100"}[data.operation];
  return <div className="v4-generated-form"><p className="v4-generated-caption">{meaning}. Local arithmetic; not sent automatically.</p>
    {data.inputs.map((i,n)=><label className="v4-generated-field" key={n}><span>{i.label}</span><input type="number" step="any" min="-1000000000000" max="1000000000000" value={values[n]} onChange={e=>setValues(old=>old.map((v,k)=>k===n?e.target.value:v))}/></label>)}
    <div className="v4-generated-result"><small>{data.resultLabel}</small><output aria-live="polite">{result===null?"Unavailable (check inputs)":format(result)+(data.operation==="percent_change"?"%":"")}</output></div>
    <button type="button" onClick={()=>setValues(data.inputs.map(i=>String(i.initial)))}>Reset inputs</button><RememberWidget state={remembered}/>
  </div>;
}
// Only a trusted current-turn execution receipt or the current run's public
// progress store may populate this component. Model JSON provides no values.
const emptyProgress={finished:false,steps:[],phase:""};
const noProgress={subscribe:()=>()=>{},snapshot:()=>emptyProgress};
const receiptName=v=>typeof v==="string"&&/^[A-Za-z0-9_-]{1,80}$/.test(v);
function ExecutionRecords({store,receipt}){
  const source=store||noProgress;
  const snapshot=React.useSyncExternalStore(source.subscribe,source.snapshot,source.snapshot);
  const names=Array.isArray(receipt?.tool_names)?receipt.tool_names.filter(receiptName).slice(0,40):[];
  const failures=Number.isSafeInteger(receipt?.failed_tool_count)&&receipt.failed_tool_count>=0&&receipt.failed_tool_count<=100?receipt.failed_tool_count:null;
  const failed=Array.isArray(receipt?.failed_tool_names)?receipt.failed_tool_names.filter(receiptName).slice(0,40):[];
  const validReceipt=receipt&&["completed","incomplete"].includes(receipt.status)&&receipt.objective_verified===false&&failures!==null&&Array.isArray(receipt.tool_names);
  const steps=Array.isArray(snapshot.steps)?snapshot.steps.filter(x=>x&&receiptName(x.name)&&["dispatched","returned","failed","unconfirmed"].includes(x.status)).slice(0,40):[];
  return <div className="v4-generated-live">
    <p className="v4-generated-caption">Current response only · backend-reported tool activity. No raw tool arguments, connector data or verified objective claim.</p>
    {store&&<p role="status">{snapshot.finished?"Recorded execution ended":"Receiving execution events"} · {snapshot.phase}</p>}
    {validReceipt?<><div className="v4-generated-metrics"><article><small>Reported successful tool names</small><strong>{names.length}</strong></article><article><small>Reported failed calls</small><strong>{failures}</strong></article></div>
      {names.length>0&&<div className="v4-generated-live-list">{names.map((name,i)=><article key={i}><strong>{name}</strong><small>Reported successful</small></article>)}</div>}
      {failed.length>0&&<p>Reported failed tools: {failed.join(", ")}</p>}
      <p className="v4-generated-caption">Receipt status: {receipt.status}. Objective not independently verified.</p></>:!steps.length&&<p>No execution receipt is available for this response.</p>}
    {steps.length>0&&<details className="v4-generated-details" open={!snapshot.finished}><summary>Recorded lifecycle events</summary><div className="v4-generated-live-list">{steps.map((step,i)=><article key={i}><strong>{executionStepLabel(step)}</strong><small>{executionStepStatus(step)}{Number.isFinite(step.elapsed_ms)?" · "+(step.elapsed_ms/1000).toFixed(1)+" s":""}</small></article>)}</div></details>}
  </div>;
}
function ArtifactPreviewWidget({data,artifacts,origin}){
  const state=useWorkspaceState();
  const [open,setOpen]=React.useState(false),[expanded,setExpanded]=React.useState(false),[editor,setEditor]=React.useState(false);
  const file=Array.isArray(artifacts)?artifacts.find(f=>f&&f.id===data.artifact_id):null;
  if(!file||!supportsArtifactPreview(file))return <p>Preview is not associated with a supported artifact from this response.</p>;
  const active=origin&&state.firstParty&&state.session===origin.session&&state.conversationId===origin.conversationId&&state.selectionVersion===origin.selectionVersion&&!state.archiveSelected;
  return <div><p>{file.filename}</p>{active&&supportsArtifactEditing(file)&&<button type="button" onClick={()=>setEditor(true)}>Open artifact editor</button>}{active&&editor&&<ArtifactEditorWorkspace file={file} onClose={()=>setEditor(false)}/>}<button type="button" aria-expanded={open} onClick={()=>setOpen(v=>!v)}>{open?"Close artifact preview":"Open artifact preview"}</button>{open&&<><button type="button" onClick={()=>setExpanded(true)}>Expand preview</button>{!expanded&&<ReadOnlyArtifactPreview file={file}/>}</>}{expanded&&<ArtifactPreviewWorkspace file={file} onClose={()=>setExpanded(false)}/>}</div>;
}
function AppResultWidget({data,origin,evidence}){
 const state=useWorkspaceState();
 const valid=origin&&state.firstParty&&state.session===origin.session&&state.conversationId===origin.conversationId&&state.selectionVersion===origin.selectionVersion&&!state.archiveSelected;
 const result=valid?validMcpAppResults(evidence?.mcpAppResults).find(r=>r.id===data.result_id):null;
 if(!result)return <p>No matching recorded interactive result is attached to this response.</p>;
 return <McpRecordedResult key={result.id} record={result} session={origin.session} scope={origin.conversationId}/>;
}
function AppearanceEditorWidget({origin,account,onNavigate,preset}){
 const state=useWorkspaceState();
 const [open,setOpen]=React.useState(Boolean(preset));
 const same=s=>Boolean(origin&&s.firstParty&&s.session&&s.session===origin.session&&s.session.accountId&&s.conversationId===origin.conversationId&&s.selectionVersion===origin.selectionVersion&&!s.archiveSelected&&s.session.nativeChatEnabled!==false&&typeof origin.requestId==="string"&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(origin.requestId)&&account);
 if(!same(state))return <p>Open Customize in your signed-in workspace to edit appearance.</p>;
 return <div><p>{preset?"A suggested local preview. Review or adjust it before saving.":"Choose your own settings. Nothing changes until you save."}</p><div className="dz-preference-footer"><button type="button" onClick={()=>{if(same(workspaceState))setOpen(true);}} disabled={open}>Open appearance editor</button><button type="button" onClick={()=>{if(same(workspaceState))onNavigate?.("customize");}}>Open Customize</button></div>{open&&<AppearanceEditor ownerId={origin.session.accountId} account={account} embedded previewPreset={preset}/>}</div>;
}
function BoundDatasetView({dataset,view,origin,path,binding,evidence,schemaData}){
 const data=schemaData||sharedDatasetData(dataset);
 const state=useSharedWorksheet(data,origin,path);
 const {values,setValues,status,canSave,save,canReload,reload}=state;
 const nums=values.map(v=>String(v).trim()!==""&&number(Number(v))?Number(v):null);
 const valid=nums.every(v=>v!==null&&(dataset.kind!=="tasks"||[0,1,2].includes(v)));
 const items=dataset.items.map((item,i)=>({label:item.label,value:nums[i]}));
 const change=(i,v)=>setValues(old=>old.map((x,j)=>i===j?v:x));
 const actions=<DatasetActions state={{...state,canSave:canSave&&(dataset.kind==="text"||valid)}}/>;
 if(view==="import"||view==="exchange")return <RecordedDatasetImport dataset={dataset} binding={binding} origin={origin} evidence={evidence} values={values} setValues={setValues}/>;
 if(view==="editor")return <div>{dataset.items.map((item,i)=><label className="dz-editor-fields" key={i}>{item.label}<textarea maxLength={500} value={values[i]} onChange={e=>change(i,e.target.value)}/></label>)}{actions}</div>;
 if(view==="records")return <dl className="dz-bound-records">{dataset.items.map((item,i)=><React.Fragment key={i}><dt>{item.label}</dt><dd>{values[i]||"—"}</dd></React.Fragment>)}</dl>;
 if(view==="checklist")return <div>{dataset.items.map((item,i)=><label className="dz-bound-check" key={i}><input type="checkbox" checked={values[i]==="1"} onChange={e=>change(i,e.target.checked?"1":"0")}/>{item.label}</label>)}{actions}</div>;
 if(view==="grid")return <div className="dz-reactive-sheet"><table aria-label={dataset.title}><thead><tr><th>Label</th><th>Value</th></tr></thead><tbody>{items.map((item,i)=><tr key={i}><th scope="row">{item.label}</th><td><input type="number" step="any" aria-label={item.label+" value"} value={values[i]} onChange={e=>change(i,e.target.value.slice(0,32))}/></td></tr>)}</tbody></table>{actions}</div>;
 if(view==="board")return <div><div className="dz-task-board">{["To do","In progress","Done"].map((stage,j)=><section key={stage} aria-label={stage}><h4>{stage}</h4>{items.map((item,i)=>({item,i})).filter(({item})=>([0,1,2].includes(item.value)?item.value:0)===j).map(({item,i})=><div key={i}><p>{item.label}</p><select aria-label={item.label+" status"} value={values[i]} onChange={e=>change(i,e.target.value)}>{["To do","In progress","Done"].map((s,k)=><option value={k} key={k}>{s}</option>)}</select></div>)}</section>)}</div>{actions}</div>;
 if(!valid)return <p role="status">Enter valid values in the editor to update this view.</p>;
 if(view==="line")return <Line items={items}/>;
 if(view==="bar")return nums.every(v=>v>=0)?<Bars items={items}/>:<p>Bar view requires non-negative values.</p>;
 if(view==="total")return <output className="dz-app-total" aria-label={dataset.title+" total"}>{format(nums.reduce((a,b)=>a+b,0))}</output>;
 const done=nums.filter(v=>v===(dataset.kind==="toggle"?1:2)).length;
 return <div><progress max={nums.length} value={done}/><p>{done} of {nums.length} completed</p></div>;
}
function RecordedDatasetImport({dataset,binding,origin,evidence,values,setValues}){
 const state=useWorkspaceState();
 const current=()=>origin&&workspaceState.firstParty&&workspaceState.session===origin.session&&workspaceState.conversationId===origin.conversationId&&workspaceState.selectionVersion===origin.selectionVersion&&!workspaceState.archiveSelected;
 const record=current()&&state.session===origin.session?validMcpAppResults(evidence?.mcpAppResults).find(r=>r.id===binding.result_id):null;
 const projected=record?projectRecordedDataset(record,binding,dataset):null;
 if(!record)return <p role="status">Matching recorded app result unavailable.</p>;
 if(binding.view==="exchange"){
  const exchange={title:dataset.title,args:buildDatasetArguments(record,binding.input_argument,dataset,values),
    project:structured=>current()?projectRecordedDataset({...record,result:{structuredContent:structured}},binding,dataset):null,
    apply:next=>{if(!current()||!Array.isArray(next))return false;setValues(next);return true;}};
  return <div><p>Review and exchange data with the compatible recorded app. Sending values invokes only the same reviewed read tool, not an external write.</p><McpRecordedResult key={record.id} record={record} session={origin.session} scope={origin.conversationId} datasetExchange={exchange}/>{projected&&<button type="button" onClick={()=>{if(current())setValues(projected);}}>Use original recorded values</button>}</div>;
 }
 if(!projected)return <p role="status">Matching recorded structured data unavailable. No values imported.</p>;
 return <div><p>Recorded {record.tool_name} result. This is a snapshot, not a live provider query.</p><dl className="dz-bound-records">{dataset.items.map((item,i)=><React.Fragment key={i}><dt>{item.label}</dt><dd>{projected[i]}</dd></React.Fragment>)}</dl><button type="button" onClick={()=>{if(current())setValues(projected);}}>Use recorded values in application</button><small>Review and save using the shared dataset editor. No external app changes.</small></div>;
}

const sharedDatasetData=d=>({version:7,type:"workspace_sheet",title:d.title,items:d.items,...(d.kind!=="numeric"?{value_kind:d.kind}:{})});
const EMPTY_DATASET={id:"",title:"Unused",kind:"numeric",items:[{label:"A",value:0},{label:"B",value:0}]};
function useApplicationColumn(application,id,origin,index){
 const d=application.datasets.find(x=>x.id===id);
 return useSharedWorksheet(sharedDatasetData(d||EMPTY_DATASET),d?origin:undefined,d?index+"."+application.datasets.indexOf(d):"");
}
function DatasetConflictRecovery({state,labels}){
 if(!state.canReconcile&&!state.mergeReview)return null;
 return <div className="dz-sheet-actions"><button type="button" disabled={!state.canReconcile} onClick={()=>void state.reconcile()}>Review and merge saved values</button>
 {state.mergeReview&&<div><p>Choose how to resolve the conflicting fields below. Other independent edits will be combined; saving remains explicit.</p>
 <table aria-label="Conflicting dataset values"><thead><tr><th scope="col">Field</th><th scope="col">Original</th><th scope="col">Your draft</th><th scope="col">Latest saved</th></tr></thead><tbody>{state.mergeReview.conflicts.map(c=><tr key={c.index}><th scope="row">{labels?.[c.index]||"Field "+(c.index+1)}</th><td>{c.baseline}</td><td>{c.local}</td><td>{c.remote}</td></tr>)}</tbody></table>
 <button type="button" onClick={()=>state.resolveMerge("local")}>Keep my conflicting values</button><button type="button" onClick={()=>state.resolveMerge("remote")}>Use saved conflicting values</button></div>}</div>;
}
function DatasetActions({state}){
 return <div className="dz-sheet-actions"><span role="status">{state.status}</span><button type="button" disabled={!state.canUndo} onClick={state.undo}>Undo</button><button type="button" disabled={!state.canRedo} onClick={state.redo}>Redo</button><button type="button" disabled={!state.canSave} onClick={state.save}>Save values</button><button type="button" disabled={!state.canReload} onClick={state.reload}>Reload saved values</button><DatasetConflictRecovery state={state}/></div>;
}
function BatchDatasetActions({states}){
 const pending=states.filter(s=>s.needsSave);
 const canSave=pending.length>0&&pending.every(s=>s.canSave);
 return <div className="dz-sheet-actions"><button type="button" disabled={!canSave} onClick={()=>void saveWorkspaceBatch(states)}>Save all changes</button><span role="status">{pending.length?pending.length+" field"+(pending.length===1?"":"s")+" to save":states.every(s=>s.status.startsWith("Saved"))?"All fields saved":"Review field status below"}</span></div>;
}
function MatrixView({application,component,origin,index}){
 const cols=component.datasets.map(id=>application.datasets.find(d=>d.id===id));
 // Fixed hook order regardless of column count, including optional slots.
 const states=[useApplicationColumn(application,component.datasets[0],origin,index),
   useApplicationColumn(application,component.datasets[1],origin,index),
   useApplicationColumn(application,component.datasets[2],origin,index),
   useApplicationColumn(application,component.datasets[3],origin,index)].slice(0,cols.length);
 const [query,setQuery]=React.useState(""),[sort,setSort]=React.useState(null);
 const matrix=datasetMatrix(cols,states.map(s=>s.values));
 if(!matrix)return <p role="status">Record labels must match across all columns.</p>;
 const display=(d,v)=>d.kind==="tasks"?["To do","In progress","Done"][Number(v)]||v:d.kind==="toggle"?(v==="1"?"Yes":"No"):v;
 const needle=query.trim().toLocaleLowerCase();
 const rows=matrix.filter(r=>!needle||[r.label,...r.cells.map((c,i)=>display(cols[i],c.value))].some(v=>String(v).toLocaleLowerCase().includes(needle)));
 if(sort)rows.sort((a,b)=>{
  const i=sort.column,va=i<0?a.label:a.cells[i].value,vb=i<0?b.label:b.cells[i].value;
  const order=i>=0&&cols[i].kind!=="text"&&va.trim()!==""&&vb.trim()!==""&&Number.isFinite(Number(va))&&Number.isFinite(Number(vb))?Number(va)-Number(vb):String(va).localeCompare(String(vb),undefined,{numeric:true,sensitivity:"base"});
  return sort.dir*order||a.index-b.index;
 });
 const change=(i,j,v)=>states[i].setValues(old=>old.map((x,k)=>k===j?v:x));
 return <div className="dz-semantic-matrix"><label>Search records<input type="search" value={query} maxLength={160} onChange={e=>setQuery(e.target.value)}/></label><p role="status">{rows.length} of {matrix.length} records</p>
 <div className="v4-generated-table-scroll" tabIndex={0} role="region" aria-label="Editable application records"><table><thead><tr>{["Record",...cols.map(d=>d.title)].map((title,j)=><th key={j} scope="col" aria-sort={sort?.column===j-1?(sort.dir===1?"ascending":"descending"):"none"}><button type="button" onClick={()=>setSort(old=>({column:j-1,dir:old?.column===j-1?-old.dir:1}))}>{title}{sort?.column===j-1?(sort.dir===1?" ↑":" ↓"):""}</button></th>)}</tr></thead><tbody>{rows.map(row=><tr key={row.label}><th scope="row">{row.label}</th>{row.cells.map((cell,i)=>{const d=cols[i],name=row.label+" "+d.title;return <td key={d.id}>{d.kind==="toggle"?<input type="checkbox" aria-label={name} checked={cell.value==="1"} onChange={e=>change(i,cell.index,e.target.checked?"1":"0")}/>:d.kind==="tasks"?<select aria-label={name} value={cell.value} onChange={e=>change(i,cell.index,e.target.value)}>{["To do","In progress","Done"].map((v,j)=><option key={j} value={j}>{v}</option>)}</select>:<input type={d.kind==="numeric"?"number":"text"} step={d.kind==="numeric"?"any":undefined} maxLength={d.kind==="text"?500:undefined} aria-label={name} value={cell.value} onChange={e=>change(i,cell.index,e.target.value.slice(0,d.kind==="text"?500:32))}/>}</td>;})}</tr>)}</tbody></table></div>{!rows.length&&<p>No matching records.</p>}
 <BatchDatasetActions states={states}/><details><summary>Save and history by field</summary>{cols.map((d,i)=><section key={d.id} aria-label={d.title+" changes"}><strong>{d.title}</strong><DatasetActions state={states[i]}/></section>)}<small>Save all changes commits changed fields together. Individual field saves remain available.</small></details></div>;
}
function AnalysisView({application,component,origin,index}){
 const [left,right]=component.datasets.map(id=>application.datasets.find(d=>d.id===id));
 const a=useApplicationColumn(application,left.id,origin,index),b=useApplicationColumn(application,right.id,origin,index);
 const rows=datasetMatrix([left,right],[a.values,b.values]);
 const summary=aggregateDatasetComparison(left,right,a.values,b.values,component.operation);
 const items=deriveNumericDataset(left,right,a.values,b.values,component.operation);
 const names={sum:"Combined total",difference:"Net difference",ratio:"Ratio",profit_margin:"Margin"};
 const result=v=>v===null?"Unavailable":component.operation==="profit_margin"?new Intl.NumberFormat(undefined,{maximumFractionDigits:2}).format(v)+"%":format(v);
 return <div className="dz-semantic-analysis">
 <div className="dz-analysis-metrics">{[{label:left.title,value:summary?format(summary.left):"Unavailable"},{label:right.title,value:summary?format(summary.right):"Unavailable"},{label:names[component.operation],value:summary?result(summary.result):"Unavailable"}].map((m,i)=><div key={i}><small>{m.label}</small><output aria-label={m.label+" aggregate"}>{m.value}</output></div>)}</div>
 {summary&&rows?<MultiLine data={{labels:rows.map(r=>r.label),series:[{label:left.title,values:rows.map(r=>Number(r.cells[0].value))},{label:right.title,values:rows.map(r=>Number(r.cells[1].value))}],unit:"Values in source units"}}/>:<p role="status">Enter matching valid numeric values to update the analysis.</p>}
 {rows&&<div className="v4-generated-table-scroll" tabIndex={0} role="region" aria-label="Analysis worksheet"><table><thead><tr><th scope="col">Record</th><th scope="col">{left.title}</th><th scope="col">{right.title}</th><th scope="col">{names[component.operation]}</th></tr></thead><tbody>{rows.map((row,i)=><tr key={row.label}><th scope="row">{row.label}</th>{row.cells.map((cell,j)=><td key={j}><input type="number" step="any" aria-label={row.label+" "+[left,right][j].title} value={cell.value} onChange={e=>[a,b][j].setValues(old=>old.map((v,k)=>k===cell.index?e.target.value.slice(0,32):v))}/></td>)}<td>{items?result(items[i].value):"Unavailable"}</td></tr>)}</tbody></table></div>}
 <BatchDatasetActions states={[a,b]}/><details><summary>Save and history by dataset</summary><strong>{left.title}</strong><DatasetActions state={a}/><strong>{right.title}</strong><DatasetActions state={b}/><small>Save all changes commits changed datasets together; individual saves remain available.</small></details></div>;
}


function SavedObjectView({data,origin}){
 const state=useWorkspaceState();
 const [loaded,setLoaded]=React.useState(null);
 const current=()=>Boolean(origin&&workspaceState.firstParty&&workspaceState.session===origin.session&&workspaceState.conversationId===origin.conversationId&&workspaceState.selectionVersion===origin.selectionVersion&&!workspaceState.archiveSelected);
 React.useEffect(()=>{
  if(!current())return;
  const c=new AbortController();setLoaded(null);
  (async()=>{
   try{
    const r=await requestJson("/dz/v2/personal/conversations/"+origin.conversationId+"/objects/"+data.object_id,{signal:c.signal});
    if(!current()||c.signal.aborted)return;
    const schema=JSON.parse(r.schema_json);
    const kind=schema.value_kind||"numeric",d={id:"d_saved",title:schema.title,kind,items:schema.items};
    if(r.object_id!==data.object_id||typeof r.request_id!=="string"||!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(r.request_id)||typeof r.path!=="string"||!/^(?:[0-9]|[1-5][0-9]|6[0-3])(?:\.[0-7]){0,3}$/.test(r.path)||!exact(schema,["version","type","title","items",...(kind==="numeric"?[]:["value_kind"])])||schema.version!==7||schema.type!=="workspace_sheet"||!label(schema.title)||!["numeric","tasks","text","toggle"].includes(kind)||!bounded(schema.items,2,24)||!schema.items.every(i=>point(i,kind==="numeric"?number:kind==="text"?v=>typeof v==="string"&&v.length<=500:kind==="tasks"?v=>[0,1,2].includes(v):v=>[0,1].includes(v)))||new Set(schema.items.map(i=>i.label)).size!==schema.items.length)throw Error("Invalid object schema");
    const bytes=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(JSON.stringify(schema)));
    const digest=Array.from(new Uint8Array(bytes),x=>x.toString(16).padStart(2,"0")).join("");
    if(!current()||c.signal.aborted)return;
    if(digest!==r.digest)throw Error("Object identity mismatch");
    setLoaded({session:origin.session,cid:origin.conversationId,id:data.object_id,dataset:d,schema,requestId:r.request_id,path:r.path});
   }catch(e){if(current()&&!c.signal.aborted)setLoaded({session:origin.session,cid:origin.conversationId,id:data.object_id,error:true});}
  })();
  return()=>c.abort();
 },[data.object_id,origin?.session,origin?.conversationId,origin?.selectionVersion]);
 if(!current()||state.session!==origin.session)return <p role="status">Saved object unavailable in this view.</p>;
 const entry=loaded?.session===origin.session&&loaded?.cid===origin.conversationId&&loaded?.id===data.object_id?loaded:null;
 if(!entry)return <p role="status">Loading saved application object…</p>;
 if(entry.error)return <p role="alert">Saved object unavailable. No data was copied or changed.</p>;
 const d=entry.dataset;
 return <BoundDatasetView dataset={d} view={d.kind==="numeric"?"grid":d.kind==="tasks"?"board":d.kind==="toggle"?"checklist":"editor"} origin={{...origin,requestId:entry.requestId}} path={entry.path} schemaData={entry.schema}/>;
}

function DerivedDatasetView({application,component,origin,index}){
 const [left,right]=component.datasets.map(id=>application.datasets.find(d=>d.id===id));
 const a=useSharedWorksheet({version:7,type:"workspace_sheet",title:left.title,items:left.items},origin,index+"."+application.datasets.indexOf(left));
 const b=useSharedWorksheet({version:7,type:"workspace_sheet",title:right.title,items:right.items},origin,index+"."+application.datasets.indexOf(right));
 const items=deriveNumericDataset(left,right,a.values,b.values,component.operation);
 if(!items)return <p role="status">Matching valid numeric values are required in both datasets.</p>;
 return <div><p>{left.title} · {component.operation} · {right.title}</p><dl className="dz-bound-records">{items.map(item=><React.Fragment key={item.label}><dt>{item.label}</dt><dd>{component.operation==="profit_margin"?new Intl.NumberFormat(undefined,{maximumFractionDigits:2,minimumFractionDigits:0}).format(item.value)+"%":format(item.value)}</dd></React.Fragment>)}</dl><Line items={items}/></div>;
}
export function ApplicationPane({application,component,origin,index,evidence}){
 const dataset=application.datasets.find(d=>d.id===component.dataset);
 const ci=application.components.indexOf(component),di=application.datasets.indexOf(dataset);
 return <section className="dz-application-pane" aria-label={component.title}><h3>{component.title}</h3>{component.widget?<GenerativeUI data={component.widget} nested={!application.originalWidget} origin={origin} path={application.originalWidget?String(index):index+"."+ci} evidence={evidence}/>:component.view==="matrix"?<MatrixView application={application} component={component} origin={origin} index={index}/>:component.view==="analysis"?<AnalysisView application={application} component={component} origin={origin} index={index}/>:component.view==="compare"?<DerivedDatasetView application={application} component={component} origin={origin} index={index}/>:<BoundDatasetView dataset={dataset} view={component.view} origin={origin} path={index+"."+di} binding={component} evidence={evidence}/>}</section>;
}
function LayoutThumbnail({node,titleFor=id=>DESK_COMPONENTS[id]?.title||id}){
 if(node.type==="panel")return <div className="dz-layout-thumb-leaf">{titleFor(node.id)}</div>;
 if(node.type==="tabs")return <div className="dz-layout-thumb-tabs">{node.children.map((c,i)=><span key={i}>{c.type==="panel"?titleFor(c.id):<LayoutThumbnail node={c} titleFor={titleFor}/>}</span>)}</div>;
 return <div className={"dz-layout-thumb-split dz-layout-thumb-"+node.axis}>{node.children.map((c,i)=><LayoutThumbnail key={i} node={c} titleFor={titleFor}/>)}</div>;
}

export function resolveRecordedComponent(rows,binding){
 const matches=rows.filter(r=>r.role==="assistant"&&r.widgetRequestId===binding.request_id&&!r.pending&&!r.error&&!r.plain&&!r.recoveredResponse);
 if(matches.length!==1)return null;
 const row=matches[0],part=extractGenerativeUI(row.content).parts.find(p=>p.kind==="widget"&&p.index===binding.widget_index);
 const app=part&&resolveWorkspaceApplication(part.data),component=app?.components.find(c=>c.id===binding.component_id);
 return component?{row,app,component,index:binding.widget_index}:null;
}
function resolveExistingLayout(layout){
 const transcript=getTranscriptSnapshot();
 if(!responseBoundLayout(layout)||!transcript.visible||transcript.mesh||transcript.archived)return null;
 const bindings=layoutBindings(layout),resolved=bindings.map(b=>resolveRecordedComponent(transcript.rows,b));
 if(!bindings.length||resolved.some(r=>!r))return null;
 if(layout.application&&resolved[0].app.components.length!==bindings.length)return null;
 return {components:bindings.map((b,i)=>({id:b.id,title:resolved[i].component.title}))};
}
function WorkspaceLayoutWidget({data,origin,onPreview,path}){
  const state=useWorkspaceState();
  const same=s=>Boolean(origin&&s.firstParty&&s.session===origin.session&&s.conversationId===origin.conversationId&&s.selectionVersion===origin.selectionVersion&&!s.archiveSelected&&s.session?.nativeChatEnabled!==false&&typeof origin.requestId==="string"&&/^[0-9a-f-]{36}$/i.test(origin.requestId)&&typeof onPreview==="function");
  const rearrange=data.type==="workspace_layout_rearrange";
  const existing=rearrange&&same(state)?resolveExistingLayout(data.layout):null;
  const layout=applicationTypes.includes(data.type)?bindApplicationLayout(data,Number(path),origin?.requestId):rearrange&&!existing?null:data.layout;
 const titleFor=id=>(existing?.components||data.components)?.find(c=>c.id===id)?.title||DESK_COMPONENTS[id]?.title||id;
 return <div className="dz-layout-option"><div className="dz-layout-thumbnail dz-layout-tree-thumbnail" aria-label="Layout diagram"><LayoutThumbnail node={deskTree(data.layout)} titleFor={titleFor}/></div><p>Preview {data.layout.panels.map(p=>titleFor(p.id)).join(" · ")}. Nothing is saved until you choose a scope.</p><button type="button" disabled={!layout||!same(state)} onClick={()=>{if(layout&&same(workspaceState)&&(!rearrange||resolveExistingLayout(layout)))onPreview(layout);}}>Preview workspace layout</button></div>;
}
const renderers={budget_workspace:(d,onStage,origin,onNavigate,path)=><BudgetWorkspace data={d} origin={origin} path={path}/>,native_mcp_tool:(d,onStage,origin)=><NativeMcpToolWidget account={d.account_id} tool={d.tool_name} origin={origin}/>,chart:(d,onStage,origin,onNavigate,path)=><NativeChart data={d} origin={origin} path={path}/>,scientific_view:(d,onStage,origin,onNavigate,path)=><ScienceView data={d} origin={origin} path={path}/>,workspace_application:(d,onStage,origin,onNavigate,path,evidence)=><WorkspaceLayoutWidget data={d} origin={origin} path={path} onPreview={evidence?.onLayoutPreview}/>,workspace_application_auto:(d,onStage,origin,onNavigate,path,evidence)=><WorkspaceLayoutWidget data={d} origin={origin} path={path} onPreview={evidence?.onLayoutPreview}/>,app_result:(d,onStage,origin,onNavigate,path,evidence)=><AppResultWidget data={d} origin={origin} evidence={evidence}/>,workspace_object:(d,onStage,origin)=><SavedObjectView data={d} origin={origin}/>,workspace_sheet:(d,onStage,origin,onNavigate,path)=><WorkspaceSheet data={d} origin={origin} path={path}/>,workspace_layout_rearrange:(d,onStage,origin,onNavigate,path,evidence)=><WorkspaceLayoutWidget data={d} origin={origin} onPreview={evidence?.onLayoutPreview}/>,workspace_layout_auto:(d,onStage,origin,onNavigate,path,evidence)=><WorkspaceLayoutWidget data={d} origin={origin} onPreview={evidence?.onLayoutPreview}/>,workspace_layout:(d,onStage,origin,onNavigate,path,evidence)=><WorkspaceLayoutWidget data={d} origin={origin} onPreview={evidence?.onLayoutPreview}/>,appearance_editor:(d,onStage,origin,onNavigate,path,evidence)=><AppearanceEditorWidget origin={origin} account={evidence?.appearance} onNavigate={onNavigate} preset={d.preset}/>,tabs:(d,onStage,origin,onNavigate,path,evidence)=><WidgetTabs data={d} onStage={onStage} origin={origin} onNavigate={onNavigate} path={path} evidence={evidence}/>,data_grid:(d,onStage,origin,onNavigate,path)=><DataGrid data={d} origin={origin} path={path}/>,multi_line:d=><MultiLine data={d}/>,artifact_preview:(d,onStage,origin,onNavigate,path,evidence)=><ArtifactPreviewWidget data={d} artifacts={evidence?.artifacts} origin={origin}/>,text:d=><p>{d.body}</p>,scatter:d=><Scatter data={d}/>,progress:d=><DataProgress data={d}/>,metrics:d=><Metrics items={d.items}/>,bar:d=><Bars items={d.items}/>,checklist:(d,onStage,origin,onNavigate,path)=><Checklist data={d} origin={origin} path={path}/>,table:d=><DataTable columns={d.columns} rows={d.rows}/>,line:d=><Line items={d.items} unit={d.unit} xLabel={d.xLabel}/>,donut:d=><Donut items={d.items}/>,timeline:d=><Timeline items={d.items}/>,cards:d=><Cards items={d.items}/>,accordion:d=><Accordion items={d.items}/>,form:(d,onStage,origin,onNavigate,path)=><LocalForm data={d} origin={origin} path={path}/>,reply_form:(d,onStage,origin,onNavigate,path)=><LocalForm data={d} onStage={onStage} origin={origin} path={path}/>,reply_choices:(d,onStage,origin,onNavigate,path)=><ReplyChoices data={d} onStage={onStage} origin={origin} path={path}/>,reply_checklist:(d,onStage,origin,onNavigate,path)=><ReplyChecklist data={d} onStage={onStage} origin={origin} path={path}/>,calculator:(d,onStage,origin,onNavigate,path)=><Calculator data={d} origin={origin} path={path}/>,live_records:(d,onStage,origin,onNavigate)=><LiveRecords source={d.source} origin={origin} onNavigate={onNavigate}/>,action_review:(d,onStage,origin)=><McpActionReview inline origin={origin}/>,execution_records:(d,onStage,origin,onNavigate,path,evidence)=><ExecutionRecords store={evidence?.store} receipt={evidence?.receipt}/>,layout:(d,onStage,origin,onNavigate,path,evidence)=><div className={"v4-generated-layout v4-generated-cols-"+d.columns}>{d.children.map((child,i)=><GenerativeUI key={i} data={child} nested onStage={onStage} origin={origin} onNavigate={onNavigate} path={path+"."+i} evidence={evidence}/>)}</div>};
export function GenerativeUI({data,nested=false,onStage,origin,onNavigate,path="0",evidence}){
  const state=useWorkspaceState();
  if(!validGenerativeUI(data,nested))return null;
  const promote=!nested&&canDockWidget(data)&&typeof evidence?.onLayoutPreview==="function"&&origin&&state.firstParty&&state.session===origin.session&&state.conversationId===origin.conversationId&&state.selectionVersion===origin.selectionVersion&&!state.archiveSelected?bindApplicationLayout(data,Number(path),origin.requestId):null;
  return <section className={"v4-generated-ui"+(nested?" v4-generated-nested":"")} aria-label={data.title}>
    <h3>{data.title}</h3>{!nested&&<p className="v4-generated-caption">{["workspace_layout","workspace_layout_auto","workspace_layout_rearrange",...applicationTypes].includes(data.type)?"Workspace layout proposal · reversible preview":data.type==="appearance_editor"?"Native account editor · explicit save required":data.type==="budget_workspace"?"Native editable budget · explicit conversation save only":data.type==="workspace_object"?"Existing saved application object · shared values":data.type==="native_mcp_tool"?"Connected tool candidate · explicit live schema and review required":data.type==="live_records"?"Source-backed panel · user-initiated read":data.type==="action_review"?"Backend-owned approval records · explicit review required":data.type==="execution_records"?"Backend-reported current-response receipt":"Assistant-generated presentation · generated values are not independently verified."}</p>}
    {renderers[data.type](data,onStage,origin,onNavigate,path,evidence)}
    {promote&&<button type="button" className="dz-widget-open-workspace" onClick={()=>{const s=workspaceState;if(s.firstParty&&s.session===origin.session&&s.conversationId===origin.conversationId&&s.selectionVersion===origin.selectionVersion&&!s.archiveSelected)evidence.onLayoutPreview(promote);}}>Open in workspace</button>}
  </section>;
}
