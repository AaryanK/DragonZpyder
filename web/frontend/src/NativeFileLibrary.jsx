import React, { useCallback, useEffect, useRef, useState } from "react";
import { UiIcon } from "./UiIcon.jsx";
import DOMPurify from "dompurify";
import { marked } from "marked";
import { BinaryArtifactPreview } from "./BinaryArtifactPreview.jsx";
import { SpatialArtifactPreview,CadArtifactPreview,CadBoxAuthor } from "./SpatialArtifactPreview.jsx";
import {evaluateWorkbook,workbookAddress} from "./workbook-calc.js";
import { useWorkspaceState,workspaceState,requestJson } from "./runtime.jsx";

// Structured authoring uses the same bounded schema as the server renderer.
function SectionEditor({sections,onChange}){
 const patch=(i,next)=>onChange(sections.map((section,j)=>j===i?{...section,...next}:section));
 const reorder=(i,delta)=>{const next=sections.slice();[next[i],next[i+delta]]=[next[i+delta],next[i]];onChange(next);};
 return <section aria-label="Document sections"><h3>Sections and tables</h3>{sections.map((section,i)=><fieldset key={i}><legend>Section {i+1}</legend><label>Heading<input maxLength={160} value={section.heading||""} onChange={e=>patch(i,{heading:e.target.value})}/></label>{(section.paragraphs||[]).map((value,j)=><div key={j}><label>Section paragraph {j+1}<textarea rows={3} maxLength={3000} value={value} onChange={e=>patch(i,{paragraphs:section.paragraphs.map((p,k)=>j===k?e.target.value:p)})}/></label><button type="button" onClick={()=>patch(i,{paragraphs:section.paragraphs.filter((_,k)=>k!==j)})}>Remove section paragraph</button></div>)}<button type="button" disabled={(section.paragraphs||[]).length>=30} onClick={()=>patch(i,{paragraphs:[...(section.paragraphs||[]),""]})}>Add section paragraph</button>
 {section.table?<><div className="dz-editor-grid"><table aria-label={"Section "+(i+1)+" table"}><tbody>{section.table.map((row,j)=><tr key={j}>{row.map((cell,k)=><td key={k}><input aria-label={"Table row "+(j+1)+", column "+(k+1)} maxLength={200} value={cell} onChange={e=>patch(i,{table:section.table.map((r,n)=>n===j?r.map((v,m)=>m===k?e.target.value:v):r)})}/></td>)}</tr>)}</tbody></table></div><button type="button" disabled={section.table.length>=100} onClick={()=>patch(i,{table:[...section.table,Array(section.table[0].length).fill("")]})}>Add table row</button><button type="button" disabled={section.table.length<=2} onClick={()=>patch(i,{table:section.table.slice(0,-1)})}>Remove last row</button><button type="button" disabled={section.table[0].length>=8} onClick={()=>patch(i,{table:section.table.map(row=>[...row,""])})}>Add table column</button><button type="button" disabled={section.table[0].length<=1} onClick={()=>patch(i,{table:section.table.map(row=>row.slice(0,-1))})}>Remove last column</button><button type="button" onClick={()=>onChange(sections.map((x,j)=>{if(j!==i)return x;const {table,...rest}=x;return rest;}))}>Remove table</button></>:<button type="button" onClick={()=>patch(i,{table:[["Column 1","Column 2"],["",""]]})}>Insert table</button>}
 <div className="dz-center-row-actions"><button type="button" disabled={i===0} onClick={()=>reorder(i,-1)}>Move section up</button><button type="button" disabled={i===sections.length-1} onClick={()=>reorder(i,1)}>Move section down</button><button type="button" onClick={()=>onChange(sections.filter((_,j)=>j!==i))}>Remove section</button></div></fieldset>)}<button type="button" disabled={sections.length>=30} onClick={()=>onChange([...sections,{heading:"New section",paragraphs:[]}])}>Add section</button></section>;
}
function SlideChartEditor({chart,onChange,onRemove}){
 const patch=next=>onChange({...chart,...next});
 return <fieldset><legend>Slide chart</legend><label>Chart title<input maxLength={100} value={chart.title||""} onChange={e=>patch({title:e.target.value})}/></label><div className="dz-editor-grid"><table aria-label="Chart data"><thead><tr><th>Category</th>{chart.series.map((series,i)=><th key={i}><input aria-label={"Series "+(i+1)+" name"} maxLength={50} value={series.name} onChange={e=>patch({series:chart.series.map((s,j)=>j===i?{...s,name:e.target.value}:s)})}/></th>)}</tr></thead><tbody>{chart.categories.map((category,i)=><tr key={i}><th><input aria-label={"Category "+(i+1)} maxLength={40} value={category} onChange={e=>patch({categories:chart.categories.map((v,j)=>i===j?e.target.value:v)})}/></th>{chart.series.map((series,j)=><td key={j}><input type="number" step="any" aria-label={"Series "+(j+1)+" category "+(i+1)} value={series.values[i]} onChange={e=>{const v=e.target.valueAsNumber;if(Number.isFinite(v))patch({series:chart.series.map((s,k)=>j===k?{...s,values:s.values.map((x,l)=>l===i?v:x)}:s)});}}/></td>)}</tr>)}</tbody></table></div><button type="button" disabled={chart.categories.length>=12} onClick={()=>patch({categories:[...chart.categories,"Category "+(chart.categories.length+1)],series:chart.series.map(s=>({...s,values:[...s.values,0]}))})}>Add category</button><button type="button" disabled={chart.categories.length<=1} onClick={()=>patch({categories:chart.categories.slice(0,-1),series:chart.series.map(s=>({...s,values:s.values.slice(0,-1)}))})}>Remove last category</button><button type="button" disabled={chart.series.length>=3} onClick={()=>patch({series:[...chart.series,{name:"Series "+(chart.series.length+1),values:chart.categories.map(()=>0)}]})}>Add series</button><button type="button" disabled={chart.series.length<=1} onClick={()=>patch({series:chart.series.slice(0,-1)})}>Remove last series</button><button type="button" onClick={onRemove}>Remove chart</button></fieldset>;
}

// Editable source is retained by the native document renderer, not inferred
// by parsing untrusted uploaded Office or PDF binaries.
function WorkbookEditor({spec,onChange,disabled}){
 const [selected,setSelected]=useState(0);
 const sheets=Array.isArray(spec.sheets)?spec.sheets:[];
 const index=Math.min(selected,sheets.length);
 const active=index===0?spec:sheets[index-1];
 const change=next=>onChange(index===0?next:{...spec,sheets:sheets.map((x,i)=>i===index-1?next:x)});
 const add=()=>{let n=1;const names=new Set(["data",...sheets.map(x=>String(x.name).toLowerCase())]);while(names.has(("Sheet "+n).toLowerCase()))n++;onChange({...spec,sheets:[...sheets,{name:"Sheet "+n,rows:[["Category","Value"],["Item",0]]}]});setSelected(sheets.length+1);};
 return <section aria-label="Workbook editor"><div className="dz-center-row-actions">{["Data",...sheets.map(x=>x.name)].map((name,i)=><button type="button" key={i} aria-pressed={index===i} onClick={()=>setSelected(i)}>{name||"Untitled sheet"}</button>)}<button type="button" disabled={disabled||sheets.length>=7} onClick={add}>Add sheet</button></div>{index>0&&<div><label>Sheet name<input disabled={disabled} maxLength={31} value={active.name} onChange={e=>change({...active,name:e.target.value})}/></label><button type="button" disabled={disabled} onClick={()=>{onChange({...spec,sheets:sheets.filter((_,i)=>i!==index-1)});setSelected(0);}}>Remove sheet</button></div>}<WorkbookSheetEditor key={index} spec={active} onChange={change} disabled={disabled}/></section>;
}
function WorkbookChartsEditor({spec,cols,rows,update}){
 const charts=Array.isArray(spec.charts)?spec.charts:[];
 const edit=(i,patch)=>update({charts:charts.map((chart,j)=>j===i?{...chart,...patch}:chart)});
 return <fieldset><legend>Native spreadsheet charts</legend>{charts.map((chart,i)=><div key={i}><label>Chart title<input maxLength={100} value={chart.title} onChange={e=>edit(i,{title:e.target.value})}/></label><label>Chart type<select value={chart.type} onChange={e=>edit(i,{type:e.target.value})}><option value="bar">Bar</option><option value="line">Line</option></select></label><label>Category column<select value={chart.category_column} onChange={e=>edit(i,{category_column:Number(e.target.value),value_columns:chart.value_columns.filter(c=>c!==Number(e.target.value))})}>{Array.from({length:cols},(_,j)=><option key={j} value={j+1}>{workbookAddress(0,j).slice(0,-1)}</option>)}</select></label><fieldset><legend>Numeric series columns</legend>{Array.from({length:cols},(_,j)=>j+1).filter(c=>c!==chart.category_column).map(c=><label key={c}><input type="checkbox" checked={chart.value_columns.includes(c)} disabled={!chart.value_columns.includes(c)&&chart.value_columns.length>=4} onChange={e=>edit(i,{value_columns:e.target.checked?[...chart.value_columns,c]:chart.value_columns.filter(x=>x!==c)})}/>{workbookAddress(0,c-1).slice(0,-1)}</label>)}</fieldset><label>Last data row<input type="number" min={2} max={Math.max(2,rows.length)} value={chart.end_row} onChange={e=>edit(i,{end_row:Number(e.target.value)})}/></label><button type="button" onClick={()=>update({charts:charts.filter((_,j)=>j!==i)})}>Remove chart</button></div>)}<button type="button" disabled={charts.length>=4||cols<2||rows.length<2} onClick={()=>update({charts:[...charts,{type:"bar",title:"Chart",category_column:1,value_columns:[2],end_row:rows.length}]})}>Add chart</button><p>Charts use the first row for series headers and the selected local worksheet data. They are written as native Excel charts on save.</p></fieldset>;
}
function WorkbookSheetEditor({spec,onChange,disabled}){
 const update=patch=>onChange({...spec,...patch});
 const [page,setPage]=useState(0),[newCell,setNewCell]=useState("");
    const rows=Array.isArray(spec.rows)?spec.rows:[],cols=Math.max(1,...rows.map(r=>r.length));
    const current=Math.min(page,Math.max(0,Math.ceil(rows.length/25)-1));
    const setCell=(i,j,value)=>update({rows:rows.map((row,k)=>{if(k!==i)return row;const next=Array.from({length:Math.max(row.length,j+1)},(_,c)=>row[c]??null);next[j]=value;return next;})});
    const formulas=Object.entries(spec.formulas||{}),calculated=evaluateWorkbook(spec);
    return <fieldset disabled={disabled} className="dz-editor-fields"><p>Cells retain explicit types. The editor recalculates bounded local SUM, AVERAGE, MIN, MAX, COUNT and arithmetic formulas as you edit. Unsupported or circular formulas are marked unavailable. This is not a full Excel calculation engine.</p><div className="dz-editor-grid"><table><thead><tr><th>Row</th>{Array.from({length:cols},(_,j)=><th key={j}>{j<26?String.fromCharCode(65+j):"A"+String.fromCharCode(65+j-26)}</th>)}</tr></thead><tbody>{rows.slice(current*25,current*25+25).map((row,index)=>{const i=current*25+index;return <tr key={i}><th>{i+1}</th>{Array.from({length:cols},(_,j)=><td key={j}>{Object.hasOwn(spec.formulas||{},workbookAddress(i,j))?<output aria-label={"Formula "+workbookAddress(i,j)}>{calculated.errors[workbookAddress(i,j)]?"Unavailable":String(calculated.values[workbookAddress(i,j)])}</output>:<><input aria-label={"Row "+(i+1)+", column "+(j+1)} value={row[j]==null?"":String(row[j])} maxLength={3000} onChange={e=>{const v=e.target.value,old=row[j];setCell(i,j,v===""?null:typeof old==="number"&&Number.isFinite(Number(v))?Number(v):typeof old==="boolean"&&/^(true|false)$/.test(v)?v==="true":v);}}/><select aria-label={"Type row "+(i+1)+", column "+(j+1)} value={row[j]==null?"blank":typeof row[j]} onChange={e=>{const t=e.target.value,v=row[j];setCell(i,j,t==="blank"?null:t==="number"?(Number.isFinite(Number(v))?Number(v):0):t==="boolean"?v===true||v==="true":String(v??""));}}>{["blank","string","number","boolean"].map(t=><option key={t}>{t}</option>)}</select></>}</td>)}</tr>})}</tbody></table></div><div className="dz-center-row-actions"><button type="button" disabled={current===0} onClick={()=>setPage(current-1)}>Previous rows</button><span>Rows {rows.length?current*25+1:0}–{Math.min(rows.length,(current+1)*25)} of {rows.length}</span><button type="button" disabled={(current+1)*25>=rows.length} onClick={()=>setPage(current+1)}>Next rows</button><button type="button" disabled={rows.length>=500} onClick={()=>update({rows:[...rows,Array(cols).fill(null)]})}>Add row</button><button type="button" disabled={cols>=40} onClick={()=>update({rows:rows.length?rows.map(r=>[...Array.from({length:cols},(_,j)=>r[j]??null),null]):[Array(cols+1).fill(null)]})}>Add column</button></div><strong>Explicit formulas</strong>{formulas.map(([address,formula])=><label key={address}>{address}<input aria-label={"Formula expression "+address} value={formula} onChange={e=>update({formulas:{...spec.formulas,[address]:e.target.value}})}/><output aria-label={"Calculated "+address}>{calculated.errors[address]?"Unavailable: "+calculated.errors[address]:String(calculated.values[address])}</output><button type="button" onClick={()=>update({formulas:Object.fromEntries(formulas.filter(([a])=>a!==address))})}>Remove formula</button></label>)}<label>New formula cell<input value={newCell} onChange={e=>setNewCell(e.target.value)} placeholder="A3" maxLength={5}/></label><button type="button" disabled={formulas.length>=100} onClick={()=>{const address=newCell.trim().toUpperCase();if(/^[A-Z]{1,2}[1-9][0-9]{0,2}$/.test(address)&&!Object.hasOwn(spec.formulas||{},address)){update({formulas:{...spec.formulas,[address]:"=SUM(A1:A2)"}});setNewCell("");}}}>Add formula</button><fieldset><legend>Column number formats</legend>{Array.from({length:cols},(_,i)=>{const column=workbookAddress(0,i).slice(0,-1);return <label key={column}>Column {column}<select value={spec.number_formats?.[column]||""} onChange={e=>{const next={...spec.number_formats};if(e.target.value)next[column]=e.target.value;else delete next[column];update({number_formats:next});}}><option value="">General</option>{["currency","percent","number","integer"].map(format=><option key={format} value={format}>{format}</option>)}</select></label>;})}</fieldset><WorkbookChartsEditor spec={spec} cols={cols} rows={rows} update={update}/></fieldset>;

}

