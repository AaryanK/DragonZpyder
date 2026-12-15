// Analytic, planar solid authoring for a bounded rectangular prism in mm.
// STEP AP214 manifold B-rep with shared vertices/edges and six planar faces.
// This is not an arbitrary solid modeler; no tessellated surrogate is written.
export function buildBoxStep(dimensions){
 if(!Array.isArray(dimensions)||dimensions.length!==3||dimensions.some(v=>typeof v!=="number"||!Number.isFinite(v)||v<.01||v>100000||Math.abs(v*1000-Math.round(v*1000))>1e-5))throw Error("Dimensions must be .01–100000 mm, with at most three decimal places.");
 const [x,y,z]=dimensions;
 const vertices=[[0,0,0],[x,0,0],[x,y,0],[0,y,0],[0,0,z],[x,0,z],[x,y,z],[0,y,z]];
 const faces=[[0,3,2,1],[4,5,6,7],[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]];
 const normals=[[0,0,-1],[0,0,1],[0,-1,0],[1,0,0],[0,1,0],[-1,0,0]];
 const records=[],add=s=>{records.push("#"+(records.length+1)+"="+s+";");return "#"+records.length;};
 const num=v=>Number.isInteger(v)?v+".":String(v);
 const tuple=v=>"("+v.map(num).join(",")+")";
 const refList=v=>"("+v.join(",")+")";
 const point=v=>add("CARTESIAN_POINT('',"+tuple(v)+")");
 const dir=v=>add("DIRECTION('',"+tuple(v)+")");
 const points=vertices.map(point),vp=points.map(id=>add("VERTEX_POINT('',"+id+")"));
 const edgeMap=new Map();
 const edge=(a,b)=>{
  const lo=Math.min(a,b),hi=Math.max(a,b),key=lo+":"+hi;
  if(!edgeMap.has(key)){
   const delta=vertices[hi].map((v,i)=>v-vertices[lo][i]),length=Math.hypot(...delta);
   const vector=add("VECTOR('',"+dir(delta.map(v=>v/length))+",1.)");
   const line=add("LINE('',"+points[lo]+","+vector+")");
   edgeMap.set(key,add("EDGE_CURVE('',"+vp[lo]+","+vp[hi]+","+line+",.T.)"));
  }
  return add("ORIENTED_EDGE('',*,*,"+edgeMap.get(key)+","+(a===lo?".T.":".F.")+")");
 };
 const faceIds=faces.map((f,i)=>{
  const loop=add("EDGE_LOOP('',"+refList(f.map((a,j)=>edge(a,f[(j+1)%4])))+")");
  const bound=add("FACE_OUTER_BOUND('',"+loop+",.T.)");
  const delta=vertices[f[1]].map((v,j)=>v-vertices[f[0]][j]),length=Math.hypot(...delta);
  const axis=add("AXIS2_PLACEMENT_3D('',"+points[f[0]]+","+dir(normals[i])+","+dir(delta.map(v=>v/length))+")");
  const plane=add("PLANE('',"+axis+")");
  return add("ADVANCED_FACE('',("+bound+"),"+plane+",.T.)");
 });
 const shell=add("CLOSED_SHELL('',"+refList(faceIds)+")"),solid=add("MANIFOLD_SOLID_BREP('Rectangular prism',"+shell+")");
 const mm=add("(LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.))");
 const angle=add("(NAMED_UNIT(*) PLANE_ANGLE_UNIT() SI_UNIT($,.RADIAN.))");
 const steradian=add("(NAMED_UNIT(*) SI_UNIT($,.STERADIAN.) SOLID_ANGLE_UNIT())");
 const uncertainty=add("UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-7),"+mm+",'distance_accuracy_value','model tolerance')");
 const context=add("(GEOMETRIC_REPRESENTATION_CONTEXT(3) GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT(("+uncertainty+")) GLOBAL_UNIT_ASSIGNED_CONTEXT("+refList([mm,angle,steradian])+") REPRESENTATION_CONTEXT('','3D'))");
 const axis=add("AXIS2_PLACEMENT_3D('',"+points[0]+","+dir([0,0,1])+","+dir([1,0,0])+")");
 const representation=add("ADVANCED_BREP_SHAPE_REPRESENTATION('Rectangular prism',"+refList([axis,solid])+","+context+")");
 const app=add("APPLICATION_CONTEXT('core data for automotive mechanical design processes')");
 add("APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2010,"+app+")");
 const productContext=add("PRODUCT_CONTEXT('',"+app+",'mechanical')");
 const product=add("PRODUCT('box','Rectangular prism','',("+productContext+"))");
 add("PRODUCT_RELATED_PRODUCT_CATEGORY('part','',("+product+"))");
 const formation=add("PRODUCT_DEFINITION_FORMATION_WITH_SPECIFIED_SOURCE('','',"+product+",.NOT_KNOWN.)");
 const definitionContext=add("PRODUCT_DEFINITION_CONTEXT('part definition',"+app+",'design')");
 const definition=add("PRODUCT_DEFINITION('design','',"+formation+","+definitionContext+")");
 const shape=add("PRODUCT_DEFINITION_SHAPE('','',"+definition+")");
 add("SHAPE_DEFINITION_REPRESENTATION("+shape+","+representation+")");
 const text=["ISO-10303-21;","HEADER;","FILE_DESCRIPTION(('Analytic rectangular prism'),'2;1');","FILE_NAME('rectangular-prism.step','2026-01-01T00:00:00',(''),(''),'DragonZpyder','DragonZpyder','');","FILE_SCHEMA(('AUTOMOTIVE_DESIGN'));","ENDSEC;","DATA;",...records,"ENDSEC;","END-ISO-10303-21;",""].join("\n");
 return new TextEncoder().encode(text);
}
// A local kernel import must return the requested dimensions before export.
// This confirms tessellation readback, not general topological proof.
export function verifyBoxBounds(meta,dimensions){
 return Array.isArray(meta?.min)&&Array.isArray(meta?.max)&&meta.min.length===3&&meta.max.length===3&&meta.triangles>=12&&dimensions.length===3&&dimensions.every((v,i)=>Number.isFinite(meta.min[i])&&Number.isFinite(meta.max[i])&&Math.abs(meta.min[i])<=1e-6&&Math.abs(meta.max[i]-v)<=Math.max(1e-6,Math.abs(v)*2e-7));
}
