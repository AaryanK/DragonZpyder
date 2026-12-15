/* Local, one-job CAD conversion worker. No credentials or network-provided code. */
const ASSET="/assets/cad-occt-0.0.23/";
self.onmessage=async event=>{
 self.onmessage=null;
 try{
  const bytes=event.data?.bytes;
  if(!(bytes instanceof Uint8Array)||bytes.byteLength<30||bytes.byteLength>8*1024*1024)throw Error("Unsupported STEP input size");
  const head=new TextDecoder().decode(bytes.subarray(0,128));
  if(!/^\s*ISO-10303-21;/i.test(head))throw Error("Unsupported STEP encoding");
  importScripts(ASSET+"occt-import-js.js");
  const kernel=await occtimportjs({locateFile:name=>ASSET+name});
  const result=kernel.ReadStepFile(bytes,{linearUnit:"millimeter",linearDeflectionType:"bounding_box_ratio",linearDeflection:.001,angularDeflection:.5});
  if(!result?.success||!Array.isArray(result.meshes)||!result.meshes.length||result.meshes.length>256)throw Error("Open CASCADE could not import this STEP file within preview bounds");
  const paths=new Map();
  let nodes=0;
  function visit(node,path=[],depth=0){
   if(!node||depth>24||++nodes>1024)throw Error("Assembly exceeds preview bounds");
   const name=typeof node.name==="string"?node.name.slice(0,120):"";
   const next=name?[...path,name]:path;
   for(const index of node.meshes||[]){
    if(!Number.isInteger(index)||index<0||index>=result.meshes.length)throw Error("Invalid assembly mesh reference");
    if(paths.has(index))throw Error("Shared assembly instance requires a dedicated CAD viewer");
    paths.set(index,next.join(" / ").slice(0,500));
   }
   for(const child of node.children||[])visit(child,next,depth+1);
  }
  if(result.root)visit(result.root);
  let triangles=0,vertices=0;
  const output=result.meshes.map((mesh,i)=>{
   const positions=mesh?.attributes?.position?.array,indices=mesh?.index?.array;
   if(!Array.isArray(positions)||!Array.isArray(indices)||positions.length%3||indices.length%3||!positions.length||!indices.length)throw Error("Invalid kernel tessellation");
   triangles+=indices.length/3;vertices+=positions.length/3;
   if(triangles>50000||vertices>250000||!positions.every(v=>Number.isFinite(v)&&Math.abs(v)<=1e12)||!indices.every(v=>Number.isInteger(v)&&v>=0&&v<positions.length/3))throw Error("Kernel tessellation exceeds preview bounds");
   return {name:typeof mesh.name==="string"?mesh.name.slice(0,120):"Part "+(i+1),path:paths.get(i)||"",positions:new Float64Array(positions),indices:new Uint32Array(indices)};
  });
  self.postMessage({ok:true,meshes:output},output.flatMap(m=>[m.positions.buffer,m.indices.buffer]));
 }catch(e){self.postMessage({ok:false,error:String(e?.message||"CAD conversion failed").slice(0,300)});}
};
