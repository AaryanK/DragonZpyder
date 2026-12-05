import React, { useCallback, useEffect, useRef, useState } from "react";
import { useModalFocus } from "./WorkspaceControls.jsx";
import { UiIcon } from "./UiIcon.jsx";
import { NativeGoals } from "./NativeGoals.jsx";
import { createPortal } from "react-dom";
import { BinaryArtifactPreview } from "./BinaryArtifactPreview.jsx";
import { useWorkspaceState } from "./runtime.jsx";

/** Browser UI for DragonZpyder's own OAuth MCP store. No bearer credentials
 * enter React. Agent tools use only the explicitly selected opaque aliases.
 */
function csrf() {
  const found = document.cookie.split(";").map(p => p.trim())
    .find(part => part.startsWith("__Host-dz_csrf="));
  return found ? decodeURIComponent(found.slice("__Host-dz_csrf=".length)) : "";
}
async function nativeRequest(path, options = {}) {
  if (!path.startsWith("/dz/internal/mcp/")) throw Error("Invalid MCP request");
  const method = options.method || "GET";
  const headers = { Accept: "application/json" };
  if (method !== "GET") {
    headers["Content-Type"] = "application/json";
    headers["X-DZ-CSRF"] = csrf();
  }
  const res = await fetch(path, {
    method, headers, credentials: "same-origin", cache: "no-store",
    redirect: "error", ...(options.body !== undefined ? { body: JSON.stringify(options.body) } : {}),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Error(
    res.status===404?"Connected apps are not available on this deployment yet. Core chat is still available.":
    res.status===401?"Your session expired. Sign in again to manage connected apps.":
    res.status===503?"Connected apps are temporarily unavailable. Try refreshing.":
    typeof data.detail === "string" ? data.detail
      : data.detail?.message || "Connection request failed (" + res.status + ")"
  );
  return data;
}
function broadcast(ids) {
  const safe = Array.isArray(ids)
    ? [...new Set(ids.filter(v => typeof v === "string" && /^c[a-f0-9]{30}$/.test(v)))].slice(0, 10)
    : [];
  window.dragonzpyderSelectedMcpAccounts = safe;
  window.dispatchEvent(new CustomEvent("dragonzpyder:mcp-selection", { detail: { ids: safe } }));
}

// Editable source is retained by the native document renderer, not inferred
// by parsing untrusted uploaded Office or PDF binaries.
function StructuredDocumentEditor({kind,spec,onChange,disabled}){
  const update=patch=>onChange({...spec,...patch});
  const [page,setPage]=useState(0),[newCell,setNewCell]=useState("");
  const title=<label>Title<input disabled={disabled} value={spec.title||""} maxLength={200} onChange={e=>update({title:e.target.value})}/></label>;
  if(kind==="pdf"||kind==="docx"){
    const paragraphs=Array.isArray(spec.paragraphs)?spec.paragraphs:[];
    return <fieldset disabled={disabled} className="dz-editor-fields">{title}{paragraphs.map((p,i)=><div key={i}><label>Paragraph {i+1}<textarea rows={4} maxLength={3000} value={p} onChange={e=>update({paragraphs:paragraphs.map((x,j)=>j===i?e.target.value:x)})}/></label><button type="button" onClick={()=>update({paragraphs:paragraphs.filter((_,j)=>i!==j)})}>Remove paragraph</button></div>)}<button type="button" disabled={paragraphs.length>=100} onClick={()=>update({paragraphs:[...paragraphs,""]})}>Add paragraph</button></fieldset>;
  }
  if(kind==="pptx"){
    const slides=Array.isArray(spec.slides)?spec.slides:[];
    const patchSlide=(i,patch)=>update({slides:slides.map((slide,j)=>j===i?{...slide,...patch}:slide)});
    return <fieldset disabled={disabled} className="dz-editor-fields">{title}{slides.map((slide,i)=><section className="dz-editor-slide" key={i}><strong>Slide {i+1}</strong><label>Slide title<input maxLength={100} value={slide.title} onChange={e=>patchSlide(i,{title:e.target.value})}/></label>{(slide.bullets||[]).map((bullet,j)=><label key={j}>Bullet {j+1}<input maxLength={180} value={bullet} onChange={e=>patchSlide(i,{bullets:slide.bullets.map((b,k)=>k===j?e.target.value:b)})}/><button type="button" onClick={()=>patchSlide(i,{bullets:slide.bullets.filter((_,k)=>k!==j)})}>Remove bullet</button></label>)}<button type="button" disabled={(slide.bullets||[]).length>=6} onClick={()=>patchSlide(i,{bullets:[...(slide.bullets||[]),""]})}>Add bullet</button><button type="button" disabled={slides.length===1} onClick={()=>update({slides:slides.filter((_,j)=>i!==j)})}>Remove slide</button></section>)}<button type="button" disabled={slides.length>=30} onClick={()=>update({slides:[...slides,{title:"New slide",bullets:[]}]})}>Add slide</button></fieldset>;
  }
  if(kind==="xlsx"){
    const rows=Array.isArray(spec.rows)?spec.rows:[],cols=Math.max(1,...rows.map(r=>r.length));
    const current=Math.min(page,Math.max(0,Math.ceil(rows.length/25)-1));
    const setCell=(i,j,value)=>update({rows:rows.map((row,k)=>{if(k!==i)return row;const next=Array.from({length:Math.max(row.length,j+1)},(_,c)=>row[c]??null);next[j]=value;return next;})});
    const formulas=Object.entries(spec.formulas||{});
    return <fieldset disabled={disabled} className="dz-editor-fields"><p>Cells retain explicit text, number, boolean or blank types. Formulas are limited to local SUM ranges; formulas are not evaluated in the preview.</p><div className="dz-editor-grid"><table><thead><tr><th>Row</th>{Array.from({length:cols},(_,j)=><th key={j}>{j<26?String.fromCharCode(65+j):"A"+String.fromCharCode(65+j-26)}</th>)}</tr></thead><tbody>{rows.slice(current*25,current*25+25).map((row,index)=>{const i=current*25+index;return <tr key={i}><th>{i+1}</th>{Array.from({length:cols},(_,j)=><td key={j}><input aria-label={"Row "+(i+1)+", column "+(j+1)} value={row[j]==null?"":String(row[j])} maxLength={3000} onChange={e=>{const v=e.target.value,old=row[j];setCell(i,j,v===""?null:typeof old==="number"&&Number.isFinite(Number(v))?Number(v):typeof old==="boolean"&&/^(true|false)$/.test(v)?v==="true":v);}}/><select aria-label={"Type row "+(i+1)+", column "+(j+1)} value={row[j]==null?"blank":typeof row[j]} onChange={e=>{const t=e.target.value,v=row[j];setCell(i,j,t==="blank"?null:t==="number"?(Number.isFinite(Number(v))?Number(v):0):t==="boolean"?v===true||v==="true":String(v??""));}}>{["blank","string","number","boolean"].map(t=><option key={t}>{t}</option>)}</select></td>)}</tr>})}</tbody></table></div><div className="dz-center-row-actions"><button type="button" disabled={current===0} onClick={()=>setPage(current-1)}>Previous rows</button><span>Rows {rows.length?current*25+1:0}–{Math.min(rows.length,(current+1)*25)} of {rows.length}</span><button type="button" disabled={(current+1)*25>=rows.length} onClick={()=>setPage(current+1)}>Next rows</button><button type="button" disabled={rows.length>=500} onClick={()=>update({rows:[...rows,Array(cols).fill(null)]})}>Add row</button><button type="button" disabled={cols>=40} onClick={()=>update({rows:rows.length?rows.map(r=>[...Array.from({length:cols},(_,j)=>r[j]??null),null]):[Array(cols+1).fill(null)]})}>Add column</button></div><strong>Explicit formulas</strong>{formulas.map(([address,formula])=><label key={address}>{address}<input value={formula} onChange={e=>update({formulas:{...spec.formulas,[address]:e.target.value}})}/><button type="button" onClick={()=>update({formulas:Object.fromEntries(formulas.filter(([a])=>a!==address))})}>Remove formula</button></label>)}<label>New formula cell<input value={newCell} onChange={e=>setNewCell(e.target.value)} placeholder="A3" maxLength={5}/></label><button type="button" disabled={formulas.length>=100} onClick={()=>{const address=newCell.trim().toUpperCase();if(/^[A-Z]{1,2}[1-9][0-9]{0,2}$/.test(address)&&!Object.hasOwn(spec.formulas||{},address)){update({formulas:{...spec.formulas,[address]:"=SUM(A1:A2)"}});setNewCell("");}}}>Add formula</button></fieldset>;
  }
  return <p>Unsupported editor format.</p>;
}

// Read-only previews use the same authenticated file IDs as the Library editor.
// No uploaded HTML, SVG, PDF JavaScript, Office macros or arbitrary URL is executed.
const previewLimit=10*1024*1024;
const safeFileId=id=>typeof id==="string"&&/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(id);
const extension=file=>String(file.filename||"").split(".").pop().toLowerCase();
const mediaTypes={png:"image/png",jpg:"image/jpeg",jpeg:"image/jpeg",webp:"image/webp",gif:"image/gif",mp4:"video/mp4",webm:"video/webm",mp3:"audio/mpeg",wav:"audio/wav",ogg:"audio/ogg"};
const structuredTypes=new Set(["pdf","docx","xlsx","pptx"]);
const binaryTypes=new Set([...structuredTypes,"zip"]);
const textTypes=new Set(["txt","md","csv","json","py","js","ts","log","yaml","yml","xml","html","css"]);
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
  return {file,text,truncated};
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
function TextFilePreview({file,text,truncated}){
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
  if(value.binary)return <BinaryArtifactPreview bytes={value.binary} kind={value.kind}/>;
  return <TextFilePreview file={file} text={value.text} truncated={value.truncated}/>;
}

// The library uses the same encrypted, owner-scoped artifact store as chat.
function NativeFileLibrary({onClose,dashboard=false}){
  const workspace=useWorkspaceState();
  const canAttach=workspace.firstParty&&workspace.session&&workspace.nativeCapabilities.artifacts_enabled===true&&!workspace.archiveSelected&&!workspace.sending&&typeof window!=="undefined"&&location.pathname==="/app";
  const [files,setFiles]=useState([]),[query,setQuery]=useState(""),[filter,setFilter]=useState("all"),[loading,setLoading]=useState(true),[error,setError]=useState("");
  const request=useRef(null);
  const [truncated,setTruncated]=useState(false);
  const [preview,setPreview]=useState(null),[previewError,setPreviewError]=useState("");
  const previewRequest=useRef(null),previewUrl=useRef(null),previewPanel=useRef(null);
  const previewId=preview?.file?.id;
  useEffect(()=>{if(previewId)previewPanel.current?.scrollIntoView({block:"nearest"});},[previewId]);
  const [editing,setEditing]=useState(false),[draft,setDraft]=useState(""),[documentDraft,setDocumentDraft]=useState(null),[saving,setSaving]=useState(false),[saveNotice,setSaveNotice]=useState("");
  const revokePreview=()=>{if(previewUrl.current){URL.revokeObjectURL(previewUrl.current);previewUrl.current=null;}};
  const closePreview=()=>{previewRequest.current?.abort();revokePreview();setPreview(null);setPreviewError("");setEditing(false);setDraft("");setSaveNotice("");};
  useEffect(()=>()=>{previewRequest.current?.abort();revokePreview();},[]);
  const previewFile=async file=>{
    previewRequest.current?.abort();revokePreview();const c=new AbortController();previewRequest.current=c;
    setPreview({file,loading:true});setPreviewError("");setEditing(false);setDraft("");setDocumentDraft(null);setSaveNotice("");
    try{
      const data=await readArtifactPreview(file,c.signal,{preferSource:true});
      if(c.signal.aborted)return;
      if(data.blob){previewUrl.current=URL.createObjectURL(data.blob);setPreview({...data,url:previewUrl.current});}
      else{setPreview(data);if(data.document)setDocumentDraft(data.document.specification);}
    }catch(e){if(!c.signal.aborted){setPreview({file});setPreviewError(e.message||"Preview unavailable.");}}
  };
  const saveCopy=async()=>{
    if(saving||!preview||preview.truncated||(!preview.document&&typeof preview.text!=="string"))return;
    const bytes=new TextEncoder().encode(draft);
    if(!preview.document&&(!bytes.length||bytes.length>65536)){setSaveNotice("Text copy must be 1 byte to 64 KiB.");return;}
    const cookie=document.cookie.split(";").map(s=>s.trim()).find(s=>s.startsWith("__Host-dz_csrf="));
    if(!cookie){setSaveNotice("Secure session missing. Sign in again.");return;}
    const source=preview.file.filename;
    const dot=source.lastIndexOf(".");
    const name=(dot>0?source.slice(0,dot):source).slice(0,90)+"-edited-"+Date.now()+(dot>0?source.slice(dot):"");
    setSaving(true);setSaveNotice("");
    try{
      const res=await fetch("/dz/v2/personal/files/"+encodeURIComponent(preview.file.id)+"/revisions",{method:"POST",credentials:"same-origin",redirect:"error",headers:{"Content-Type":"application/json","X-DZ-CSRF":decodeURIComponent(cookie.slice("__Host-dz_csrf=".length))},body:JSON.stringify({filename:name,...(preview.document?{specification:documentDraft}:{text:draft})})});
      if(!res.ok){const error=await res.json().catch(()=>({}));throw Error(typeof error.detail==="string"?error.detail:"Copy publication not confirmed.");}
      const info=await res.json();
      const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),b=>b.toString(16).padStart(2,"0")).join("");
      if(typeof info.id!=="string"||info.parent_artifact_id!==preview.file.id||info.integrity_verified!==true||(!preview.document&&(info.sha256!==digest||info.size!==bytes.length)))throw Error("Copy integrity receipt not confirmed.");
      setEditing(false);setSaveNotice("Saved a separate copy: "+info.filename);await refresh();
    }catch(e){setSaveNotice(e.message||"Copy publication not confirmed.");}finally{setSaving(false);}
  };
  const refresh=useCallback(async()=>{
    request.current?.abort();const c=new AbortController();request.current=c;setLoading(true);setError("");
    try{
      const collected=new Map();let offset=0;
      setTruncated(false);
      for(;;){
      const res=await fetch("/dz/v2/personal/files"+(offset?"?offset="+offset:""),{credentials:"same-origin",redirect:"error",cache:"no-store",signal:c.signal,headers:{Accept:"application/json"}});
      if(!res.ok)throw Error("Files are unavailable right now. Try refreshing.");
      const data=await res.json();
      if(!Array.isArray(data.files))throw Error("The file list could not be read.");
      for(const f of data.files.filter(f=>typeof f.id==="string"&&/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(f.id)&&typeof f.filename==="string"&&["generated","upload"].includes(f.direction)))collected.set(f.id,f);
      if(data.next_offset==null)break;
      if(!Number.isInteger(data.next_offset)||data.next_offset<=offset)throw Error("Invalid file pagination.");
      if(data.next_offset>10000){setTruncated(true);break;}
      offset=data.next_offset;
      }
      if(!c.signal.aborted)setFiles([...collected.values()]);
    }catch(e){if(!c.signal.aborted){setFiles([]);setError(e.message);}}
    finally{if(!c.signal.aborted)setLoading(false);}
  },[]);
  useEffect(()=>{void refresh();return()=>request.current?.abort();},[refresh]);
  const [sort,setSort]=useState("newest"),[pageIndex,setPageIndex]=useState(0),[category,setCategory]=useState("all"),[layout,setLayout]=useState("grid");
  useEffect(()=>setPageIndex(0),[query,filter,sort,category]);
  const categories=[["all","All"],["documents","Documents"],["spreadsheets","Spreadsheets"],["slides","Slides"],["code","Code"],["media","Media"],["other","Other"]];
  const extension=f=>f.filename.includes(".")?f.filename.split(".").pop().toLowerCase():"";
  const kind=f=>{const ext=extension(f);return ["doc","docx","pdf","txt","md","rtf","odt"].includes(ext)?"documents":["xls","xlsx","csv","tsv","ods"].includes(ext)?"spreadsheets":["ppt","pptx","odp"].includes(ext)?"slides":["py","js","ts","jsx","tsx","html","css","json","yaml","yml","sh","sql","java","cpp","c","ipynb","xml"].includes(ext)?"code":["png","jpg","jpeg","gif","webp","svg","mp4","webm","mp3","wav","ogg","m4a"].includes(ext)?"media":"other";};
  const date=f=>Date.parse(f.created_at||f.uploaded_at||"")||0;
  const shown=files.filter(f=>(filter==="all"||f.direction===filter)&&(!dashboard||category==="all"||kind(f)===category)&&f.filename.toLowerCase().includes(query.trim().toLowerCase())).sort((a,b)=>sort==="newest"?date(b)-date(a):sort==="size"?(Number.isSafeInteger(b.size)?b.size:-1)-(Number.isSafeInteger(a.size)?a.size:-1)||a.filename.localeCompare(b.filename):sort==="reverse"?b.filename.localeCompare(a.filename):a.filename.localeCompare(b.filename));
  const pageSize=25,lastPage=Math.max(0,Math.ceil(shown.length/pageSize)-1),currentPage=Math.min(pageIndex,lastPage);
  const size=n=>!Number.isSafeInteger(n)||n<0?"Size unavailable":n<1024?n+" B":n<1048576?(n/1024).toFixed(1)+" KB":(n/1048576).toFixed(1)+" MB";
  return <div className={"dz-center-stack"+(dashboard?" v4-files-page":"")}><div className="dz-center-intro"><h2>{dashboard?"Files":"Library"}</h2><p>Files you've uploaded and work DragonZpyder has produced.</p></div>
    {dashboard&&<div className="v4-filter-row"><div role="group" aria-label="File category">{categories.map(([value,title])=><button type="button" key={value} aria-pressed={category===value} onClick={()=>setCategory(value)}>{title}</button>)}</div><div role="group" aria-label="File layout">{["grid","list"].map(value=><button type="button" key={value} aria-pressed={layout===value} onClick={()=>setLayout(value)}>{value==="grid"?"Grid":"List"}</button>)}</div></div>}
    <div className="dz-center-search"><UiIcon name="search"/><input type="search" aria-label="Search files" placeholder="Search files" value={query} onChange={e=>setQuery(e.target.value)}/></div>
    <div className="dz-library-toolbar"><div className="dz-library-filters" role="group" aria-label="File type">{[["all","All files"],["generated","Generated"],["upload","Uploaded"]].map(([value,title])=><button type="button" key={value} aria-pressed={filter===value} onClick={()=>setFilter(value)}>{title}</button>)}</div><label className="dz-library-sort">Sort <select aria-label="Sort files" value={sort} onChange={e=>setSort(e.target.value)}><option value="newest">Newest first</option><option value="name">Name A–Z</option><option value="reverse">Name Z–A</option><option value="size">Largest first</option></select></label><button type="button" className="dz-center-small-button" disabled={loading} onClick={()=>void refresh()}>Refresh files</button></div><p role="status">{!loading&&!error?`${shown.length} of ${files.length} files${truncated?" (listing limit reached)":""}`:""}</p>
    {loading&&<p role="status">Loading files…</p>}{error&&<p className="dz-center-error" role="alert">{error}</p>}
    {!loading&&!error&&!shown.length&&<div className="dz-center-empty"><strong>{files.length?"No matching files":"Your library is empty"}</strong><p>{files.length?"Try another search or filter.":"Generated files and uploads will appear here."}</p></div>}
    {!!shown.length&&<div className={"dz-center-list"+(dashboard&&layout==="grid"?" v4-file-grid":"")}>{shown.slice(currentPage*pageSize,(currentPage+1)*pageSize).map(f=><article className={"dz-center-row"+(dashboard&&layout==="grid"?" v4-file-card":"")} key={f.id}>{dashboard&&layout==="grid"?<div className="v4-file-thumb" aria-hidden="true"><UiIcon name="file" size={36}/><small>{(extension(f)||"file").slice(0,8).toUpperCase()}</small></div>:<span className="dz-center-provider"><UiIcon name="file"/></span>}<div className="dz-center-row-body"><strong>{f.filename}</strong><small>{f.direction==="generated"?"Generated":"Uploaded"} · {size(f.size)}</small>{f.parent_artifact_id&&<small>Revision of {files.find(parent=>parent.id===f.parent_artifact_id)?.filename||"earlier file"}</small>}{f.editable_source&&<small>Editable structured document</small>}</div><div className="dz-center-row-actions">{canAttach&&<button type="button" disabled={workspace.agentFiles.some(file=>file.artifactId===f.id)||workspace.agentFiles.length>=5} onClick={()=>{if(window.dragonzpyderQueueLibraryFile?.(f))onClose?.();}}>Attach to chat</button>}{supportsArtifactPreview(f)&&<button type="button" aria-expanded={previewId===f.id} onClick={()=>void previewFile(f)}>Preview</button>}<a className="dz-center-small-button" aria-label={"Download "+f.filename} href={"/dz/v2/personal/files/"+encodeURIComponent(f.id)} download={f.filename}>Download</a></div></article>)}</div>}
    {preview&&<section ref={previewPanel} className="dz-center-detail" aria-label="File preview"><div className="dz-center-section-header"><h3>{preview.file.filename}</h3><button type="button" disabled={saving} onClick={closePreview}>Close preview</button></div>{preview.loading&&<p role="status">Reading file…</p>}{previewError&&<p role="alert">{previewError}</p>}{preview.document&&<><p>Structured source preview. Saving renders a new {preview.document.kind.toUpperCase()} file; the original is retained.</p>{editing?<StructuredDocumentEditor key={preview.file.id} kind={preview.document.kind} spec={documentDraft||preview.document.specification} disabled={saving} onChange={setDocumentDraft}/>:<DocumentSourcePreview key={preview.file.id} document={preview.document}/>}<div className="dz-center-row-actions">{editing?<><button type="button" disabled={saving} onClick={()=>void saveCopy()}>Save edited document</button><button type="button" disabled={saving} onClick={()=>{setDocumentDraft(preview.document.specification);setEditing(false);}}>Cancel edit</button></>:<button type="button" onClick={()=>{setDocumentDraft(preview.document.specification);setEditing(true);setSaveNotice("");}}>Edit document</button>}</div>{saveNotice&&<p role="status">{saveNotice}</p>}</>}{preview.binary&&<BinaryArtifactPreview key={preview.file.id} bytes={preview.binary} kind={preview.kind}/>}{preview.document&&!editing&&<details className="dz-original-preview"><summary>Preview original binary file</summary><OriginalFilePreview file={preview.file}/></details>}{preview.url&&<MediaPreview url={preview.url} file={preview.file}/>}{typeof preview.text==="string"&&<>{editing?<textarea aria-label="Edit text copy" rows={12} value={draft} disabled={saving} onChange={e=>setDraft(e.target.value)} style={{width:"100%",boxSizing:"border-box"}}/>:<TextFilePreview file={preview.file} text={preview.text} truncated={false}/>}{preview.truncated?<p>First 64 KiB shown. Download the complete file.</p>:<div className="dz-center-row-actions">{editing?<><button type="button" disabled={saving} onClick={()=>void saveCopy()}>Save edited copy</button><button type="button" disabled={saving} onClick={()=>setEditing(false)}>Cancel edit</button></>:<button type="button" onClick={()=>{setDraft(preview.text);setEditing(true);setSaveNotice("");}}>Edit a copy</button>}</div>}{saveNotice&&<p role="status">{saveNotice}</p>}</>}</section>}
    {shown.length>pageSize&&<div className="dz-center-row-actions" aria-label="File pages"><button type="button" disabled={currentPage===0} onClick={()=>setPageIndex(currentPage-1)}>Previous</button><span role="status">Page {currentPage+1} of {lastPage+1}</span><button type="button" disabled={currentPage===lastPage} onClick={()=>setPageIndex(currentPage+1)}>Next</button></div>}
  </div>;
}
function ElicitationForm({action,busy,onApprove,onCancel}){
  const [answers,setAnswers]=useState({});
  const schema=action.question?.schema;
  if(!schema||!schema.properties)return <p role="alert">Unsupported question. Reject this action.</p>;
  const props=Object.entries(schema.properties);
  const ready=(schema.required||[]).every(name=>Object.hasOwn(answers,name))&&props.every(([name,spec])=>{
    if(!Object.hasOwn(answers,name))return true;
    const value=answers[name];
    return spec.type==="boolean"?typeof value==="boolean":spec.type==="integer"?Number.isInteger(value)&&value>=spec.minimum&&value<=spec.maximum:spec.type==="string"&&spec.enum.includes(value);
  });
  const update=(name,value)=>setAnswers(old=>{const next={...old};if(value===undefined)delete next[name];else next[name]=value;return next;});
  return <section className="dz-center-stack" aria-label="Provider question">
    <strong>External provider question · Round {action.question.round}</strong>
    <p>{action.question.message}</p>
    <p>Review this question and the original action. Your selections will be sent to the connected provider. Never enter credentials or verification codes.</p>
    {props.map(([name,spec])=><label key={name}>{spec.title||name}{(schema.required||[]).includes(name)?" (required)":""}
      {spec.description&&<small>{spec.description}</small>}
      {spec.type==="integer"?<input type="number" min={spec.minimum} max={spec.maximum} step="1" disabled={busy} value={answers[name]??""} onChange={e=>update(name,e.target.value===""?undefined:Number(e.target.value))}/>:
       <select disabled={busy} value={!Object.hasOwn(answers,name)?"":spec.type==="boolean"?String(answers[name]):String(spec.enum.indexOf(answers[name]))}
         onChange={e=>update(name,e.target.value===""?undefined:spec.type==="boolean"?e.target.value==="true":spec.enum[Number(e.target.value)])}>
         <option value="">Choose…</option>{spec.type==="boolean"?<><option value="true">Yes</option><option value="false">No</option></>:spec.enum.map((value,i)=><option key={i} value={String(i)}>{value}</option>)}
       </select>}
    </label>)}
    <div className="dz-center-row-actions"><button type="button" disabled={busy||!ready||Date.parse(action.expires_at)<=Date.now()} onClick={()=>onApprove(answers)}>Submit answers and continue once</button>
      <button type="button" disabled={busy} onClick={onCancel}>Stop continuation</button></div>
  </section>;
}

