import React,{useEffect,useState} from "react";
import {defaultUiPreferences,readUiPreferences,saveUiPreferences,normalizeUiPreferences} from "./ui-preferences.js";
import {defaultAppearance,useProductAppearance} from "./ProductAppearance.jsx";
import {UiIcon} from "./UiIcon.jsx";
import {fontCatalog,fontChoice} from "./FontCatalog.js";

function TypographyPicker({font,onChange}){
 const [query,setQuery]=useState("");
 const selected=fontChoice(font);
 const matches=fontCatalog.filter(f=>f.id===font||(`${f.label} ${f.group}`).toLowerCase().includes(query.trim().toLowerCase()));
 const groups=[...new Set(matches.map(f=>f.group))];
 return <div className="dz-font-picker"><label>Find a font<input type="search" value={query} placeholder="Search fonts or categories" onChange={e=>setQuery(e.target.value)}/></label><label>Typography<select value={font} onChange={e=>onChange(e.target.value)}>{groups.map(group=><optgroup key={group} label={group}>{matches.filter(f=>f.group===group).map(f=><option key={f.id} value={f.id}>{f.label}</option>)}</optgroup>)}</select></label><div className="dz-font-sample" aria-label="Typography preview" style={{fontFamily:selected.stack}}><strong>{selected.label}</strong><p>The quick brown fox jumps over the lazy dog.</p><p>0123456789 · Aa Bb Cc</p>{font==="google_notosansdevanagari"&&<p lang="ne">नमस्ते, यो अक्षरको नमुना हो।</p>}</div><small>{matches.length} matching choices · preview only until saved.</small>{selected.license&&<details><summary>Font license (SIL OFL)</summary><pre className="dz-font-license">{selected.license}</pre></details>}</div>;
}


