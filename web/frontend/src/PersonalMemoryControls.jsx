import React from "react";
import {requestJson,workspaceState,useWorkspaceState} from "./runtime.jsx";

const route="/dz/v2/personal/memory";
export const validMemorySettings=v=>v&&Number.isSafeInteger(v.revision)&&v.revision>=0&&typeof v.recall_enabled==="boolean"&&typeof v.suggestions_enabled==="boolean"&&typeof v.history_enabled==="boolean";
export const validMemoryItem=v=>v&&typeof v.id==="string"&&/^[a-f0-9-]{36}$/i.test(v.id)&&typeof v.content==="string"&&v.content.length<=2000&&typeof v.recall_in_chat==="boolean"&&/^[a-f0-9]{64}$/.test(v.sha256);
const categories={answer_detail:"Answer detail",explanation_level:"Explanation level",presentation:"Presentation",interaction:"Interaction",execution_tradeoff:"Execution priorities",execution_visibility:"Execution updates"};
const choices={concise:"Concise",detailed:"Detailed",introductory:"Introductory",technical:"Technical",visual:"Visual",text:"Text only",guided:"Guided",direct:"Direct",economy:"Cost efficiency",speed:"Speed",quality:"Quality first",progress:"Visible progress",results:"Final results"};
const allowedChoices={answer_detail:["concise","detailed"],explanation_level:["introductory","technical"],presentation:["visual","text"],interaction:["guided","direct"],execution_tradeoff:["economy","speed","quality"],execution_visibility:["progress","results"]};
const validChoice=(category,value)=>Object.hasOwn(allowedChoices,category)&&allowedChoices[category].includes(value);
const taskScopes={research:"Research",authoring:"Authoring",analysis:"Analysis",engineering:"Engineering",business:"Business",learning:"Learning",spatial:"Spatial",apps:"Connected apps"};
const validScope=scope=>typeof scope==="string"&&Object.hasOwn(taskScopes,scope);
const profileObject=v=>v&&typeof v==="object"&&!Array.isArray(v);
const validTaskPreferences=v=>profileObject(v)&&Object.keys(v).length<=8&&Object.entries(v).every(([scope,profile])=>validScope(scope)&&profileObject(profile));
function PreferenceList({profile}){
 return <dl>{Object.entries(categories).map(([key,label])=>{const item=profile[key];if(!item||typeof item!=="object")return null;
  return <React.Fragment key={key}><dt>{label}</dt><dd>{item.status==="explicit"&&validChoice(key,item.value)?choices[item.value]:item.status==="conflict"?"Conflicting saved preferences — edit or disable the outdated record below.":"Not confirmed"}</dd></React.Fragment>;
 })}</dl>;
}
const live=session=>session&&workspaceState.firstParty&&workspaceState.session===session;
const validProfile=v=>v?.source==="explicit_recall_enabled_memories"&&v.preferences&&typeof v.preferences==="object"&&!Array.isArray(v.preferences);
const validConsolidation=v=>v?.policy==="non_destructive_explicit_equivalence"&&Number.isInteger(v.source_count)&&Number.isInteger(v.distinct_count)&&v.source_count>=v.distinct_count&&v.source_count<=200&&v.distinct_count>=0&&Array.isArray(v.equivalent_groups)&&v.equivalent_groups.length<=100&&v.equivalent_groups.every(g=>typeof g.representative==="string"&&g.representative.length<=2000&&Array.isArray(g.source_ids)&&g.source_ids.length>=2&&g.source_ids.length<=200&&g.source_ids.every(id=>typeof id==="string"&&/^[a-f0-9-]{36}$/i.test(id)));
const revisionMatches=(before,next,values)=>validMemorySettings(next)&&next.recall_enabled===values.recall_enabled&&next.suggestions_enabled===values.suggestions_enabled&&next.history_enabled===values.history_enabled&&next.revision===before.revision+Number(before.recall_enabled!==values.recall_enabled||before.suggestions_enabled!==values.suggestions_enabled||before.history_enabled!==values.history_enabled);

