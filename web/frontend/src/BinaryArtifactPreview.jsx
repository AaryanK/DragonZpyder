import React,{useEffect,useRef,useState,lazy,Suspense} from "react";
const VisualPresentationPreview=lazy(()=>import("./VisualPresentationPreview.jsx"));

// Only browser-local, bounded read-only previews. Never mount document HTML,
// enable PDF scripting or evaluate Office formula or macro contents.
const MAX_ENTRY=2*1024*1024,MAX_EXPANDED=12*1024*1024,MAX_ENTRIES=2048;
const decoder=new TextDecoder("utf-8",{fatal:true});
const clipped=(v,n=2000)=>String(v??"").slice(0,n);
const nodes=(root,local)=>Array.from(root.getElementsByTagNameNS("*",local));
const node=(root,local)=>root.getElementsByTagNameNS("*",local)[0];
const relId=(el)=>Array.from(el.attributes).find(a=>a.localName==="id"&&a.namespaceURI?.includes("/relationships"))?.value;

function zipDirectory(bytes){
  const view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
  const u16=p=>view.getUint16(p,true),u32=p=>view.getUint32(p,true);
  let end=-1;
  for(let p=bytes.length-22;p>=Math.max(0,bytes.length-65557);p--){
    if(u32(p)===0x06054b50&&p+22+u16(p+20)===bytes.length){end=p;break;}
  }
  if(end<0||u16(end+4)||u16(end+6)||u16(end+8)!==u16(end+10))throw Error("Unsupported or damaged ZIP archive.");
  const count=u16(end+10),size=u32(end+12),start=u32(end+16);
  if(count>MAX_ENTRIES||start+size!==end||start>end)throw Error("Archive directory exceeds preview bounds.");
  const entries=new Map();let offset=start,expanded=0;
  for(let i=0;i<count;i++){
    if(offset+46>end||u32(offset)!==0x02014b50)throw Error("Invalid ZIP entry.");
    const flags=u16(offset+8),method=u16(offset+10),crc=u32(offset+16),compressed=u32(offset+20),length=u32(offset+24);
    const nameLength=u16(offset+28),extra=u16(offset+30),comment=u16(offset+32),local=u32(offset+42);
    const next=offset+46+nameLength+extra+comment;
    if(next>end||!nameLength||u16(offset+34)||[compressed,length,local].includes(0xffffffff))throw Error("Unsupported ZIP structure.");
    const name=decoder.decode(bytes.subarray(offset+46,offset+46+nameLength));
    if(name.startsWith("/")||name.includes("\\")||name.includes("\0")||name.split("/").includes("..")||entries.has(name))throw Error("Unsafe archive entry name.");
    if(local+30>start||u32(local)!==0x04034b50)throw Error("Invalid ZIP local header.");
    const localNameLength=u16(local+26),dataStart=local+30+localNameLength+u16(local+28);
    if(dataStart+compressed>start||u16(local+8)!==method||decoder.decode(bytes.subarray(local+30,local+30+localNameLength))!==name)throw Error("Mismatched archive entry.");
    entries.set(name,{name,length,compressed,method,flags,crc,dataStart});
    offset=next;
  }
  if(offset!==end)throw Error("Invalid archive directory.");
  const crc32=bytes=>{let crc=0xffffffff;for(const v of bytes){crc^=v;for(let k=0;k<8;k++)crc=(crc>>>1)^((crc&1)?0xedb88320:0);}return (crc^0xffffffff)>>>0;};
  async function read(name,maxEntry=MAX_ENTRY,maxTotal=MAX_EXPANDED){
    const entry=entries.get(name);
    if(!entry)throw Error("Required document component is missing.");
    if(entry.length>maxEntry||expanded+entry.length>maxTotal||entry.flags&1||![0,8].includes(entry.method))throw Error("Document component exceeds safe preview bounds.");
    expanded+=entry.length;
    const data=bytes.subarray(entry.dataStart,entry.dataStart+entry.compressed);
    let output;
    if(entry.method===0){output=data;}
    else{
      if(typeof DecompressionStream!=="function")throw Error("This browser does not support compressed document previews.");
      const reader=new Blob([data]).stream().pipeThrough(new DecompressionStream("deflate-raw")).getReader();
      output=new Uint8Array(entry.length);let written=0;
      try{for(;;){const {done,value}=await reader.read();if(done)break;
        if(written+value.length>entry.length){await reader.cancel();throw Error("Archive expansion exceeds declared size.");}
        output.set(value,written);written+=value.length;
      }if(written!==entry.length)throw Error("Archive size mismatch.");}finally{reader.releaseLock();}
    }
    if(output.length!==entry.length||crc32(output)!==entry.crc)throw Error("Archive entry integrity mismatch.");
    return output;
  }
  return {entries,read,async xml(name){
    const xml=decoder.decode(await read(name));
    if(/<!DOCTYPE|<!ENTITY/i.test(xml))throw Error("External document definitions are not allowed.");
    const doc=new DOMParser().parseFromString(xml,"application/xml");
    if(doc.querySelector("parsererror"))throw Error("Invalid document XML.");
    return doc;
  }};
}

