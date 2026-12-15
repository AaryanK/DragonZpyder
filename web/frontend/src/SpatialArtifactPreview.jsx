import React from "react";
import {inspectSTL,spatialCommand,spatialViewAction,meshDisplayTransform,meshSourcePoint,meshPointDistance,meshSection,handGestureStep,packPreviewMeshes,parse3DXMLRepresentation,parse3DXMLPackage} from "./spatial-mesh.js";
import {zipDirectory} from "./BinaryArtifactPreview.jsx";
import {buildBoxStep,verifyBoxBounds,buildPolygonPrism,verifyPrismReadback} from "./cad-box.js";

export function CadBoxAuthor(){
 const [input,setInput]=React.useState(["100","60","30"]),[job,setJob]=React.useState(null),[preview,setPreview]=React.useState(null),[notice,setNotice]=React.useState(""),[url,setUrl]=React.useState("");
 const [mode,setMode]=React.useState("box"),[sketch,setSketch]=React.useState("0,0\n100,0\n100,30\n50,30\n50,60\n0,60");
 const serial=React.useRef(0);
 React.useEffect(()=>{
  if(!job)return;
  let active=true,worker=null,timer=null,download=null;
  const fail=message=>{if(active){setNotice(message);setPreview(null);setUrl("");}};
  try{
   worker=new Worker("/assets/cad-occt-0.0.23/dz-cad-worker-v1.js");
   timer=window.setTimeout(()=>{worker.terminate();fail("Local STEP verification timed out. Nothing exported.");},30000);
   worker.onerror=()=>{clearTimeout(timer);worker.terminate();fail("Local CAD kernel unavailable. Nothing exported.");};
   worker.onmessage=e=>{
    clearTimeout(timer);worker.terminate();if(!active)return;
    try{
     if(e.data?.ok!==true)throw Error(e.data?.error||"Local CAD import failed");
     const converted=packPreviewMeshes(e.data.meshes),meta=inspectSTL(converted.bytes);
     if(job.prism?!verifyPrismReadback(meta,converted.bytes,job.prism):!verifyBoxBounds(meta,job.dimensions))throw Error("Imported geometry does not match the authored bounds or volume");
     download=URL.createObjectURL(new Blob([job.bytes],{type:"model/step"}));
     setUrl(download);setPreview(converted);setNotice(job.prism?"STEP kernel import, bounds and tessellated volume verified.":"STEP kernel import and dimension readback verified. Export the new solid below.");
    }catch(error){fail(String(error.message||"STEP verification failed").slice(0,300));}
   };
   const copy=job.bytes.slice();worker.postMessage({bytes:copy},[copy.buffer]);
  }catch(error){fail("Could not start local CAD verification.");}
  return()=>{active=false;if(timer!==null)clearTimeout(timer);worker?.terminate();if(download)URL.revokeObjectURL(download);};
 },[job]);
 const clear=()=>{setJob(null);setPreview(null);setUrl("");setNotice("");};
 const edit=(index,value)=>{clear();setInput(old=>old.map((v,i)=>i===index?value:v));};
 function generate(e){
  e.preventDefault();setPreview(null);setUrl("");setJob(null);
  try{
   if(mode==="polygon"){
    if(!input[2].trim()||sketch.length>4096)throw Error("Enter a bounded sketch and extrusion height.");
    const profile=sketch.trim().split(/\r?\n/).map(row=>{
     const cells=row.split(",").map(v=>v.trim());
     if(cells.length!==2||cells.some(v=>!/^[-+]?(?:\d+(?:\.\d{1,3})?|\.\d{1,3})$/.test(v)))throw Error("Use one X,Y coordinate pair per line, in millimetres.");
     return cells.map(Number);
    });
    const prism=buildPolygonPrism(profile,Number(input[2]));
    setJob({id:++serial.current,prism,bytes:prism.bytes,filename:"polygon-prism.step"});
   }else{
    if(input.some(v=>!v.trim()))throw Error("Enter all three dimensions.");
    const dimensions=input.map(Number),bytes=buildBoxStep(dimensions);
    setJob({id:++serial.current,dimensions,bytes,filename:"rectangular-prism.step"});
   }
   setNotice("Verifying generated STEP with the local kernel…");
  }catch(error){setNotice(error.message);}
 }
 return <section aria-label="Rectangular solid authoring" className="dz-center-detail"><h3>Parametric solid authoring</h3>
 <p>Author a rectangular solid or extrude a closed, simple polygon sketch. Original files remain unchanged. Export requires local Open CASCADE readback.</p>
 <label>Solid type<select value={mode} onChange={e=>{clear();setMode(e.target.value);}}><option value="box">Rectangular prism</option><option value="polygon">Extruded polygon</option></select></label>
 <form onSubmit={generate}>{mode==="polygon"&&<><label>Polygon sketch (X,Y in mm)<textarea rows={7} maxLength={4096} value={sketch} onChange={e=>{clear();setSketch(e.target.value);}}/></label><p>One coordinate pair per line, 3–32 vertices. The last edge closes automatically. Concave outlines are supported; self-intersections, holes and curves are not.</p></>}
 {["X length","Y width","Z height"].map((label,i)=>(mode==="box"||i===2)&&<label key={label}>{label} (mm)<input type="number" required min=".01" max="100000" step=".001" value={input[i]} onChange={e=>edit(i,e.target.value)}/></label>)}<button type="submit">Generate and verify STEP</button></form>
 <p role="status">{notice}</p>
 {preview&&job&&url&&<>{job.prism&&<p>Authored volume: {Number(job.prism.volume.toPrecision(9))} mm³ · {job.prism.vertexCount} sketch vertices.</p>}<a href={url} download={job.filename}>Download verified STEP</a><SpatialArtifactPreview key={job.id} bytes={preview.bytes} source={{label:"Authored planar solid · verified STEP preview",units:"mm"}} parts={preview.parts}/></>}
 </section>;
}


