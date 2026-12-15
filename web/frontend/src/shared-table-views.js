// Read-only projections of the existing ACL-checked shared table draft.
// No separate dataset, persistence, authorization, executable expression or
// model/provider call. Each chart page retains original positional row labels.
const numeric=v=>typeof v==="string"&&v.length<=32&&/^[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$/.test(v)&&Number.isFinite(Number(v))&&Math.abs(Number(v))<=1e12;
export function sharedTableAnalysis(data,column,page=0){
 if(!data||!Array.isArray(data.columns)||!Array.isArray(data.rows)||data.columns.length<1||data.columns.length>12||data.rows.length>200||
 !Number.isInteger(column)||data.columns[column]?.kind!=="number"||!Number.isInteger(page)||page<0||
 !data.rows.every(row=>Array.isArray(row)&&row.length===data.columns.length&&row.every(v=>typeof v==="string"&&v.length<=500)))return null;
 const items=[],invalid=[];
 for(let i=0;i<data.rows.length;i++){
  const v=data.rows[i][column];if(v.trim()==="")continue;
  if(!numeric(v)){invalid.push(i+1);continue;}
  items.push({label:"Row "+(i+1),value:Number(v)});
 }
 const values=items.map(x=>x.value),sum=values.reduce((a,b)=>a+b,0);
 const pageCount=Math.max(1,Math.ceil(items.length/24)),index=Math.min(page,pageCount-1),points=items.slice(index*24,(index+1)*24);
 return {count:values.length,missing:data.rows.length-values.length-invalid.length,invalid,sum,mean:values.length?sum/values.length:null,min:values.length?Math.min(...values):null,max:values.length?Math.max(...values):null,page:index,pageCount,
  // Invalid non-empty values block the analysis rather than silently excluding
  // them from a claim about the column.
  chart:!invalid.length&&points.length>=2?{version:2,type:"line",title:"Shared numeric series",items:points}:null};
}
export function confirmedSharedTableWrite(receipt,submitted,id,revision){
 return receipt?.id===id&&Number.isSafeInteger(revision)&&revision>0&&revision<Number.MAX_SAFE_INTEGER&&receipt.revision===revision+1&&["owner","editor"].includes(receipt.role)&&JSON.stringify(receipt.data)===JSON.stringify(submitted);
}
