
export const MAX_STL_TRIANGLES=50000;

// Validate before passing untrusted bytes to a mature mesh loader.
// Mesh validation never loads external resources or mutates the source.
export function inspectBinarySTL(bytes){
 if(!(bytes instanceof Uint8Array)||bytes.byteLength<134)throw Error("Unsupported or truncated binary STL.");
 const view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength),count=view.getUint32(80,true);
 if(count<1||count>MAX_STL_TRIANGLES||84+count*50!==bytes.byteLength)throw Error("Unsupported binary STL length or triangle count.");
 const min=[Infinity,Infinity,Infinity],max=[-Infinity,-Infinity,-Infinity];
 for(let i=0;i<count;i++){
  const base=84+i*50+12;
  for(let v=0;v<3;v++)for(let axis=0;axis<3;axis++){
   const value=view.getFloat32(base+v*12+axis*4,true);
   if(!Number.isFinite(value)||Math.abs(value)>1e12)throw Error("Invalid mesh coordinate.");
   min[axis]=Math.min(min[axis],value);max[axis]=Math.max(max[axis],value);
  }
 }
 const dimensions=max.map((v,i)=>v-min[i]);
 if(!dimensions.some(v=>v>0))throw Error("Mesh has no spatial extent.");
 return {triangles:count,min,max,dimensions,units:"unspecified"};
}


// ASCII STL is a bounded line-oriented grammar, not arbitrary text or XML.
// Validate every facet before handing bytes to the existing Three.js loader.
const stlNumber=/^[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$/;
export function inspectASCIISTL(bytes){
 if(!(bytes instanceof Uint8Array)||bytes.byteLength>8*1024*1024)throw Error("Unsupported ASCII STL size.");
 let source;
 try{source=new TextDecoder("utf-8",{fatal:true}).decode(bytes);}catch{throw Error("Unsupported STL encoding.");}
 if(!/^[\x09\x0a\x0d\x20-\x7e]*$/.test(source))throw Error("Invalid ASCII STL characters.");
 const lines=source.split(/\r\n|\r|\n/).map(l=>l.trim()).filter(Boolean);
 let i=0,count=0;
 const min=[Infinity,Infinity,Infinity],max=[-Infinity,-Infinity,-Infinity];
 const triple=(line,prefix)=>{
  const parts=(line||"").split(/\s+/),head=prefix.split(" ");
  if(parts.length!==head.length+3||head.some((h,j)=>parts[j]!==h))throw Error("Invalid ASCII STL facet.");
  const values=parts.slice(head.length).map(v=>{const n=Number(v);if(v.length>48||!stlNumber.test(v)||!Number.isFinite(n)||Math.abs(n)>1e12)throw Error("Invalid mesh coordinate.");return n;});
  return values;
 };
 while(i<lines.length){
  if(!/^solid(?:\s+.*)?$/.test(lines[i++]))throw Error("Invalid ASCII STL solid.");
  let facets=0;
  while(i<lines.length&&/^facet\s/.test(lines[i])){
   if(++count>MAX_STL_TRIANGLES)throw Error("Unsupported STL triangle count.");
   facets++;
   triple(lines[i++],"facet normal");
   if(!/^outer\s+loop$/.test(lines[i++]||""))throw Error("Invalid ASCII STL loop.");
   for(let v=0;v<3;v++){
    const xyz=triple(lines[i++],"vertex");
    xyz.forEach((n,axis)=>{min[axis]=Math.min(min[axis],n);max[axis]=Math.max(max[axis],n);});
   }
   if(lines[i++]!=="endloop"||lines[i++]!=="endfacet")throw Error("Invalid ASCII STL facet ending.");
  }
  if(!facets||!/^endsolid(?:\s+.*)?$/.test(lines[i++]||""))throw Error("Invalid ASCII STL solid ending.");
 }
 const dimensions=max.map((v,i)=>v-min[i]);
 if(!count||!dimensions.some(v=>v>0))throw Error("Mesh has no spatial extent.");
 return {triangles:count,min,max,dimensions,units:"unspecified"};
}
export function inspectSTL(bytes){
 if(!(bytes instanceof Uint8Array))throw Error("Unsupported STL bytes.");
 // Binary STL headers are arbitrary and may themselves begin with "solid".
 if(bytes.byteLength>=84){
  const count=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength).getUint32(80,true);
  if(84+count*50===bytes.byteLength)return {...inspectBinarySTL(bytes),format:"binary"};
 }
 return {...inspectASCIISTL(bytes),format:"ascii"};
}