export function NativeMcpCenter({ onClose, page = "connections", embedded=false }) {
  const [activePage,setActivePage]=useState(["tasks","library","activity"].includes(page)?page:"connections");
  const dialogRef=useRef(null);
  useModalFocus(dialogRef,!embedded);
  useEffect(()=>setActivePage(["tasks","library","activity"].includes(page)?page:"connections"),[page]);
  const [providers, setProviders] = useState([]);
  const [connections, setConnections] = useState([]);
  const [actions,setActions]=useState([]);
  const [actionsEnabled,setActionsEnabled]=useState(false);
  const [actionError,setActionError]=useState("");
  const [actionBusy,setActionBusy]=useState(false);
  const actionLock=useRef(false);
  const [selection, setSelection] = useState(
    () => window.dragonzpyderSelectedMcpAccounts || []
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [appQuery,setAppQuery]=useState("");
  const appMatch=(...values)=>values.some(value=>typeof value==="string"&&value.toLowerCase().includes(appQuery.trim().toLowerCase()));

  const refresh = useCallback(async () => {
    setBusy(true); setError("");
    try {
      const [p, c] = await Promise.all([
        nativeRequest("/dz/internal/mcp/providers"),
        nativeRequest("/dz/internal/mcp/connections"),
      ]);
      const active = (Array.isArray(c.connections) ? c.connections : [])
        .filter(x => x.status === "active" && /^c[a-f0-9]{30}$/.test(x.connection_id));
      setProviders(Array.isArray(p.providers) ? p.providers : []);
      setConnections(active);
      const valid = new Set(active.map(x => x.connection_id));
      setSelection(old => {
        const checked = old.filter(id => valid.has(id));
        broadcast(checked);
        return checked;
      });
    } catch (e) {
      setProviders([]);setConnections([]);setSelection([]);broadcast([]);
      setError(e.message || "Could not read DragonZpyder connections.");
    } finally { setBusy(false); }
  }, []);

  const refreshActions=useCallback(async()=>{
    setActionError("");
    try{
      const response=await nativeRequest("/dz/internal/mcp/actions");
      setActionsEnabled(response.enabled===true);
      setActions(Array.isArray(response.actions)?response.actions:[]);
    }catch(e){
      setActionsEnabled(false);setActions([]);setActionError(e.message||"Action approvals unavailable.");
    }
  },[]);
  useEffect(() => { if(activePage==="connections"){void refresh();void refreshActions();} }, [refresh,refreshActions,activePage]);
  const decideAction=async(action,decision,answers)=>{
    if(actionLock.current||action.state!=="pending"||!safeFileId(action.action_id))return;
    if(decision==="approve"&&(!/^[a-f0-9]{64}$/.test(action.approval_digest)||!window.confirm(action.question?"Send these exact answers and continue the original external action once?":"Execute this exact reviewed external action once?")))return;
    actionLock.current=true;setActionBusy(true);setActionError("");
    try{
      const result=await nativeRequest("/dz/internal/mcp/actions/"+encodeURIComponent(action.action_id)+"/"+decision,{
        method:"POST",body:decision==="approve"?{approval_digest:action.approval_digest,...(answers===undefined?{}:{answers})}:undefined});
      setActions(old=>old.map(a=>a.action_id===result.action_id?result:a));
      await refreshActions();
    }catch(e){
      setActionError(e.message||"Action outcome unconfirmed. Refresh before making another request.");
      // Disable the stale approval card until authoritative state is retrieved.
      setActions(old=>old.map(a=>a.action_id===action.action_id?{...a,state:"unconfirmed"}:a));
    }finally{actionLock.current=false;setActionBusy(false);}
  };

  const connect = async (provider) => {
    setBusy(true); setError("");
    try {
      const response = await nativeRequest(
        "/dz/internal/mcp/connections/" + encodeURIComponent(provider) + "/start",
        { method: "POST", body: { label: "" } }
      );
      const url = response.authorization_url;
      if (typeof url !== "string" || !url.startsWith("https://"))
        throw Error("OAuth provider did not supply an approved authorization link.");
      window.location.assign(url);
    } catch (e) { setError(e.message); setBusy(false); }
  };
  const disconnect = async (connection) => {
    if (!window.confirm("Disconnect this MCP account? This revokes its authorization for future Agent work."))
      return;
    setBusy(true); setError("");
    try {
      await nativeRequest("/dz/internal/mcp/connections/" +
        encodeURIComponent(connection.connection_id), { method: "DELETE" });
      setSuccess("Disconnected; future tool calls are no longer authorized.");
      await refresh();
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  };
  const toggle = (id, checked) => {
    const next = checked
      ? [...new Set([...selection, id])].slice(0, 10)
      : selection.filter(x => x !== id);
    setSelection(next); broadcast(next);
  };
  const content=<section ref={dialogRef} className={"dz-center-shell"+(embedded?" v4-embedded-center":"")} role={embedded?"region":"dialog"} aria-modal={embedded?undefined:true}
      aria-label={activePage==="library"?"DragonZpyder file library":["tasks","activity"].includes(activePage)?"DragonZpyder Personal goals":"DragonZpyder MCP connections"}>
      {!embedded&&<aside className="dz-center-rail">
        <div className="dz-center-brand"><img src="/brand-icon.png" alt="" width="32" height="32"/><strong>DragonZpyder</strong></div>
        <p className="dz-center-rail-caption">PERSONAL WORKSPACE</p>
        <nav aria-label="Personal capabilities"><button className={activePage==="connections"?"selected":""} aria-current={activePage==="connections"?"page":undefined} type="button" onClick={()=>setActivePage("connections")}><UiIcon name="plug"/> Connected tools</button><button className={activePage==="tasks"?"selected":""} aria-current={activePage==="tasks"?"page":undefined} type="button" onClick={()=>setActivePage("tasks")}><UiIcon name="tasks"/> Tasks &amp; goals</button><button className={activePage==="library"?"selected":""} aria-current={activePage==="library"?"page":undefined} type="button" onClick={()=>setActivePage("library")}><UiIcon name="file"/> Library</button><button type="button" onClick={()=>{const memory=document.getElementById("personal-memory-open");if(memory){onClose();requestAnimationFrame(()=>memory.click());}else location.assign("/app?panel=memory");}}><UiIcon name="idea"/> Personal memory</button><a href="/account"><UiIcon name="user"/> Settings</a></nav>
        <div className="dz-center-rail-foot">External services are optional.</div>
      </aside>}
      <div className="dz-center-content">
        <header className="dz-center-top"><strong>{activePage==="library"?"Files":activePage==="tasks"?(embedded?"Tasks":"Activity"):activePage==="activity"?"Activity":embedded?"Apps":"Connections & tools"}</strong><button type="button" onClick={onClose} aria-label="Close capability center"><UiIcon name="close"/> {embedded?"Back to chat":"Close"}</button></header>
        <div className="dz-center-body">
          {activePage==="library"?<NativeFileLibrary onClose={onClose} dashboard={embedded}/>:["tasks","activity"].includes(activePage)?<NativeGoals dashboard={embedded} activityOnly={activePage==="activity"} onNewTask={embedded?onClose:undefined}/>:<div className={"dz-center-stack"+(embedded?" v4-apps-page":"")}><div className="dz-center-intro"><h2>Connected apps</h2><p>Connect an app, then choose which accounts DragonZpyder may use in this conversation.</p></div>
          {embedded&&<><div className="dz-center-search"><UiIcon name="search"/><input type="search" aria-label="Search apps" placeholder="Search connected accounts or providers" value={appQuery} onChange={e=>setAppQuery(e.target.value)}/></div>{!busy&&!error&&<div className="v4-stat-grid"><article><small>Connected accounts</small><strong>{connections.length}</strong></article><article><small>Selected for chat</small><strong>{selection.length}</strong></article><article><small>Reviewed providers</small><strong>{providers.length}</strong></article></div>}</>}
          {error && <div className="dz-center-error" role="alert">{error}</div>}
          {success && <p role="status">{success}</p>}
          {!["connections","tasks","library","activity"].includes(page) && <p>Other legacy workspace controls are not
            available in first-party mode. Business operations remain inside
            the linked provider's explicit MCP permissions.</p>}
          <div className="dz-center-section-header">
            <h3>Your accounts</h3>
            <button type="button" disabled={busy} onClick={() => void refresh()}>Refresh</button>
          </div>
          {busy&&<p role="status">Checking connections…</p>}{!busy&&!error&&connections.length === 0 && <p>No connected MCP accounts. You can still
            use DragonZpyder's core agent without an Operly account.</p>}
          <div className={embedded?"v4-app-grid":"dz-center-list"}>{connections.filter(account=>!embedded||appMatch(account.label,account.provider_id)).map(account => <div className={"dz-center-row"+(embedded?" v4-app-card":"")} key={account.connection_id}>
            {embedded&&<div className="v4-app-symbol"><UiIcon name="plug"/><span>Connected</span></div>}
            <label className="dz-center-row-body">
              <input type="checkbox" disabled={busy}
                checked={selection.includes(account.connection_id)}
                onChange={e => toggle(account.connection_id, e.target.checked)}/>
              {" "}<strong>{account.label || account.provider_id}</strong>
              <small> {account.provider_id} · Use only when selected</small>
            </label>
            <button className="dz-center-small-button" type="button" disabled={busy} onClick={() => void disconnect(account)}>
              Disconnect
            </button>
          </div>)}</div>
          {(actionsEnabled||actionError)&&<section aria-label="External action approvals">
            <div className="dz-center-section-header"><h3>Pending actions</h3><button type="button" disabled={actionBusy} onClick={()=>void refreshActions()}>Refresh actions</button></div>
            {actionError&&<p role="alert">{actionError}</p>}
            {actionsEnabled&&!actions.length&&<p>No external action requests.</p>}
            {actions.map(action=><section className="dz-center-row" key={action.action_id}>
              <div className="dz-center-row-body">
                <strong>{action.provider_id} · {action.tool_name}</strong>
                <small>{action.account_label} · {action.connection_id} · {action.state} · expires {new Date(action.expires_at).toLocaleString()}</small>
                <p>Review every argument before approving. Approval applies to this exact operation only.</p>
                <pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{JSON.stringify(action.arguments,null,2).replace(/[\u007f-\u009f\u200b-\u200f\u202a-\u202e\u2060-\u206f]/g,ch=>"\\u"+ch.charCodeAt(0).toString(16).padStart(4,"0"))}</pre>
                <small>Required scopes: {(action.required_scopes||[]).join(", ")}</small>
                {action.state==="completed"&&<p>Provider response received. External effect not independently verified.</p>}
                {["uncertain","unconfirmed"].includes(action.state)&&<p>Outcome uncertain. Inspect the provider before requesting another action.</p>}
                {action.state==="pending"&&action.question&&<ElicitationForm key={action.approval_digest} action={action} busy={actionBusy} onApprove={answers=>void decideAction(action,"approve",answers)} onCancel={()=>void decideAction(action,"cancel")}/>}
                {action.state==="pending"&&!action.question&&<div className="dz-center-row-actions">
                  <button type="button" disabled={actionBusy||Date.parse(action.expires_at)<=Date.now()} onClick={()=>void decideAction(action,"approve")}>Approve once</button>
                  <button type="button" disabled={actionBusy} onClick={()=>void decideAction(action,"cancel")}>Reject</button>
                </div>}
              </div>
            </section>)}
          </section>}
          <div className="dz-center-section-header"><h3>Add a provider</h3></div>
          {!busy&&!error&&providers.length === 0 && <p>No reviewed OAuth providers are enabled
            for this deployment.</p>}
          <div className={embedded?"v4-app-grid":"dz-center-list"}>{providers.filter(p=>!embedded||appMatch(p.provider_id,p.description)).map(p => <div className={"dz-center-row"+(embedded?" v4-app-card":"")} key={p.provider_id}>
            {embedded&&<div className="v4-app-symbol"><UiIcon name="plug"/><span>Provider</span></div>}
            <div className="dz-center-row-body"><strong>{p.provider_id}</strong>
              <small>{p.description || "MCP provider"} · Scope approved by provider</small></div>
            <button className="dz-center-small-button" type="button" disabled={busy} onClick={() => void connect(p.provider_id)}>Connect</button>
          </div>)}</div>
          {embedded&&!busy&&!error&&appQuery.trim()&&!connections.some(x=>appMatch(x.label,x.provider_id))&&!providers.some(x=>appMatch(x.provider_id,x.description))&&<p role="status">No matching accounts or providers.</p>}
          <p className="dz-center-fineprint">Read-only capabilities require a reviewed tool
            policy. Mutating business actions require independent authorization
            and approval. Connecting does not grant all provider permissions.</p></div>}
        </div>
      </div>
    </section>;
  return embedded?content:createPortal(<div className="dz-center-scrim" onMouseDown={e=>{if(e.target===e.currentTarget)onClose();}}>{content}</div>,document.body);
}