// Verify every archive entry with streaming expansion bounds before passing
// bytes to the separate visual engine. No untrusted document DOM is mounted
// in the authenticated application. No external Office conversion service.
async function preflightPresentation(bytes,signal){
  const zip=zipDirectory(bytes),limit=64*1024*1024;
  let total=0,media=0;
  for(const entry of zip.entries.values()){
    if(signal.aborted)throw Error("Preview closed.");
    total+=entry.length;
    if(entry.name.startsWith("ppt/media/"))media+=entry.length;
    if(total>limit||media>48*1024*1024||entry.length>16*1024*1024)throw Error("Presentation exceeds preview resource bounds.");
    const output=await zip.read(entry.name,16*1024*1024,limit);
    if(/\.(xml|rels)$/i.test(entry.name)){
      const xml=decoder.decode(output);
      if(/<!DOCTYPE|<!ENTITY/i.test(xml))throw Error("External document definitions are not supported.");
    }
    if(/(^|\/)vbaProject\.bin$/i.test(entry.name))throw Error("Macro-enabled presentations are not supported.");
  }
  const pres=await zipDirectory(bytes).xml("ppt/presentation.xml");
  const size=node(pres,"sldSz"),w=Number(size?.getAttribute("cx")),h=Number(size?.getAttribute("cy"));
  if(!Number.isSafeInteger(w)||!Number.isSafeInteger(h)||w<914400||h<914400||w>47625000||h>47625000||w/h<.25||w/h>4)throw Error("Slide dimensions exceed preview bounds.");
  const count=nodes(pres,"sldId").length;
  if(count<1||count>200)throw Error("Presentation preview supports up to 200 slides.");
  return w/h;
}
function PresentationPreview({bytes}){
  const [aspect,setAspect]=useState(null),[error,setError]=useState(""),[textView,setTextView]=useState(false);
  useEffect(()=>{
    const c=new AbortController();setAspect(null);setError("");setTextView(false);
    preflightPresentation(bytes,c.signal).then(a=>{if(!c.signal.aborted)setAspect(a);}).catch(e=>{if(!c.signal.aborted)setError(e.message||"Presentation could not be validated.");});
    return()=>c.abort();
  },[bytes]);
  if(textView)return <><div className="dz-center-row-actions"><button type="button" onClick={()=>setTextView(false)}>Visual view</button></div><OfficePreview bytes={bytes} kind="pptx"/></>;
  if(error)return <><p role="alert">{error}</p><button type="button" onClick={()=>setTextView(true)}>Open text fallback</button></>;
  if(!aspect)return <p role="status">Validating presentation…</p>;
  return <Suspense fallback={<p role="status">Loading slide renderer…</p>}><VisualPresentationPreview bytes={bytes} aspect={aspect} onFallback={()=>setTextView(true)}/></Suspense>;
}