export function LocalCommandControls({ready,dispatch,parse,labels,scope=null}){
 const [text,setText]=React.useState(""),[status,setStatus]=React.useState(""),[listening,setListening]=React.useState(false);
 const active=React.useRef(null),mounted=React.useRef(false),readyRef=React.useRef(ready),send=React.useRef(dispatch);
 readyRef.current=ready;send.current=dispatch;
 const stop=()=>{const flight=active.current;active.current=null;try{flight?.recognizer?.abort();}catch{}if(mounted.current)setListening(false);};
 React.useEffect(()=>{
  mounted.current=true;
  const hidden=()=>{if(document.visibilityState!=="visible")stop();};
  document.addEventListener("visibilitychange",hidden);
  return()=>{mounted.current=false;document.removeEventListener("visibilitychange",hidden);stop();};
 },[]);
 React.useEffect(()=>{if(!ready)stop();return()=>stop();},[ready,scope]);
 function run(value){
  const action=parse(value);
  if(!readyRef.current||!mounted.current||document.visibilityState!=="visible")return;
  if(!action){setStatus(labels.unsupported);return;}
  const applied=send.current(action);setStatus(applied===false?labels.unavailable:labels.applied);
 }
 async function listen(){
  if(!readyRef.current||active.current||document.visibilityState!=="visible")return;
  const Recognition=window.SpeechRecognition||window.webkitSpeechRecognition;
  if(typeof Recognition?.available!=="function"||!("processLocally" in Recognition.prototype)){setStatus("On-device speech recognition is unavailable. Use the text or keyboard controls.");return;}
  const flight={recognizer:null};active.current=flight;setListening(true);setStatus("Checking installed on-device English speech support…");
  try{
   const availability=await Recognition.available({langs:["en-US"],processLocally:true});
   if(active.current!==flight||!readyRef.current)return;
   if(availability!=="available")throw Error("An installed on-device English speech pack is required.");
   const recognizer=new Recognition();flight.recognizer=recognizer;recognizer.lang="en-US";recognizer.processLocally=true;recognizer.continuous=false;recognizer.interimResults=false;recognizer.maxAlternatives=1;
   const current=()=>active.current===flight&&mounted.current&&readyRef.current&&document.visibilityState==="visible";
   recognizer.onresult=e=>{if(current()&&e.results?.[e.resultIndex]?.isFinal)run(e.results[e.resultIndex][0].transcript);};
   recognizer.onerror=()=>{if(current())setStatus("Local speech was unavailable or permission was denied. No cloud fallback.");};
   recognizer.onend=()=>{if(active.current===flight){active.current=null;if(mounted.current)setListening(false);}};
   if(current()){setStatus("Listening on this device for one local command…");recognizer.start();}
  }catch(error){if(active.current===flight){stop();setStatus(String(error.message||"Local speech unavailable."));}}
 }
 return <fieldset disabled={!ready}><legend>{labels.legend}</legend>
 <p>Use a typed command or optional on-device English speech. No transcript is sent to the agent. Speech starts only when requested, never falls back to cloud recognition, and stops when hidden.</p>
 <form onSubmit={e=>{e.preventDefault();run(text);}}><label>{labels.input}<input value={text} maxLength={64} onChange={e=>setText(e.target.value)} placeholder={labels.placeholder}/></label><button type="submit">{labels.apply}</button></form>
 <button type="button" onClick={()=>{if(listening){stop();setStatus("Local speech stopped.");}else void listen();}}>{listening?"Stop local speech":labels.speak}</button>
 <small>{labels.help}</small><p role="status" aria-label={labels.status}>{status}</p>
 </fieldset>;
}