export function PersonalMemoryControls({session,refreshKey=0,onSettings}){
 const [snapshot,setSnapshot]=React.useState(null),[draft,setDraft]=React.useState(null),[profile,setProfile]=React.useState(null),[taskPreferences,setTaskPreferences]=React.useState(null),[consolidation,setConsolidation]=React.useState(null),[busy,setBusy]=React.useState(false),[notice,setNotice]=React.useState(""),[profileUnavailable,setProfileUnavailable]=React.useState(false);
 const active=React.useRef(null),flight=React.useRef(false),profileVersion=React.useRef(0);
 const current=c=>active.current===c&&!c.signal.aborted&&live(session);
 const clearProfile=()=>{setProfile(null);setTaskPreferences(null);setConsolidation(null);};
 async function loadProfile(c){
  if(!c||!current(c))return;
  const version=++profileVersion.current;setProfileUnavailable(false);
  try{
   const data=await requestJson(route+"/profile",{signal:c.signal});
   if(!validProfile(data))throw Error("Profile unavailable");
   if(current(c)&&version===profileVersion.current){setProfile(data.preferences);setTaskPreferences(validTaskPreferences(data.task_preferences)?data.task_preferences:null);setConsolidation(validConsolidation(data.consolidation)?data.consolidation:null);}
  }catch{
   if(current(c)&&version===profileVersion.current){clearProfile();setProfileUnavailable(true);}
  }
 }
 async function load(c){
  if(!c||!current(c)||flight.current)return;
  flight.current=true;setBusy(true);
  try{
   const settings=await requestJson(route+"/settings",{signal:c.signal});
   if(!validMemorySettings(settings))throw Error("Settings unavailable");
   if(current(c)){setSnapshot(settings);setDraft(settings);setNotice("");void loadProfile(c);}
  }catch{if(current(c)){setSnapshot(null);setDraft(null);clearProfile();setNotice("Memory permissions unavailable. Saved records are managed separately.");}}
  finally{if(current(c)){flight.current=false;setBusy(false);}}
 }
 React.useEffect(()=>{
  const c=new AbortController();active.current=c;flight.current=false;setSnapshot(null);setDraft(null);clearProfile();setProfileUnavailable(false);setBusy(false);setNotice("");
  if(live(session))void load(c);
  return()=>{c.abort();if(active.current===c){active.current=null;flight.current=false;++profileVersion.current;}};
 },[session]);
 React.useEffect(()=>{if(refreshKey>0&&active.current)void loadProfile(active.current);},[refreshKey]);
 React.useEffect(()=>{onSettings?.(snapshot);},[snapshot,onSettings]);
 async function save(){
  const c=active.current;if(!c||!current(c)||!snapshot||!draft||flight.current)return;
  const before=snapshot,values={recall_enabled:draft.recall_enabled,suggestions_enabled:draft.suggestions_enabled,history_enabled:draft.history_enabled};
  flight.current=true;setBusy(true);setNotice("");
  try{
   const next=await requestJson(route+"/settings",{method:"PATCH",body:{expected_revision:before.revision,...values},signal:c.signal});
   if(!revisionMatches(before,next,values))throw Error("Unconfirmed settings");
   const verified=await requestJson(route+"/settings",{signal:c.signal});
   if(!revisionMatches(before,verified,values))throw Error("Settings changed");
   if(current(c)){setSnapshot(verified);setDraft(verified);clearProfile();setNotice("Memory settings saved and read back.");void loadProfile(c);}
  }catch{if(current(c)){setSnapshot(null);setDraft(null);clearProfile();setNotice("Settings outcome unconfirmed. Refresh before another update.");}}
  finally{if(current(c)){flight.current=false;setBusy(false);}}
 }
 if(!live(session))return null;
 const dirty=snapshot&&draft&&(snapshot.recall_enabled!==draft.recall_enabled||snapshot.suggestions_enabled!==draft.suggestions_enabled||snapshot.history_enabled!==draft.history_enabled);
 const preferenceCount=profile?Object.keys(categories).filter(k=>profile[k]).length:0;
 return <section className="v4-product-card dz-memory-permissions" aria-label="Personal intelligence settings">
  <h3>Memory permissions</h3>
  <p>Choose what may inform future conversations. Nothing is saved from a chat without your confirmation.</p>
  {snapshot&&draft?<fieldset disabled={busy}><legend>Future conversations</legend>
   <label className="dz-memory-permission-row"><input type="checkbox" checked={draft.recall_enabled} onChange={e=>setDraft(old=>({...old,recall_enabled:e.target.checked}))}/><span><strong>Allow saved memories in future chats</strong><small>Master recall permission. Turning this off pauses saved-memory and past-chat recall, but keeps your records.</small></span></label>
   <label className="dz-memory-permission-row"><input type="checkbox" checked={draft.history_enabled} onChange={e=>setDraft(old=>({...old,history_enabled:e.target.checked}))}/><span><strong>Allow relevant excerpts from earlier conversations</strong><small>Search permitted past conversations for relevant context. Separate from saved records; no transcript is copied into memory.</small>{!draft.recall_enabled&&<small>Paused while master recall is off.</small>}</span></label>
   <label className="dz-memory-permission-row"><input type="checkbox" checked={draft.suggestions_enabled} onChange={e=>setDraft(old=>({...old,suggestions_enabled:e.target.checked}))}/><span><strong>Suggest remembering explicit preferences</strong><small>Offer to remember a preference. You choose whether to save it.</small>{!draft.recall_enabled&&<small>Paused while master recall is off.</small>}</span></label>
   <div className="dz-project-actions"><button type="button" disabled={!dirty||busy} onClick={()=>void save()}>Save memory settings</button>{dirty&&<button type="button" disabled={busy} onClick={()=>setDraft(snapshot)}>Discard changes</button>}</div>
   {dirty&&<small role="status">Changes have not been saved.</small>}
  </fieldset>:<button type="button" disabled={busy} onClick={()=>void load(active.current)}>Refresh memory settings</button>}
  {notice&&<p role="status">{notice}</p>}
  {snapshot?.recall_enabled&&consolidation&&consolidation.equivalent_groups.length>0&&<details aria-label="Consolidated knowledge"><summary>Equivalent saved records ({consolidation.equivalent_groups.length} groups)</summary><p>{consolidation.source_count} recalled records · {consolidation.distinct_count} distinct groups. Original records remain editable.</p>{consolidation.equivalent_groups.map(g=><details key={g.source_ids[0]}><summary>{g.source_ids.length} equivalent records</summary><p style={{overflowWrap:"anywhere"}}>{g.representative}</p></details>)}</details>}
  {profile&&snapshot&&<section aria-label="Confirmed personal preferences"><h4>Confirmed preferences</h4>
   {!snapshot.recall_enabled?<small>Recall is paused; records remain editable.</small>:preferenceCount===0?<small>No recognized saved preferences yet.</small>:<PreferenceList profile={profile}/>}
   {snapshot.recall_enabled&&taskPreferences&&Object.keys(taskPreferences).length>0&&<section aria-label="Task-specific confirmed preferences"><h4>Task-specific preferences</h4>{Object.entries(taskScopes).filter(([scope])=>taskPreferences[scope]).map(([scope,label])=><details key={scope}><summary>{label}</summary><PreferenceList profile={taskPreferences[scope]}/></details>)}</section>}
   <small>Derived from explicit recall-enabled records; not new permissions.</small>
  </section>}
  {profileUnavailable&&<small>Preference summary unavailable. You can still change verified memory permissions.</small>}
 </section>;
}

