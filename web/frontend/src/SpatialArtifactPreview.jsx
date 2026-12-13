import React from "react";
import {inspectSTL,spatialViewAction,meshDisplayTransform,meshSourcePoint,meshPointDistance,meshSection} from "./spatial-mesh.js";

export function SpatialArtifactPreview({bytes}){
 const canvas=React.useRef(null),action=React.useRef(null),instructions=React.useId();
 const [status,setStatus]=React.useState("Preparing mesh preview…"),[ready,setReady]=React.useState(false),[wire,setWire]=React.useState(false);
 const [section,setSection]=React.useState({enabled:false,axis:"Z",fraction:.5}),[measuring,setMeasuring]=React.useState(false),[points,setPoints]=React.useState([]);
 const result=React.useMemo(()=>{try{return {meta:inspectSTL(bytes)};}catch(e){return {error:e.message};}},[bytes]);
 React.useEffect(()=>{
  if(!result.meta)return;
  let active=true,dispose=()=>{};
  setReady(false);setWire(false);setSection({enabled:false,axis:"Z",fraction:.5});setMeasuring(false);setPoints([]);setStatus("Preparing mesh preview…");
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
 },[bytes,result]);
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
 <p>{meta.format==="binary"?"Binary":"ASCII"} STL · {meta.triangles.toLocaleString()} triangles · source units unspecified. Visualization mesh only; not authoritative CAD geometry.</p>
 <canvas ref={canvas} tabIndex={ready?0:-1} onKeyDown={keyboard} aria-label="Interactive three-dimensional mesh" aria-describedby={instructions} aria-keyshortcuts="ArrowLeft ArrowRight ArrowUp ArrowDown Shift+ArrowLeft Shift+ArrowRight Shift+ArrowUp Shift+ArrowDown + - Home" style={{width:"100%",height:"clamp(220px,44vh,480px)",display:"block",background:"#192532",borderRadius:8,touchAction:"none"}}/>
 <p role="status">{status}</p>
 <div className="dz-center-row-actions">{[["rotate_left","Rotate left"],["rotate_right","Rotate right"],["rotate_up","Rotate up"],["rotate_down","Rotate down"],["zoom_in","Zoom in"],["zoom_out","Zoom out"],["pan_left","Pan left"],["pan_right","Pan right"],["pan_up","Pan up"],["pan_down","Pan down"],["reset","Reset view"]].map(([id,label])=><button type="button" key={id} disabled={!ready} onClick={()=>action.current?.(id)}>{label}</button>)}<button type="button" aria-pressed={wire} disabled={!ready} onClick={()=>action.current?.("wireframe")}>Wireframe</button></div>
 <p id={instructions}>Drag to orbit, scroll or pinch to zoom, and right-drag or use two-finger gestures to pan. With the canvas focused, use arrow keys to rotate, Shift plus arrows to pan, plus/minus to zoom, or Home to reset. All camera actions also have buttons.</p>
 <fieldset disabled={!ready}><legend>Visual section</legend><label><input type="checkbox" checked={section.enabled} onChange={e=>action.current?.("section",{...section,enabled:e.target.checked})}/> Enable clipping plane</label><label>Section axis <select value={section.axis} onChange={e=>action.current?.("section",{...section,axis:e.target.value})}>{["X","Y","Z"].map(a=><option key={a}>{a}</option>)}</select></label><label>Section position <input aria-label="Section position" type="range" min={0} max={100} value={Math.round(section.fraction*100)} onChange={e=>action.current?.("section",{...section,fraction:Number(e.target.value)/100})}/></label><small>Keep points with {section.axis} coordinate at or above {fmt(plane.source)} source units. This clips the display; it does not cut or modify the source geometry.</small></fieldset>
 <fieldset disabled={!ready}><legend>Surface distance</legend><button type="button" aria-pressed={measuring} onClick={()=>action.current?.("measure")}>{measuring?"Finish selecting points":"Select two surface points"}</button><button type="button" disabled={!points.length} onClick={()=>action.current?.("clear_measure")}>Clear points</button><p>{measuring?"Click or tap the visible mesh to select points. Camera buttons remain available.":"Point selection is optional; source bounds are always available below."}</p>{points.map((p,i)=><div key={i}>Point {i+1}: {p.map(fmt).join(", ")}</div>)}{distance!==null&&<p>Mesh distance: <output aria-label="Approximate mesh distance">{fmt(distance)}</output> source units. Approximate tessellated-surface measurement.</p>}</fieldset>
 <table aria-label="Source mesh bounding box"><thead><tr><th scope="col">Axis</th><th scope="col">Minimum</th><th scope="col">Maximum</th><th scope="col">Extent</th></tr></thead><tbody>{["X","Y","Z"].map((axis,i)=><tr key={axis}><th scope="row">{axis}</th><td>{fmt(meta.min[i])}</td><td>{fmt(meta.max[i])}</td><td>{fmt(meta.dimensions[i])}</td></tr>)}</tbody></table>
 <small>Bounds are derived from the encoded vertices in their original coordinates. No unit conversion, assembly inference or exact CAD measurement is claimed. Rendering does not modify the source file.</small></section>;
}
