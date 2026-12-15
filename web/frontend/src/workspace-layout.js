// Shared bounded presentation contract. Never accepts CSS, URLs or authority.
export const DESK_COMPONENTS=Object.freeze({
 chat:Object.freeze({title:"Chat",source:"conversation",kind:"native"}),
 work:Object.freeze({title:"Work Area",source:"response_table",kind:"genui"}),
 sources:Object.freeze({title:"Sources",source:"recorded_retrieval",kind:"native"}),
 files:Object.freeze({title:"Files",source:"conversation_artifacts",kind:"native"}),
 activity:Object.freeze({title:"Activity",source:"execution_receipts",kind:"native"}),
 apps:Object.freeze({title:"Interactive apps",source:"reviewed_mcp_views",kind:"mcp"})
});
export const DESK_IDS=Object.freeze(Object.keys(DESK_COMPONENTS));
export const DEFAULT_DESK=Object.freeze({panels:Object.freeze([{id:"chat",size:2},{id:"work",size:3},{id:"sources",size:1}].map(Object.freeze))});
export const DESK_PRESETS=Object.freeze({
 research:DEFAULT_DESK,
 documents:Object.freeze({panels:Object.freeze([{id:"chat",size:2},{id:"files",size:3},{id:"work",size:2}].map(Object.freeze))}),
 development:Object.freeze({panels:Object.freeze([{id:"chat",size:2},{id:"files",size:3},{id:"activity",size:2}].map(Object.freeze))}),
 apps:Object.freeze({panels:Object.freeze([{id:"chat",size:2},{id:"apps",size:3},{id:"activity",size:1}].map(Object.freeze))})
});
const exact=(v,keys)=>v!==null&&typeof v==="object"&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
// The tree is a bounded declarative layout, not executable UI code.
// Every registered panel appears once. Tab children may be nested layout groups.
export const componentId=id=>typeof id==="string"&&/^c_[a-z][a-z0-9_]{0,23}$/.test(id);
const applicationRef=v=>exact(v,["request_id","widget_index"])&&typeof v.request_id==="string"&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(v.request_id)&&Number.isInteger(v.widget_index)&&v.widget_index>=0&&v.widget_index<=63;
function treeIds(node,depth=0){
 if(depth>4||!node||typeof node!=="object")throw Error("Invalid layout tree");
 if(exact(node,["type","id"])&&node.type==="panel"&&(DESK_IDS.includes(node.id)||componentId(node.id)))return [node.id];
 if(node.type==="tabs"&&exact(node,["type","children"])&&Array.isArray(node.children)&&node.children.length>=2&&node.children.length<=10)return node.children.flatMap(c=>treeIds(c,depth+1));
 if(node.type==="split"&&exact(node,["type","axis","children"])&&["horizontal","vertical"].includes(node.axis)&&Array.isArray(node.children)&&node.children.length>=2&&node.children.length<=10)return node.children.flatMap(c=>treeIds(c,depth+1));
 throw Error("Invalid layout tree");
}
function validateLayout(v,extra=null){
 if(!v||typeof v!=="object"||!Array.isArray(v.panels))return false;
 const single=Object.hasOwn(v,"application"),multi=Object.hasOwn(v,"bindings"),bound=single||multi;
 if(single&&multi||bound&&extra!==null||single&&!applicationRef(v.application))return false;
 if(multi&&(!Array.isArray(v.bindings)||v.bindings.length<1||v.bindings.length>8||!v.bindings.every(b=>exact(b,["id","request_id","widget_index","component_id"])&&componentId(b.id)&&componentId(b.component_id)&&applicationRef({request_id:b.request_id,widget_index:b.widget_index}))||new Set(v.bindings.map(b=>b.id)).size!==v.bindings.length||new Set(v.bindings.map(b=>JSON.stringify([b.request_id.toLowerCase(),b.widget_index,b.component_id]))).size!==v.bindings.length))return false;
 const allowed=extra!==null?[...DESK_IDS,...extra]:bound?[...DESK_IDS,...v.panels.map(p=>p?.id).filter(componentId)]:DESK_IDS;
 const limit=bound||extra!==null?10:DESK_IDS.length;
 if(v.panels.length<2||v.panels.length>limit||!v.panels.every(p=>(exact(p,["id","size"])||exact(p,["id","size","locked"])&&typeof p.locked==="boolean")&&allowed.includes(p.id)&&Number.isInteger(p.size)&&p.size>=1&&p.size<=4))return false;
 const ids=v.panels.map(p=>p.id),dynamic=ids.filter(componentId);
 if(new Set(ids).size!==ids.length||!ids.includes("chat"))return false;
 if(bound&&(!dynamic.length||dynamic.length>8)||extra!==null&&(dynamic.length!==extra.length||extra.some(id=>!dynamic.includes(id))))return false;
 if(multi&&(dynamic.length!==v.bindings.length||v.bindings.some(b=>!dynamic.includes(b.id))))return false;
 const keys=single?["panels","application"]:multi?["panels","bindings"]:["panels"];
 if(exact(v,keys))return true;
 let flat;
 if(exact(v,[...keys,"columns"])&&Array.isArray(v.columns)&&v.columns.length>=1&&v.columns.length<=limit&&v.columns.every(c=>Array.isArray(c)&&c.length>=1&&c.length<=limit))flat=v.columns.flat();
 else if(exact(v,[...keys,"tree"])){try{flat=treeIds(v.tree);}catch{return false;}}
 else return false;
 return flat.length===ids.length&&new Set(flat).size===ids.length&&flat.every(id=>ids.includes(id));
}
// Normalize presentation-only shorthand before strict validation. Never repair
// unknown keys, duplicates, invalid trees, authority, or persisted receipts.
export function normalizeProposalLayout(layout,ids=null){
 if(!exact(layout,["tree"]))return layout;
 try{
  const panels=treeIds(layout.tree).map(id=>({id,size:2}));
  const next={panels,tree:layout.tree};
  return (ids===null?validDeskLayout(next):validApplicationLayout(next,ids))?next:layout;
 }catch{return layout;}
}
export function validDeskLayout(v){return validateLayout(v);}
export function validApplicationLayout(v,ids){return Array.isArray(ids)&&ids.length>=1&&ids.length<=8&&ids.every(componentId)&&new Set(ids).size===ids.length&&validateLayout(v,ids);}
export const responseBoundLayout=layout=>!!(layout?.application||layout?.bindings);
const keepApplication=(next,layout)=>layout.application?{...next,application:layout.application}:layout.bindings?{...next,bindings:layout.bindings}:next;
export function deskSnapshot(v){
 if(!exact(v,["revision","layout","previous_layout"])||!Number.isSafeInteger(v.revision)||v.revision<0||![v.layout,v.previous_layout].every(l=>l===null||validDeskLayout(l)))throw Error("Invalid project layout receipt.");
 return v;
}
const panel=id=>({type:"panel",id});
const split=(axis,children)=>children.length===1?children[0]:({type:"split",axis,children});
export function deskTree(layout){
 if(layout.tree)return layout.tree;
 return split("horizontal",(layout.columns||layout.panels.map(p=>[p.id])).map(col=>split("vertical",col.map(panel))));
}
function swapTree(node,from,to){
 if(node.type==="panel")return panel(node.id===from?to:node.id===to?from:node.id);
 return {...node,children:node.children.map(c=>swapTree(c,from,to))};
}
export function editDesk(layout,id,operation,delta){
 if(!validDeskLayout(layout)||!layout.panels.some(p=>p.id===id)||![-1,1].includes(delta)||!["move","resize"].includes(operation))return layout;
 const panels=layout.panels.map(p=>({...p})),i=panels.findIndex(p=>p.id===id);
 if(i<0)return layout;
 if(operation==="resize")panels[i].size=Math.max(1,Math.min(4,panels[i].size+delta));
 else if(i+delta>=0&&i+delta<panels.length)[panels[i],panels[i+delta]]=[panels[i+delta],panels[i]];
 if(layout.tree)return keepApplication({panels,tree:operation==="move"&&i+delta>=0&&i+delta<panels.length?swapTree(layout.tree,id,layout.panels[i+delta].id):layout.tree},layout);
 const columns=layout.columns?.map(c=>c.slice());
 if(columns&&operation==="move"&&i+delta>=0&&i+delta<layout.panels.length){const other=layout.panels[i+delta].id;return keepApplication({panels,columns:columns.map(c=>c.map(x=>x===id?other:x===other?id:x))},layout);}
 return keepApplication(columns?{panels,columns}:{panels},layout);
}
export function moveDesk(layout,from,to){
 if(!validDeskLayout(layout)||from===to)return layout;
 const panels=layout.panels.map(p=>({...p})),i=panels.findIndex(p=>p.id===from),j=panels.findIndex(p=>p.id===to);
 if(i<0||j<0)return layout;
 const [moved]=panels.splice(i,1);panels.splice(j,0,moved);
 if(layout.tree)return keepApplication({panels,tree:swapTree(layout.tree,from,to)},layout);
 if(layout.columns){const columns=layout.columns.map(c=>c.filter(x=>x!==from));const dest=columns.find(c=>c.includes(to));dest.splice(dest.indexOf(to),0,from);return keepApplication({panels,columns:columns.filter(c=>c.length)},layout);}
 return keepApplication({panels},layout);
}
function detach(node,id){
 if(node.type==="panel")return node.id===id?null:node;
 const children=node.children.map(c=>detach(c,id)).filter(Boolean);
 return children.length===0?null:children.length===1?children[0]:{...node,children};
}
// Explicit native panel composition uses the same layout and lock contracts.
// No source, identity or provider capability can be created by this operation.
export function changeNativeDeskPanel(layout,id,operation){
 if(!validDeskLayout(layout)||!DESK_IDS.includes(id)||id==="chat"||!["add","remove"].includes(operation))return null;
 const existing=layout.panels.find(p=>p.id===id);
 if(operation==="add"&&(existing||layout.panels.length>=10)||operation==="remove"&&(!existing||existing.locked||layout.panels.length<=2))return null;
 const panels=operation==="add"?[...layout.panels,{id,size:2}]:layout.panels.filter(p=>p.id!==id);
 let next={panels};
 if(layout.columns)next.columns=operation==="add"?[...layout.columns,[id]]:layout.columns.map(c=>c.filter(v=>v!==id)).filter(c=>c.length);
 if(layout.tree){
  const root=layout.tree;
  next.tree=operation==="remove"?detach(root,id):root.type==="split"&&root.axis==="horizontal"?{...root,children:[...root.children,panel(id)]}:split("horizontal",[root,panel(id)]);
 }
 next=keepApplication(next,layout);
 return validDeskLayout(next)&&layoutRespectsLocks(layout,next)?next:null;
}

