// Bounded native presentation over the reviewed server tool contract. The
// provider schema is untrusted data; it cannot supply UI code or authority.
const object=v=>v!==null&&typeof v==="object"&&!Array.isArray(v);
const scalar=v=>typeof v==="string"||typeof v==="boolean"||typeof v==="number"&&Number.isFinite(v)||v===null;
const fieldName=v=>typeof v==="string"&&/^[A-Za-z][A-Za-z0-9_.-]{0,79}$/.test(v)&&!["constructor","prototype","__proto__"].includes(v);
export const nativeAlias=v=>typeof v==="string"&&/^c[a-f0-9]{30}$/.test(v);
export const nativeToolName=v=>typeof v==="string"&&/^[A-Za-z0-9_.:-]{1,160}$/.test(v);
export const nativeDigest=v=>typeof v==="string"&&/^[a-f0-9]{64}$/.test(v);
export function nativeToolInventory(v){
 if(!Array.isArray(v?.tools)||v.tools.length>200||!v.tools.every(t=>nativeToolName(t?.tool_name)&&["read","review","dynamic_review"].includes(t.permission))||new Set(v.tools.map(t=>t.tool_name)).size!==v.tools.length)return null;
 return v.tools;
}
export function nativeToolDescription(v,alias,tool){
 if(!object(v)||v.account_id!==alias||v.tool_name!==tool.tool_name||v.permission!==tool.permission||!nativeDigest(v.schema_sha256)||!object(v.input_schema)||typeof v.description!=="string"||v.description.length>2000)return null;
 try{if(JSON.stringify(v.input_schema).length>32000)return null;}catch{return null;}
 return v;
}
// Automatically generate fields only for a conservative subset. Any schema
// with nested or conditional semantics uses the explicit JSON argument editor.
export function nativeFormFields(schema){
 if(!object(schema)||schema.type!=="object"||!object(schema.properties)||Object.keys(schema.properties).length>24||
 Object.keys(schema).some(k=>!["type","properties","required","additionalProperties","title","description","$schema"].includes(k))||
 (schema.required!==undefined&&(!Array.isArray(schema.required)||!schema.required.every(k=>Object.hasOwn(schema.properties,k)))))return null;
 const fields=[];
 for(const [name,spec] of Object.entries(schema.properties)){
  if(!fieldName(name)||!object(spec)||!["string","integer","number","boolean"].includes(spec.type)||Object.keys(spec).some(k=>!["type","title","description","default","enum","minimum","maximum","minLength","maxLength","format","pattern"].includes(k)))return null;
  if(spec.enum!==undefined&&(!Array.isArray(spec.enum)||!spec.enum.length||spec.enum.length>40||!spec.enum.every(v=>scalar(v)&&v!==null&&typeof v===(spec.type==="integer"?"number":spec.type))))return null;
  if(spec.type==="string"&&spec.format&& !["date","date-time","email","uri"].includes(spec.format))return null;
  if(["integer","number"].includes(spec.type)&&["minimum","maximum"].some(k=>spec[k]!==undefined&&(typeof spec[k]!=="number"||!Number.isFinite(spec[k]))))return null;
  fields.push({name,type:spec.type,label:typeof spec.title==="string"?spec.title.slice(0,120):name,help:typeof spec.description==="string"?spec.description.slice(0,500):"",required:schema.required?.includes(name)||false,spec});
 }
 return fields;
}
export function nativeArguments(fields,draft,raw){
 let args;
 if(fields===null){try{args=JSON.parse(raw);}catch{return null;}}
 else{
  args=Object.create(null);
  for(const f of fields){
   if(!Object.hasOwn(draft,f.name)){if(f.required)return null;continue;}
   const value=draft[f.name],s=f.spec;
   if(f.type==="string"&&(typeof value!=="string"||value.length>4000||value.length<(s.minLength??0)||value.length>(s.maxLength??4000)))return null;
   if(f.type==="boolean"&&typeof value!=="boolean")return null;
   if(["integer","number"].includes(f.type)&&(typeof value!=="number"||!Number.isFinite(value)||f.type==="integer"&&!Number.isSafeInteger(value)||value<(s.minimum??-Infinity)||value>(s.maximum??Infinity)))return null;
   if(s.enum&&!s.enum.includes(value))return null;
   args[f.name]=value;
  }
 }
 if(!object(args))return null;
 try{return new TextEncoder().encode(JSON.stringify(args)).length<=16000?args:null;}catch{return null;}
}
export function nativeResultRecords(value){
 const structured=object(value?.structuredContent)?value.structuredContent:value;
 const items=Array.isArray(structured)?structured:object(structured)?Object.values(structured).filter(Array.isArray):[];
 const rows=Array.isArray(structured)?structured:items.length===1?items[0]:null;
 if(!rows||!rows.length||rows.length>200||!rows.every(object))return null;
 const columns=[...new Set(rows.flatMap(r=>Object.keys(r)))];
 if(!columns.length||columns.length>16||!columns.every(k=>k.length<=120)||!rows.every(r=>Object.values(r).every(v=>scalar(v)&&String(v).length<=2000)))return null;
 return {columns,rows};
}
export function nativeResultTable(value){
 const records=nativeResultRecords(value);if(!records)return null;
 return {columns:records.columns,rows:records.rows.map(r=>records.columns.map(k=>Object.hasOwn(r,k)&&r[k]!==null?String(r[k]):""))};
}
// Display an actual bounded rectangular value matrix, e.g. a Sheets read.
// Column labels are positional, never invented header data.
function nativeMatrixValues(value){
 const structured=object(value?.structuredContent)?value.structuredContent:value;
 const rows=Array.isArray(structured)?structured:object(structured)&&Array.isArray(structured.values)?structured.values:null;
 if(!rows||!rows.length||rows.length>200||!rows.every(r=>Array.isArray(r)&&r.length<=32&&r.every(v=>scalar(v)&&String(v).length<=2000)))return null;
 const width=Math.max(...rows.map(r=>r.length));if(!width)return null;
 return {columns:Array.from({length:width},(_,i)=>"Column "+(i+1)),rows};
}
export function nativeResultMatrix(value){
 const matrix=nativeMatrixValues(value);if(!matrix)return null;
 return {columns:matrix.columns,rows:matrix.rows.map(r=>matrix.columns.map((_,i)=>r[i]===undefined||r[i]===null?"":String(r[i])))};
}
// Explicit native handoff from a complete record OR positional matrix.
// Preserve actual scalar types; do not invent values for ragged cells.
export function nativeResultTransferRecords(value){
 const records=nativeResultRecords(value);if(records)return records;
 const matrix=nativeMatrixValues(value);if(!matrix)return null;
 return {columns:matrix.columns,rows:matrix.rows.map(r=>Object.fromEntries(r.map((v,i)=>[matrix.columns[i],v])))};
}
export function nativeTransferValue(field,value){
 if(!field||value===null||!scalar(value))return false;
 const args=nativeArguments([field],{[field.name]:value},null);
 return !!args&&Object.hasOwn(args,field.name);
}
export function validNativeRead(v,alias,tool,digest){
 const r=v?.receipt;
 if(v?.kind!=="read"||r?.status!=="completed"||r?.provider_id!==alias||r.capability_id!==tool||r.schema_sha256!==digest||!nativeDigest(r.result_sha256)||!nativeDigest(r.arguments_sha256)||typeof v.result_truncated!=="boolean"||!Object.hasOwn(v,"result"))return false;
 try{return JSON.stringify(v.result).length<=40000;}catch{return false;}
}