export function AppearanceSettings({ownerId}){
 const account=useProductAppearance(ownerId||null);
 return <AppearanceEditor ownerId={ownerId} account={account}/>;
}
function AppearancePreview({draft,preset}){
 const developer=preset==="developer"||preset==="developer_light";
 const dark=draft.theme==="dark"||(draft.theme==="system"&&typeof matchMedia==="function"&&matchMedia("(prefers-color-scheme: dark)").matches);
 const style={fontFamily:fontChoice(draft.font).stack,fontSize:(14*draft.fontScale/100)+"px","--sample-accent":draft.accent||"#f47731","--sample-ambient":draft.ambient||"#ffaf72","--sample-radius":draft.cornerRadius+"px","--sample-gap":draft.density==="compact"?"6px":draft.density==="spacious"?"18px":"12px","--sample-glow":draft.glow/150,"--sample-blur":draft.glassBlur+"px","--sample-sidebar":Math.round(draft.sidebarWidth/2.5)+"px","--sample-width":Math.round(draft.messageWidth/1.65)+"px"};
 return <div className="dz-appearance-sample" data-preview-theme={dark?"dark":"light"} data-preview-nav={draft.navPosition} style={style} aria-label="Appearance preview"><div className="fe15-preview-header"><strong>{developer?"Developer workbench preview":"Workspace preview"}</strong><small>Illustration · not saved</small></div><div className="dz-sample-workspace"><aside>{[["chat","Chat"],["tasks","Tasks"],["folder","Files"],["tools","Apps"]].map(([icon,name])=><span key={name}><UiIcon name={icon} size={17}/>{draft.navLabels&&<span>{name}</span>}</span>)}</aside><div className="dz-sample-thread"><small>{({auto:"Adaptive workspace",chat:"Chat",research:"Research",documents:"Documents and files",development:"Development",apps:"Connected apps"})[draft.workspacePreset]||"Workspace"}</small><div className="dz-sample-user">{developer?"Review my project setup.":"Help me plan my day."}</div><div>{developer?"Here is a sample engineering checklist.":"Here is a simple plan for your day."}</div><div className="fe15-preview-result"><UiIcon name={developer?"tools":"tasks"}/><div><strong>{developer?"Workspace checks":"Daily plan"}</strong><small>{developer?"Files · tests · next steps":"Priorities · schedule · follow-ups"}</small></div></div><div className="dz-sample-compose">Message DragonZpyder <span>↑</span></div></div></div></div>;
}
function draftPreset(current,preset){
 if(preset==="readable")return {...current,font:"google_inter",fontScale:Math.max(current.fontScale,115),density:"spacious",glow:Math.min(current.glow,50)};
 if(preset==="calm"){
  const dark=current.theme==="dark"||(current.theme==="system"&&typeof matchMedia==="function"&&matchMedia("(prefers-color-scheme: dark)").matches);
  return {...current,font:"google_inter",accent:dark?"#59d8c6":"#08766b",ambient:dark?"#27766e":"#a2d4cf",glow:35,density:"comfortable"};
 }
 if(preset==="developer"||preset==="developer_light"){
  const dark=preset==="developer";
  return {...current,theme:dark?"dark":"light",accent:dark?"#59d8c6":"#08766b",ambient:dark?"#173e45":"#add9d2",glow:22,font:"google_jetbrainsmono",fontScale:Math.max(current.fontScale,115),density:"compact",cornerRadius:12,glassBlur:0};
 }
 if(preset==="dark"||preset==="light")return {...current,theme:preset};
 return current;
}
export function AppearanceEditor({ownerId,account,embedded=false,previewPreset}){
 const [device,setDevice]=useState(defaultUiPreferences),[message,setMessage]=useState("");
 const [draft,setDraft]=useState(defaultAppearance),[editingBase,setEditingBase]=useState(null);
 useEffect(()=>setDevice(readUiPreferences()),[]);
 useEffect(()=>{setEditingBase(null);setDraft(defaultAppearance);setMessage("");},[ownerId]);
 useEffect(()=>{if(account.receipt&&(editingBase===null||(editingBase.revision!==account.receipt.revision&&JSON.stringify(draft)===JSON.stringify(editingBase.preferences)))){setDraft(embedded&&editingBase===null?draftPreset(account.receipt.preferences,previewPreset):account.receipt.preferences);setEditingBase(account.receipt);}},[account.receipt,editingBase,draft,embedded,previewPreset]);
 function changeDevice(next){const valid=normalizeUiPreferences(next);setDevice(valid);setMessage(saveUiPreferences(valid)?"Appearance saved on this device.":"Appearance applied; browser storage is unavailable.");account.reapply();}
 const select=(label,key,choices)=><label>{label}<select value={draft[key]} onChange={e=>setDraft(p=>({...p,[key]:e.target.value}))}>{choices.map(([v,t])=><option key={v} value={v}>{t}</option>)}</select></label>;
 const slider=(label,key,min,max)=><label>{label} · {draft[key]}<input type="range" min={min} max={max} value={draft[key]} onChange={e=>setDraft(p=>({...p,[key]:Number(e.target.value)}))}/></label>;
 const color=(label,key,defaultColor)=><label>{label}<input type="color" value={draft[key]||defaultColor} onChange={e=>setDraft(p=>({...p,[key]:e.target.value}))}/><button type="button" onClick={()=>setDraft(p=>({...p,[key]:null}))}>Default</button></label>;
 const changed=editingBase&&JSON.stringify(draft)!==JSON.stringify(editingBase.preferences);
 const stale=editingBase&&account.receipt&&editingBase.revision!==account.receipt.revision;
 const reload=()=>{if(account.receipt){setDraft(account.receipt.preferences);setEditingBase(account.receipt);}};
 return <section className="dz-account-group dz-appearance-settings" id={embedded?undefined:"dz-appearance"}>
 <div className="dz-account-group-heading"><div><h3>Appearance</h3><p className="muted small">{ownerId?"Saved to your DragonZpyder account.":"Saved on this device."}</p></div><span className="dz-account-symbol"><UiIcon name="sun"/></span></div>
 {ownerId?<>{!account.receipt?<p role="status">{account.error||"Loading appearance…"}</p>:<>
 <fieldset disabled={account.pending} className="v4-appearance-fields"><div className="fe15-appearance-layout"><AppearancePreview draft={draft} preset={embedded?previewPreset:undefined}/><div className="fe15-appearance-controls"><h4>Look and feel</h4><div className="dz-preference-grid">
 {select("Theme","theme",[["light","Light"],["dark","Dark"],["system","System"]])}
 {color("Accent","accent","#f47731")}{color("Background glow","ambient","#ffaf72")}
 {slider("Glow intensity","glow",0,150)}
 <TypographyPicker font={draft.font} onChange={font=>setDraft(p=>({...p,font}))}/>
 {slider("Font size","fontScale",85,125)}
 </div><h4>Workspace and navigation</h4><div className="dz-preference-grid">{select("Navigation","navPosition",[["auto","Automatic"],["left","Left"],["top","Top"],["bottom","Bottom"]])}
 {select("Default workspace","workspacePreset",[["auto","Adapt to task"],["chat","Chat only"],["research","Research"],["documents","Documents and files"],["development","Files and execution"],["apps","Connected apps"]])}
 <small>Account default on Web. Explicit chat and project layouts take precedence. App availability is checked when opening the view.</small>
 {select("Navigation language","locale",[["en","English"],["es","Español"],["ar","العربية"],["ne","नेपाली"],["hi","हिन्दी"],["ru","Русский"]])}<small>Navigation, welcome, and common chat controls are translated. Some advanced controls and messages may remain in English.</small><label className="dz-preference-checkbox"><input type="checkbox" checked={draft.adaptiveSuggestions} onChange={e=>setDraft(p=>({...p,adaptiveSuggestions:e.target.checked}))}/> Suggest task-specific layouts automatically (preview only)</label><label className="dz-preference-checkbox"><input type="checkbox" checked={draft.adaptiveLearning} onChange={e=>setDraft(p=>({...p,adaptiveLearning:e.target.checked}))}/> Learn from my explicit layout choices</label><small>Only accepted or dismissed layout categories are stored. Repeated dismissals reduce future suggestions. Turning this off deletes learned counts.</small><label className="dz-preference-checkbox"><input type="checkbox" checked={draft.adaptiveTaskDiscovery} onChange={e=>setDraft(p=>({...p,adaptiveTaskDiscovery:e.target.checked}))}/> Suggest workspaces from structured results and recorded files</label><small>Optional discovery uses the current task output only. No prompt history is stored in your layout preferences.</small>{account.receipt?.preferences?.adaptiveLearning&&<><small>{Object.entries(account.receipt.feedback||{}).map(([k,v])=>k+": "+v.accepted+" accepted, "+v.dismissed+" dismissed").join(" · ")||"No feedback recorded yet."}</small><button type="button" onClick={()=>void account.feedback(null,null)}>Clear learned layout choices</button></>}
 {select("Density","density",[["comfortable","Comfortable"],["compact","Compact"],["spacious","Spacious"]])}
 {slider("Sidebar width","sidebarWidth",210,340)}{slider("Corners","cornerRadius",12,32)}{slider("Glass blur","glassBlur",0,32)}{slider("Message width","messageWidth",600,1100)}
 <label className="dz-preference-checkbox"><input type="checkbox" checked={draft.navLabels} onChange={e=>setDraft(p=>({...p,navLabels:e.target.checked}))}/> Show navigation labels</label>
 </div></div></div><div className="dz-preference-footer"><button type="button" disabled={!changed||stale} onClick={()=>{const patch=Object.fromEntries(Object.entries(draft).filter(([k,v])=>v!==editingBase.preferences[k]));void account.update(patch,editingBase.revision).then(ok=>{if(ok){setEditingBase(null);setMessage("Appearance saved to your account.");}});}}>Save appearance</button><button type="button" onClick={()=>setDraft({...defaultAppearance,taskWorkspaceProfiles:draft.taskWorkspaceProfiles})}>Restore Luminous</button><button type="button" disabled={!changed&&!stale} onClick={()=>{reload();setMessage("Unsaved edits discarded.");}}>Cancel edits</button></div></fieldset>
 {stale&&<p role="status">Appearance changed on another screen. <button type="button" onClick={reload}>Load latest preferences</button></p>}{account.error&&<p role="alert">{account.error}</p>}<p role="status">{message}</p></>}</>:<div className="dz-preference-grid">
 <label>Theme<select value={device.theme} onChange={e=>changeDevice({...device,theme:e.target.value})}><option value="light">Light</option><option value="dark">Dark</option></select></label>
 <label>Layout density<select value={device.density} onChange={e=>changeDevice({...device,density:e.target.value})}><option value="comfortable">Comfortable</option><option value="compact">Compact</option></select></label>
 <label>Chat text size<select value={device.textSize} onChange={e=>changeDevice({...device,textSize:e.target.value})}><option value="normal">Normal</option><option value="large">Large</option><option value="extra-large">Extra large</option></select></label>
 <button type="button" onClick={()=>changeDevice(defaultUiPreferences)}>Restore defaults</button><span role="status">{message}</span>
 </div>}
 {!embedded&&<fieldset className="dz-preference-grid"><legend>Accessibility on this device</legend>{ownerId&&<label>Chat text size<select aria-label="Device chat text size" value={device.textSize} onChange={e=>changeDevice({...device,textSize:e.target.value})}><option value="normal">Normal</option><option value="large">Large</option><option value="extra-large">Extra large</option></select></label>}<label className="dz-preference-checkbox"><input type="checkbox" checked={device.reducedMotion} onChange={e=>changeDevice({...device,reducedMotion:e.target.checked})}/> Reduce motion on this device</label><label className="dz-preference-checkbox"><input type="checkbox" checked={device.highContrast} onChange={e=>changeDevice({...device,highContrast:e.target.checked})}/> High contrast on this device</label></fieldset>}
 </section>;
}
