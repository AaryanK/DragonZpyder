import React,{useEffect,useState} from "react";
import {defaultUiPreferences,readUiPreferences,saveUiPreferences,normalizeUiPreferences} from "./ui-preferences.js";
import {defaultAppearance,useProductAppearance} from "./ProductAppearance.jsx";
import {UiIcon} from "./UiIcon.jsx";

export function AppearanceSettings({ownerId}){
 const account=useProductAppearance(ownerId||null);
 const [device,setDevice]=useState(defaultUiPreferences),[message,setMessage]=useState("");
 const [draft,setDraft]=useState(defaultAppearance);
 useEffect(()=>setDevice(readUiPreferences()),[]);
 useEffect(()=>{if(account.receipt)setDraft(account.receipt.preferences);},[account.receipt]);
 function changeDevice(next){const valid=normalizeUiPreferences(next);setDevice(valid);setMessage(saveUiPreferences(valid)?"Appearance saved on this device.":"Appearance applied; browser storage is unavailable.");}
 const select=(label,key,choices)=><label>{label}<select value={draft[key]} onChange={e=>setDraft(p=>({...p,[key]:e.target.value}))}>{choices.map(([v,t])=><option key={v} value={v}>{t}</option>)}</select></label>;
 const slider=(label,key,min,max)=><label>{label} · {draft[key]}<input type="range" min={min} max={max} value={draft[key]} onChange={e=>setDraft(p=>({...p,[key]:Number(e.target.value)}))}/></label>;
 const color=(label,key,defaultColor)=><label>{label}<input type="color" value={draft[key]||defaultColor} onChange={e=>setDraft(p=>({...p,[key]:e.target.value}))}/><button type="button" onClick={()=>setDraft(p=>({...p,[key]:null}))}>Default</button></label>;
 const changed=account.receipt&&JSON.stringify(draft)!==JSON.stringify(account.receipt.preferences);
 return <section className="dz-account-group dz-appearance-settings" id="dz-appearance">
 <div className="dz-account-group-heading"><div><h3>Appearance</h3><p className="muted small">{ownerId?"Saved to your DragonZpyder account.":"Saved on this device."}</p></div><span className="dz-account-symbol"><UiIcon name="sun"/></span></div>
 {ownerId?<>{!account.receipt?<p role="status">{account.error||"Loading appearance…"}</p>:<>
 <fieldset disabled={account.pending} className="v4-appearance-fields"><div className="dz-preference-grid">
 {select("Theme","theme",[["light","Light"],["dark","Dark"],["system","System"]])}
 {color("Accent","accent","#f47731")}{color("Background glow","ambient","#ffaf72")}
 {slider("Glow intensity","glow",0,150)}
 {select("Typography","font",[["system","System"],["editorial","Editorial"],["humanist","Humanist"],["mono","Monospace"]])}
 {slider("Font size","fontScale",85,125)}
 {select("Navigation","navPosition",[["auto","Automatic"],["left","Left"],["top","Top"],["bottom","Bottom"]])}
 {select("Density","density",[["comfortable","Comfortable"],["compact","Compact"],["spacious","Spacious"]])}
 {slider("Sidebar width","sidebarWidth",210,340)}{slider("Corners","cornerRadius",12,32)}{slider("Glass blur","glassBlur",0,32)}{slider("Message width","messageWidth",600,1100)}
 <label className="dz-preference-checkbox"><input type="checkbox" checked={draft.navLabels} onChange={e=>setDraft(p=>({...p,navLabels:e.target.checked}))}/> Show navigation labels</label>
 </div><div className="dz-preference-footer"><button type="button" disabled={!changed} onClick={()=>{const patch=Object.fromEntries(Object.entries(draft).filter(([k,v])=>v!==account.receipt.preferences[k]));void account.update(patch).then(ok=>{if(ok)setMessage("Appearance saved to your account.");});}}>Save appearance</button><button type="button" onClick={()=>setDraft({...defaultAppearance})}>Restore Luminous</button></div></fieldset>
 {account.error&&<p role="alert">{account.error}</p>}<p role="status">{message}</p></>}</>:<div className="dz-preference-grid">
 <label>Theme<select value={device.theme} onChange={e=>changeDevice({...device,theme:e.target.value})}><option value="light">Light</option><option value="dark">Dark</option></select></label>
 <label>Layout density<select value={device.density} onChange={e=>changeDevice({...device,density:e.target.value})}><option value="comfortable">Comfortable</option><option value="compact">Compact</option></select></label>
 <label>Chat text size<select value={device.textSize} onChange={e=>changeDevice({...device,textSize:e.target.value})}><option value="normal">Normal</option><option value="large">Large</option><option value="extra-large">Extra large</option></select></label>
 <button type="button" onClick={()=>changeDevice(defaultUiPreferences)}>Restore defaults</button><span role="status">{message}</span>
 </div>}
 <label className="dz-preference-checkbox"><input type="checkbox" checked={device.reducedMotion} onChange={e=>changeDevice({...device,reducedMotion:e.target.checked})}/> Reduce motion on this device</label>
 </section>;
}