function SpatialCommandControls({ready,dispatch}){
 return <LocalCommandControls ready={ready} dispatch={dispatch} parse={spatialCommand} labels={{legend:"Local camera commands",input:"Camera command",placeholder:"Rotate left",apply:"Apply camera command",speak:"Speak camera command",help:"Rotate or pan left/right/up/down; zoom in/out; reset view; toggle wireframe.",status:"Camera command status",unsupported:"Unsupported camera command. Use one of the listed phrases.",unavailable:"Camera action unavailable.",applied:"Applied local camera action."}}/>;
}

function HandGestureControls({ready,dispatch}){
 const [enabled,setEnabled]=React.useState(false),[mode,setMode]=React.useState("rotate"),[status,setStatus]=React.useState("Camera off");
 const video=React.useRef(null),currentMode=React.useRef(mode),send=React.useRef(dispatch);
 currentMode.current=mode;send.current=dispatch;
 React.useEffect(()=>{if(!ready)setEnabled(false);},[ready]);
 React.useEffect(()=>{
  if(!enabled||!ready)return;
  let active=true,model=null,stream=null,frame=0,anchor=null,last=-Infinity,lastVideo=-1,lastMode=currentMode.current;
  const stop=()=>{active=false;cancelAnimationFrame(frame);stream?.getTracks().forEach(t=>t.stop());if(video.current)video.current.srcObject=null;model?.close();model=null;};
  const hide=()=>{if(document.visibilityState!=="visible"){stop();setEnabled(false);setStatus("Camera stopped when the page was hidden.");}};
  document.addEventListener("visibilitychange",hide);
  setStatus("Loading local hand tracking…");
  (async()=>{
   try{
    if(!navigator.mediaDevices?.getUserMedia)throw Error("Camera unavailable");
    const {FilesetResolver,HandLandmarker}=await import("@mediapipe/tasks-vision");
    if(!active)return;
    const assets="/assets/vision-0.10.21-fbc2a300";
    const vision=await FilesetResolver.forVisionTasks(assets);
    if(!active)return;
    const loaded=await HandLandmarker.createFromOptions(vision,{baseOptions:{modelAssetPath:assets+"/hand_landmarker.task",delegate:"CPU"},runningMode:"VIDEO",numHands:1,minHandDetectionConfidence:.65,minHandPresenceConfidence:.65,minTrackingConfidence:.65});
    if(!active){loaded.close();return;}model=loaded;
    const captured=await navigator.mediaDevices.getUserMedia({audio:false,video:{width:{ideal:640},height:{ideal:480},facingMode:"user"}});
    if(!active){captured.getTracks().forEach(t=>t.stop());return;}stream=captured;
    for(const track of stream.getVideoTracks())track.addEventListener("ended",()=>{if(active){stop();setEnabled(false);setStatus("Camera permission or stream ended.");}},{once:true});
    const el=video.current;if(!el)throw Error("Camera preview unavailable");el.srcObject=stream;await el.play();
    if(!active)return;setStatus("Camera active. Pinch thumb and index finger, then move.");
    function tick(now){
     if(!active)return;
     try{
      if(now-last>=125&&el.readyState>=2&&el.currentTime!==lastVideo){
       last=now;lastVideo=el.currentTime;
       if(currentMode.current!==lastMode){anchor=null;lastMode=currentMode.current;}
       const result=model.detectForVideo(el,now);
       const step=handGestureStep(anchor,result.landmarks?.[0],currentMode.current);
       anchor=step.anchor;if(step.action)send.current(step.action);
      }
      frame=requestAnimationFrame(tick);
     }catch{stop();setEnabled(false);setStatus("Local hand tracking stopped after an error.");}
    }
    frame=requestAnimationFrame(tick);
   }catch{if(active){stop();setEnabled(false);setStatus("Camera or local hand tracking unavailable. Use keyboard or pointer controls.");}}
  })();
  return()=>{document.removeEventListener("visibilitychange",hide);stop();};
 },[enabled,ready]);
 return <fieldset disabled={!ready}><legend>Webcam hand controls</legend>
 <p>Optional local hand-landmark processing. No camera or microphone starts until you choose Start. Frames are processed in this browser, not sent by DragonZpyder to its agent or server. Camera stops when hidden or closed.</p>
 <label>Gesture action <select value={mode} onChange={e=>setMode(e.target.value)}><option value="rotate">Rotate</option><option value="pan">Pan</option><option value="zoom">Zoom</option></select></label>
 <button type="button" onClick={()=>{if(enabled){setEnabled(false);setStatus("Camera off");}else setEnabled(true);}}>{enabled?"Stop hand tracking":"Start hand tracking"}</button>
 <video ref={video} muted playsInline autoPlay hidden={!enabled} aria-label="Local camera preview" style={{width:"min(100%,240px)",transform:"scaleX(-1)"}}/>
 <p role="status" aria-label="Hand tracking status">{status}</p><small>Hold a pinch to move the camera; release to stop. For zoom, move up or down. Ordinary controls remain available.</small></fieldset>;
}