// Deterministic camera action shared by keyboard, pointer controls and
// future authorized modalities. These coordinates are display state only.
export function spatialViewAction(state,action){
 if(!state||![state.azimuth,state.elevation,state.distance].every(Number.isFinite)||state.distance<=0)return null;
 const next={...state};
 if(action==="rotate_left")next.azimuth-=Math.PI/12;
 else if(action==="rotate_right")next.azimuth+=Math.PI/12;
 else if(action==="rotate_up")next.elevation+=Math.PI/12;
 else if(action==="rotate_down")next.elevation-=Math.PI/12;
 else if(action==="zoom_in")next.distance*=.8;
 else if(action==="zoom_out")next.distance*=1.25;
 else if(["pan_left","pan_right","pan_up","pan_down"].includes(action)){
  const target=state.target??[0,0,0];
  if(!Array.isArray(target)||target.length!==3||!target.every(Number.isFinite))return null;
  const a=state.azimuth,e=state.elevation,step=Math.max(.05,Math.min(2,state.distance*.1));
  const axis=action==="pan_left"||action==="pan_right"?[Math.cos(a),0,-Math.sin(a)]:[-Math.sin(a)*Math.sin(e),Math.cos(e),-Math.cos(a)*Math.sin(e)];
  const sign=action==="pan_left"||action==="pan_down"?-1:1;
  next.target=target.map((v,i)=>Math.max(-20,Math.min(20,v+sign*step*axis[i])));
 }else return null;
 next.elevation=Math.max(-Math.PI/2+.05,Math.min(Math.PI/2-.05,next.elevation));
 next.distance=Math.max(.5,Math.min(20,next.distance));
 return next;
}


// Mesh visualization transforms preserve original coordinate readback.
// Never describe a tessellated surface distance as an exact CAD measurement.
export function meshDisplayTransform(meta){
 const center=meta.min.map((v,i)=>v+meta.dimensions[i]/2),scale=2/Math.max(...meta.dimensions);
 if(!center.every(Number.isFinite)||!Number.isFinite(scale)||scale<=0)throw Error("Invalid display transform");
 return {center,scale};
}
export function meshSourcePoint(point,transform){
 if(!Array.isArray(point)||point.length!==3||!point.every(Number.isFinite)||!transform?.center?.every(Number.isFinite)||!Number.isFinite(transform.scale)||transform.scale<=0)return null;
 return point.map((v,i)=>v/transform.scale+transform.center[i]);
}
export function meshPointDistance(a,b){
 if(![a,b].every(p=>Array.isArray(p)&&p.length===3&&p.every(Number.isFinite)))return null;
 return Math.hypot(...a.map((v,i)=>v-b[i]));
}
export function meshSection(meta,axis,fraction){
 const index=["X","Y","Z"].indexOf(axis);
 if(index<0||!Number.isFinite(fraction)||fraction<0||fraction>1)return null;
 const {center,scale}=meshDisplayTransform(meta),source=meta.min[index]+meta.dimensions[index]*fraction;
 const normal=[0,0,0];normal[index]=1;
 return {source,normal,constant:-(source-center[index])*scale};
}


// Pinch acts as a local clutch. Releasing it or losing the hand resets the
// anchor. Movement triggers bounded camera steps without model inference.
export function handGestureStep(previous,landmarks,mode="rotate"){
 if(!["rotate","pan","zoom"].includes(mode)||!Array.isArray(landmarks)||landmarks.length!==21||!landmarks.every(p=>p&&Number.isFinite(p.x)&&Number.isFinite(p.y)&&p.x>=-.25&&p.x<=1.25&&p.y>=-.25&&p.y<=1.25))return {anchor:null,action:null};
 const d=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y);
 const palm=d(landmarks[0],landmarks[9]);
 if(palm<.035||d(landmarks[4],landmarks[8])>palm*.32)return {anchor:null,action:null};
 const center={x:1-(landmarks[4].x+landmarks[8].x)/2,y:(landmarks[4].y+landmarks[8].y)/2};
 if(!previous||!Number.isFinite(previous.x)||!Number.isFinite(previous.y))return {anchor:center,action:null};
 const dx=center.x-previous.x,dy=center.y-previous.y;
 const threshold=Math.max(.035,Math.min(.08,palm*.25));
 if(mode==="zoom"){
  if(Math.abs(dy)<threshold)return {anchor:previous,action:null};
  return {anchor:center,action:dy<0?"zoom_in":"zoom_out"};
 }
 if(Math.max(Math.abs(dx),Math.abs(dy))<threshold)return {anchor:previous,action:null};
 const direction=Math.abs(dx)>Math.abs(dy)?(dx>0?"right":"left"):(dy<0?"up":"down");
 return {anchor:center,action:mode+"_"+direction};
}