function relationships(doc,base,allowed){
  const result=new Map();
  for(const r of nodes(doc,"Relationship")){
    if(r.getAttribute("TargetMode")==="External")continue;
    const raw=r.getAttribute("Target")||"";
    if(raw.includes("\\")||raw.includes("%")||raw.split("/").includes(".."))continue;
    const target=raw.startsWith("/")?raw.slice(1):base+raw;
    if(allowed.test(target))result.set(r.getAttribute("Id"),target);
  }
  return result;
}

async function openOffice(bytes,kind){
  const zip=zipDirectory(bytes);
  if(kind==="zip")return {kind,entries:[...zip.entries.values()].map(({name,length})=>({name,length}))};
  if(!zip.entries.has("[Content_Types].xml"))throw Error("Not a supported Office document.");
  if(kind==="docx"){
    const doc=await zip.xml("word/document.xml");
    const body=node(doc,"body");
    if(!body)throw Error("Word document body is unavailable.");
    const blocks=[];
    for(const child of Array.from(body.children).slice(0,200)){
      if(child.localName==="p")blocks.push({text:clipped(nodes(child,"t").map(n=>n.textContent).join(""),6000)});
      if(child.localName==="tbl")blocks.push({rows:nodes(child,"tr").slice(0,100).map(row=>nodes(row,"tc").slice(0,40).map(cell=>clipped(nodes(cell,"t").map(n=>n.textContent).join(" "))))});
    }
    return {kind,blocks};
  }
  if(kind==="pptx"){
    const [presentation,rels]=await Promise.all([zip.xml("ppt/presentation.xml"),zip.xml("ppt/_rels/presentation.xml.rels")]);
    const map=relationships(rels,"ppt/",/^ppt\/slides\/slide[0-9]+\.xml$/);
    const paths=nodes(presentation,"sldId").map(s=>map.get(relId(s))).filter(Boolean);
    if(!paths.length)throw Error("No readable slides.");
    return {kind,items:paths.slice(0,100).map((path,i)=>({name:"Slide "+(i+1),path})),async read(item){
      const doc=await zip.xml(item.path);
      return {text:nodes(doc,"p").slice(0,150).map(p=>clipped(nodes(p,"t").map(n=>n.textContent).join(""),4000)).filter(Boolean)};
    }};
  }
  const [book,rels]=await Promise.all([zip.xml("xl/workbook.xml"),zip.xml("xl/_rels/workbook.xml.rels")]);
  const map=relationships(rels,"xl/",/^xl\/worksheets\/[A-Za-z0-9_-]+\.xml$/);
  const items=nodes(book,"sheet").slice(0,100).map(s=>({name:clipped(s.getAttribute("name"),100),path:map.get(relId(s))})).filter(s=>s.path);
  if(!items.length)throw Error("No readable worksheets.");
  let shared=[];
  if(zip.entries.has("xl/sharedStrings.xml")){
    const doc=await zip.xml("xl/sharedStrings.xml");
    shared=nodes(doc,"si").slice(0,20000).map(si=>clipped(nodes(si,"t").map(t=>t.textContent).join("")));
  }
  return {kind,items,async read(item){
    const doc=await zip.xml(item.path),rows=[];
    for(const row of nodes(doc,"row")){
      const number=Number(row.getAttribute("r"));
      if(!Number.isSafeInteger(number)||number<1||number>100)continue;
      const values=Array(40).fill("");
      for(const cell of Array.from(row.children).filter(c=>c.localName==="c")){
        const addr=/^([A-Z]{1,3})([1-9][0-9]*)$/.exec(cell.getAttribute("r")||"");
        if(!addr||Number(addr[2])!==number)continue;
        let col=0;for(const char of addr[1])col=col*26+char.charCodeAt(0)-64;
        if(col<1||col>40)continue;
        const type=cell.getAttribute("t"),raw=node(cell,"v")?.textContent??"";
        let value=type==="s"?shared[Number(raw)]??"":type==="inlineStr"?nodes(cell,"t").map(t=>t.textContent).join(""):type==="b"?(raw==="1"?"TRUE":"FALSE"):raw;
        const formula=node(cell,"f")?.textContent;
        if(formula)value="="+formula+(value?" · cached: "+value:"");
        values[col-1]=clipped(value);
      }
      rows.push({number,values});
    }
    const width=Math.max(1,...rows.map(row=>row.values.reduce((n,v,i)=>v?i+1:n,0)));
    return {rows:rows.map(row=>({number:row.number,values:row.values.slice(0,width)})),width};
  }};
}

