import React from "react";
import {marked} from "marked";

// Only complete top-level, explicitly labeled code fences are candidates.
// No HTML, scripts, URLs, expressions, tool calls or server mutations are interpreted.
const object=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
const exact=(x,keys)=>object(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const label=(x,max=120)=>typeof x==="string"&&x.trim().length>0&&x.length<=max;
const bounded=(x,min,max)=>Array.isArray(x)&&x.length>=min&&x.length<=max;
export function validGenerativeUI(x){
  if(!object(x)||x.version!==1||!label(x.title)||!bounded(x.items,1,12))return false;
  if(!exact(x,["version","type","title","items"]))return false;
  if(x.type==="metrics")return x.items.length<=6&&x.items.every(i=>exact(i,["label","value"])&&label(i.label)&&label(i.value,80));
  if(x.type==="bar")return x.items.every(i=>exact(i,["label","value"])&&label(i.label)&&typeof i.value==="number"&&Number.isFinite(i.value)&&i.value>=0&&i.value<=1e12);
  if(x.type==="checklist")return x.items.every(i=>exact(i,["label"])&&label(i.label,240));
  return false;
}
export function extractGenerativeUI(input){
  const source=String(input||"");
  if(source.length>16000)return {markdown:source,widgets:[]};
  let tokens;
  try{tokens=marked.lexer(source);}catch{return {markdown:source,widgets:[]};}
  if(!tokens||tokens.map(t=>t.raw||"").join("")!==source)return {markdown:source,widgets:[]};
  const widgets=[];
  const parts=tokens.map(t=>{
    if(t.type!=="code"||t.lang!=="dz-ui"||widgets.length>=3||typeof t.text!=="string"||t.text.length>4096)return t.raw;
    // marked may recognize an unterminated fence as code. Keep it literal.
    if(!/^ {0,3}\x60{3}dz-ui[ \t]*\n/.test(t.raw)||! /\n {0,3}\x60{3}[ \t]*(?:\n|$)/.test(t.raw.slice(-24)))return t.raw;
    try{const data=JSON.parse(t.text);if(!validGenerativeUI(data))return t.raw;widgets.push(data);return "\n\n";}catch{return t.raw;}
  });
  return {markdown:parts.join(""),widgets};
}
function Checklist({items}){
  const [checked,setChecked]=React.useState([]);
  return <><p className="v4-generated-caption">{checked.length} of {items.length} checked · local to this view</p>
    {items.map((item,i)=><label key={i} className="v4-generated-check"><input type="checkbox" checked={checked.includes(i)} onChange={e=>setChecked(old=>e.target.checked?[...old,i]:old.filter(x=>x!==i))}/><span>{item.label}</span></label>)}</>;
}
export function GenerativeUI({data}){
  if(!validGenerativeUI(data))return null;
  const max=data.type==="bar"?Math.max(1,...data.items.map(i=>i.value)):1;
  return <section className="v4-generated-ui" aria-label={data.title}>
    <h3>{data.title}</h3><p className="v4-generated-caption">Assistant-generated presentation · values are not independently verified.</p>
    {data.type==="metrics"?<div className="v4-generated-metrics">{data.items.map((item,i)=><article key={i}><small>{item.label}</small><strong>{item.value}</strong></article>)}</div>:data.type==="bar"?<div className="v4-generated-bars">{data.items.map((item,i)=><div key={i} className="v4-generated-bar"><div><span>{item.label}</span><strong>{String(item.value)}</strong></div><meter min={0} max={max} value={item.value} aria-label={item.label}/></div>)}</div>:<Checklist items={data.items}/>}
  </section>;
}
