// Tab-local text only. The server-confirmed account gates every read and write.
const key="dz.personal.drafts.v1";
const validOwner=v=>typeof v==="string"&&v.length>0&&v.length<=200;
const validScope=v=>v==="new"||typeof v==="string"&&/^native:[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(v);
const normalize=scope=>typeof scope==="string"&&/^new:\d+$/.test(scope)?"new":scope;
function read(owner){
  if(!validOwner(owner))return [];
  try{
    const raw=sessionStorage.getItem(key);
    if(!raw)return [];
    if(raw.length>400000){sessionStorage.removeItem(key);return [];}
    const data=JSON.parse(raw);
    if(data?.owner!==owner){sessionStorage.removeItem(key);return [];}
    return Array.isArray(data.entries)?data.entries.filter(e=>Array.isArray(e)&&e.length===2&&validScope(e[0])&&typeof e[1]==="string"&&e[1].length<=12000).slice(-30):[];
  }catch{return [];}
}
export function readPersonalDraft(owner,scope){
  scope=normalize(scope);
  return validScope(scope)?new Map(read(owner)).get(scope)||"":"";
}
export function savePersonalDraft(owner,scope,value){
  scope=normalize(scope);
  if(!validOwner(owner)||!validScope(scope)||typeof value!=="string")return false;
  try{
    const entries=new Map(read(owner));entries.delete(scope);
    if(value)entries.set(scope,value.slice(0,12000));
    const limited=[...entries].slice(-30);
    if(limited.length)sessionStorage.setItem(key,JSON.stringify({owner,entries:limited}));
    else sessionStorage.removeItem(key);
    return true;
  }catch{return false;}
}
// Explicitly remembered non-free-text widget values use the same tab-local
// account boundary as composer drafts. Store only a SHA-256 scope digest,
// never the response schema, credentials, actions, or authorization.
const widgetKey="dz.personal.widget-values.v1";
const digestValid=v=>typeof v==="string"&&/^[a-f0-9]{64}$/.test(v);
const scalarValid=v=>typeof v==="boolean"||typeof v==="number"&&Number.isFinite(v)||typeof v==="string"&&v.length<=256;
const widgetValueValid=v=>scalarValid(v)||Array.isArray(v)&&v.length<=64&&v.every(scalarValid);
function readWidgets(owner){
  if(!validOwner(owner))return [];
  try{
    const raw=sessionStorage.getItem(widgetKey);
    if(!raw)return [];
    if(raw.length>131072){sessionStorage.removeItem(widgetKey);return [];}
    const data=JSON.parse(raw);
    if(data?.owner!==owner){sessionStorage.removeItem(widgetKey);return [];}
    return Array.isArray(data.entries)?data.entries.filter(e=>Array.isArray(e)&&e.length===2&&digestValid(e[0])&&widgetValueValid(e[1])).slice(-128):[];
  }catch{return [];}
}
export function readRememberedWidget(owner,digest){
  return digestValid(digest)?new Map(readWidgets(owner)).get(digest):undefined;
}
export function saveRememberedWidget(owner,digest,value){
  if(!validOwner(owner)||!digestValid(digest)||value!==undefined&&!widgetValueValid(value))return false;
  try{
    const entries=new Map(readWidgets(owner));entries.delete(digest);
    if(value!==undefined)entries.set(digest,value);
    const limited=[...entries].slice(-128);
    while(limited.length&&JSON.stringify({owner,entries:limited}).length>131072)limited.shift();
    if(value!==undefined&&!limited.some(e=>e[0]===digest))return false;
    if(limited.length)sessionStorage.setItem(widgetKey,JSON.stringify({owner,entries:limited}));
    else sessionStorage.removeItem(widgetKey);
    return true;
  }catch{return false;}
}
export function clearPersonalDrafts(){try{sessionStorage.removeItem(key);sessionStorage.removeItem(widgetKey);}catch{}}
