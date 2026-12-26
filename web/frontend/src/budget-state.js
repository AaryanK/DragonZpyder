export const BUDGET_ROW_CAP=16;
const currencies=new Set(["USD","EUR","GBP","CAD","AUD","NPR","INR"]);
const kinds=new Set(["income","expense","hidden"]);
export const isBudgetKind=value=>kinds.has(value);
const exact=(value,keys)=>value!==null&&typeof value==="object"&&!Array.isArray(value)&&Object.keys(value).length===keys.length&&keys.every(k=>Object.hasOwn(value,k));
const title=value=>typeof value==="string"&&value.trim().length>0&&value.length<=120;
export const rowLabel=value=>typeof value==="string"&&value.length<=80&&!/[\x00-\x1f\x7f]/.test(value);
const minor=value=>Number.isSafeInteger(value)&&value>=0&&value<=9999999999;
export const amountDraft=value=>typeof value==="string"&&/^\d{0,8}(?:\.\d{0,2})?$/.test(value);
export function validBudgetWorkspace(value){
  return exact(value,["version","type","title","currency","rows"])&&value.version===7&&value.type==="budget_workspace"&&title(value.title)&&currencies.has(value.currency)
    &&Array.isArray(value.rows)&&value.rows.length<=BUDGET_ROW_CAP
    &&value.rows.every(row=>exact(row,["label","kind","planned_minor","scenario_minor"])&&rowLabel(row.label)&&row.label.trim().length>0&&["income","expense"].includes(row.kind)&&minor(row.planned_minor)&&minor(row.scenario_minor))
    &&new Set(value.rows.map(row=>row.kind+"\u0000"+row.label.trim().toLowerCase())).size===value.rows.length;
}
export function parseBudgetMinor(value){
  if(!amountDraft(value))return null;
  const match=value.match(/^(\d{1,8})(?:\.(\d{0,2}))?$/);
  if(!match)return null;
  const cents=Number(match[1])*100+Number((match[2]||"").padEnd(2,"0"));
  return minor(cents)?cents:null;
}
export function budgetDatasets(data){
  const slots=Array.from({length:BUDGET_ROW_CAP},(_,i)=>data.rows[i]||null);
  const make=(name,kind,values)=>({version:7,type:"workspace_sheet",title:(data.title.slice(0,72)+" · "+name+" ("+data.currency+")").slice(0,120),
    ...(kind==="numeric"?{}:{value_kind:kind}),items:values.map((value,i)=>({label:"Budget row "+String(i+1).padStart(2,"0"),value}))});
  return [
    make("category labels","text",slots.map(row=>row?.label||"")),
    make("income / expense / hidden","text",slots.map(row=>row?.kind||"hidden")),
    make("planned amounts","numeric",slots.map(row=>row?row.planned_minor/100:0)),
    make("scenario amounts","numeric",slots.map(row=>row?row.scenario_minor/100:0)),
  ];
}
export const all=(values,rule)=>Array.isArray(values)&&values.length===BUDGET_ROW_CAP&&values.every(rule);
export function calculateBudget(labels,kindsValues,plan,scenario){
  if(!all(labels,rowLabel)||!all(kindsValues,x=>kinds.has(x))||!all(plan,amountDraft)||!all(scenario,amountDraft))return null;
  const rows=[],names=new Set();
  let valid=true,hiddenError=false;
  for(let index=0;index<BUDGET_ROW_CAP;index++){
    if(kindsValues[index]==="hidden"){if(labels[index]!==""||parseBudgetMinor(plan[index])!==0||parseBudgetMinor(scenario[index])!==0){hiddenError=true;valid=false;}continue;}
    const key=kindsValues[index]+"\u0000"+labels[index].trim().toLowerCase();
    const duplicate=names.has(key);names.add(key);
    const p=parseBudgetMinor(plan[index]),s=parseBudgetMinor(scenario[index]);
    const error=!labels[index].trim()?"Enter a category":duplicate?"Use a unique category for this type":p===null||s===null?"Enter nonnegative amounts with up to two decimal places":null;
    valid=valid&&!error;
    rows.push({index,label:labels[index],kind:kindsValues[index],planned:p,scenario:s,error});
  }
  const totals=valid?rows.reduce((result,row)=>{
    result[row.kind].planned+=row.planned;result[row.kind].scenario+=row.scenario;return result;
  },{income:{planned:0,scenario:0},expense:{planned:0,scenario:0}}):null;
  if(totals)totals.balance={planned:totals.income.planned-totals.expense.planned,scenario:totals.income.scenario-totals.expense.scenario};
  return {valid,hiddenError,rows,totals};
}