export function dockDesk(layout,from,to,position){
 if(!validDeskLayout(layout)||from===to||!layout.panels.some(p=>p.id===from)||!layout.panels.some(p=>p.id===to)||!["left","right","above","below","tab"].includes(position))return layout;
 const root=detach(deskTree(layout),from);
 function insert(node){
  if(node.type==="panel"&&node.id===to||node.type==="tabs"&&node.children.some(c=>c.id===to)){
   if(position==="tab")return node.type==="tabs"?{...node,children:[...node.children,panel(from)]}:{type:"tabs",children:[node,panel(from)]};
   const axis=["left","right"].includes(position)?"horizontal":"vertical",before=["left","above"].includes(position);
   return split(axis,before?[panel(from),node]:[node,panel(from)]);
  }
  return node.type==="panel"?node:{...node,children:node.children.map(insert)};
 }
 const next=keepApplication({panels:layout.panels,tree:insert(root)},layout);
 return validDeskLayout(next)?next:layout;
}
export function deskGrid(layout,tabChoices={}){
 const root=deskTree(layout),byId=Object.fromEntries(layout.panels.map(p=>[p.id,p]));
 const rects={},tabGroups=[],visible=new Set(),weights=n=>n.type==="panel"?byId[n.id].size:Math.max(...n.children.map(weights));
 function visit(n,x,y,w,h,path,active=true){
  if(n.type==="panel"){rects[n.id]=[x,y,x+w,y+h];if(active)visible.add(n.id);return;}
  if(n.type==="tabs"){
   const groups=n.children.map(c=>treeIds(c));
   const ids=groups.map(group=>group[0]),selected=ids.includes(tabChoices[path])?tabChoices[path]:ids[0];
   if(active)tabGroups.push({path,ids,selected,members:Object.fromEntries(ids.map((id,i)=>[id,groups[i]]))});
   n.children.forEach((c,i)=>visit(c,x,y,w,h,path+"."+i,active&&ids[i]===selected));return;
  }
  const sizes=n.children.map(weights),total=sizes.reduce((a,b)=>a+b,0);let offset=0;
  n.children.forEach((c,i)=>{const ratio=sizes[i]/total;
   if(n.axis==="horizontal")visit(c,x+w*offset,y,w*ratio,h,path+"."+i,active);
   else visit(c,x,y+h*offset,w,h*ratio,path+"."+i,active);
   offset+=ratio;});
 }
 visit(root,0,0,1,1,"0");
 const round=n=>Math.round(n*1e8)/1e8;
 const bounds=(a,b)=>[...new Set(Object.values(rects).flatMap(r=>[round(r[a]),round(r[b])]))].sort((x,y)=>x-y);
 const xs=bounds(0,2),ys=bounds(1,3);
 const tracks=bs=>bs.slice(1).map((v,i)=>"minmax(0,"+(v-bs[i])*1000+"fr)").join(" ");
 const cells={};
 for(const [id,r] of Object.entries(rects)){
  const x1=xs.indexOf(round(r[0])),x2=xs.indexOf(round(r[2])),y1=ys.indexOf(round(r[1])),y2=ys.indexOf(round(r[3]));
  cells[id]={gridColumn:(x1+1)+" / span "+(x2-x1),gridRow:(y1+2)+" / span "+(y2-y1)};
 }
 return {columns:tracks(xs),rows:"auto "+tracks(ys),cells,visible,tabGroups};
}
// A view-only projection: keep the authoritative layout and tab choices intact.
export function focusDeskGrid(layout,tabChoices,focusId){
 const grid=deskGrid(layout,tabChoices);
 if(!focusId||!layout.panels.some(p=>p.id===focusId))return grid;
 return {...grid,columns:"minmax(0,1fr)",rows:"auto minmax(0,1fr)",
   cells:{...grid.cells,[focusId]:{gridColumn:"1 / span 1",gridRow:"2 / span 1"}},
   visible:new Set([focusId]),tabGroups:[]};
}
export async function verifyRecordedLinks(list,sourceHashes){
 if(!sourceHashes||typeof sourceHashes!=="object"||!globalThis.crypto?.subtle)return [];
 const links=await Promise.all(list.slice(0,20).map(async link=>{
   for(const value of new Set([link.raw,link.url])){
     const bytes=new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(value)));
     const digest=Array.from(bytes,b=>b.toString(16).padStart(2,"0")).join("");
     const kind=sourceHashes[digest];
     if(kind==="direct_read"||kind==="search_result")return {...link,evidence:kind};
   }
   return null;
 }));
 return links.filter(Boolean);
}