export function CadArtifactPreview({bytes,kind}){
 const [result,setResult]=React.useState(null),[error,setError]=React.useState("");
 React.useEffect(()=>{
  let active=true,worker=null,timer=null;
  setResult(null);setError("");
  const fail=e=>{if(active)setError(String(e?.message||"CAD preview unavailable").slice(0,300));};
  if(kind==="step"||kind==="stp"){
   try{
    worker=new Worker("/assets/cad-occt-0.0.23/dz-cad-worker-v1.js");
    timer=window.setTimeout(()=>{worker.terminate();fail(Error("CAD conversion exceeded 30 seconds."));},30000);
    worker.onerror=()=>{window.clearTimeout(timer);worker.terminate();fail(Error("Local CAD kernel unavailable."));};
    worker.onmessage=e=>{
     window.clearTimeout(timer);worker.terminate();
     if(!active)return;
     try{if(e.data?.ok!==true)throw Error(e.data?.error||"CAD conversion failed");setResult({...packPreviewMeshes(e.data.meshes),source:{label:"STEP · Open CASCADE tessellation",units:"mm",parts:null}});}catch(err){fail(err);}
    };
    const copy=bytes.slice();worker.postMessage({bytes:copy},[copy.buffer]);
   }catch(e){fail(e);}
  }else{
   (async()=>{
    try{
     let model;
     if(bytes[0]===0x50&&bytes[1]===0x4b)model=await parse3DXMLPackage(zipDirectory(bytes));
     else{
      if(bytes.length>2*1024*1024)throw Error("XML representation exceeds preview limit");
      const xml=new TextDecoder("utf-8",{fatal:true}).decode(bytes);
      if(/<!DOCTYPE|<!ENTITY/i.test(xml))throw Error("External document definitions are not allowed");
      const doc=new DOMParser().parseFromString(xml,"application/xml");
      if(doc.querySelector("parsererror")||doc.getElementsByTagNameNS("*","ProductStructure").length)throw Error("Standalone representation required; assembly must be in its 3DXML archive");
      model=packPreviewMeshes(parse3DXMLRepresentation(doc));
     }
     if(active)setResult({...model,source:{label:"3DXML · source tessellation",units:"unspecified"}});
    }catch(e){fail(e);}
   })();
  }
  return()=>{active=false;if(timer!==null)window.clearTimeout(timer);worker?.terminate();};
 },[bytes,kind]);
 if(error)return <p role="alert">{error} Original CAD file retained; exact or unsupported geometry requires an appropriate CAD application.</p>;
 if(!result)return <p role="status">Preparing local CAD geometry…</p>;
 return <SpatialArtifactPreview bytes={result.bytes} source={result.source} parts={result.parts}/>;
}

