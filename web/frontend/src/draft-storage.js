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
export function clearPersonalDrafts(){try{sessionStorage.removeItem(key);}catch{}}
