const bytes=v=>new TextEncoder().encode(v).length;
// Same bounded table contract as the server; validation is UX defense, not authority.
export function validExtensionTable(data){
 return !!data&&typeof data==="object"&&!Array.isArray(data)&&Object.keys(data).length===2&&Array.isArray(data.columns)&&data.columns.length>=1&&data.columns.length<=12&&data.columns.every(c=>c&&Object.keys(c).length===2&&typeof c.label==="string"&&c.label.length>=1&&c.label.length<=80&&["text","number"].includes(c.kind))&&Array.isArray(data.rows)&&data.rows.length<=200&&data.rows.every(row=>Array.isArray(row)&&row.length===data.columns.length&&row.every((v,i)=>typeof v==="string"&&v.length<=500&&!/[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(v)&&(data.columns[i].kind==="text"||v===""||v.length<=32&&/^[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$/.test(v)&&Number.isFinite(Number(v))&&Math.abs(Number(v))<=1e12)))&&bytes(JSON.stringify(data))<=131072;
}
export function stageExtensionCells(receipt,revision,edits){
 if(!receipt||!Number.isSafeInteger(revision)||revision<1||receipt.revision!==revision||!["owner","editor"].includes(receipt.role)||!validExtensionTable(receipt.data)||!Array.isArray(edits)||!edits.length||edits.length>200)return null;
 const data=JSON.parse(JSON.stringify(receipt.data)),seen=new Set();
 for(const edit of edits){
  if(!edit||Object.keys(edit).length!==3||!Number.isInteger(edit.row)||!Number.isInteger(edit.column)||edit.row<0||edit.row>=data.rows.length||edit.column<0||edit.column>=data.columns.length||typeof edit.value!=="string")return null;
  const key=edit.row+":"+edit.column;if(seen.has(key))return null;seen.add(key);
  data.rows[edit.row][edit.column]=edit.value;
 }
 return validExtensionTable(data)&&JSON.stringify(data)!==JSON.stringify(receipt.data)?data:null;
}


