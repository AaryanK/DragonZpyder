import React,{useEffect,useRef,useState} from "react";

// The renderer is loaded lazily as trusted build-time source, never from a
// third-party URL. It executes in an opaque sandboxed frame with no network,
// parent DOM, storage, popups, downloads, or same-origin privileges.
const json=value=>JSON.stringify(value).replace(/</g,"\\u003c").replace(/\u2028/g,"\\u2028").replace(/\u2029/g,"\\u2029");
function frameDocument(source,token){
  const bootstrap=String.raw`
const channel=TOKEN, root=document.getElementById("slide"), send=(type,extra={})=>parent.postMessage({channel,type,...extra},"*");
let viewer=null,busy=false,started=false,nodeErrors=0;
document.addEventListener("click",e=>{if(e.target.closest?.("a,button,input,video,audio")){e.preventDefault();e.stopImmediatePropagation();}},true);
document.addEventListener("submit",e=>e.preventDefault(),true);
async function boot(buffer){
  const url=URL.createObjectURL(new Blob([SOURCE],{type:"text/javascript"}));
  try{
    const {PptxViewer}=await import(url);
    viewer=await PptxViewer.open(buffer,root,{renderMode:"slide",fitMode:"contain",lazyMedia:true,lazySlides:true,pdfjs:false,
      zipLimits:{maxEntries:2048,maxEntryUncompressedBytes:16*1024*1024,maxTotalUncompressedBytes:64*1024*1024,maxMediaBytes:48*1024*1024,maxConcurrency:2},
      onNodeError:()=>{nodeErrors++;},onSlideError:()=>{nodeErrors++;}});
    if(!Number.isInteger(viewer.slideCount)||viewer.slideCount<1||viewer.slideCount>200)throw Error("Invalid slide count");
    if(!Number.isFinite(viewer.slideWidth)||!Number.isFinite(viewer.slideHeight)||viewer.slideWidth<=0||viewer.slideHeight<=0||viewer.slideWidth>5000||viewer.slideHeight>5000)throw Error("Invalid slide dimensions");
    send("opened",{count:viewer.slideCount,warnings:nodeErrors});
  }finally{URL.revokeObjectURL(url);}
}
window.addEventListener("message",async e=>{
  if(e.source!==parent||e.data?.channel!==channel||busy)return;
  const m=e.data;
  if(m.type==="load"&&!started&&m.buffer instanceof ArrayBuffer&&m.buffer.byteLength<=10*1024*1024){
    started=true;busy=true;
    try{await boot(m.buffer);}catch{send("error");}finally{busy=false;}
  }else if(m.type==="page"&&viewer&&Number.isInteger(m.index)&&m.index>=0&&m.index<viewer.slideCount){
    busy=true;nodeErrors=0;
    try{await viewer.goToSlide(m.index);send("page",{index:m.index,warnings:nodeErrors});}catch{send("error");}finally{busy=false;}
  }
});
window.addEventListener("pagehide",()=>viewer?.destroy(),{once:true});
send("ready");
`;
  const script=bootstrap.replace("TOKEN",()=>json(token)).replace("SOURCE",()=>json(source));
  return '<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'nonce-'+token+'\' blob:; style-src \'unsafe-inline\'; img-src data: blob:; font-src data: blob:; connect-src \'none\'; media-src \'none\'; object-src \'none\'; frame-src \'none\'; form-action \'none\'; base-uri \'none\'"><style>html,body{margin:0;width:100%;height:100%;overflow:hidden;background:#fff}#slide{width:100%;height:100%;overflow:hidden;pointer-events:none}</style></head><body><div id="slide"></div><script nonce="'+token+'" type="module">'+script+'</script></body></html>';
}
export default function VisualPresentationPreview({bytes,aspect,onFallback}){
  const iframe=useRef(null),shell=useRef(null),channel=useRef(""),pending=useRef(null),timer=useRef(null);
  const [html,setHtml]=useState(""),[count,setCount]=useState(0),[page,setPage]=useState(0),[busy,setBusy]=useState(true),[error,setError]=useState(""),[warnings,setWarnings]=useState(0);
  useEffect(()=>{
    let alive=true,loaded=false;
    const token=crypto.randomUUID().replaceAll("-","");
    channel.current=token;pending.current=null;
    setHtml("");setCount(0);setPage(0);setBusy(true);setError("");setWarnings(0);
    const stop=()=>{clearTimeout(timer.current);setBusy(false);setError("Visual slide rendering unavailable. Open the text fallback or download the original.");setHtml("");};
    const arm=()=>{clearTimeout(timer.current);timer.current=setTimeout(()=>{if(alive)stop();},30000);};
    const receive=e=>{
      if(!alive||e.source!==iframe.current?.contentWindow||e.origin!=="null"||e.data?.channel!==token)return;
      const m=e.data;
      if(m.type==="ready"&&!loaded){
        loaded=true;arm();const copy=bytes.slice().buffer;
        iframe.current.contentWindow.postMessage({channel:token,type:"load",buffer:copy},"*",[copy]);
      }else if(m.type==="opened"&&loaded&&Number.isInteger(m.count)&&m.count>0&&m.count<=200){
        clearTimeout(timer.current);setCount(m.count);setWarnings(Number.isSafeInteger(m.warnings)?Math.max(0,m.warnings):0);setBusy(false);
      }else if(m.type==="page"&&m.index===pending.current){
        clearTimeout(timer.current);pending.current=null;setPage(m.index);setWarnings(Number.isSafeInteger(m.warnings)?Math.max(0,m.warnings):0);setBusy(false);
      }else if(m.type==="error")stop();
    };
    window.addEventListener("message",receive);
    arm();
    import("../node_modules/@aiden0z/pptx-renderer/dist/aiden0z-pptx-renderer.browser.es.js?raw")
      .then(({default:source})=>{if(alive)setHtml(frameDocument(source,token));})
      .catch(()=>{if(alive)stop();});
    return()=>{alive=false;clearTimeout(timer.current);window.removeEventListener("message",receive);channel.current="";};
  },[bytes]);
  const go=index=>{
    if(busy||pending.current!==null||!iframe.current||index<0||index>=count||index===page)return;
    pending.current=index;setBusy(true);clearTimeout(timer.current);
    timer.current=setTimeout(()=>{setBusy(false);setError("Slide rendering timed out. Open the text fallback or download the original.");setHtml("");},30000);
    iframe.current.contentWindow.postMessage({channel:channel.current,type:"page",index},"*");
  };
  const fullscreen=async()=>{
    try{if(document.fullscreenElement===shell.current)await document.exitFullscreen();else await shell.current?.requestFullscreen();}
    catch{setWarnings(w=>Math.max(w,1));}
  };
  return <section ref={shell} className="dz-presentation-viewer" aria-label="Visual PowerPoint preview" onKeyDown={e=>{if(e.target.tagName==="SELECT")return;if(e.key==="ArrowLeft"){e.preventDefault();go(page-1);}if(e.key==="ArrowRight"){e.preventDefault();go(page+1);}}}>
    <header className="dz-presentation-toolbar">
      <div><strong>Presentation preview</strong><small>{count?count+" slides · Original layout":"Opening presentation"}</small></div>
      <div className="dz-presentation-actions">
        <button type="button" onClick={()=>go(page-1)} disabled={busy||!page||!!error} aria-label="Previous slide">‹</button>
        <select aria-label="Slide" value={page} disabled={busy||!count||!!error} onChange={e=>go(Number(e.target.value))}>{Array.from({length:count||1},(_,i)=><option value={i} key={i}>Slide {i+1}</option>)}</select>
        <button type="button" onClick={()=>go(page+1)} disabled={busy||page+1>=count||!!error} aria-label="Next slide">›</button>
        <button type="button" disabled={!count||!!error} onClick={fullscreen}>Full screen</button>
      </div>
    </header>
    {error?<p role="alert">{error}</p>:<div className="dz-presentation-stage" style={{aspectRatio:aspect,"--dz-presentation-ratio":aspect}}>
      {html&&<iframe ref={iframe} srcDoc={html} title="Rendered PowerPoint slide" sandbox="allow-scripts" referrerPolicy="no-referrer" tabIndex={-1}/>}
      {busy&&<div className="dz-presentation-loading" role="status">Rendering slide…</div>}
    </div>}
    <footer className="dz-presentation-footer"><small>{warnings?"Some slide elements may be approximate or unsupported. ":""}Static visual preview · Fonts and advanced effects may differ.</small><button type="button" onClick={onFallback}>Text view</button></footer>
  </section>;
}