export function SpatialArtifactPreview({bytes,source=null,parts=null}){
 const canvas=React.useRef(null),action=React.useRef(null),instructions=React.useId();
 const [status,setStatus]=React.useState("Preparing mesh preview…"),[ready,setReady]=React.useState(false),[wire,setWire]=React.useState(false);
 const [section,setSection]=React.useState({enabled:false,axis:"Z",fraction:.5}),[measuring,setMeasuring]=React.useState(false),[points,setPoints]=React.useState([]),[isolated,setIsolated]=React.useState("");
 const result=React.useMemo(()=>{try{return {meta:inspectSTL(bytes)};}catch(e){return {error:e.message};}},[bytes]);
 React.useEffect(()=>{
  if(!result.meta)return;
  let active=true,dispose=()=>{};
  setReady(false);setWire(false);setSection({enabled:false,axis:"Z",fraction:.5});setMeasuring(false);setPoints([]);setIsolated("");setStatus("Preparing mesh preview…");
  (async()=>{
   let renderer,geometry,material,controls,observer,pick,markerGeometry,markerMaterial,lineGeometry,lineMaterial;
   const el=canvas.current;
   const lost=e=>{e.preventDefault();if(active){setReady(false);setStatus("Graphics context lost. Close and reopen the preview.");}};
   dispose=()=>{action.current=null;observer?.disconnect();controls?.dispose();geometry?.dispose();material?.dispose();renderer?.dispose();markerGeometry?.dispose();markerMaterial?.dispose();lineGeometry?.dispose();lineMaterial?.dispose();el?.removeEventListener("webglcontextlost",lost);if(pick)el?.removeEventListener("click",pick);};
   try{
    const [THREE,{STLLoader},{OrbitControls}]=await Promise.all([import("three"),import("three/addons/loaders/STLLoader.js"),import("three/addons/controls/OrbitControls.js")]);
    if(!active||!el)return;
    geometry=new STLLoader().parse(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength));
    if(geometry.getAttribute("position")?.count!==result.meta.triangles*3)throw Error("Mesh loader readback mismatch.");
    geometry.computeVertexNormals();
    const transform=meshDisplayTransform(result.meta),{center,scale}=transform;
    geometry.translate(-center[0],-center[1],-center[2]);geometry.scale(scale,scale,scale);
    material=new THREE.MeshStandardMaterial({color:0x7ba6cb,roughness:.75,metalness:.08,side:THREE.DoubleSide});
    const scene=new THREE.Scene();scene.background=new THREE.Color(0x192532);
    const surface=new THREE.Mesh(geometry,material);scene.add(surface);
    const selected=new THREE.Group();scene.add(selected);
    markerGeometry=new THREE.SphereGeometry(.025,12,8);markerMaterial=new THREE.MeshBasicMaterial({color:0xffb74d,depthTest:false});
    lineGeometry=new THREE.BufferGeometry();lineMaterial=new THREE.LineBasicMaterial({color:0xffb74d,depthTest:false});
    const distanceLine=new THREE.Line(lineGeometry,lineMaterial);distanceLine.visible=false;distanceLine.renderOrder=10;scene.add(distanceLine);
    const ray=new THREE.Raycaster(),pointer=new THREE.Vector2();let measureMode=false,picked=[];
    scene.add(new THREE.HemisphereLight(0xffffff,0x526274,2.2));
    const key=new THREE.DirectionalLight(0xffffff,2);key.position.set(3,4,5);scene.add(key);
    const camera=new THREE.PerspectiveCamera(45,1,.02,100);camera.position.set(3,2,3);
    renderer=new THREE.WebGLRenderer({canvas:el,antialias:true,powerPreference:"low-power"});
    renderer.setPixelRatio(Math.min(1.5,window.devicePixelRatio||1));renderer.localClippingEnabled=true;
    controls=new OrbitControls(camera,el);controls.enableDamping=false;controls.minDistance=.5;controls.maxDistance=20;
    const render=()=>{if(active)renderer.render(scene,camera);};
    controls.addEventListener("change",render);
    const resize=()=>{if(!active)return;const width=Math.max(1,Math.min(1600,el.clientWidth||640)),height=Math.max(1,Math.min(1000,el.clientHeight||360));renderer.setSize(width,height,false);camera.aspect=width/height;camera.updateProjectionMatrix();render();};
    observer=new ResizeObserver(resize);observer.observe(el);
    el.addEventListener("webglcontextlost",lost);
    function clearPoints(){picked=[];selected.clear();distanceLine.visible=false;setPoints([]);render();}
    pick=e=>{
      if(!active||!measureMode)return;
      const bounds=el.getBoundingClientRect();if(!bounds.width||!bounds.height)return;
      pointer.set((e.clientX-bounds.left)/bounds.width*2-1,-(e.clientY-bounds.top)/bounds.height*2+1);
      ray.setFromCamera(pointer,camera);
      const hit=ray.intersectObject(surface,false).find(h=>!material.clippingPlanes?.some(p=>p.distanceToPoint(h.point)<-1e-8));
      if(!hit)return;
      if(picked.length===2)clearPoints();
      picked.push(hit.point.clone());const marker=new THREE.Mesh(markerGeometry,markerMaterial);marker.position.copy(hit.point);marker.renderOrder=10;selected.add(marker);
      if(picked.length===2){lineGeometry.setFromPoints(picked);distanceLine.visible=true;}
      setPoints(picked.map(p=>meshSourcePoint(p.toArray(),transform)));render();
    };
    el.addEventListener("click",pick);
    action.current=(kind,payload)=>{
      if(!active)return;
      if(kind==="isolate"){
        const part=payload===""?null:parts?.[Number(payload)];
        if(payload!==""&&!part)return;
        geometry.setDrawRange(part?part.start*3:0,part?part.count*3:result.meta.triangles*3);setIsolated(payload);clearPoints();render();return;
      }
      if(kind==="section"){
        const plane=payload?.enabled?meshSection(result.meta,payload.axis,payload.fraction):null;
        if(payload?.enabled&&!plane)return;
        material.clippingPlanes=plane?[new THREE.Plane(new THREE.Vector3(...plane.normal),plane.constant)]:[];material.needsUpdate=true;
        clearPoints();setSection(payload);render();return;
      }
      if(kind==="measure"){measureMode=!measureMode;controls.enabled=!measureMode;setMeasuring(measureMode);render();return;}
      if(kind==="clear_measure"){clearPoints();return;}
      if(kind==="reset"){controls.reset();render();return;}
      if(kind==="wireframe"){material.wireframe=!material.wireframe;setWire(material.wireframe);render();return;}
      const spherical=new THREE.Spherical().setFromVector3(camera.position.clone().sub(controls.target));
      const next=spatialViewAction({azimuth:spherical.theta,elevation:Math.PI/2-spherical.phi,distance:spherical.radius,target:controls.target.toArray()},kind);
      if(!next)return;
      if(next.target)controls.target.set(...next.target);
      camera.position.copy(new THREE.Vector3().setFromSpherical(new THREE.Spherical(next.distance,Math.PI/2-next.elevation,next.azimuth)).add(controls.target));
      controls.update();render();
    };
    controls.update();controls.saveState();resize();setReady(true);setStatus("Interactive mesh preview ready.");
   }catch(e){dispose();if(active){setReady(false);setStatus("Interactive graphics unavailable; mesh metadata remains available.");}}
  })();
  return()=>{active=false;dispose();};
 },[bytes,result,parts]);
 if(result.error)return <p role="alert">{result.error} Original file retained. Download it for another compatible viewer.</p>;
 const meta=result.meta,fmt=v=>new Intl.NumberFormat(undefined,{maximumSignificantDigits:7}).format(v),plane=meshSection(meta,section.axis,section.fraction);
 const distance=points.length===2?meshPointDistance(points[0],points[1]):null;
 const keyboard=e=>{
  if(!ready||e.altKey||e.ctrlKey||e.metaKey)return;
  const arrows={ArrowLeft:"left",ArrowRight:"right",ArrowUp:"up",ArrowDown:"down"};
  const kind=arrows[e.key]?(e.shiftKey?"pan_":"rotate_")+arrows[e.key]:e.key==="+"||e.key==="="?"zoom_in":e.key==="-"?"zoom_out":e.key==="Home"?"reset":null;
  if(kind){e.preventDefault();action.current?.(kind);}
 };
 return <section aria-label="Spatial mesh inspector" style={{display:"grid",gap:12,minWidth:0}}>
 <p>{source?.label||((meta.format==="binary"?"Binary":"ASCII")+" STL")} · {meta.triangles.toLocaleString()} triangles · {source?.units==="mm"?"kernel output in millimetres":"source units unspecified"}. Visualization mesh only; not authoritative CAD geometry.</p>
 {parts?.length>0&&<label>Assembly component <select disabled={!ready} value={isolated} onChange={e=>action.current?.("isolate",e.target.value)}><option value="">Show all components</option>{parts.map((part,i)=><option key={i} value={String(i)}>{part.path?part.path+" / ":""}{part.name} ({part.count} triangles)</option>)}</select></label>}
 <canvas ref={canvas} tabIndex={ready?0:-1} onKeyDown={keyboard} aria-label="Interactive three-dimensional mesh" aria-describedby={instructions} aria-keyshortcuts="ArrowLeft ArrowRight ArrowUp ArrowDown Shift+ArrowLeft Shift+ArrowRight Shift+ArrowUp Shift+ArrowDown + - Home" style={{width:"100%",height:"clamp(220px,44vh,480px)",display:"block",background:"#192532",borderRadius:8,touchAction:"none"}}/>
 <p role="status" aria-label="Mesh preview status">{status}</p>
 <div className="dz-center-row-actions">{[["rotate_left","Rotate left"],["rotate_right","Rotate right"],["rotate_up","Rotate up"],["rotate_down","Rotate down"],["zoom_in","Zoom in"],["zoom_out","Zoom out"],["pan_left","Pan left"],["pan_right","Pan right"],["pan_up","Pan up"],["pan_down","Pan down"],["reset","Reset view"]].map(([id,label])=><button type="button" key={id} disabled={!ready} onClick={()=>action.current?.(id)}>{label}</button>)}<button type="button" aria-pressed={wire} disabled={!ready} onClick={()=>action.current?.("wireframe")}>Wireframe</button></div>
 <p id={instructions}>Drag to orbit, scroll or pinch to zoom, and right-drag or use two-finger gestures to pan. With the canvas focused, use arrow keys to rotate, Shift plus arrows to pan, plus/minus to zoom, or Home to reset. All camera actions also have buttons.</p>
 <HandGestureControls ready={ready} dispatch={kind=>action.current?.(kind)}/>
 <SpatialCommandControls ready={ready} dispatch={kind=>action.current?.(kind)}/>
 <fieldset disabled={!ready}><legend>Visual section</legend><label><input type="checkbox" checked={section.enabled} onChange={e=>action.current?.("section",{...section,enabled:e.target.checked})}/> Enable clipping plane</label><label>Section axis <select value={section.axis} onChange={e=>action.current?.("section",{...section,axis:e.target.value})}>{["X","Y","Z"].map(a=><option key={a}>{a}</option>)}</select></label><label>Section position <input aria-label="Section position" type="range" min={0} max={100} value={Math.round(section.fraction*100)} onChange={e=>action.current?.("section",{...section,fraction:Number(e.target.value)/100})}/></label><small>Keep points with {section.axis} coordinate at or above {fmt(plane.source)} {source?.units==="mm"?"mm":"source units"}. This clips the display; it does not cut or modify the source geometry.</small></fieldset>
 <fieldset disabled={!ready}><legend>Surface distance</legend><button type="button" aria-pressed={measuring} onClick={()=>action.current?.("measure")}>{measuring?"Finish selecting points":"Select two surface points"}</button><button type="button" disabled={!points.length} onClick={()=>action.current?.("clear_measure")}>Clear points</button><p>{measuring?"Click or tap the visible mesh to select points. Camera buttons remain available.":"Point selection is optional; source bounds are always available below."}</p>{points.map((p,i)=><div key={i}>Point {i+1}: {p.map(fmt).join(", ")}</div>)}{distance!==null&&<p>Mesh distance: <output aria-label="Approximate mesh distance">{fmt(distance)}</output> {source?.units==="mm"?"mm":"source units"}. Approximate tessellated-surface measurement.</p>}</fieldset>
 <table aria-label="Source mesh bounding box"><thead><tr><th scope="col">Axis</th><th scope="col">Minimum</th><th scope="col">Maximum</th><th scope="col">Extent</th></tr></thead><tbody>{["X","Y","Z"].map((axis,i)=><tr key={axis}><th scope="row">{axis}</th><td>{fmt(meta.min[i])}</td><td>{fmt(meta.max[i])}</td><td>{fmt(meta.dimensions[i])}</td></tr>)}</tbody></table>
 <small>Bounds cover the complete tessellation in its authored or kernel-output coordinates, even when a part is isolated. No exact CAD measurement or parametric editing is claimed. Rendering does not modify the source file.</small></section>;
}
