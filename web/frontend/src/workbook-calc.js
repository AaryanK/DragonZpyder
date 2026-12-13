// Bounded local arithmetic and reviewed range functions. No eval, network,
// external references or spreadsheet code execution.
export function workbookAddress(r,c){
 return (c<26?String.fromCharCode(65+c):"A"+String.fromCharCode(65+c-26))+(r+1);
}
function coordinate(s){
 const m=/^([A-Z]{1,2})([1-9][0-9]{0,2})$/.exec(s);
 if(!m)throw Error("Invalid cell");
 let col=0;for(const ch of m[1])col=col*26+ch.charCodeAt(0)-64;
 const row=Number(m[2]);
 if(row>500||col>40)throw Error("Outside workbook bounds");
 return [row-1,col-1];
}
export function evaluateWorkbook(spec){
 const rows=Array.isArray(spec.rows)?spec.rows:[],formulas=spec.formulas||{},values={},errors={};
 const cache=new Map(),visiting=new Set();
 let budget=250000;
 const finite=x=>{if(typeof x!=="number"||!Number.isFinite(x))throw Error("Numeric result unavailable");return x;};
 function read(ref){
  if(--budget<0)throw Error("Calculation limit");
  const [r,c]=coordinate(ref);
  if(cache.has(ref))return cache.get(ref);
  if(!Object.hasOwn(formulas,ref))return rows[r]?.[c]??null;
  if(visiting.has(ref))throw Error("Circular formula");
  const formula=formulas[ref];
  if(typeof formula!=="string"||formula.length>256||formula[0]!=="=")throw Error("Invalid formula");
  visiting.add(ref);
  try{
   let result;
   const sum=/^=(SUM|AVERAGE|MIN|MAX|COUNT)\(([A-Z]{1,2}[1-9][0-9]{0,2}):([A-Z]{1,2}[1-9][0-9]{0,2})\)$/.exec(formula);
   if(sum){
    const [r1,c1]=coordinate(sum[2]),[r2,c2]=coordinate(sum[3]);
    if(r1>r2||c1>c2)throw Error("Invalid range");
    let count=0,total=0,min=Infinity,max=-Infinity;
    for(let r=r1;r<=r2;r++)for(let c=c1;c<=c2;c++){
     const v=read(workbookAddress(r,c));
     if(typeof v==="number"){
      finite(v);count++;if(sum[1]==="SUM"||sum[1]==="AVERAGE")total=finite(total+v);
      min=Math.min(min,v);max=Math.max(max,v);
     }
    }
    if(sum[1]==="COUNT")result=count;
    else if(sum[1]==="MIN")result=count?min:0;
    else if(sum[1]==="MAX")result=count?max:0;
    else if(sum[1]==="AVERAGE"){if(!count)throw Error("Numeric result unavailable");result=total/count;}
    else result=total;
   }else{
    const src=formula.slice(1).trim();
    const tokens=src.match(/[A-Z]{1,2}[1-9][0-9]{0,2}|(?:0|[1-9]\d*)(?:\.\d*)?|\.\d+|[()+*/-]| +/g)||[];
    if(tokens.join("")!==src)throw Error("Unsupported formula");
    const ts=tokens.filter(t=>t.trim());let pos=0;
    function atom(depth){
     if(depth>80)throw Error("Formula depth limit");
     const token=ts[pos++];
     if(token==="+"||token==="-")return finite((token==="-"?-1:1)*atom(depth+1));
     if(token==="("){const n=expr(depth+1);if(ts[pos++]!==")")throw Error("Missing parenthesis");return n;}
     if(token&&/^[A-Z]/.test(token)){const v=read(token);return v===null?0:finite(v);}
     if(token&&/^(?:\d|\.)/.test(token))return finite(Number(token));
     throw Error("Invalid operand");
    }
    function term(depth){
     let n=atom(depth);
     while(ts[pos]==="*"||ts[pos]==="/"){const op=ts[pos++],v=atom(depth);n=finite(op==="*"?n*v:n/v);}
     return n;
    }
    function expr(depth){
     let n=term(depth);
     while(ts[pos]==="+"||ts[pos]==="-"){const op=ts[pos++],v=term(depth);n=finite(op==="+"?n+v:n-v);}
     return n;
    }
    result=expr(0);
    if(pos!==ts.length)throw Error("Invalid arithmetic");
   }
   result=finite(result);cache.set(ref,result);return result;
  }finally{visiting.delete(ref);}
 }
 for(const ref of Object.keys(formulas).slice(0,100)){
  try{values[ref]=read(ref);}catch(e){errors[ref]=e.message||"Formula unavailable";}
 }
 return {values,errors};
}
