import {validDeskLayout,responseBoundLayout,DESK_PRESETS,sameDeskLayout,changeNativeDeskPanel,DESK_IDS} from "./workspace-layout.js";

// Presentation-only task policy. No prompt classification, new execution,
// provider call or persistent learning from conversation content.
export const TASK_CATEGORIES=Object.freeze({
 research:"Research and reading",authoring:"Document and media authoring",
 analysis:"Data analysis",engineering:"Software and engineering",
 business:"Business and no-code operations",learning:"Learning and simulation",
 spatial:"Spatial design and CAD",apps:"Connected applications"
});
const preset=(entries,columns)=>Object.freeze({panels:Object.freeze(entries.map(([id,size])=>Object.freeze({id,size}))),...(columns?{columns}: {})});
export const TASK_LAYOUTS=Object.freeze({
 research:DESK_PRESETS.research,
 authoring:DESK_PRESETS.documents,
 analysis:preset([["chat",2],["work",4],["files",1]]),
 engineering:DESK_PRESETS.development,
 business:preset([["chat",2],["work",4],["activity",1]]),
 learning:preset([["chat",2],["work",4]]),
 spatial:preset([["chat",1],["files",4],["work",2]]),
 apps:DESK_PRESETS.apps
});
const LEGACY_FEEDBACK=Object.freeze({authoring:"documents",engineering:"development"});
export function validTaskProfiles(value){
 return !!value&&typeof value==="object"&&!Array.isArray(value)&&Object.keys(value).length<=8&&Object.entries(value).every(([task,layout])=>Object.hasOwn(TASK_CATEGORIES,task)&&validDeskLayout(layout)&&!responseBoundLayout(layout)&&JSON.stringify(layout).length<=8192);
}
export function sameTaskProfiles(a,b){
 return validTaskProfiles(a)&&validTaskProfiles(b)&&Object.keys(a).length===Object.keys(b).length&&Object.keys(a).every(k=>Object.hasOwn(b,k)&&sameDeskLayout(a[k],b[k]));
}
export function changeTaskProfile(profiles,task,layout){
 if(!validTaskProfiles(profiles)||!Object.hasOwn(TASK_CATEGORIES,task)||layout!==null&&(!validDeskLayout(layout)||responseBoundLayout(layout)))return null;
 const next={...profiles};
 if(layout===null)delete next[task];else next[task]=JSON.parse(JSON.stringify(layout));
 return validTaskProfiles(next)?next:null;
}
const ext=name=>typeof name==="string"?name.split(".").at(-1).toLowerCase():"";
const SPATIAL=new Set(["step","stp","stl","3dxml","3drep","glb","gltf","3mf","obj","ply"]);
const AUTHOR=new Set(["docx","pdf","pptx","md","txt","rtf","odt","odp","mp4","webm","mp3","wav","png","jpg","jpeg","svg","html"]);
const ENGINEERING=new Set(["py","js","ts","jsx","tsx","cpp","c","h","java","rs","go","sql","sh","ipynb","yaml","yml","json"]);
const ANALYSIS=new Set(["xlsx","xls","csv","tsv","ods"]);
function leafWidgets(items,depth=0){
 if(!Array.isArray(items)||depth>3)return [];
 return items.slice(0,64).flatMap(x=>x?.type==="layout"?leafWidgets(x.children,depth+1):x?.type==="tabs"?leafWidgets(x.tabs?.map(t=>t.child),depth+1):x?[x]:[]);
}
export function taskEvidence({widgets=[],artifacts=[],appResults=[],hasSources=false,proposal=null}={}){
 const leaves=leafWidgets(widgets),types=new Set(leaves.map(x=>x.type));
 const files=(Array.isArray(artifacts)?artifacts:[]).slice(0,100).filter(x=>x&&typeof x.id==="string"&&/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(x.id)&&typeof x.filename==="string");
 const extensions=files.map(f=>ext(f.filename));
 let task=null,required=["chat"],reason="";
 const choose=(category,panels,why)=>{
  if(!task){task=category;reason=why;}
  else if(panels.some(id=>!required.includes(id)))reason+="; "+why;
  required=[...new Set([...required,...panels])];
 };
 // These are recorded, validated payload types and artifact metadata, not a
 // user's identity, occupation, inferred demographics or hidden prompt text.
 if(extensions.some(x=>SPATIAL.has(x)))choose("spatial",["files"],"Recorded CAD or mesh file");
 if(types.has("native_mcp_tool"))choose("apps",["work"],"Proposed native connected capability");
 if(Array.isArray(appResults)&&appResults.length)choose("apps",["apps"],"Recorded connected-app view");
 if(types.has("scientific_view"))choose("learning",["work"],"Interactive scientific model");
 if(extensions.some(x=>ANALYSIS.has(x)))choose("analysis",["files"],"Recorded spreadsheet or data file");
 if(extensions.some(x=>ENGINEERING.has(x)))choose("engineering",["files"],"Recorded software or engineering file");
 if(extensions.some(x=>AUTHOR.has(x)))choose("authoring",["files"],"Recorded document or media file");
 if(leaves.some(x=>x.type==="workspace_sheet"&&["text","toggle","tasks"].includes(x.value_kind))||types.has("workspace_object"))choose("business",["work"],"Editable business records or tasks");
 if(["chart","data_grid","workspace_sheet","multi_line","scatter"].some(x=>types.has(x)))choose("analysis",["work"],"Structured data or interactive worksheet");
 if(hasSources&&types.has("table"))choose("research",["sources","work"],"Recorded sources and comparison");
 if(!task&&validDeskLayout(proposal)&&!responseBoundLayout(proposal)){
  const ids=new Set(proposal.panels.map(p=>p.id));
  if(ids.has("apps"))choose("apps",["apps"],"Proposed connected-app workspace");
  else if(ids.has("files")&&ids.has("activity"))choose("engineering",["files","activity"],"Proposed engineering workspace");
  else if(ids.has("files"))choose("authoring",["files"],"Proposed authoring workspace");
  else if(ids.has("sources"))choose("research",["sources"],"Proposed research workspace");
  else if(ids.has("work"))choose("analysis",["work"],"Proposed interactive work area");
 }
 return task?{task,required,reason}:null;
}
export function chooseTaskWorkspace({proposal=null,evidence,profiles={},feedback={}}){
 if(proposal!==null&&!validDeskLayout(proposal))return null;
 // Never reinterpret or replace a recorded application binding.
 if(responseBoundLayout(proposal))return {layout:proposal,task:null,reason:"Recorded application composition",personalized:false,category:null};
 if(!evidence)return proposal?{layout:proposal,task:null,reason:"Suggested workspace",personalized:false,category:null}:null;
 const {task,required,reason}=evidence;
 if(!Object.hasOwn(TASK_CATEGORIES,task)||!Array.isArray(required)||!required.includes("chat")||required.some(id=>!DESK_IDS.includes(id)))return null;
 const profile=validTaskProfiles(profiles)?profiles[task]:null;
 const category=task,history=feedback?.[task]??feedback?.[LEGACY_FEEDBACK[task]];
 const compatible=profile&&required.every(id=>profile.panels.some(p=>p.id===id));
 // Explicit saved preference wins over learned suppression, but may not
 // hide required task content. Connected app panels remain capability-gated.
 if(compatible)return {layout:profile,task,reason,personalized:true,category};
 if(history&&history.dismissed>=3&&history.dismissed>2*history.accepted)return null;
 const covers=layout=>validDeskLayout(layout)&&required.every(id=>layout.panels.some(p=>p.id===id));
 let layout=covers(proposal)?proposal:TASK_LAYOUTS[task];
 if(task==="apps"&&!covers(layout)&&required.includes("work"))layout=preset([["chat",2],["work",4],["apps",2]]);
 // Mixed recorded artifacts/results may require additional native panels.
 // Expand only the preview, using the canonical layout editor. Never rewrite
 // a stored profile, response binding, locked layout, or provider authority.
 for(const id of required){
  if(!layout.panels.some(p=>p.id===id)){
   layout=changeNativeDeskPanel(layout,id,"add");
   if(!layout)return null;
  }
 }
 if(!covers(layout))return null;
 return validDeskLayout(layout)?{layout,task,reason,personalized:false,category}:null;
}


// Typed and on-device spoken commands are limited to presentation actions.
// No command can save, approve, submit, run tools, or change account settings.
const TASK_PHRASES=Object.freeze({research:"research",authoring:"authoring",analysis:"analysis",engineering:"engineering",business:"business",learning:"learning",spatial:"spatial",apps:"apps"});
const PANEL_PHRASES=Object.freeze({chat:"chat",work:"work","work area":"work",sources:"sources",files:"files",activity:"activity",apps:"apps"});
export function workspaceCommand(text){
 if(typeof text!=="string"||text.length>64)return null;
 const value=text.trim().toLowerCase().replace(/[.!?]$/,"").replace(/\s+/g," ");
 if(value==="show all panels"||value==="restore all panels")return {kind:"restore"};
 for(const [prefix,words,kind] of [["focus ",PANEL_PHRASES,"focus"],["preview ",TASK_PHRASES,"preview"]]){
  if(value.startsWith(prefix)){const key=value.slice(prefix.length);if(Object.hasOwn(words,key))return {kind,id:words[key]};}
 }
 return null;
}
