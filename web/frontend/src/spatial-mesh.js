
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


// Canonical tessellation representation used by STEP and 3DXML preview.
// Retain assembly paths and ranges while reusing the existing validated viewer.
export function packPreviewMeshes(meshes){
 if(!Array.isArray(meshes)||!meshes.length||meshes.length>256)throw Error("Unsupported mesh assembly");
 let count=0,vertices=0;
 const parts=meshes.map((mesh,i)=>{
  const {positions,indices}=mesh;
  if(!(Array.isArray(positions)||positions instanceof Float64Array)||!(Array.isArray(indices)||indices instanceof Uint32Array)||!positions.length||!indices.length||positions.length%3||indices.length%3)throw Error("Invalid tessellation");
  const start=count,triangles=indices.length/3;
  count+=triangles;vertices+=positions.length/3;
  if(count>50000||vertices>250000||!positions.every(v=>Number.isFinite(v)&&Math.abs(v)<=1e12)||!indices.every(v=>Number.isInteger(v)&&v>=0&&v<positions.length/3))throw Error("Mesh exceeds preview bounds");
  return {name:String(mesh.name||"Part "+(i+1)).slice(0,120),path:String(mesh.path||"").slice(0,500),start,count:triangles};
 });
 const bytes=new Uint8Array(84+count*50),view=new DataView(bytes.buffer);
 view.setUint32(80,count,true);
 let face=0;
 for(const mesh of meshes)for(let i=0;i<mesh.indices.length;i+=3){
  const offset=84+face++*50+12;
  for(let v=0;v<3;v++)for(let a=0;a<3;a++)view.setFloat32(offset+(v*3+a)*4,mesh.positions[mesh.indices[i+v]*3+a],true);
 }
 inspectBinarySTL(bytes);
 return {bytes,parts};
}
const identityMatrix=[1,0,0,0,1,0,0,0,1,0,0,0];
function safeNumbers(raw,limit){
 if(typeof raw!=="string"||raw.length>2*1024*1024)throw Error("Invalid representation array");
 const parts=raw.trim().split(/[\s,;]+/).filter(Boolean);
 if(parts.length>limit||parts.some(x=>!stlNumber.test(x)||x.length>48))throw Error("Representation exceeds numeric bounds");
 const numbers=parts.map(Number);
 if(numbers.some(v=>!Number.isFinite(v)||Math.abs(v)>1e12))throw Error("Invalid representation coordinate");
 return numbers;
}
const child=(el,name)=>Array.from(el.children||[]).find(c=>c.localName===name);
const descendants=(el,name)=>Array.from(el.getElementsByTagNameNS("*",name));
const cleanText=(el,name)=>child(el,name)?.textContent?.trim()||"";
function applyMatrix(m,p){
 return [m[0]*p[0]+m[3]*p[1]+m[6]*p[2]+m[9],m[1]*p[0]+m[4]*p[1]+m[7]*p[2]+m[10],m[2]*p[0]+m[5]*p[1]+m[8]*p[2]+m[11]];
}
function multiplyMatrix(a,b){
 const t=applyMatrix(a,b.slice(9,12));
 const cols=[0,3,6].flatMap(i=>[0,1,2].map(j=>a[j]*b[i]+a[3+j]*b[i+1]+a[6+j]*b[i+2]));
 return [...cols,...t];
}
function instanceMatrix(el){
 const raw=cleanText(el,"RelativeMatrix");
 if(!raw)return identityMatrix;
 const m=safeNumbers(raw,12);
 if(m.length!==12)throw Error("Unsupported 3DXML assembly transform");
 return m;
}
export function parse3DXMLRepresentation(doc){
 const meshes=[];
 for(const vb of descendants(doc,"VertexBuffer")){
  const rep=vb.parentElement;
  if(!rep||Array.from(rep.children).filter(n=>n.localName==="VertexBuffer").length!==1)throw Error("Ambiguous representation buffer");
  const positions=safeNumbers(child(vb,"Positions")?.textContent||vb.getAttribute("positions")||"",750000);
  if(!positions.length||positions.length%3)throw Error("Invalid 3DXML vertex buffer");
  const faces=child(rep,"Faces");
  if(!faces)throw Error("Unsupported representation without faces");
  const indices=[];
  function add(a,b,c){
   if(indices.length>=150000)throw Error("3DXML triangle count exceeds preview bounds");
   if(![a,b,c].every(i=>Number.isInteger(i)&&i>=0&&i<positions.length/3))throw Error("Invalid 3DXML face index");
   if(a!==b&&a!==c&&b!==c)indices.push(a,b,c);
  }
  for(const face of Array.from(faces.children).filter(n=>n.localName==="Face")){
   let recognized=false;
   const tri=face.getAttribute("triangles");
   if(tri){
    recognized=true;
    const values=safeNumbers(tri,150000);
    if(values.length%3)throw Error("Invalid triangle list");
    for(let i=0;i<values.length;i+=3)add(values[i],values[i+1],values[i+2]);
   }
   for(const kind of ["strips","fans"]){
    const raw=face.getAttribute(kind);
    if(!raw)continue;
    recognized=true;
    for(const group of raw.split(",")){
     const values=safeNumbers(group,150002);
     if(values.length<3)throw Error("Invalid face strip or fan");
     for(let i=2;i<values.length;i++)if(kind==="fans")add(values[0],values[i-1],values[i]);else if(i%2===0)add(values[i-2],values[i-1],values[i]);else add(values[i-1],values[i-2],values[i]);
    }
   }
   if(!recognized)throw Error("Unsupported 3DXML face encoding");
  }
  if(!indices.length)throw Error("Empty 3DXML representation");
  meshes.push({name:rep.getAttribute("name")||rep.getAttribute("id")||"Representation",positions,indices});
  if(meshes.length>256)throw Error("Too many 3DXML representations");
 }
 if(!meshes.length)throw Error("Unsupported binary or exact 3DXML representation");
 return meshes;
}
// Resolve only existing entries in a validated ZIP; never fetch an external URI.
function local3DXMLReference(zip,raw){
 let name=String(raw||"").trim();
 if(/^urn:3dxml:/i.test(name))name=name.slice(name.lastIndexOf(":")+1);
 if(!name||name.includes(":")||name.includes("\\")||name.startsWith("/")||name.includes("%")||name.split("/").includes(".."))throw Error("External or unsafe 3DXML reference");
 if(zip.entries.has(name))return name;
 const matches=[...zip.entries.keys()].filter(k=>k.toLowerCase()===name.toLowerCase()||k.split("/").at(-1).toLowerCase()===name.toLowerCase());
 if(matches.length!==1)throw Error("Missing or ambiguous 3DXML representation");
 return matches[0];
}
export async function parse3DXMLPackage(zip){
 const manifestName=local3DXMLReference(zip,"Manifest.xml");
 const manifest=await zip.xml(manifestName);
 const rootFile=descendants(manifest,"Root")[0]?.textContent;
 const doc=await zip.xml(local3DXMLReference(zip,rootFile));
 const structure=descendants(doc,"ProductStructure")[0];
 if(!structure)throw Error("3DXML product structure unavailable");
 const refs=new Map(),reps=new Map(),children=new Map(),attached=new Map(),instanced=new Set();
 function addMap(map,id,value){
  if(!id||id.length>160||map.has(id)||map.size>=256)throw Error("Invalid or excessive 3DXML assembly identifiers");
  map.set(id,value);
 }
 for(const el of descendants(structure,"Reference3D"))addMap(refs,el.getAttribute("id"),el.getAttribute("name")||el.getAttribute("id"));
 for(const el of descendants(structure,"ReferenceRep")){
  const format=el.getAttribute("format")||"";
  if(format&&format.toUpperCase()!=="TESSELLATED")throw Error("Unsupported exact 3DXML representation");
  addMap(reps,el.getAttribute("id"),local3DXMLReference(zip,el.getAttribute("associatedFile")));
 }
 function link(map,parent,value){if(!map.has(parent))map.set(parent,[]);const list=map.get(parent);if(list.length>=256)throw Error("Excessive assembly fanout");list.push(value);}
 for(const el of descendants(structure,"Instance3D")){
  const parent=cleanText(el,"IsAggregatedBy"),target=cleanText(el,"IsInstanceOf");
  if(!refs.has(parent)||!refs.has(target))throw Error("Invalid 3DXML instance reference");
  instanced.add(target);link(children,parent,{target,matrix:instanceMatrix(el),name:el.getAttribute("name")||refs.get(target)});
 }
 for(const el of descendants(structure,"InstanceRep")){
  const parent=cleanText(el,"IsAggregatedBy"),target=cleanText(el,"IsInstanceOf");
  if(!refs.has(parent)||!reps.has(target))throw Error("Invalid 3DXML representation reference");
  link(attached,parent,{target,matrix:instanceMatrix(el)});
 }
 const roots=[...refs.keys()].filter(id=>!instanced.has(id)),root=structure.getAttribute("root")||(roots.length===1?roots[0]:null);
 if(!root||!refs.has(root))throw Error("Ambiguous 3DXML root");
 const cache=new Map(),output=[],seen=new Set(),seenReps=new Set();
 let visited=0,total=0;
 async function visit(id,matrix,path,ancestors){
  if(ancestors.includes(id)||ancestors.length>24||++visited>1024)throw Error("Cyclic or excessive 3DXML assembly");
  seen.add(id);
  for(const rep of attached.get(id)||[]){
   seenReps.add(rep.target);
   if(!cache.has(rep.target))cache.set(rep.target,parse3DXMLRepresentation(await zip.xml(reps.get(rep.target))));
   const combined=multiplyMatrix(matrix,rep.matrix);
   for(const m of cache.get(rep.target)){
    total+=m.indices.length/3;
    if(total>50000||output.length>=256)throw Error("Instanced 3DXML geometry exceeds preview bounds");
    const positions=[];
    for(let i=0;i<m.positions.length;i+=3)positions.push(...applyMatrix(combined,m.positions.slice(i,i+3)));
    output.push({...m,path:path.join(" / ").slice(0,500),positions});
   }
  }
  for(const c of children.get(id)||[])await visit(c.target,multiplyMatrix(matrix,c.matrix),[...path,c.name],[...ancestors,id]);
 }
 await visit(root,identityMatrix,[refs.get(root)],[]);
 if(seen.size!==refs.size||seenReps.size!==reps.size)throw Error("Unresolved or disconnected 3DXML components");
 return packPreviewMeshes(output);
}


// Finite camera vocabulary shared by typed and local speech input.
// Never interpret arbitrary natural language, tool names or compound commands.
const CAMERA_COMMANDS=Object.freeze({"rotate left":"rotate_left","rotate right":"rotate_right","rotate up":"rotate_up","rotate down":"rotate_down","pan left":"pan_left","pan right":"pan_right","pan up":"pan_up","pan down":"pan_down","zoom in":"zoom_in","zoom out":"zoom_out","reset view":"reset","toggle wireframe":"wireframe"});
export function spatialCommand(text){
 if(typeof text!=="string"||text.length>64)return null;
 const normalized=text.trim().toLowerCase().replace(/[.!?]$/,"").replace(/\s+/g," ");
 return Object.hasOwn(CAMERA_COMMANDS,normalized)?CAMERA_COMMANDS[normalized]:null;
}