// Project an exact recorded structured result onto an existing dataset. Only own
// properties, bounded scalar values and a complete unique label match are accepted.
export const bindingKey=k=>typeof k==="string"&&/^[A-Za-z0-9_. -]{1,80}$/.test(k)&&!["__proto__","constructor","prototype"].includes(k);
export function projectRecordedDataset(record,binding,dataset){
 if(!record||record.id!==binding.result_id||!Array.isArray(binding.path)||binding.path.length>8||!binding.path.every(bindingKey)||!bindingKey(binding.label_key)||!bindingKey(binding.value_key)||binding.label_key===binding.value_key)return null;
 let rows=record.result?.structuredContent;
 for(const part of binding.path){
  if(!rows||typeof rows!=="object"||Array.isArray(rows)||!Object.hasOwn(rows,part))return null;
  rows=rows[part];
 }
 if(!Array.isArray(rows)||rows.length!==dataset.items.length||rows.length>24)return null;
 const mapped=new Map();
 for(const row of rows){
  if(!row||typeof row!=="object"||Array.isArray(row)||!Object.hasOwn(row,binding.label_key)||!Object.hasOwn(row,binding.value_key))return null;
  const label=row[binding.label_key],value=row[binding.value_key];
  if(typeof label!=="string"||mapped.has(label))return null;
  const valid=dataset.kind==="text"?typeof value==="string"&&value.length<=500&&!/[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(value):dataset.kind==="toggle"?typeof value==="boolean"||[0,1].includes(value):dataset.kind==="tasks"?[0,1,2].includes(value):typeof value==="number"&&Number.isFinite(value)&&Math.abs(value)<=1e12;
  if(!valid)return null;
  mapped.set(label,String(typeof value==="boolean"?Number(value):value));
 }
 if(!dataset.items.every(item=>mapped.has(item.label)))return null;
 return dataset.items.map(item=>mapped.get(item.label));
}

// Cross-dataset derived values are pure; the host never interprets expressions.
export function deriveNumericDataset(left,right,leftValues,rightValues,operation){
 if(!["sum","difference","ratio","profit_margin"].includes(operation)||left?.kind!=="numeric"||right?.kind!=="numeric"||left.items.length!==right.items.length||leftValues.length!==left.items.length||rightValues.length!==right.items.length)return null;
 const parse=v=>typeof v==="string"&&v.trim()!==""&&Number.isFinite(Number(v))&&Math.abs(Number(v))<=1e12?Number(v):null;
 const indices=new Map(right.items.map((item,i)=>[item.label,i]));
 if(indices.size!==right.items.length)return null;
 const result=[];
 for(let i=0;i<left.items.length;i++){
  const label=left.items[i].label;
  if(!indices.has(label))return null;
  const a=parse(leftValues[i]),b=parse(rightValues[indices.get(label)]);
  if(a===null||b===null)return null;
  const value=operation==="sum"?a+b:operation==="difference"?a-b:operation==="profit_margin"?(a===0?null:100*(a-b)/a):b===0?null:a/b;
  if(value===null||!Number.isFinite(value)||Math.abs(value)>1e12)return null;
  result.push({label,value});
 }
 return result;
}



// An outbound MCP read can replace only an existing scalar-array argument.
// Preserve the actual recorded argument shape and never invent provider inputs.
export function buildDatasetArguments(record,argument,dataset,values){
 if(!record||!bindingKey(argument)||!record.arguments||typeof record.arguments!=="object"||Array.isArray(record.arguments)||!Object.hasOwn(record.arguments,argument)||!Array.isArray(values)||values.length!==dataset.items.length)return null;
 const original=record.arguments[argument];
 if(!Array.isArray(original)||original.length!==values.length)return null;
 const result=[];
 for(let i=0;i<values.length;i++){
  const value=values[i],prior=original[i];
  if(typeof value!=="string")return null;
  if(dataset.kind==="text"){
   if(typeof prior!=="string"||value.length>500||/[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(value))return null;
   result.push(value);
  }else{
   if(value.trim()===""||!Number.isFinite(Number(value))||Math.abs(Number(value))>1e12)return null;
   const n=Number(value);
   if(dataset.kind==="toggle"&&![0,1].includes(n)||dataset.kind==="tasks"&&![0,1,2].includes(n))return null;
   if(typeof prior==="number")result.push(n);
   else if(typeof prior==="boolean"&&dataset.kind==="toggle")result.push(n===1);
   else if(typeof prior==="string")result.push(value);
   else return null;
  }
 }
 const args={...record.arguments,[argument]:result};
 try{if(new TextEncoder().encode(JSON.stringify(args)).length>16000)return null;}catch{return null;}
 return args;
}


// A semantic row projection across existing typed columns. Labels identify
// records within this response; sorting/filtering never changes the source index.
export function datasetMatrix(datasets,values){
 if(!Array.isArray(datasets)||datasets.length<2||datasets.length>4||!Array.isArray(values)||values.length!==datasets.length)return null;
 const first=datasets[0]?.items;
 if(!Array.isArray(first)||first.length<2||first.length>24)return null;
 const labels=first.map(x=>x.label);
 if(new Set(labels).size!==labels.length)return null;
 const maps=datasets.map((ds,i)=>{
  if(!Array.isArray(ds.items)||ds.items.length!==labels.length||!Array.isArray(values[i])||values[i].length!==labels.length)return null;
  const map=new Map(ds.items.map((x,j)=>[x.label,j]));
  return map.size===labels.length&&labels.every(x=>map.has(x))?map:null;
 });
 if(maps.some(x=>!x))return null;
 return labels.map((label,i)=>({label,index:i,cells:maps.map((m,j)=>({index:m.get(label),value:values[j][m.get(label)]}))}));
}
export function aggregateDatasetComparison(left,right,leftValues,rightValues,operation){
 const rows=datasetMatrix([left,right],[leftValues,rightValues]);
 if(!rows||left.kind!=="numeric"||right.kind!=="numeric"||!["sum","difference","ratio","profit_margin"].includes(operation))return null;
 const parse=v=>typeof v==="string"&&v.trim()!==""&&Number.isFinite(Number(v))&&Math.abs(Number(v))<=1e12?Number(v):null;
 const pairs=rows.map(row=>row.cells.map(c=>parse(c.value)));
 if(pairs.some(pair=>pair.includes(null)))return null;
 const a=pairs.reduce((n,p)=>n+p[0],0),b=pairs.reduce((n,p)=>n+p[1],0);
 const result=operation==="sum"?a+b:operation==="difference"?a-b:operation==="ratio"?(b===0?null:a/b):(a===0?null:100*(a-b)/a);
 return {left:a,right:b,result:Number.isFinite(result)?result:null};
}

// Local edit history: bounded, deterministic and not persisted as authority.
export function datasetHistoryChange(history,current,next){
 if(JSON.stringify(current)===JSON.stringify(next))return history;
 return {past:[...history.past,current.slice()].slice(-40),future:[]};
}
export function datasetHistoryMove(history,current,direction){
 if(direction==="undo"&&history.past.length)return {values:history.past.at(-1).slice(),history:{past:history.past.slice(0,-1),future:[current.slice(),...history.future].slice(0,40)}};
 if(direction==="redo"&&history.future.length)return {values:history.future[0].slice(),history:{past:[...history.past,current.slice()].slice(-40),future:history.future.slice(1)}};
 return null;
}


// Portable layouts contain presentation only, never data or response bindings.
export function exportDeskConfiguration(layout){
 if(!validDeskLayout(layout)||responseBoundLayout(layout))return null;
 return JSON.stringify({version:1,layout},null,2);
}
export function importDeskConfiguration(raw){
 if(typeof raw!=="string"||raw.length>8192)return null;
 try{
  const parsed=JSON.parse(raw);
  return exact(parsed,["version","layout"])&&parsed.version===1&&validDeskLayout(parsed.layout)&&!responseBoundLayout(parsed.layout)?parsed.layout:null;
 }catch{return null;}
}

export function layoutBindings(layout){
 if(!validDeskLayout(layout))return [];
 return layout.bindings|| (layout.application?layout.panels.filter(p=>componentId(p.id)).map(p=>({id:p.id,...layout.application,component_id:p.id})):[]);
}
// A mixed-source composition retains the recorded source ID and state path.
export function appendRecordedApplication(layout,source){
 if(!validDeskLayout(layout)||!validDeskLayout(source)||!source.application)return null;
 const bindings=layoutBindings(layout).map(b=>({...b})),panels=layout.panels.map(p=>({...p})),ids=new Set(panels.map(p=>p.id)),added=[];
 for(const p of source.panels){
  if(!componentId(p.id))continue;
  const ref={...source.application,component_id:p.id};
  if(bindings.some(b=>b.request_id.toLowerCase()===ref.request_id.toLowerCase()&&b.widget_index===ref.widget_index&&b.component_id===ref.component_id))continue;
  let id=p.id,n=1;while(ids.has(id))id="c_view_"+n++;
  ids.add(id);bindings.push({id,...ref});panels.push({id,size:p.size});added.push(panel(id));
 }
 if(!added.length||bindings.length>8||panels.length>10)return null;
 const old=deskTree(layout);
 const tree=old.type==="split"&&old.axis==="horizontal"?{...old,children:[...old.children,...added]}:split("horizontal",[old,...added]);
 let next={panels,tree,bindings};
 if(!validDeskLayout(next))next={panels,bindings};
 return validDeskLayout(next)?next:null;
}
export function removeRecordedPanel(layout,id){
 if(!validDeskLayout(layout)||!componentId(id)||!layout.panels.some(p=>p.id===id))return null;
 const panels=layout.panels.filter(p=>p.id!==id),bindings=layoutBindings(layout).filter(b=>b.id!==id);
 if(panels.length<2)return null;
 const next={panels,tree:detach(deskTree(layout),id),...(bindings.length?{bindings}:{})};
 return validDeskLayout(next)?next:null;
}

// Compare canonical structure, not JSON property insertion order. PostgreSQL
// JSONB and Pydantic may order keys differently from the browser.
export function sameDeskLayout(a,b){
 if(a===null||b===null)return a===b;
 if(!validDeskLayout(a)||!validDeskLayout(b))return false;
 const canonical=v=>Array.isArray(v)?v.map(canonical):v&&typeof v==="object"?Object.fromEntries(Object.keys(v).sort().map(k=>[k,canonical(v[k])])):v;
 return JSON.stringify(canonical(a))===JSON.stringify(canonical(b));
}
// A direct splitter acts on adjacent leaves in the same split group. Keep
// the total weight constant and the original binding identities unchanged.
export function deskSplitters(layout){
 if(!validDeskLayout(layout))return [];
 const result=[];
 function visit(n,path){
  if(n.type==="panel")return;
  if(n.type==="split")for(let i=0;i<n.children.length-1;i++){
   const a=n.children[i],b=n.children[i+1];
   if(a.type==="panel"&&b.type==="panel")result.push({id:path+"."+i,axis:n.axis,first:a.id,second:b.id});
  }
  n.children.forEach((c,i)=>visit(c,path+"."+i));
 }
 visit(deskTree(layout),"0");return result;
}
export function resizeDeskPair(layout,splitter,delta){
 if(!validDeskLayout(layout)||!Number.isInteger(delta)||Math.abs(delta)>3)return layout;
 const pair=deskSplitters(layout).find(p=>p.id===splitter?.id&&p.first===splitter.first&&p.second===splitter.second&&p.axis===splitter.axis);
 if(!pair)return layout;
 const a=layout.panels.find(p=>p.id===pair.first),b=layout.panels.find(p=>p.id===pair.second);
 const amount=Math.max(1-a.size,b.size-4,Math.min(4-a.size,b.size-1,delta));
 if(!amount)return layout;
 return {...layout,panels:layout.panels.map(p=>p.id===a.id?{...p,size:p.size+amount}:p.id===b.id?{...p,size:p.size-amount}:p)};
}

// Adopt a first read revision for an already edited draft only when no saved
// data exists or the server values exactly equal the user's original baseline.
// Never rebase a draft silently onto a different set of saved values.
// A changed or initial dataset write must advance exactly one revision.
// A receipt with matching values alone does not prove that write committed.
export function confirmedDatasetWrite(receipt,expectedRevision,submittedValues){
 return Number.isSafeInteger(expectedRevision)&&expectedRevision>=0&&expectedRevision<Number.MAX_SAFE_INTEGER&&
  Number.isSafeInteger(receipt?.revision)&&receipt.revision===expectedRevision+1&&
  Array.isArray(submittedValues)&&Array.isArray(receipt.values)&&receipt.values.length===submittedValues.length&&
  submittedValues.every((value,i)=>typeof value==="string"&&receipt.values[i]===value);
}

export function reconcileInitialDraftRevision(baseline,receipt){
 if(!Array.isArray(baseline)||!receipt||!Number.isSafeInteger(receipt.revision)||receipt.revision<0)return null;
 if(receipt.revision===0)return receipt.values===null?0:null;
 return Array.isArray(receipt.values)&&receipt.values.length===baseline.length&&receipt.values.every((v,i)=>typeof v==="string"&&v===baseline[i])?receipt.revision:null;
}


// Three-way, field-level reconciliation. No last-writer-wins behavior:
// identical edits converge; independent fields merge; differing concurrent
// edits require an explicit user choice before another revision-checked save.
export function mergeDatasetDraft(baseline,local,remote){
 if(![baseline,local,remote].every(Array.isArray)||baseline.length!==local.length||local.length!==remote.length||!baseline.length||![...baseline,...local,...remote].every(v=>typeof v==="string"))return null;
 const conflicts=[],values=local.map((value,i)=>{
  if(value===remote[i]||remote[i]===baseline[i])return value;
  if(value===baseline[i])return remote[i];
  conflicts.push({index:i,baseline:baseline[i],local:value,remote:remote[i]});
  return value;
 });
 return {values,conflicts};
}


// A lock protects a panel's explicit order, placement, size and original
// component binding, not the physical pixel size of its responsive container.
function lockedPanelSignature(layout,id){
 if(!layout)return null;
 const index=layout.panels.findIndex(p=>p.id===id);
 if(index<0)return null;
 const p=layout.panels[index];
 function walk(node,route=[]){
  if(node.type==="panel")return node.id===id?route:null;
  for(let i=0;i<node.children.length;i++){
   const found=walk(node.children[i],[...route,[node.type,node.axis??null,i]]);
   if(found!==null)return found;
  }
  return null;
 }
 const placement=layout.tree?walk(layout.tree):layout.columns?layout.columns.flatMap((c,i)=>c.includes(id)?[[i,c.indexOf(id)]]:[])[0]:[index];
 const b=layoutBindings(layout).find(x=>x.id===id);
 return JSON.stringify([index,p.size,p.locked===true,placement,b?[b.id,b.request_id,b.widget_index,b.component_id]:null]);
}
export function layoutRespectsLocks(prior,next,exceptId=null){
 return !prior||prior.panels.every(p=>!p.locked||p.id===exceptId||lockedPanelSignature(prior,p.id)===lockedPanelSignature(next,p.id));
}
export function toggleDeskPanelLock(layout,id){
 if(!validDeskLayout(layout)||!layout.panels.some(p=>p.id===id))return layout;
 return {...layout,panels:layout.panels.map(p=>p.id!==id?p:p.locked?{id:p.id,size:p.size}:{...p,locked:true})};
}
