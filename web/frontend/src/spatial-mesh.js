
export const MAX_STL_TRIANGLES=50000;

// Validate before passing untrusted bytes to a mature mesh loader.
// Initial support deliberately excludes ASCII STL and external resources.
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
 else return null;
 next.elevation=Math.max(-Math.PI/2+.05,Math.min(Math.PI/2-.05,next.elevation));
 next.distance=Math.max(.5,Math.min(20,next.distance));
 return next;
}