const defaultWordRun=()=>({text:"",bold:false,italic:false,underline:false,size:11,color:"#17354A"});
function WordRichEditor({spec,onChange,disabled}){
 const rich=Array.isArray(spec.rich_paragraphs)?spec.rich_paragraphs:[],images=Array.isArray(spec.images)?spec.images:[];
 const [notice,setNotice]=useState(""),[busy,setBusy]=useState(false);
 const latest=useRef({spec,onChange}),active=useRef(true);
 latest.current={spec,onChange};
 useEffect(()=>{active.current=true;return()=>{active.current=false;};},[]);
 const update=patch=>onChange({...spec,...patch});
 const changeParagraph=(i,patch)=>update({rich_paragraphs:rich.map((p,j)=>j===i?{...p,...patch}:p)});
 const changeRun=(i,j,patch)=>changeParagraph(i,{runs:rich[i].runs.map((r,k)=>j===k?{...r,...patch}:r)});
 async function addImage(file){
  if(!file||busy)return;
  if(!["image/png","image/jpeg"].includes(file.type)||file.size<1||file.size>49152){setNotice("Select a PNG or JPEG up to 48 KiB.");return;}
  setBusy(true);setNotice("");
  try{
   const data=new Uint8Array(await file.arrayBuffer());
   const value=btoa(Array.from(data,b=>String.fromCharCode(b)).join(""));
   if(!active.current)return;
   const {spec:now,onChange:commit}=latest.current;
   const prior=Array.isArray(now.images)?now.images:[];
   if(prior.length>=4){setNotice("Maximum four images.");return;}
   const next={...now,images:[...prior,{format:file.type==="image/png"?"PNG":"JPEG",data_base64:value,alt:file.name.slice(0,200),width:4}]};
   if(new TextEncoder().encode(JSON.stringify(next)).length>100000){setNotice("Document source would exceed the 100 KB limit.");return;}
   commit(next);
  }catch{if(active.current)setNotice("Image could not be read.");}
  finally{if(active.current)setBusy(false);}
 }
 return <fieldset disabled={disabled} aria-label="Rich Word content"><legend>Formatted paragraphs and images</legend>{rich.map((paragraph,i)=><fieldset key={i}><legend>Formatted paragraph {i+1}</legend><label>Alignment<select value={paragraph.alignment} onChange={e=>changeParagraph(i,{alignment:e.target.value})}>{["left","center","right","justify"].map(x=><option key={x}>{x}</option>)}</select></label><div style={{textAlign:paragraph.alignment,whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{paragraph.runs.map((r,j)=><span key={j} style={{fontWeight:r.bold?700:400,fontStyle:r.italic?"italic":"normal",textDecoration:r.underline?"underline":"none",fontSize:r.size+"pt",color:r.color}}>{r.text}</span>)}</div>{paragraph.runs.map((r,j)=><fieldset key={j}><legend>Text run {j+1}</legend><label>Text<textarea rows={2} maxLength={3000} value={r.text} onChange={e=>changeRun(i,j,{text:e.target.value})}/></label>{["bold","italic","underline"].map(k=><label key={k}><input type="checkbox" checked={r[k]} onChange={e=>changeRun(i,j,{[k]:e.target.checked})}/>{k}</label>)}<label>Font size<input type="number" min={8} max={48} value={r.size} onChange={e=>{const n=e.target.valueAsNumber;if(Number.isInteger(n)&&n>=8&&n<=48)changeRun(i,j,{size:n});}}/></label><label>Text color<input type="color" value={r.color} onChange={e=>changeRun(i,j,{color:e.target.value})}/></label><button type="button" disabled={paragraph.runs.length<=1} onClick={()=>changeParagraph(i,{runs:paragraph.runs.filter((_,k)=>k!==j)})}>Remove text run</button></fieldset>)}<button type="button" disabled={paragraph.runs.length>=20} onClick={()=>changeParagraph(i,{runs:[...paragraph.runs,defaultWordRun()]})}>Add text run</button><button type="button" onClick={()=>update({rich_paragraphs:rich.filter((_,j)=>j!==i)})}>Remove formatted paragraph</button></fieldset>)}<button type="button" disabled={rich.length>=30} onClick={()=>update({rich_paragraphs:[...rich,{alignment:"left",runs:[defaultWordRun()]}]})}>Add formatted paragraph</button>
 <fieldset><legend>Inline images</legend>{images.map((img,i)=><div key={i}>{["PNG","JPEG"].includes(img.format)&&typeof img.data_base64==="string"&&img.data_base64.length<=65536&&/^[A-Za-z0-9+/]*={0,2}$/.test(img.data_base64)&&<img style={{maxWidth:"100%",maxHeight:220,objectFit:"contain"}} src={"data:image/"+(img.format==="PNG"?"png":"jpeg")+";base64,"+img.data_base64} alt={img.alt}/>}<label>Alternative text<input maxLength={200} value={img.alt} onChange={e=>update({images:images.map((x,j)=>j===i?{...x,alt:e.target.value}:x)})}/></label><label>Width (inches)<input type="number" min={1} max={6} step={0.25} value={img.width} onChange={e=>{const v=e.target.valueAsNumber;if(v>=1&&v<=6)update({images:images.map((x,j)=>j===i?{...x,width:v}:x)});}}/></label><button type="button" onClick={()=>update({images:images.filter((_,j)=>i!==j)})}>Remove image</button></div>)}<label>Insert local image<input type="file" accept="image/png,image/jpeg" disabled={busy||images.length>=4} onChange={e=>{const f=e.target.files?.[0];e.target.value="";void addImage(f);}}/></label><p>PNG/JPEG up to 48 KiB each, at most four and within the document source limit. Images are appended after the formatted paragraphs.</p>{notice&&<p role="status">{notice}</p>}</fieldset></fieldset>;
}

const SLIDE_W=13.3333,SLIDE_H=7.5;
function SlideCanvasEditor({slide,patch}){
 const elements=Array.isArray(slide.elements)?slide.elements:[];
 const [selected,setSelected]=useState(0);
 const canvas=useRef(null),drag=useRef(null);
 const index=Math.min(selected,Math.max(0,elements.length-1)),element=elements[index];
 const edit=(i,next)=>patch({elements:elements.map((x,j)=>j===i?{...x,...next}:x)});
 const round=n=>Math.round(n*100)/100;
 const pos=(x,y,w,h)=>({x:Math.min(Math.max(0,round(x)),Math.floor((SLIDE_W-w)*100)/100),y:Math.min(Math.max(0,round(y)),Math.floor((SLIDE_H-h)*100)/100)});
 const add=type=>{patch({elements:[...elements,{type,text:type==="textbox"?"New text":"",x:1,y:2,w:3,h:1,fill:type==="textbox"?null:"#D9E9ED",color:"#17354A",size:18,bold:false}]});setSelected(elements.length);};
 return <fieldset><legend>Slide composition</legend><label>Layout<select aria-label="Slide layout" value={slide.layout||"standard"} onChange={e=>patch({layout:e.target.value})}><option value="standard">Title and content</option><option value="blank" disabled={Boolean(slide.chart)||(slide.bullets||[]).length>0}>Blank canvas</option></select></label><div ref={canvas} aria-label="Slide composition preview" style={{position:"relative",aspectRatio:"16 / 9",background:"#fff",color:"#17354A",border:"1px solid #aab5bc",overflow:"hidden"}}>{slide.layout!=="blank"&&<><div style={{position:"absolute",left:"5%",top:"7%",right:"5%",fontWeight:700,fontSize:"clamp(10px,2vw,22px)",overflow:"hidden"}}>{slide.title}</div><div style={{position:"absolute",top:"24%",left:"5%",width:slide.chart?"38%":"88%",fontSize:"clamp(8px,1.3vw,15px)",overflow:"hidden"}}>{(slide.bullets||[]).map((b,j)=><div key={j}>• {b}</div>)}</div>{slide.chart&&<div style={{position:"absolute",left:"45%",top:"24%",width:"49%",height:"65%",border:"1px dashed #9aaab5",display:"grid",placeItems:"center",fontSize:10}}>Chart area</div>}</>}{elements.map((el,i)=><button type="button" key={i} aria-label={"Select "+el.type+" "+(i+1)} aria-pressed={index===i} onClick={()=>setSelected(i)} onPointerDown={e=>{if(e.button!==0||!canvas.current)return;const rect=canvas.current.getBoundingClientRect();if(!rect.width||!rect.height)return;drag.current={i,startX:e.clientX,startY:e.clientY,x:el.x,y:el.y,scaleX:SLIDE_W/rect.width,scaleY:SLIDE_H/rect.height};setSelected(i);e.currentTarget.setPointerCapture(e.pointerId);}} onPointerMove={e=>{const d=drag.current;if(d?.i===i&&e.currentTarget.hasPointerCapture(e.pointerId))edit(i,pos(d.x+(e.clientX-d.startX)*d.scaleX,d.y+(e.clientY-d.startY)*d.scaleY,el.w,el.h));}} onPointerUp={()=>{drag.current=null;}} onPointerCancel={()=>{drag.current=null;}} style={{position:"absolute",left:el.x/SLIDE_W*100+"%",top:el.y/SLIDE_H*100+"%",width:el.w/SLIDE_W*100+"%",height:el.h/SLIDE_H*100+"%",border:index===i?"2px solid #1673a6":"1px dashed #9aaab5",borderRadius:el.type==="ellipse"?"50%":0,background:el.fill||"transparent",color:el.color,fontWeight:el.bold?700:400,fontSize:Math.min(20,el.size*.55)+"px",whiteSpace:"pre-wrap",overflow:"hidden",padding:2,touchAction:"none",cursor:"move"}}>{el.text||el.type}</button>)}</div><p>Approximate preview. Drag elements to position them; use numeric controls for exact sizes.</p><div className="dz-center-row-actions">{["textbox","rectangle","ellipse"].map(type=><button type="button" key={type} disabled={elements.length>=20} onClick={()=>add(type)}>Add {type}</button>)}</div>{element&&<fieldset><legend>Selected {element.type} {index+1}</legend><label>Text<textarea rows={2} maxLength={500} value={element.text} onChange={e=>edit(index,{text:e.target.value})}/></label>{["x","y","w","h"].map(k=><label key={k}>{({x:"Left",y:"Top",w:"Width",h:"Height"})[k]} (inches)<input type="number" step={.05} min={(k==="w"||k==="h") ? .25 : 0} max={k==="x"||k==="w"?SLIDE_W:SLIDE_H} value={element[k]} onChange={e=>{const v=e.target.valueAsNumber;if(!Number.isFinite(v))return;const next={...element,[k]:v};const w=Math.max(.25,Math.min(Math.floor(SLIDE_W*100)/100,next.w)),h=Math.max(.25,Math.min(SLIDE_H,next.h));edit(index,{w,h,...pos(next.x,next.y,w,h)});}}/></label>)}<label>Text size<input type="number" min={8} max={60} value={element.size} onChange={e=>{const v=e.target.valueAsNumber;if(Number.isInteger(v)&&v>=8&&v<=60)edit(index,{size:v});}}/></label><label><input type="checkbox" checked={element.bold} onChange={e=>edit(index,{bold:e.target.checked})}/>Bold</label><label>Text color<input type="color" value={element.color} onChange={e=>edit(index,{color:e.target.value})}/></label><label><input type="checkbox" checked={element.fill!==null} onChange={e=>edit(index,{fill:e.target.checked?"#D9E9ED":null})}/>Fill</label>{element.fill&&<label>Fill color<input type="color" value={element.fill} onChange={e=>edit(index,{fill:e.target.value})}/></label>}<button type="button" onClick={()=>patch({elements:elements.filter((_,i)=>i!==index)})}>Remove selected element</button></fieldset>}</fieldset>;
}

function StructuredDocumentEditor({kind,spec,onChange,disabled}){
  const update=patch=>onChange({...spec,...patch});

  const title=<label>Title<input disabled={disabled} value={spec.title||""} maxLength={200} onChange={e=>update({title:e.target.value})}/></label>;
  if(kind==="pdf"||kind==="docx"){
    const paragraphs=Array.isArray(spec.paragraphs)?spec.paragraphs:[];
    return <fieldset disabled={disabled} className="dz-editor-fields">{title}{paragraphs.map((p,i)=><div key={i}><label>Paragraph {i+1}<textarea rows={4} maxLength={3000} value={p} onChange={e=>update({paragraphs:paragraphs.map((x,j)=>j===i?e.target.value:x)})}/></label><button type="button" onClick={()=>update({paragraphs:paragraphs.filter((_,j)=>i!==j)})}>Remove paragraph</button></div>)}<button type="button" disabled={paragraphs.length>=100} onClick={()=>update({paragraphs:[...paragraphs,""]})}>Add paragraph</button><SectionEditor sections={spec.sections||[]} onChange={sections=>update({sections})}/>{kind==="docx"&&<WordRichEditor spec={spec} onChange={onChange} disabled={disabled}/>}</fieldset>;
  }
  if(kind==="pptx"){
    const slides=Array.isArray(spec.slides)?spec.slides:[];
    const patchSlide=(i,patch)=>update({slides:slides.map((slide,j)=>j===i?{...slide,...patch}:slide)});
    return <fieldset disabled={disabled} className="dz-editor-fields">{title}{slides.map((slide,i)=><section className="dz-editor-slide" key={i}><strong>Slide {i+1}</strong><SlideCanvasEditor slide={slide} patch={patch=>patchSlide(i,patch)}/><label>Slide title<input maxLength={100} value={slide.title} onChange={e=>patchSlide(i,{title:e.target.value})}/></label>{(slide.bullets||[]).map((bullet,j)=><label key={j}>Bullet {j+1}<input maxLength={slide.chart?110:180} value={bullet} onChange={e=>patchSlide(i,{bullets:slide.bullets.map((b,k)=>k===j?e.target.value:b)})}/><button type="button" onClick={()=>patchSlide(i,{bullets:slide.bullets.filter((_,k)=>k!==j)})}>Remove bullet</button></label>)}<button type="button" disabled={slide.layout==="blank"||(slide.bullets||[]).length>=(slide.chart?4:6)} onClick={()=>patchSlide(i,{bullets:[...(slide.bullets||[]),""]})}>Add bullet</button><button type="button" disabled={slides.length===1} onClick={()=>update({slides:slides.filter((_,j)=>i!==j)})}>Remove slide</button><button type="button" disabled={i===0} onClick={()=>{const next=slides.slice();[next[i-1],next[i]]=[next[i],next[i-1]];update({slides:next});}}>Move slide up</button><button type="button" disabled={i===slides.length-1} onClick={()=>{const next=slides.slice();[next[i+1],next[i]]=[next[i],next[i+1]];update({slides:next});}}>Move slide down</button>{slide.chart?<SlideChartEditor chart={slide.chart} onChange={chart=>patchSlide(i,{chart})} onRemove={()=>update({slides:slides.map((s,j)=>{if(j!==i)return s;const {chart,...rest}=s;return rest;})})}/>:<button type="button" disabled={slide.layout==="blank"||(slide.bullets||[]).length>4||(slide.bullets||[]).some(b=>b.length>110)} onClick={()=>patchSlide(i,{chart:{title:"",categories:["Category 1","Category 2"],series:[{name:"Series 1",values:[0,0]}]}})}>Insert chart</button>}</section>)}<button type="button" disabled={slides.length>=30} onClick={()=>update({slides:[...slides,{title:"New slide",bullets:[]}]})}>Add slide</button></fieldset>;
  }
  if(kind==="xlsx")return <WorkbookEditor spec={spec} onChange={onChange} disabled={disabled}/>;
  return <p>Unsupported editor format.</p>;
}

// Read-only previews use the same authenticated file IDs as the Library editor.
// HTML runs only inside an opaque-origin sandbox on explicit user activation.
// Office macros and PDF JavaScript are not executed.
const previewLimit=10*1024*1024;
const htmlPreviewLimit=1024*1024;
const safeFileId=id=>typeof id==="string"&&/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(id);
const extension=file=>String(file.filename||"").split(".").pop().toLowerCase();
/** Type-specific, local presentation; actual media preview uses the existing authorized reader. */
const fileVisual=file=>{const ext=extension(file);if(/^(png|jpe?g|webp|gif)$/.test(ext))return ["image","Image"];if(/^(mp4|webm)$/.test(ext))return ["video","Video"];if(/^(mp3|wav|ogg)$/.test(ext))return ["audio","Audio"];if(/^(xlsx|csv|tsv)$/.test(ext))return ["sheet","Spreadsheet"];if(/^(pptx|ppt)$/.test(ext))return ["slide","Presentation"];if(/^(py|js|jsx|ts|tsx|json|html|css|sh)$/.test(ext))return ["code","Code"];return ["file",ext==="pdf"?"PDF document":ext==="docx"?"Document":"File"];};
function FileTileVisual({file}){
 const [icon,type]=fileVisual(file),node=useRef(null),[thumb,setThumb]=useState(null);
 const session=useWorkspaceState().session;
 // Only small static images in view; existing owner-scoped, bounded and integrity-checked reader.
 useEffect(()=>{
   setThumb(null);
   if(!session||!safeFileId(file.id)||!(/^(png|jpe?g|webp)$/.test(extension(file)))||!Number.isSafeInteger(file.size)||file.size<1||file.size>524288||typeof IntersectionObserver!=="function"||!node.current)return;
   const c=new AbortController();let url=null,started=false;
   const observer=new IntersectionObserver(entries=>{
     if(started||!entries.some(e=>e.isIntersecting))return;
     started=true;observer.disconnect();
     void readArtifactPreview(file,c.signal).then(result=>{
       if(c.signal.aborted||workspaceState.session!==session||!result.blob||result.blob.size>524288)return;
       url=URL.createObjectURL(result.blob);setThumb(url);
     }).catch(()=>{});
   });
   observer.observe(node.current);
   return()=>{observer.disconnect();c.abort();if(url)URL.revokeObjectURL(url);};
 },[file.id,file.size,file.filename,file.sha256,session]);
 return <div ref={node} className="v4-file-thumb fe15-file-visual" data-file-kind={icon} aria-hidden="true">{thumb?<img src={thumb} alt="" onError={()=>setThumb(null)}/>:<><UiIcon name={icon} size={32}/><span>{type}</span></>}<small>{(extension(file)||"file").slice(0,8).toUpperCase()}</small></div>;
}

const mediaTypes={png:"image/png",jpg:"image/jpeg",jpeg:"image/jpeg",webp:"image/webp",gif:"image/gif",mp4:"video/mp4",webm:"video/webm",mp3:"audio/mpeg",wav:"audio/wav",ogg:"audio/ogg"};
const structuredTypes=new Set(["pdf","docx","xlsx","pptx"]);
const packageTypes=new Set(["docx","xlsx","pptx"]);
const binaryTypes=new Set([...structuredTypes,"zip","stl","step","stp","3dxml","3drep"]);
const textTypes=new Set(["txt","md","csv","json","py","js","ts","log","yaml","yml","xml","html","css"]);
export function supportsArtifactEditing(file){
  const ext=extension(file);
  return safeFileId(file.id)&&(textTypes.has(ext)||packageTypes.has(ext)||structuredTypes.has(ext)&&file.editable_source===true);
}
export function supportsArtifactPreview(file){
  const ext=extension(file);
  return safeFileId(file.id)&&(Object.hasOwn(mediaTypes,ext)||textTypes.has(ext)||binaryTypes.has(ext));
}
async function readPreviewBytes(response){
  const length=response.headers.get("content-length");
  if(length!==null&&Number(length)>previewLimit)throw Error("Preview size limit exceeded. Download the complete file.");
  if(!response.body)throw Error("File content unavailable.");
  const reader=response.body.getReader(),chunks=[];
  let total=0;
  try{
    for(;;){const {value,done}=await reader.read();if(done)break;
      total+=value.byteLength;
      if(total>previewLimit){await reader.cancel();throw Error("Preview size limit exceeded. Download the complete file.");}
      chunks.push(value);
    }
  }finally{reader.releaseLock();}
  const bytes=new Uint8Array(total);let offset=0;
  for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.byteLength;}
  return bytes;
}
async function readArtifactPreview(file,signal,{preferSource=false}={}){
  if(!supportsArtifactPreview(file))throw Error("Preview unavailable for this format.");
  const ext=extension(file),path="/dz/v2/personal/files/"+encodeURIComponent(file.id);
  const options={credentials:"same-origin",cache:"no-store",redirect:"error",signal};
  if(preferSource&&structuredTypes.has(ext)&&file.editable_source===true){
    const response=await fetch(path+"/editor",{...options,headers:{Accept:"application/json"}});
    if(response.ok){
      const bytes=await readPreviewBytes(response);
      const source=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
      if(source.kind!==ext||!source.specification||typeof source.specification!=="object"||Array.isArray(source.specification))throw Error("Invalid structured document source.");
      return {file,document:source};
    }
    if(response.status!==404)throw Error("Structured source could not be read.");
  }
  if(Number.isSafeInteger(file.size)&&file.size>previewLimit)throw Error("Preview size limit exceeded. Download the complete file.");
  const response=await fetch(path,options);
  if(!response.ok)throw Error("File readback failed. Try again or download the file.");
  const bytes=await readPreviewBytes(response);
  if(typeof file.sha256==="string"&&/^[a-f0-9]{64}$/i.test(file.sha256)){
    const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),b=>b.toString(16).padStart(2,"0")).join("");
    if(digest!==file.sha256.toLowerCase())throw Error("File integrity check failed.");
  }
  if(signal.aborted)throw Error("Preview cancelled.");
  if(binaryTypes.has(ext))return {file,binary:bytes,kind:ext};
  if(Object.hasOwn(mediaTypes,ext)){
    return {file,blob:new Blob([bytes],{type:mediaTypes[ext]})};
  }
  const truncated=bytes.byteLength>65536;
  const text=new TextDecoder("utf-8",{fatal:!truncated}).decode(bytes.slice(0,65536));
  const html=ext==="html"&&bytes.byteLength<=htmlPreviewLimit?new TextDecoder("utf-8",{fatal:true}).decode(bytes):null;
  return {file,text,truncated,html};
}
function OfficePackageEditor({file,disabled,onSaved,onDirty}){
 const [source,setSource]=useState(null),[edits,setEdits]=useState({}),[status,setStatus]=useState(""),[busy,setBusy]=useState(false),[uncertain,setUncertain]=useState(false),[page,setPage]=useState(0);
 const {session,conversationId}=useWorkspaceState(),scope=useRef({session,conversationId}),lock=useRef(false),active=useRef(true);
 const current=()=>active.current&&workspaceState.session===scope.current.session&&workspaceState.conversationId===scope.current.conversationId;
 useEffect(()=>{active.current=true;return()=>{active.current=false;};},[]);
 useEffect(()=>{onDirty?.(Object.keys(edits).length>0||busy||uncertain);},[edits,busy,uncertain,onDirty]);
 async function open(){
   if(lock.current||!current())return;lock.current=true;setBusy(true);setStatus("");
   try{
     const data=await requestJson("/dz/v2/personal/files/"+file.id+"/editor");
     if(!current())return;
     if(data.kind!==extension(file)||!Array.isArray(data.package_fields)||data.package_fields.length>400||!data.package_fields.every(f=>typeof f.id==="string"&&f.id.length<=150&&typeof f.label==="string"&&typeof f.value==="string"&&f.value.length<=3000&&["text","number","boolean"].includes(f.type))||new Set(data.package_fields.map(f=>f.id)).size!==data.package_fields.length)throw Error("Invalid package editor response.");
     setSource(data);setPage(0);
   }catch(e){if(current())setStatus(e.message||"Package cannot be edited safely.");}
   finally{lock.current=false;if(current())setBusy(false);}
 }
 async function save(){
   if(lock.current||uncertain||!current()||!Object.keys(edits).length)return;
   lock.current=true;setBusy(true);setStatus("");
   const dot=file.filename.lastIndexOf("."),name=file.filename.slice(0,dot).slice(0,90)+"-edited-"+Date.now()+file.filename.slice(dot);
   try{
     const info=await requestJson("/dz/v2/personal/files/"+file.id+"/revisions",{method:"POST",body:{filename:name,expected_parent_sha256:file.sha256,package_edits:edits}});
     if(!safeFileId(info.id)||info.parent_artifact_id!==file.id||info.filename!==name||info.integrity_verified!==true||typeof info.sha256!=="string"||!/^[a-f0-9]{64}$/.test(info.sha256))throw Error("Copy receipt not confirmed.");
     if(current()){setEdits({});setSource(null);setStatus("Saved a separate copy: "+name);onSaved?.();}
   }catch(e){if(current()){if(![400,401,403,404,409,413,422,429].includes(e.status))setUncertain(true);setStatus([400,401,403,404,409,413,422,429].includes(e.status)?e.message||"Edit rejected.":"Copy outcome unconfirmed. Check your library before retrying.");}}
   finally{lock.current=false;if(current())setBusy(false);}
 }
 const change=(field,value)=>setEdits(old=>{const next={...old};if(value===field.value)delete next[field.id];else next[field.id]=value;return next;});
 return <section className="dz-editor-fields" aria-label="Original Office package editor"><p>Edit existing text runs and scalar spreadsheet cells. Other package parts are preserved. Formulas and unsupported elements are not edited; Excel recalculates after opening the saved copy.</p>{!source?<button type="button" disabled={disabled||busy||uncertain} onClick={open}>Edit original Office copy</button>:<><p>{source.package_fields.length} editable fields{source.limited?" (first 400 eligible fields)":""}. Formatting and surrounding layout remain in the original package.</p><fieldset disabled={disabled||busy||uncertain}>{source.package_fields.slice(page*25,(page+1)*25).map(field=><label key={field.id}>{field.label}{field.type==="boolean"?<select value={edits[field.id]??field.value} onChange={e=>change(field,e.target.value)}><option value="0">False</option><option value="1">True</option></select>:<textarea rows={field.type==="number"?1:2} maxLength={field.type==="number"?32:3000} value={edits[field.id]??field.value} onChange={e=>change(field,e.target.value)}/>}</label>)}</fieldset><div className="dz-center-row-actions"><button type="button" disabled={page===0||busy} onClick={()=>setPage(p=>p-1)}>Previous fields</button><button type="button" disabled={(page+1)*25>=source.package_fields.length||busy} onClick={()=>setPage(p=>p+1)}>Next fields</button><button type="button" disabled={!Object.keys(edits).length||busy||uncertain||disabled} onClick={save}>Save Office copy</button><button type="button" disabled={busy} onClick={()=>{if(!Object.keys(edits).length||window.confirm("Discard unsaved Office edits?")){setSource(null);setEdits({});setUncertain(false);}}}>Close edit</button></div></>}{status&&<p role="status">{status}</p>}</section>;
}
function OriginalFilePreview({file}){
  const [open,setOpen]=useState(false);
  return open?<ReadOnlyArtifactPreview file={file}/>:<button type="button" onClick={()=>setOpen(true)}>Load original preview</button>;
}
function MediaPreview({url,file}){
  const [failed,setFailed]=useState(false),ext=extension(file);
  useEffect(()=>setFailed(false),[url]);
  if(failed)return <p role="alert">This media could not be decoded by your browser. Download the original.</p>;
  const onError=()=>setFailed(true);
  return mediaTypes[ext]?.startsWith("image/")?<img className="dz-preview-media" src={url} alt={file.filename} onError={onError}/>:mediaTypes[ext]?.startsWith("video/")?<video className="dz-preview-media" src={url} controls preload="metadata" onError={onError}/>:<audio className="dz-preview-audio" src={url} controls preload="metadata" onError={onError}/>;
}
// Bounded RFC-style CSV display; fields are React text nodes, never formulas.
function csvRows(text){
  const rows=[];let row=[],field="",quoted=false;
  const addField=()=>{if(row.length<40)row.push(field);field="";};
  const addRow=()=>{addField();if(rows.length<101)rows.push(row);row=[];};
  for(let i=0;i<text.length&&rows.length<101;i++){
    const c=text[i];
    if(c==='"'){
      if(quoted&&text[i+1]==='"'){field+='"';i++;}
      else if(quoted||field==="")quoted=!quoted;
      else field+=c;
    }else if(!quoted&&c===",")addField();
    else if(!quoted&&(c==="\n"||c==="\r")){if(c==="\r"&&text[i+1]==="\n")i++;addRow();}
    else field+=c;
  }
  if((field||row.length)&&rows.length<101&&!quoted)addRow();
  return rows.slice(0,100);
}
function PreviewTable({rows}){
  return <div className="dz-preview-table" tabIndex={0} role="region" aria-label="Data preview"><table><tbody>{rows.map((row,i)=><tr key={i}><th scope="row">{i+1}</th>{row.slice(0,40).map((cell,j)=><td key={j}>{cell==null?"":typeof cell==="object"?JSON.stringify(cell):String(cell)}</td>)}</tr>)}</tbody></table></div>;
}
// Separate generated document execution from the trusted application DOM.
function HtmlArtifactPreview({file,text,html,truncated}){
  const [mode,setMode]=useState("visual");
  useEffect(()=>setMode("visual"),[file.id,html]);
  const staticDocument=React.useMemo(()=>{
    const purifier=DOMPurify.sanitize?DOMPurify:DOMPurify(window);
    return purifier.sanitize(html,{
      WHOLE_DOCUMENT:true,
      USE_PROFILES:{html:true,svg:true,svgFilters:true},
      FORBID_TAGS:["script","meta","base","link","iframe","frame","frameset","object","embed","form","portal"],
      FORBID_ATTR:["href","xlink:href","action","formaction","ping","srcset"],
      ALLOW_DATA_ATTR:false,
    });
  },[html]);
  // srcdoc inherits no application privileges: never allow same-origin, forms,
  // popups, top navigation, downloads, or a parent message/action bridge.
  // CSP blocks external subresources and connections; sandboxed documents can
  // still navigate their own frame, so this is not a network-isolated Computer.
  const scriptPolicy=mode==="run"?"script-src 'unsafe-inline'":"script-src 'none'";
  const policy="default-src 'none'; "+scriptPolicy+"; style-src 'unsafe-inline'; img-src data: blob:; media-src data: blob:; font-src data:; connect-src 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; worker-src 'none'";
  const document='<!doctype html><meta http-equiv="Content-Security-Policy" content="'+policy+'"><meta name="referrer" content="no-referrer">'+(mode==="run"?html:staticDocument);
  return <section aria-label="HTML artifact preview">
    <div className="dz-center-row-actions" role="group" aria-label="HTML preview mode">
      <button type="button" aria-pressed={mode==="visual"} onClick={()=>setMode("visual")}>Visual preview</button>
      <button type="button" aria-pressed={mode==="source"} onClick={()=>setMode("source")}>Source</button>
      <button type="button" aria-pressed={mode==="run"} onClick={()=>setMode("run")}>Run scripts</button>
    </div>
    {mode==="source"?<><pre className="dz-preview-text">{text}</pre>{truncated&&<p>First 64 KiB shown. Download the complete source.</p>}</>:<>
      <p className="dz-center-fineprint">{mode==="run"?"Interactive preview runs the file's inline scripts in an isolated browser frame. Do not enter secrets. The file can navigate within its own frame. Switch to Visual preview to stop the script.":"Scripts are disabled in visual preview. External resources are not loaded."}</p>
      <iframe key={mode} title={file.filename+" preview"} sandbox={mode==="run"?"allow-scripts":""} credentialless="" allow="camera 'none'; microphone 'none'; geolocation 'none'; display-capture 'none'; clipboard-read 'none'; clipboard-write 'none'; payment 'none'; usb 'none'; serial 'none'; fullscreen 'none'" referrerPolicy="no-referrer" srcDoc={document} style={{display:"block",width:"100%",height:"min(60vh,560px)",minHeight:220,border:"1px solid currentColor",borderRadius:8,background:"#fff"}}/>
    </>}
  </section>;
}

