import React from "react";

const kinds={email:{label:"Gmail",link:"Open in Gmail",icon:"✉"},event:{label:"Google Calendar",link:"Open event",icon:"▣"},document:{label:"Google Workspace",link:"Open file",icon:"▤"}};
export function validWorkspaceCards(value){
  if(!Array.isArray(value))return [];
  const clean=[];
  for(const item of value.slice(0,24)){
    if(!item||!Object.hasOwn(kinds,item.kind)||typeof item.title!=="string"||item.title.length>300)continue;
    let url="";
    try{
      const p=new URL(item.url);
      const hosts={email:["mail.google.com"],event:["calendar.google.com"],document:["docs.google.com","drive.google.com"]}[item.kind];
      if(p.protocol==="https:"&&hosts.includes(p.hostname)&&!p.username&&!p.password&&(!p.port||p.port==="443")&&item.url.length<=1500)url=p.href;
    }catch{}
    const row={kind:item.kind,title:item.title,url};
    for(const key of ["detail","when","end","preview"])if(typeof item[key]==="string")row[key]=item[key].slice(0,key==="preview"?1200:300);
    clean.push(row);
  }
  return clean;
}
export function WorkspaceResultCards({cards}){
  const records=validWorkspaceCards(cards);
  if(!records.length)return null;
  return <section className="dz-center-stack" aria-label="Google Workspace results">
    {records.map((item,i)=><article className="dz-center-row" key={i}>
      <span aria-hidden="true" className="dz-center-provider-symbol">{kinds[item.kind].icon}</span>
      <div className="dz-center-row-body" style={{minWidth:0,overflowWrap:"anywhere"}}>
        <small>{kinds[item.kind].label}</small>
        <strong>{item.title}</strong>
        {item.detail&&<small>{item.detail}</small>}
        {item.when&&<small><time>{item.when}</time>{item.end?" – "+item.end:""}</small>}
        {item.preview&&<details><summary>Preview</summary><p style={{whiteSpace:"pre-wrap"}}>{item.preview}</p></details>}
        {item.url&&<a href={item.url} target="_blank" rel="noopener noreferrer">{kinds[item.kind].link}</a>}
      </div>
    </article>)}
  </section>;
}