export function EditMemory({item,session,onSaved}){
 const [editing,setEditing]=React.useState(false),[draft,setDraft]=React.useState(item.content),[recall,setRecall]=React.useState(item.recall_in_chat),[busy,setBusy]=React.useState(false),[notice,setNotice]=React.useState(""),[blocked,setBlocked]=React.useState(false);
 const flight=React.useRef(null),mounted=React.useRef(false);
 React.useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;flight.current?.abort();flight.current=null;};},[]);
 const current=()=>mounted.current&&live(session);
 async function save(){
  if(!current()||flight.current||blocked||!draft.trim()||!validMemoryItem(item))return;
  const c=new AbortController();flight.current=c;setBusy(true);setNotice("");
  try{
   const next=await requestJson(route+"/"+encodeURIComponent(item.id),{method:"PATCH",body:{expected_sha256:item.sha256,content:draft,recall_in_chat:recall,consent:true},signal:c.signal});
   if(!validMemoryItem(next)||next.id!==item.id||next.content!==draft||next.recall_in_chat!==recall)throw Error("Unconfirmed correction");
   const read=await requestJson(route,{signal:c.signal});
   if(!Array.isArray(read.memories)||!read.memories.some(v=>validMemoryItem(v)&&v.id===next.id&&v.sha256===next.sha256&&v.content===draft&&v.recall_in_chat===recall))throw Error("Correction changed");
   if(current()&&!c.signal.aborted){setEditing(false);onSaved(next);}
  }catch{if(current()&&!c.signal.aborted){setBlocked(true);setNotice("Correction not confirmed. Refresh memories before editing again.");}}
  finally{if(flight.current===c){flight.current=null;if(current())setBusy(false);}}
 }
 if(!validMemoryItem(item)||!live(session))return null;
 return <div className="dz-center-stack">{!editing?<button type="button" onClick={()=>{setDraft(item.content);setRecall(item.recall_in_chat);setEditing(true);}}>Edit memory</button>:<fieldset disabled={busy||blocked}><legend>Correct saved memory</legend>
 <label>Memory content<textarea rows={3} maxLength={2000} value={draft} onChange={e=>setDraft(e.target.value)}/></label>
 <label><input type="checkbox" checked={recall} onChange={e=>setRecall(e.target.checked)}/> Allow future recall</label>
 <button type="button" disabled={!draft.trim()||draft===item.content&&recall===item.recall_in_chat} onClick={()=>void save()}>Save correction</button>
 <button type="button" onClick={()=>setEditing(false)}>Cancel correction</button></fieldset>}
 {notice&&<p role="status">{notice}</p>}</div>;
}