function parseEditorCsv(source){
  if(typeof source!=="string"||source.length>65536||source.startsWith("\uFEFF"))return null;
  const rows=[];let row=[],field="",state="start",count=0;
  const pushField=()=>{if(row.length>=40||++count>2000)return false;row.push(field);field="";state="start";return true;};
  const pushRow=()=>{if(!pushField()||rows.length>=100)return false;rows.push(row);row=[];return true;};
  for(let i=0;i<source.length;i++){
    const c=source[i];
    if(state==="quoted"){
      if(c==='"'){if(source[i+1]==='"'){field+='"';i++;}else state="closed";}
      else field+=c;
    }else if(c===","){if(!pushField())return null;}
    else if(c==="\r"||c==="\n"){if(!pushRow())return null;if(c==="\r"&&source[i+1]==="\n")i++;}
    else if(state==="closed")return null;
    else if(c==='"'){if(state!=="start")return null;state="quoted";}
    else{field+=c;state="plain";}
  }
  if(state==="quoted")return null;
  if(row.length||state!=="start"||!rows.length){if(!pushRow())return null;}
  return rows;
}
function serializeEditorCsv(rows){return rows.map(row=>row.map(v=>'"'+v.replace(/"/g,'""')+'"').join(",")).join("\r\n");}
function jsonEditorFields(source){
  if(typeof source!=="string"||source.length>65536)return null;
  try{JSON.parse(source);}catch{return null;}
  let i=0;const fields=[];
  const skip=()=>{while(i<source.length&&/[\t\n\r ]/.test(source[i]))i++;};
  const stringEnd=()=>{i++;while(i<source.length){const c=source[i++];if(c==="\\")i++;else if(c==='"')return;}};
  const valueEnd=()=>{
    const first=source[i];
    if(first==='"'){stringEnd();return;}
    if(first==="{"||first==="["){
      let depth=0;
      do{const c=source[i];if(c==='"'){stringEnd();continue;}if(c==="{"||c==="[")depth++;else if(c==="}"||c==="]")depth--;i++;}while(i<source.length&&depth);
      return;
    }
    while(i<source.length&&!/[\t\n\r ,}\]]/.test(source[i]))i++;
  };
  skip();const root=source[i++];
  if(root!=="{"&&root!=="[")return null;
  skip();
  while(source[i]!=="}"&&source[i]!=="]"){
    if(fields.length>=100)return null;
    let label=String(fields.length);
    if(root==="{"){const start=i;stringEnd();label=JSON.parse(source.slice(start,i));skip();i++;skip();}
    const start=i;valueEnd();fields.push({label,start,end:i});skip();
    if(source[i]!==",")break;
    i++;skip();
  }
  return fields;
}

// Specialized editing only changes the existing text revision draft. No
// generated script, spreadsheet formula, URL or file content is executed.
function SpecializedTextEditor({file,value,onChange,onPending,disabled}){
  const ext=extension(file);
  const modes=ext==="csv"?["source","grid"]:ext==="json"?["source","fields"]:ext==="md"?["source","markdown"]:[];
  const [mode,setMode]=useState("source"),[selected,setSelected]=useState(null),[replacement,setReplacement]=useState("");
  const rows=React.useMemo(()=>mode==="grid"?parseEditorCsv(value):null,[mode,value]);
  const fields=React.useMemo(()=>mode==="fields"?jsonEditorFields(value):null,[mode,value]);
  const field=selected?.source===value?fields?.[selected.index]:null;
  const pending=Boolean(field&&replacement!==value.slice(field.start,field.end));
  const selectField=index=>{const f=fields[index];setSelected({source:value,index});setReplacement(value.slice(f.start,f.end));onPending(false);};
  const switchMode=next=>{setMode(next);setSelected(null);setReplacement("");onPending(false);};
  const replaceRows=next=>{
    const text=serializeEditorCsv(next);
    if(new TextEncoder().encode(text).byteLength<=65536)onChange(text);
    else return false;
    return true;
  };
  const [notice,setNotice]=useState("");
  const changeRows=next=>setNotice(replaceRows(next)?"":"Grid edit exceeds the 64 KiB revision limit.");
  const validReplacement=React.useMemo(()=>{try{JSON.parse(replacement);return true;}catch{return false;}},[replacement]);
  const markdown=React.useMemo(()=>{
    if(mode!=="markdown"||value.length>65536)return "";
    const purifier=DOMPurify.sanitize?DOMPurify:DOMPurify(window);
    return purifier.sanitize(marked.parse(value,{async:false}),{
      ALLOWED_TAGS:["h1","h2","h3","h4","h5","h6","p","ul","ol","li","strong","em","del","blockquote","pre","code","hr","br","table","thead","tbody","tr","th","td"],
      ALLOWED_ATTR:[],ALLOW_DATA_ATTR:false,ALLOW_ARIA_ATTR:false,
    });
  },[mode,value]);
  const raw=<textarea aria-label="Edit text copy" rows={12} value={value} disabled={disabled} onChange={e=>onChange(e.target.value)} style={{width:"100%",boxSizing:"border-box"}}/>;
  if(!modes.length)return raw;
  return <section aria-label="Specialized file editor" className="dz-editor-fields">
    <div className="dz-center-row-actions" role="group" aria-label="Editing mode">{modes.map(m=><button type="button" key={m} disabled={disabled||pending&&m!==mode} aria-pressed={mode===m} onClick={()=>{if(m!==mode)switchMode(m);}}>{{source:"Source",grid:"CSV grid",fields:"JSON fields",markdown:"Markdown preview"}[m]}</button>)}</div>
    {mode==="source"?raw:mode==="grid"?(!rows?<p role="alert">Grid unavailable: use Source for malformed or larger CSV files (100 rows, 40 columns, 2,000 cells).</p>:<>
      <p>Edits preserve all field values, but normalize CSV quoting and line endings. Formula-like text is not evaluated; use caution when opening it in spreadsheet software.</p>
      <div className="dz-editor-grid"><table aria-label="CSV grid"><tbody>{rows.map((row,r)=><tr key={r}><th scope="row">{r+1}</th>{row.map((cell,c)=><td key={c}><textarea rows={1} aria-label={"CSV row "+(r+1)+", column "+(c+1)} value={cell} disabled={disabled} onChange={e=>changeRows(rows.map((v,j)=>j===r?v.map((x,k)=>k===c?e.target.value:x):v))}/></td>)}<td><button type="button" disabled={disabled||row.length>=40||rows.reduce((n,v)=>n+v.length,0)>=2000} onClick={()=>changeRows(rows.map((v,j)=>j===r?[...v,""]:v))}>Add cell to row {r+1}</button><button type="button" disabled={disabled||rows.length===1} onClick={()=>changeRows(rows.filter((_,j)=>j!==r))}>Remove row {r+1}</button></td></tr>)}</tbody></table></div>
      <button type="button" disabled={disabled||rows.length>=100||rows.reduce((n,v)=>n+v.length,0)+rows[0].length>2000} onClick={()=>changeRows([...rows,Array(rows[0].length).fill("")])}>Add CSV row</button>
      {notice&&<p role="alert">{notice}</p>}
    </>):mode==="fields"?(!fields?<p role="alert">Fields mode requires a valid JSON object or array with at most 100 top-level fields. Use Source for other content.</p>:<>
      <p>Choose a top-level value, including nested objects and arrays. Only the selected value is replaced; untouched source, duplicate keys and exact number literals are retained.</p>
      <label>JSON field<select aria-label="JSON field" disabled={disabled||pending||!fields.length} value={field?selected.index:""} onChange={e=>{if(e.target.value!=="")selectField(Number(e.target.value));}}><option value="">Choose a field</option>{fields.map((f,i)=><option key={i} value={i}>{i+1}: {f.label.slice(0,160)}</option>)}</select></label>
      {!fields.length&&<p>No fields. Use Source to add a field.</p>}
      {field&&<><label>JSON value<textarea aria-label="JSON value" rows={6} disabled={disabled} value={replacement} onChange={e=>{setReplacement(e.target.value);onPending(e.target.value!==value.slice(field.start,field.end));setNotice("");}}/></label>
      {pending&&!validReplacement&&<p role="alert">Enter a valid JSON value before applying.</p>}
      <div className="dz-center-row-actions"><button type="button" disabled={disabled||!pending||!validReplacement} onClick={()=>{const normalized=replacement.trim();const next=value.slice(0,field.start)+normalized+value.slice(field.end);if(new TextEncoder().encode(next).byteLength>65536){setNotice("JSON edit exceeds the 64 KiB revision limit.");return;}onChange(next);setSelected({source:next,index:selected.index});setReplacement(normalized);onPending(false);setNotice("");}}>Apply JSON value</button><button type="button" disabled={disabled||!pending} onClick={()=>{setReplacement(value.slice(field.start,field.end));onPending(false);setNotice("");}}>Discard field edit</button></div>
      {pending&&<p role="status">Apply or discard the field edit before saving the file or changing modes.</p>}{notice&&<p role="alert">{notice}</p>}</>}
    </>):<>{raw}<h4>Live Markdown preview</h4><p>Links, images, scripts and external resources are disabled in this preview.</p>{value.length>65536?<p role="alert">Preview exceeds 64 KiB.</p>:<div className="dz-preview-paper" dangerouslySetInnerHTML={{__html:markdown}}/>}</>}
  </section>;
}

function TextFilePreview({file,text,truncated,html}){
  if(extension(file)==="html"&&typeof html==="string")return <HtmlArtifactPreview file={file} text={text} html={html} truncated={truncated}/>;
  return <>{extension(file)==="csv"?<><PreviewTable rows={csvRows(text)}/><small>Up to 100 rows and 40 columns. Download for the complete data.</small></>:<pre className="dz-preview-text">{text}</pre>}{truncated&&<p>First 64 KiB shown. Download the complete file.</p>}</>;
}
function DocumentSourcePreview({document:source}){
  const spec=source.specification;
  const [page,setPage]=useState(0);
  const slides=Array.isArray(spec.slides)?spec.slides:[];
  const rows=Array.isArray(spec.rows)?spec.rows:[];
  const index=Math.min(page,Math.max(0,slides.length-1));
  return <div className="dz-document-preview"><small>Structured source preview · not a pixel-accurate rendering of the original</small>{source.kind==="xlsx"?<><h3>{String(spec.title||"Spreadsheet")}</h3><PreviewTable rows={rows.slice(0,100).filter(Array.isArray)}/><small>Up to 100 rows. Formulas are not evaluated here.</small></>:source.kind==="pptx"?<><div className="dz-preview-slide"><h3>{String(slides[index]?.title||spec.title||"Slide")}</h3><ul>{(Array.isArray(slides[index]?.bullets)?slides[index].bullets:[]).map((v,i)=><li key={i}>{String(v)}</li>)}</ul></div><div className="dz-center-row-actions"><button type="button" disabled={!index} onClick={()=>setPage(index-1)}>Previous slide</button><span>{slides.length?index+1:0} of {slides.length}</span><button type="button" disabled={index+1>=slides.length} onClick={()=>setPage(index+1)}>Next slide</button></div></>:<div className="dz-preview-paper"><h3>{String(spec.title||"Document")}</h3>{(Array.isArray(spec.paragraphs)?spec.paragraphs:[]).map((v,i)=><p key={i}>{String(v)}</p>)}</div>}</div>;
}
export function ReadOnlyArtifactPreview({file}){
  const [value,setValue]=useState(null),[error,setError]=useState("");
  useEffect(()=>{
    const c=new AbortController();let url=null;
    setValue(null);setError("");
    readArtifactPreview(file,c.signal).then(data=>{
      if(c.signal.aborted)return;
      if(data.blob)url=URL.createObjectURL(data.blob);
      setValue({...data,url});
    }).catch(e=>{if(!c.signal.aborted)setError(e.message||"Preview unavailable.");});
    return()=>{c.abort();if(url)URL.revokeObjectURL(url);};
  },[file.id,file.filename,file.sha256,file.size]);
  if(error)return <p role="alert">{error}</p>;
  if(!value)return <p role="status">Reading file…</p>;
  if(value.url)return <MediaPreview url={value.url} file={file}/>;
  if(value.document)return <DocumentSourcePreview document={value.document}/>;
  if(value.binary)return value.kind==="stl"?<SpatialArtifactPreview bytes={value.binary}/>:["step","stp","3dxml","3drep"].includes(value.kind)?<CadArtifactPreview bytes={value.binary} kind={value.kind}/>:<BinaryArtifactPreview bytes={value.binary} kind={value.kind}/>;
  return <TextFilePreview file={file} text={value.text} truncated={value.truncated} html={value.html}/>;
}

// The modal uses the existing read-only owner-scoped reader. Opening it is
// not script activation or a new file mutation. Native dialog supplies modal
// focus containment, keyboard Escape and backdrop semantics.
export function ArtifactPreviewWorkspace({file,onClose}){
  const ref=useRef(null),close=useRef(null);
  useEffect(()=>{
    const dialog=ref.current,previous=document.activeElement;
    if(dialog&&!dialog.open){dialog.showModal();close.current?.focus();}
    return()=>{if(dialog?.open)dialog.close();if(previous?.isConnected)previous.focus();}
  },[]);
  return <dialog ref={ref} className="dz-artifact-workspace" aria-label={"Expanded preview: "+file.filename} onCancel={event=>{event.preventDefault();onClose();}}>
    <header className="dz-artifact-workspace-header"><strong>{file.filename}</strong><div className="dz-center-row-actions"><a href={"/dz/v2/personal/files/"+encodeURIComponent(file.id)} download={file.filename}>Download</a><button ref={close} type="button" onClick={onClose}>Close expanded preview</button></div></header>
    <div className="dz-artifact-workspace-body"><ReadOnlyArtifactPreview key={file.id} file={file}/></div>
  </dialog>;
}

// The library uses the same encrypted, owner-scoped artifact store as chat.
export function ArtifactEditorWorkspace({file,onClose}){
 const {session,conversationId,firstParty,archiveSelected}=useWorkspaceState();
 const [scope]=useState(()=>({session,cid:conversationId}));
 const ref=useRef(null),close=useRef(null);
 const ids=React.useMemo(()=>[file.id],[file.id]);
 const active=firstParty&&session===scope.session&&conversationId===scope.cid&&!archiveSelected&&safeFileId(file.id)&&safeFileId(scope.cid);
 useEffect(()=>{
   const dialog=ref.current,previous=document.activeElement;
   if(dialog&&!dialog.open){dialog.showModal();close.current?.focus();}
   return()=>{if(dialog?.open)dialog.close();if(previous?.isConnected)previous.focus();};
 },[]);
 const [dirty,setDirty]=useState(false);
 const requestClose=()=>{if(!dirty||window.confirm("Close and discard unsaved editor changes?"))onClose();};
 if(!active)return null;
 return <dialog ref={ref} className="dz-artifact-workspace" aria-label={"Edit workspace: "+file.filename} onCancel={e=>{e.preventDefault();requestClose();}}>
   <header className="dz-artifact-workspace-header"><strong>{file.filename}</strong><button ref={close} type="button" onClick={requestClose}>Close editor workspace</button></header>
   <div className="dz-artifact-workspace-body"><NativeFileLibrary workspaceScope={scope.cid} workspaceFileIds={ids} initialFileId={file.id} onDirty={setDirty}/></div>
 </dialog>;
}

function RevisionHistory({file,files,onPreview,disabled}){
  const parent=files.find(f=>f.id===file.parent_artifact_id);
  const children=files.filter(f=>f.parent_artifact_id===file.id&&f.id!==file.id);
  if(!file.parent_artifact_id&&!children.length)return null;
  return <section className="dz-center-detail" aria-label="Revision history"><h3>Revision history</h3><p>Linked copies reported by the file library. Original files are retained.</p>
    {file.parent_artifact_id&&<div className="dz-center-row"><div className="dz-center-row-body"><small>Parent file</small><strong>{parent?.filename||"Earlier file not in this listing"}</strong></div>{parent&&supportsArtifactPreview(parent)&&<button type="button" disabled={disabled} onClick={()=>void onPreview(parent)}>Open revision {parent.filename}</button>}</div>}
    {children.map(child=><div className="dz-center-row" key={child.id}><div className="dz-center-row-body"><small>Direct revision</small><strong>{child.filename}</strong></div>{supportsArtifactPreview(child)&&<button type="button" disabled={disabled} onClick={()=>void onPreview(child)}>Open revision {child.filename}</button>}</div>)}
  </section>;
}

const librarySessionKeys=new WeakMap();let librarySessionSequence=0;
export function NativeFileLibrary(props){
  const {session,firstParty}=useWorkspaceState();
  if(!firstParty||!session)return <p>Sign in to open your Personal library.</p>;
  if(!librarySessionKeys.has(session))librarySessionKeys.set(session,++librarySessionSequence);
  return <LibrarySession key={librarySessionKeys.get(session)} {...props} session={session}/>;
}
function LibrarySession({onClose,dashboard=false,session,workspaceScope=null,workspaceFileIds=null,initialFileId=null,onDirty}){
  const workspace=useWorkspaceState();
  const current=()=>workspaceState.firstParty&&workspaceState.session===session&&(!workspaceScope||workspaceState.conversationId===workspaceScope&&!workspaceState.archiveSelected);
  const saveLock=useRef(false);
  const deleteLock=useRef(false),mounted=useRef(true);
  const [selectMode,setSelectMode]=useState(false),[selected,setSelected]=useState([]),[deleteReview,setDeleteReview]=useState(null),[deleting,setDeleting]=useState(false),[deleteNotice,setDeleteNotice]=useState("");
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
  const deletable=f=>safeFileId(f?.id)&&typeof f.sha256==="string"&&/^[a-f0-9]{64}$/.test(f.sha256);
  const deleteCurrent=()=>mounted.current&&current()&&dashboard&&!workspaceScope&&!workspaceState.archiveSelected&&!saveLock.current;
  const prepareDeletion=items=>{
    if(!deleteCurrent()||deleteLock.current||editing||packageDirty||uncertain||!items.length||items.length>25||items.some(f=>!deletable(f)))return;
    setDeleteNotice("");setDeleteReview(items.map(({id,filename,sha256,size,created_at,uploaded_at})=>({id,filename,sha256,size,created_at,uploaded_at})));
  };
  const confirmDeletion=async()=>{
    if(!deleteCurrent()||deleteLock.current||!deleteReview?.length||editing||packageDirty||uncertain)return;
    deleteLock.current=true;setDeleting(true);let count=0;
    try{
      for(const f of deleteReview){
        if(!deleteCurrent())throw Error("File review context changed.");
        const r=await requestJson("/dz/v2/personal/files/"+encodeURIComponent(f.id)+"?confirm=true&expected_sha256="+f.sha256,{method:"DELETE"});
        if(r?.deleted!==f.id||r.integrity_verified!==true)throw Error("Deletion could not be verified.");
        count++;
        if(!deleteCurrent())return;
        setFiles(old=>old.filter(file=>file.id!==f.id));
        if(validUsage(r.usage))setStorageUsage(r.usage);
        if(previewId===f.id)closePreview();
      }
      if(deleteCurrent())setDeleteNotice(count+" file"+(count===1?"":"s")+" deleted and verified.");
    }catch{
      if(deleteCurrent())setDeleteNotice(count+" deletions verified. Remaining outcome unconfirmed. Check refreshed library records before trying again.");
    }finally{
      deleteLock.current=false;
      if(deleteCurrent()){setDeleting(false);setDeleteReview(null);setSelected([]);await refresh();}
    }
  };

  const canAttach=workspace.firstParty&&workspace.session&&workspace.nativeCapabilities.artifacts_enabled===true&&!workspace.archiveSelected&&!workspace.sending&&typeof window!=="undefined"&&location.pathname==="/app";
  const [cadAuthorOpen,setCadAuthorOpen]=useState(false);
  const [files,setFiles]=useState([]),[query,setQuery]=useState(""),[filter,setFilter]=useState("all"),[loading,setLoading]=useState(true),[error,setError]=useState("");
  const request=useRef(null);
  const [truncated,setTruncated]=useState(false),[storageUsage,setStorageUsage]=useState(null);
  const validUsage=u=>u&&["bytes","byte_limit","files","file_limit"].every(k=>Number.isSafeInteger(u[k])&&u[k]>=0)&&u.byte_limit>0&&u.file_limit>0;
  const [preview,setPreview]=useState(null),[previewError,setPreviewError]=useState(""),[expanded,setExpanded]=useState(null);
  const previewRequest=useRef(null),previewUrl=useRef(null),previewPanel=useRef(null);
  const previewId=preview?.file?.id;
  useEffect(()=>{if(previewId)previewPanel.current?.scrollIntoView({block:"nearest"});},[previewId]);
  const [specializedPending,setSpecializedPending]=useState(false);
  const [packageDirty,setPackageDirty]=useState(false);
  const [editing,setEditing]=useState(false),[draft,setDraft]=useState(""),[documentDraft,setDocumentDraft]=useState(null),[saving,setSaving]=useState(false),[saveNotice,setSaveNotice]=useState(""),[uncertain,setUncertain]=useState(null);
  useEffect(()=>{onDirty?.(editing||saving||Boolean(uncertain)||packageDirty);},[editing,saving,uncertain,packageDirty,onDirty]);
  const revokePreview=()=>{if(previewUrl.current){URL.revokeObjectURL(previewUrl.current);previewUrl.current=null;}};
  const closePreview=()=>{if(packageDirty&&!window.confirm("Close and discard unsaved Office changes?"))return;setPackageDirty(false);previewRequest.current?.abort();revokePreview();setPreview(null);setPreviewError("");setEditing(false);setSpecializedPending(false);setDraft("");setSaveNotice("");};
  useEffect(()=>()=>{previewRequest.current?.abort();revokePreview();},[]);
  const previewFile=async file=>{
    if(!current()||saveLock.current||deleteLock.current||deleteReview||packageDirty&&!window.confirm("Switch files and discard unsaved Office changes?"))return;
    setPackageDirty(false);previewRequest.current?.abort();revokePreview();const c=new AbortController();previewRequest.current=c;
    setPreview({file,loading:true});setPreviewError("");setEditing(false);setSpecializedPending(false);setDraft("");setDocumentDraft(null);setSaveNotice("");
    try{
      const data=await readArtifactPreview(file,c.signal,{preferSource:true});
      if(c.signal.aborted||!current())return;
      if(data.blob){previewUrl.current=URL.createObjectURL(data.blob);setPreview({...data,url:previewUrl.current});}
      else{setPreview(data);if(data.document)setDocumentDraft(data.document.specification);}
    }catch(e){if(!c.signal.aborted){setPreview({file});setPreviewError(e.message||"Preview unavailable.");}}
  };
  const openedInitial=useRef(null);
  useEffect(()=>{if(!initialFileId||openedInitial.current===initialFileId||!current())return;const file=files.find(f=>f.id===initialFileId);if(file){openedInitial.current=initialFileId;void previewFile(file);}},[files,initialFileId]);
  const saveCopy=async()=>{
    if(!current()||saveLock.current||deleteLock.current||deleteReview||uncertain||specializedPending||!preview||preview.truncated||(!preview.document&&typeof preview.text!=="string"))return;
    const bytes=new TextEncoder().encode(draft);
    if(!preview.document&&(!bytes.length||bytes.length>65536)){setSaveNotice("Text copy must be 1 byte to 64 KiB.");return;}
    const source=preview.file.filename;
    const dot=source.lastIndexOf(".");
    const name=(dot>0?source.slice(0,dot):source).slice(0,90)+"-edited-"+Date.now()+(dot>0?source.slice(dot):"");
    let specification=documentDraft;
    if(preview.document?.kind==="xlsx"){
      const primary=documentDraft||{}, extra=Array.isArray(primary.sheets)?primary.sheets:[];
      const results=[primary,...extra].map(evaluateWorkbook);
      if(results.some(calculated=>Object.keys(calculated.errors).length)){setSaveNotice("Correct invalid formulas on every sheet before saving the workbook.");return;}
      specification={...primary,expected_values:results[0].values,...(extra.length?{sheets:extra.map((sheet,i)=>({...sheet,expected_values:results[i+1].values}))}:{})};
    }
    const parentId=preview.file.id;saveLock.current=true;setSaving(true);setSaveNotice("");
    try{
      const info=await requestJson("/dz/v2/personal/files/"+encodeURIComponent(parentId)+"/revisions",{method:"POST",body:{filename:name,expected_parent_sha256:preview.file.sha256,...(preview.document?{specification}:{text:draft})}});
      const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),b=>b.toString(16).padStart(2,"0")).join("");
      if(!safeFileId(info.id)||info.parent_artifact_id!==parentId||info.filename!==name||info.integrity_verified!==true||(!preview.document&&(info.sha256!==digest||info.size!==bytes.length)))throw Error("Copy integrity receipt not confirmed.");
      if(current()){setEditing(false);setSaveNotice("Saved a separate copy: "+info.filename);await refresh();}
    }catch(e){if(current()){
      if(e.status===429){setSaveNotice("Copy rejected: storage quota reached. Free space in your library before saving.");void refresh();}
      else if([400,401,403,404,409,413,422,429].includes(e.status))setSaveNotice(e.message||"Copy request rejected.");
      else{setUncertain({filename:name,parentId});setSaveNotice("Copy outcome unconfirmed. Check the library before another edit.");}
    }}finally{saveLock.current=false;if(current())setSaving(false);}
  };
  const refresh=useCallback(async()=>{
    if(!current())return;
    request.current?.abort();const c=new AbortController();request.current=c;setLoading(true);setError("");
    try{
      const collected=new Map();let offset=0,usage=null;
      setTruncated(false);
      for(;;){
      const data=await requestJson("/dz/v2/personal/files"+(offset?"?offset="+offset:""),{signal:c.signal});
      if(!Array.isArray(data.files))throw Error("The file list could not be read.");
      if(validUsage(data.usage))usage=data.usage;
      for(const f of data.files.filter(f=>typeof f.id==="string"&&/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(f.id)&&typeof f.filename==="string"&&["generated","upload"].includes(f.direction)))collected.set(f.id,f);
      if(data.next_offset==null)break;
      if(!Number.isInteger(data.next_offset)||data.next_offset<=offset)throw Error("Invalid file pagination.");
      if(data.next_offset>10000){setTruncated(true);break;}
      offset=data.next_offset;
      }
      if(!c.signal.aborted&&current()){
        let result=[...collected.values()];
        if(workspaceScope){
          const roots=new Set(Array.isArray(workspaceFileIds)?workspaceFileIds.filter(safeFileId):[]);
          const included=new Set(roots);
          // Descendants are owned library receipts, never arbitrary paths or URLs.
          for(let i=0;i<result.length;i++){const n=included.size;for(const f of result)if(included.has(f.parent_artifact_id))included.add(f.id);if(n===included.size)break;}
          result=result.filter(f=>included.has(f.id));
        }
        setFiles(result);setStorageUsage(usage);
      }
    }catch(e){if(!c.signal.aborted&&current()){setStorageUsage(null);setError(e.message);}}
    finally{if(!c.signal.aborted&&current())setLoading(false);}
  },[session,workspaceScope,workspaceFileIds]);
  useEffect(()=>{void refresh();return()=>request.current?.abort();},[refresh]);
  const [sort,setSort]=useState("newest"),[pageIndex,setPageIndex]=useState(0),[category,setCategory]=useState("all"),[layout,setLayout]=useState("grid");
  useEffect(()=>setPageIndex(0),[query,filter,sort,category]);
  const categories=[["all","All"],["documents","Documents"],["spreadsheets","Spreadsheets"],["slides","Slides"],["code","Code"],["media","Media"],["other","Other"]];
  const extension=f=>f.filename.includes(".")?f.filename.split(".").pop().toLowerCase():"";
  const kind=f=>{const ext=extension(f);return ["doc","docx","pdf","txt","md","rtf","odt"].includes(ext)?"documents":["xls","xlsx","csv","tsv","ods"].includes(ext)?"spreadsheets":["ppt","pptx","odp"].includes(ext)?"slides":["py","js","ts","jsx","tsx","html","css","json","yaml","yml","sh","sql","java","cpp","c","ipynb","xml"].includes(ext)?"code":["png","jpg","jpeg","gif","webp","svg","mp4","webm","mp3","wav","ogg","m4a"].includes(ext)?"media":"other";};
  const date=f=>Date.parse(f.created_at||f.uploaded_at||"")||0;
  const shown=files.filter(f=>(filter==="all"||f.direction===filter)&&(!dashboard||category==="all"||kind(f)===category)&&f.filename.toLowerCase().includes(query.trim().toLowerCase())).sort((a,b)=>sort==="newest"?date(b)-date(a):sort==="size"?(Number.isSafeInteger(b.size)?b.size:-1)-(Number.isSafeInteger(a.size)?a.size:-1)||a.filename.localeCompare(b.filename):sort==="reverse"?b.filename.localeCompare(a.filename):a.filename.localeCompare(b.filename));
  const pageSize=25,lastPage=Math.max(0,Math.ceil(shown.length/pageSize)-1),currentPage=Math.min(pageIndex,lastPage);
  const pageFiles=shown.slice(currentPage*pageSize,(currentPage+1)*pageSize);
  const selection=selected.map(id=>files.find(f=>f.id===id)).filter(deletable);
  const deleteBlocked=loading||deleting||Boolean(deleteReview)||editing||saving||packageDirty||Boolean(uncertain);
  const quotaSize=n=>!Number.isSafeInteger(n)||n<0?"Size unavailable":n<1024?n+" B":n<1048576?(n/1024).toFixed(1)+" KiB":n<1073741824?(n/1048576).toFixed(1)+" MiB":(n/1073741824).toFixed(2)+" GiB";
  const size=n=>!Number.isSafeInteger(n)||n<0?"Size unavailable":n<1024?n+" B":n<1048576?(n/1024).toFixed(1)+" KB":(n/1048576).toFixed(1)+" MB";
  return <div className={"dz-center-stack"+(dashboard?" v4-files-page":"")}><div className="dz-center-intro"><h2>{workspaceScope?"Workspace file editor":dashboard?"Files":"Library"}</h2><p>{workspaceScope?"Recorded conversation files and their saved revisions.":"Files you've uploaded and work DragonZpyder has produced."}</p></div>
    {!workspaceScope&&storageUsage&&<section className="dz-center-info" aria-label="Storage quota"><strong>Personal storage</strong><p>{quotaSize(storageUsage.bytes)} used of {quotaSize(storageUsage.byte_limit)} · {quotaSize(Math.max(0,storageUsage.byte_limit-storageUsage.bytes))} remaining</p><progress aria-label="Storage bytes used" value={Math.min(storageUsage.bytes,storageUsage.byte_limit)} max={storageUsage.byte_limit}/><p>{storageUsage.files} of {storageUsage.file_limit} file slots used</p>{(storageUsage.bytes>=storageUsage.byte_limit||storageUsage.files>=storageUsage.file_limit)&&<p role="alert">Storage quota reached. {storageUsage.files>=storageUsage.file_limit?"All file slots are used. Delete files to free slots before saving or uploading.":"Delete files to free storage before saving or uploading."}</p>}{loading&&<small>Refreshing last returned usage…</small>}</section>}
    {dashboard&&<div className="v4-filter-row"><div role="group" aria-label="File category">{categories.map(([value,title])=><button type="button" key={value} aria-pressed={category===value} onClick={()=>setCategory(value)}>{title}</button>)}</div><div role="group" aria-label="File layout">{["grid","list"].map(value=><button type="button" key={value} aria-pressed={layout===value} onClick={()=>setLayout(value)}>{value==="grid"?"Grid":"List"}</button>)}</div></div>}
    <div className="dz-center-search"><UiIcon name="search"/><input type="search" aria-label="Search files" placeholder="Search files" value={query} onChange={e=>setQuery(e.target.value)}/></div>
    <div className="dz-library-toolbar"><div className="dz-library-filters" role="group" aria-label="File type">{[["all","All files"],["generated","Generated"],["upload","Uploaded"]].map(([value,title])=><button type="button" key={value} aria-pressed={filter===value} onClick={()=>setFilter(value)}>{title}</button>)}</div><label className="dz-library-sort">Sort <select aria-label="Sort files" value={sort} onChange={e=>setSort(e.target.value)}><option value="newest">Newest first</option><option value="name">Name A–Z</option><option value="reverse">Name Z–A</option><option value="size">Largest first</option></select></label><button type="button" className="dz-center-small-button" disabled={loading||deleting||Boolean(deleteReview)} onClick={()=>void refresh()}>Refresh files</button></div>{dashboard&&!workspaceScope&&<div className="dz-center-row-actions" aria-label="File management">
      <button type="button" disabled={deleteBlocked||!files.some(deletable)} onClick={()=>{setSelectMode(!selectMode);setSelected([]);setDeleteNotice("");}}>{selectMode?"Cancel selection":"Select files to delete"}</button>
      {selectMode&&<><button type="button" disabled={deleteBlocked||!pageFiles.some(deletable)} onClick={()=>setSelected(pageFiles.filter(deletable).map(f=>f.id))}>Select this page</button><button type="button" disabled={deleteBlocked||!selection.length} onClick={()=>prepareDeletion(selection)}>Review {selection.length} selected for deletion</button><span>{selection.length} selected (maximum 25)</span></>}
    </div>}
    {deleteReview&&<section className="dz-center-info" aria-label="Review file deletion"><strong>Delete {deleteReview.length} selected file{deleteReview.length===1?"":"s"}?</strong><p>Permanent deletion frees file slots and storage, but may break existing chat links or workflow inputs. Only the files listed below will be deleted.</p><ul>{deleteReview.map(f=><li key={f.id}>{f.filename} · {size(f.size)}{date(f)>0?" · "+new Date(date(f)).toLocaleString():""} · File ending {f.id.slice(-8)}</li>)}</ul><div className="dz-center-row-actions"><button type="button" disabled={deleting} onClick={()=>void confirmDeletion()}>Confirm file deletion</button><button type="button" disabled={deleting} onClick={()=>setDeleteReview(null)}>Cancel deletion</button></div></section>}
    {deleteNotice&&<p role="status">{deleteNotice}</p>}
    <p role="status">{!loading&&!error?`${shown.length} of ${files.length} files${truncated?" (listing limit reached)":""}`:""}{!workspaceScope&&!storageUsage&&<small aria-label="Storage quota status">{!loading&&!error?" · ":""}{loading?"Reading storage…":"Storage usage unavailable"}</small>}</p>
    {loading&&<p role="status">Loading files…</p>}{error&&<p className="dz-center-error" role="alert">{error}{files.length?" Last returned records shown.":""}</p>}
    {uncertain&&<section className="dz-center-info" aria-label="Unconfirmed revision"><strong>Copy outcome unconfirmed</strong><p>{uncertain.filename}</p><p>{files.some(f=>f.filename===uncertain.filename&&f.parent_artifact_id===uncertain.parentId)?"Matching linked file returned. Inspect it; the original integrity receipt was not confirmed.":"No matching file in the returned listing. This does not establish failure."}</p><button type="button" disabled={loading} onClick={()=>void refresh()}>Check library records</button><button type="button" disabled={loading} onClick={()=>{setUncertain(null);closePreview();}}>Close this edit without retrying</button></section>}
    {!loading&&!error&&!shown.length&&<div className="dz-center-empty"><strong>{files.length?"No matching files":"Your library is empty"}</strong><p>{files.length?"Try another search or filter.":"Generated files and uploads will appear here."}</p></div>}
    {!!shown.length&&<div className={"dz-center-list"+(dashboard&&layout==="grid"?" v4-file-grid":"")}>{pageFiles.map(f=><article className={"dz-center-row"+(dashboard&&layout==="grid"?" v4-file-card":"")} key={f.id}>{dashboard&&layout==="grid"?<FileTileVisual file={f}/>:<span className="dz-center-provider"><UiIcon name={fileVisual(f)[0]}/></span>}<div className="dz-center-row-body"><strong title={f.filename}>{f.filename}</strong><small>{f.direction==="generated"?"Generated":"Uploaded"} · {size(f.size)}</small>{f.parent_artifact_id&&<small>Revision of {files.find(parent=>parent.id===f.parent_artifact_id)?.filename||"earlier file"}</small>}{f.editable_source&&<small>Editable structured document</small>}</div><div className="dz-center-row-actions fe15-file-actions">{dashboard&&!workspaceScope&&deletable(f)&&(selectMode?<label><input type="checkbox" aria-label={"Select "+f.filename+" for deletion"} checked={selected.includes(f.id)} disabled={deleteBlocked||!selected.includes(f.id)&&selected.length>=25} onChange={e=>setSelected(old=>e.target.checked?[...old,f.id]:old.filter(id=>id!==f.id))}/> Select</label>:<button type="button" disabled={deleteBlocked} aria-label={"Delete "+f.filename} onClick={()=>prepareDeletion([f])}>Delete</button>)}{canAttach&&<button type="button" disabled={workspace.agentFiles.some(file=>file.artifactId===f.id)||workspace.agentFiles.length>=5} onClick={()=>{if(window.dragonzpyderQueueLibraryFile?.(f))onClose?.();}}>Attach to chat</button>}{supportsArtifactPreview(f)&&<button type="button" aria-expanded={previewId===f.id} disabled={deleting||Boolean(deleteReview)} onClick={()=>void previewFile(f)}>Preview</button>}<a className="dz-center-small-button" aria-label={"Download "+f.filename} href={"/dz/v2/personal/files/"+encodeURIComponent(f.id)} download={f.filename}>Download</a></div></article>)}</div>}
    {dashboard&&<details className="dz-center-info" open={cadAuthorOpen} onToggle={e=>setCadAuthorOpen(e.currentTarget.open)}><summary>Create CAD solid</summary>{cadAuthorOpen&&<CadBoxAuthor/>}</details>}
    {expanded&&<ArtifactPreviewWorkspace file={expanded} onClose={()=>setExpanded(null)}/>}
    {preview&&<section ref={previewPanel} className="dz-center-detail" aria-label="File preview"><div className="dz-center-section-header"><h3>{preview.file.filename}</h3><button type="button" disabled={saving||editing||preview.loading} onClick={()=>{setExpanded(preview.file);closePreview();}}>Expand preview</button><button type="button" disabled={saving} onClick={closePreview}>Close preview</button></div>{preview.loading&&<p role="status">Reading file…</p>}{previewError&&<p role="alert">{previewError}</p>}{preview.document&&<><p>Structured source preview. Saving renders a new {preview.document.kind.toUpperCase()} file; the original is retained.</p>{editing?<StructuredDocumentEditor key={preview.file.id} kind={preview.document.kind} spec={documentDraft||preview.document.specification} disabled={saving} onChange={setDocumentDraft}/>:<DocumentSourcePreview key={preview.file.id} document={preview.document}/>}<div className="dz-center-row-actions">{editing?<><button type="button" disabled={saving||Boolean(uncertain)} onClick={()=>void saveCopy()}>Save edited document</button><button type="button" disabled={saving} onClick={()=>{setDocumentDraft(preview.document.specification);setEditing(false);}}>Cancel edit</button></>:<button type="button" onClick={()=>{setDocumentDraft(preview.document.specification);setEditing(true);setSaveNotice("");}}>Edit document</button>}</div>{saveNotice&&<p role="status">{saveNotice}</p>}</>}{preview.binary&&<>{preview.kind==="stl"?<SpatialArtifactPreview key={preview.file.id} bytes={preview.binary}/>:<BinaryArtifactPreview key={preview.file.id} bytes={preview.binary} kind={preview.kind}/> }{packageTypes.has(preview.kind)&&!preview.file.editable_source&&<OfficePackageEditor key={preview.file.id} file={preview.file} disabled={saving} onSaved={refresh} onDirty={setPackageDirty}/>}</>}{preview.document&&!editing&&<details className="dz-original-preview"><summary>Preview original binary file</summary><OriginalFilePreview file={preview.file}/></details>}{preview.url&&<MediaPreview url={preview.url} file={preview.file}/>}{typeof preview.text==="string"&&<>{editing?<SpecializedTextEditor key={preview.file.id} file={preview.file} value={draft} onChange={setDraft} onPending={setSpecializedPending} disabled={saving}/>:<TextFilePreview key={preview.file.id} file={preview.file} text={preview.text} truncated={preview.truncated} html={preview.html}/>}{preview.truncated?<p>First 64 KiB shown. Download the complete file.</p>:<div className="dz-center-row-actions">{editing?<><button type="button" disabled={saving||Boolean(uncertain)||specializedPending} onClick={()=>void saveCopy()}>Save edited copy</button><button type="button" disabled={saving} onClick={()=>{setSpecializedPending(false);setEditing(false);}}>Cancel edit</button></>:<button type="button" onClick={()=>{setDraft(preview.text);setSpecializedPending(false);setEditing(true);setSaveNotice("");}}>Edit a copy</button>}</div>}{saveNotice&&<p role="status">{saveNotice}</p>}</>}</section>}
    {preview&&<RevisionHistory file={preview.file} files={files} onPreview={previewFile} disabled={saving||editing||Boolean(uncertain)}/>}
    {shown.length>pageSize&&<div className="dz-center-row-actions" aria-label="File pages"><button type="button" disabled={currentPage===0} onClick={()=>setPageIndex(currentPage-1)}>Previous</button><span role="status">Page {currentPage+1} of {lastPage+1}</span><button type="button" disabled={currentPage===lastPage} onClick={()=>setPageIndex(currentPage+1)}>Next</button></div>}
  </div>;
}
