import React from "react";
import {useSharedWorksheet,saveWorkspaceBatch} from "./workspace-state.js";
import "./budget-workspace.css";
import {BUDGET_ROW_CAP,budgetDatasets,calculateBudget,rowLabel,amountDraft,all,isBudgetKind} from "./budget-state.js";

// Fixed-size typed datasets allow a variable number of visible user rows
// without inventing an opaque blob, schema, backend action or new storage.
const formatFactory=currency=>new Intl.NumberFormat(undefined,{style:"currency",currency,minimumFractionDigits:2,maximumFractionDigits:2});
function BudgetComparison({result,money}){
  const totals=result?.totals;
  return <div className="dz-budget-comparison" aria-label="Plan and scenario comparison">
    {[["Income","income"],["Expenses","expense"],["Balance","balance"]].map(([label,key])=><article key={key} data-negative={key==="balance"&&totals&&(totals.balance.planned<0||totals.balance.scenario<0)}>
      <h4>{label}</h4><dl><div><dt>Plan</dt><dd><output aria-label={"Planned "+label.toLowerCase()}>{totals?money(totals[key].planned):"Unavailable"}</output></dd></div>
      <div><dt>Scenario</dt><dd><output aria-label={"Scenario "+label.toLowerCase()}>{totals?money(totals[key].scenario):"Unavailable"}</output></dd></div>
      <div><dt>Difference</dt><dd><output aria-label={label+" difference"}>{totals?money(totals[key].scenario-totals[key].planned):"Unavailable"}</output></dd></div></dl>
    </article>)}
  </div>;
}
function BudgetExpenseChart({result,money}){
  const rows=result?.totals?result.rows.filter(row=>row.kind==="expense"):[];
  const max=Math.max(1,...rows.flatMap(row=>[row.planned,row.scenario]));
  return <section className="dz-budget-chart" aria-label="Live expense comparison chart"><header><h4>Expenses by category</h4><span><i data-series="planned"/> Plan <i data-series="scenario"/> Scenario</span></header>
    {!result?.valid?<p>Resolve incomplete or duplicated rows to update the comparison.</p>:!rows.length?<p>No expense rows yet.</p>:<div>{rows.map(row=><div className="dz-budget-bars" key={row.index}><strong>{row.label}</strong><div><meter data-series="planned" min={0} max={max} value={row.planned} aria-label={row.label+" planned expense"}/><span>{money(row.planned)}</span></div><div><meter data-series="scenario" min={0} max={max} value={row.scenario} aria-label={row.label+" scenario expense"}/><span>{money(row.scenario)}</span></div></div>)}</div>}
  </section>;
}
export function BudgetWorkspace({data,origin,path}){
  const schemas=React.useMemo(()=>budgetDatasets(data),[data]);
  const labels=useSharedWorksheet(schemas[0],origin,path+".0",{validateValues:v=>all(v,rowLabel)});
  const kindsState=useSharedWorksheet(schemas[1],origin,path+".1",{validateValues:v=>all(v,isBudgetKind)});
  const plan=useSharedWorksheet(schemas[2],origin,path+".2",{validateValues:v=>all(v,amountDraft)});
  const scenario=useSharedWorksheet(schemas[3],origin,path+".3",{validateValues:v=>all(v,amountDraft)});
  const states=[labels,kindsState,plan,scenario],result=calculateBudget(labels.values,kindsState.values,plan.values,scenario.values);
  const formatter=React.useMemo(()=>formatFactory(data.currency),[data.currency]),money=cents=>formatter.format(cents/100);
  const [preview,setPreview]=React.useState(null);
  const active=result?.rows||[],canAdd=active.length<BUDGET_ROW_CAP&&kindsState.values.includes("hidden");
  const needsSave=states.some(s=>s.needsSave);
  const ready=states.every(s=>Boolean(s.batchTarget?.({includeUnchanged:true})));
  const canSave=!!result?.valid&&needsSave&&ready;
  const snapshot=()=>JSON.stringify(states.map(s=>({revision:s.revision,values:s.values})));
  const stored=states.every(s=>Number.isSafeInteger(s.revision)&&s.revision>0&&!s.needsSave);
  const saving=states.some(s=>s.status==="Saving together…"||s.status==="Saving…");
  const conflicted=states.some(s=>/conflict|unconfirmed|differ|unavailable/i.test(s.status));
  const update=(target,index,value)=>{setPreview(null);target.setValues(old=>old.map((existing,i)=>i===index?value:existing));};
  const add=kind=>{const index=kindsState.values.indexOf("hidden");if(index<0)return;update(labels,index,(kind==="income"?"New income ":"New expense ")+(index+1));update(plan,index,"0");update(scenario,index,"0");update(kindsState,index,kind);};
  const remove=index=>{update(kindsState,index,"hidden");update(labels,index,"");update(plan,index,"0");update(scenario,index,"0");};
  const copyPlan=()=>{setPreview(null);scenario.setValues(old=>old.map((_,i)=>plan.values[i]));};
  const useScenario=()=>{setPreview(null);plan.setValues(old=>old.map((_,i)=>scenario.values[i]));};
  const reset=()=>{if(!window.confirm("Reset the budget draft to the original generated values? No saved values will be changed."))return;setPreview(null);states.forEach((state,i)=>state.setValues(schemas[i].items.map(item=>String(item.value))));};
  const reload=()=>{if(!window.confirm("Reload all four budget datasets and discard any unsaved draft values?"))return;setPreview(null);states.forEach(state=>state.reload({confirmed:true}));};
  const clearHidden=()=>{setPreview(null);labels.setValues(old=>old.map((v,i)=>kindsState.values[i]==="hidden"?"":v));plan.setValues(old=>old.map((v,i)=>kindsState.values[i]==="hidden"?"0":v));scenario.setValues(old=>old.map((v,i)=>kindsState.values[i]==="hidden"?"0":v));};
  const review=()=>{if(canSave)setPreview({key:snapshot(),rows:active.map(row=>({...row}))});};
  const confirm=async()=>{if(!canSave||preview?.key!==snapshot())return;setPreview(null);await saveWorkspaceBatch(states,{includeUnchanged:true});};
  return <div className="dz-budget-workspace">
    <p className="dz-budget-intro">Compare two plans in {data.currency}. Edit values and categories to update every calculation locally. No banking, payment or external action is performed.</p>
    <BudgetComparison result={result} money={money}/>
    <div className="dz-budget-main">
      <section className="dz-budget-grid" aria-label="Editable budget categories">
        <header><h4>Budget categories</h4><span>{active.length} of {BUDGET_ROW_CAP} rows</span></header>
        <div className="dz-budget-table-wrap" role="region" tabIndex={0} aria-label="Scrollable budget table"><table><thead><tr><th scope="col">Category</th><th scope="col">Type</th><th scope="col">Plan</th><th scope="col">Scenario</th><th scope="col"><span className="dz-budget-sr">Remove</span></th></tr></thead><tbody>
        {active.map(row=><tr key={row.index} data-invalid={!!row.error}>
          <td><label><span className="dz-budget-mobile-label">Category</span><input type="text" aria-label={"Category "+(row.index+1)} maxLength={80} value={labels.values[row.index]} onChange={e=>update(labels,row.index,e.target.value)} aria-invalid={row.error?true:undefined}/></label>{row.error&&<small role="status">{row.error}</small>}</td>
          <td><label><span className="dz-budget-mobile-label">Type</span><select aria-label={"Type "+(row.index+1)} value={kindsState.values[row.index]} onChange={e=>update(kindsState,row.index,e.target.value)}><option value="income">Income</option><option value="expense">Expense</option></select></label></td>
          <td><label><span className="dz-budget-mobile-label">Plan</span><input type="text" inputMode="decimal" aria-label={"Plan amount "+(row.index+1)} value={plan.values[row.index]} maxLength={11} onChange={e=>update(plan,row.index,e.target.value)}/></label></td>
          <td><label><span className="dz-budget-mobile-label">Scenario</span><input type="text" inputMode="decimal" aria-label={"Scenario amount "+(row.index+1)} value={scenario.values[row.index]} maxLength={11} onChange={e=>update(scenario,row.index,e.target.value)}/></label></td>
          <td><button type="button" aria-label={"Remove category "+(row.index+1)} onClick={()=>remove(row.index)}>Remove</button></td>
        </tr>)}</tbody></table></div>
        {!active.length&&<p>No categories. Add income or an expense to begin.</p>}
        <div className="dz-budget-actions"><button type="button" disabled={!canAdd} onClick={()=>add("income")}>+ Add income</button><button type="button" disabled={!canAdd} onClick={()=>add("expense")}>+ Add expense</button><button type="button" disabled={!result?.valid} onClick={copyPlan}>Copy plan to scenario</button><button type="button" disabled={!result?.valid} onClick={useScenario}>Use scenario as plan</button></div>
      </section>
      <BudgetExpenseChart result={result} money={money}/>
    </div>
    <section className="dz-budget-save" aria-label="Budget save review">
      <h4>Save this budget</h4>
      <p role="status">{saving?"Saving the four reviewed datasets together…":conflicted?"One or more datasets need readback or conflict resolution. No unconfirmed save is treated as successful.":stored?"Saved to this conversation · confirmed revisions "+states.map(s=>s.revision).join(" / "):ready?"Local draft · review and save explicitly":"Local preview · saved values not available in this context."}</p>
      {!result?.valid&&<p>Correct incomplete, duplicated or hidden budget values before saving.</p>}{result?.hiddenError&&<button type="button" onClick={clearHidden}>Clear hidden row values in this draft</button>}
      <div className="dz-budget-actions"><button type="button" disabled={!canSave} onClick={review}>Review budget save</button><button type="button" disabled={!states.every(s=>s.canReload)} onClick={reload}>Reload budget</button><button type="button" onClick={reset}>Reset draft</button></div>
      {preview&&<div className="dz-budget-review"><strong>Save exactly these {preview.rows.length} rows to this conversation?</strong><p>Plan and scenario amounts are saved together with category labels and types. No external application or payment changes.</p><ul>{preview.rows.map(row=><li key={row.index}>{row.label} · {row.kind} · {money(row.planned)} / {money(row.scenario)}</li>)}</ul><div className="dz-budget-actions"><button type="button" disabled={!canSave||preview.key!==snapshot()} onClick={()=>void confirm()}>Confirm budget save</button>{preview.key!==snapshot()&&<small>The draft or saved revision changed. Review again before saving.</small>}<button type="button" onClick={()=>setPreview(null)}>Cancel review</button></div></div>}
      {conflicted&&<details><summary>Dataset save and recovery details</summary>{states.map((state,i)=><div key={i}><strong>{schemas[i].title}</strong><p>{state.status}</p>{state.canReconcile&&<button type="button" onClick={state.reconcile}>Review saved changes</button>}{state.mergeReview&&<><p>Conflicting fields: {state.mergeReview.conflicts.length}. Choose a draft or saved value source; no change is saved yet.</p><button type="button" onClick={()=>state.resolveMerge("local")}>Keep my conflicting edits</button><button type="button" onClick={()=>state.resolveMerge("remote")}>Use saved conflicting values</button></>}</div>)}</details>}
    </section>
  </div>;
}