function BinaryTable({rows,columns}){
  return <div className="dz-preview-table" role="region" aria-label="Document data preview" tabIndex={0}><table>{columns&&<thead><tr><th>Row</th>{columns.map((c,i)=><th key={i}>{c}</th>)}</tr></thead>}<tbody>{rows.map((row,i)=><tr key={i}><th scope="row">{row.number??i+1}</th>{(row.values??row).map((v,j)=><td key={j}>{v}</td>)}</tr>)}</tbody></table></div>;
}

function OfficePreview({bytes,kind}){
  const [model,setModel]=useState(null),[part,setPart]=useState(null),[index,setIndex]=useState(0),[error,setError]=useState("");
  useEffect(()=>{let alive=true;setModel(null);setPart(null);setIndex(0);setError("");
    openOffice(bytes,kind).then(m=>{if(alive)setModel(m);}).catch(e=>{if(alive)setError(e.message||"Document preview unavailable.");});
    return()=>{alive=false;};
  },[bytes,kind]);
  useEffect(()=>{if(!model?.items?.length)return;let alive=true;setPart(null);setError("");
    model.read(model.items[index]).then(p=>{if(alive)setPart(p);}).catch(e=>{if(alive)setError(e.message||"Page unavailable.");});
    return()=>{alive=false;};
  },[model,index]);
  if(!model)return error?<p role="alert">{error}</p>:<p role="status">Opening document…</p>;
  if(kind==="zip")return <><p>Archive inventory · no files extracted or executed.</p><BinaryTable rows={model.entries.slice(0,200).map(e=>[e.name,String(e.length)+" bytes"])}/><small>Showing up to 200 of {model.entries.length} entries.</small></>;
  if(kind==="docx")return <div className="dz-preview-paper"><small>Text and table preview from the actual file. Layout, images and formatting may differ.</small>{model.blocks.map((b,i)=>b.rows?<BinaryTable key={i} rows={b.rows}/>:<p key={i}>{b.text}</p>)}<small>Up to 200 body blocks.</small></div>;
  const colName=i=>i<26?String.fromCharCode(65+i):"A"+String.fromCharCode(65+i-26);
  return <div className="dz-document-preview"><small>{kind==="xlsx"?"Read-only workbook cells. Formulas are displayed, never evaluated.":"Slide text from the actual file; visual layout and media are not rendered."}</small>
    <div className="dz-center-row-actions"><button type="button" disabled={!index} onClick={()=>setIndex(i=>i-1)}>Previous</button><select aria-label={kind==="xlsx"?"Worksheet":"Slide"} value={index} onChange={e=>setIndex(Number(e.target.value))}>{model.items.map((s,i)=><option key={i} value={i}>{s.name}</option>)}</select><button type="button" disabled={index+1>=model.items.length} onClick={()=>setIndex(i=>i+1)}>Next</button></div>
    {error?<p role="alert">{error}</p>:!part?<p role="status">Reading component…</p>:kind==="xlsx"?<><BinaryTable rows={part.rows} columns={Array.from({length:part.width},(_,i)=>colName(i))}/><small>First 100 rows and 40 columns.</small></>:<div className="dz-preview-slide">{part.text.map((text,i)=><p key={i}>{text}</p>)}</div>}
  </div>;
}