// Only short, whole, first-person preference statements can trigger discovery.
// The server is authoritative for actual candidate classification.
export const possiblePreference=value=>typeof value==="string"&&value.length<=240&&/^(?:for (?:research|authoring|analysis|engineering|business|learning|spatial|apps),? )?(?:i (?:prefer|like|want)|my preference is|please remember(?: that)? i prefer)\s+/i.test(value.trim())&&!/[\r\n]/.test(value);
export function MemoryPreferenceSuggestion({content,origin}){
 const state=useWorkspaceState();
 const [candidate,setCandidate]=React.useState(null),[review,setReview]=React.useState(false),[busy,setBusy]=React.useState(false),[done,setDone]=React.useState(false),[notice,setNotice]=React.useState("");
 const active=React.useRef(null),pendingId=React.useRef(null),flight=React.useRef(false);
 const current=c=>active.current===c&&!c.signal.aborted&&live(origin.session)&&workspaceState.conversationId===origin.conversationId&&workspaceState.selectionVersion===origin.selectionVersion&&!workspaceState.archiveSelected;
 React.useEffect(()=>{
  const c=new AbortController();active.current=c;flight.current=false;pendingId.current=null;setCandidate(null);setReview(false);setDone(false);setBusy(false);setNotice("");
  if(possiblePreference(content)&&current(c))void(async()=>{
   try{
    const settings=await requestJson(route+"/settings",{signal:c.signal});
    if(!current(c)||!validMemorySettings(settings)||!settings.recall_enabled||!settings.suggestions_enabled)return;
    const r=await requestJson(route+"/suggest",{method:"POST",body:{content:content.trim()},signal:c.signal});
    if(!current(c)||!r?.candidate||r.candidate.content!==content.trim()||r.candidate.requires_confirmation!==true||r.settings_revision!==settings.revision||r.recall_enabled!==true||!validChoice(r.candidate.category,r.candidate.value)||(r.candidate.scope!==undefined&&!validScope(r.candidate.scope)))return;
    setCandidate({...r.candidate,revision:r.settings_revision});
   }catch{/* Optional suggestion cannot block normal chat. */}
  })();
  return()=>{c.abort();if(active.current===c){active.current=null;flight.current=false;}};
 },[origin.session,origin.conversationId,origin.selectionVersion,content]);
 async function save(){
  const c=active.current;if(!c||!current(c)||!candidate||!review||flight.current||done)return;
  flight.current=true;setBusy(true);setNotice("");
  try{
   pendingId.current ||= crypto.randomUUID();
   const response=await requestJson(route+"/confirm-preference",{method:"POST",body:{id:pendingId.current,expected_revision:candidate.revision,content:candidate.content,recall_in_chat:true,consent:true},signal:c.signal});
   const m=response?.memory;
   if(!validMemoryItem(m)||m.content!==candidate.content||m.recall_in_chat!==true||typeof response.already_saved!=="boolean"||!response.already_saved&&m.id!==pendingId.current)throw Error("Memory save unconfirmed");
   if(current(c)){setDone(true);setNotice(response.already_saved?"Preference was already saved.":"Preference saved for future conversations.");}
  }catch{if(current(c)){setDone(true);setNotice("Preference save unconfirmed. Inspect Personal memory before another save.");}}
  finally{if(current(c)){flight.current=false;setBusy(false);}}
 }
 if(!candidate||state.session!==origin.session||state.conversationId!==origin.conversationId||state.selectionVersion!==origin.selectionVersion||state.archiveSelected)return null;
 return <section className="dz-center-stack" aria-label="Optional memory suggestion">
  {!done&&(!review?<><button type="button" onClick={()=>setReview(true)}>Remember this preference?</button><button type="button" onClick={()=>setDone(true)}>Dismiss</button></>:<><p>Save this explicit preference for future chats?</p><p>{candidate.content}</p><small>{candidate.scope?taskScopes[candidate.scope]+" · ":""}{categories[candidate.category]} · {choices[candidate.value]}. This will not override future requests.</small><button type="button" disabled={busy} onClick={()=>void save()}>Confirm and remember</button><button type="button" disabled={busy} onClick={()=>setDone(true)}>Do not save</button></>)}
  {notice&&<p role="status">{notice}</p>}
 </section>;
}