function PdfPreview({bytes}){
  const canvas=useRef(null);
  const [doc,setDoc]=useState(null),[page,setPage]=useState(1),[error,setError]=useState(""),[rendered,setRendered]=useState(false);
  useEffect(()=>{
    let alive=true,loading=null,timer=null;
    setDoc(null);setPage(1);setError("");setRendered(false);
    (async()=>{
      const [pdf,worker]=await Promise.all([import("pdfjs-dist"),import("pdfjs-dist/build/pdf.worker.min.mjs?url")]);
      if(!alive)return;
      pdf.GlobalWorkerOptions.workerSrc=worker.default;
      loading=pdf.getDocument({data:bytes.slice(),isEvalSupported:false,enableXfa:false,disableWorkerRendering:true,disableAutoFetch:true,disableStream:true,disableRange:true,useWasm:false,maxImageSize:16000000});
      loading.onPassword=()=>{if(alive)setError("Encrypted PDFs cannot be previewed.");void loading.destroy().catch(()=>{});};
      timer=setTimeout(()=>{if(alive){setError("PDF preview exceeded its loading time limit.");void loading.destroy().catch(()=>{});}},20000);
      const result=await loading.promise;
      clearTimeout(timer);
      if(alive){if(result.numPages<1||result.numPages>2000)throw Error("PDF page count exceeds preview bounds.");setDoc(result);}
    })().catch(()=>{if(alive)setError(old=>old||"PDF could not be opened. Download the original.");});
    return()=>{alive=false;clearTimeout(timer);if(loading)void loading.destroy().catch(()=>{});};
  },[bytes]);
  useEffect(()=>{
    if(!doc)return;
    let alive=true,task=null,timer=null;
    setRendered(false);setError("");
    (async()=>{
      const pdfPage=await doc.getPage(page);
      if(!alive||!canvas.current)return;
      const size=pdfPage.getViewport({scale:1});
      const scale=Math.min(2,1500/Math.max(size.width,size.height));
      if(!Number.isFinite(scale)||scale<=0)throw Error("Invalid PDF page dimensions.");
      const viewport=pdfPage.getViewport({scale});
      const target=canvas.current;target.width=Math.ceil(viewport.width);target.height=Math.ceil(viewport.height);
      task=pdfPage.render({canvas:target,viewport,annotationMode:0});
      timer=setTimeout(()=>{if(alive){task.cancel();setError("PDF page render exceeded its time limit.");}},20000);
      await task.promise;clearTimeout(timer);
      if(alive)setRendered(true);
    })().catch(()=>{if(alive)setError(old=>old||"This PDF page could not be rendered.");});
    return()=>{alive=false;clearTimeout(timer);task?.cancel();};
  },[doc,page]);
  return <div className="dz-pdf-preview">{doc&&<div className="dz-center-row-actions"><button type="button" disabled={page===1} onClick={()=>setPage(p=>p-1)}>Previous page</button><span>Page {page} of {doc.numPages}</span><button type="button" disabled={page===doc.numPages} onClick={()=>setPage(p=>p+1)}>Next page</button></div>}{error?<p role="alert">{error}</p>:!rendered&&<p role="status">Rendering PDF page…</p>}<canvas ref={canvas} aria-label={"PDF page "+page} hidden={!rendered}/><small>Read-only page rendering. Interactive annotations and scripting are disabled.</small></div>;
}

export function BinaryArtifactPreview({bytes,kind}){
  return kind==="pdf"?<PdfPreview bytes={bytes}/>:kind==="pptx"?<PresentationPreview bytes={bytes}/>:<OfficePreview bytes={bytes} kind={kind}/>;
}
