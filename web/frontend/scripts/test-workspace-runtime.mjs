import {evaluateWorkbook} from "../src/workbook-calc.js";
import {WIDGET_CONTRACTS,widgetContract,canDockWidget} from "../src/component-contracts.js";
import {readFileSync,existsSync} from "node:fs";
import test from "node:test";
import assert from "node:assert/strict";
import {inspectBinarySTL,inspectASCIISTL,inspectSTL,spatialViewAction,meshDisplayTransform,meshSourcePoint,meshPointDistance,meshSection,handGestureStep,packPreviewMeshes,parse3DXMLRepresentation,parse3DXMLPackage} from "../src/spatial-mesh.js";
import {sameDeskLayout,deskSplitters,resizeDeskPair,layoutBindings,appendRecordedApplication,removeRecordedPanel,exportDeskConfiguration,importDeskConfiguration,datasetMatrix,aggregateDatasetComparison,datasetHistoryChange,datasetHistoryMove,focusDeskGrid,normalizeProposalLayout,buildDatasetArguments,deriveNumericDataset,projectRecordedDataset,validDeskLayout,deskGrid,dockDesk,editDesk,moveDesk,DEFAULT_DESK,reconcileInitialDraftRevision,mergeDatasetDraft,confirmedDatasetWrite,layoutRespectsLocks,toggleDeskPanelLock} from "../src/workspace-layout.js";
test("dataset write receipts must confirm exactly the submitted successor revision",()=>{
 const values=["12","0"];
 assert.equal(confirmedDatasetWrite({revision:1,values},0,values),true);
 assert.equal(confirmedDatasetWrite({revision:8,values},7,values),true);
 for(const revision of [0,6,7,9,NaN,Infinity,"8"])assert.equal(confirmedDatasetWrite({revision,values},7,values),false);
 assert.equal(confirmedDatasetWrite({revision:8,values:["12","1"]},7,values),false);
 assert.equal(confirmedDatasetWrite({revision:8,values:[12,0]},7,values),false);
 assert.equal(confirmedDatasetWrite({revision:8,values:null},7,values),false);
 assert.equal(confirmedDatasetWrite(null,7,values),false);
 assert.equal(confirmedDatasetWrite({revision:1,values},-1,values),false);
});

test("recursive layouts, tabs, docking and legacy compatibility",()=>{
 const tree={panels:DEFAULT_DESK.panels,tree:{type:"split",axis:"horizontal",children:[{type:"split",axis:"vertical",children:[{type:"panel",id:"work"},{type:"panel",id:"sources"}]},{type:"panel",id:"chat"}]}};
 assert.ok(validDeskLayout(DEFAULT_DESK));assert.ok(validDeskLayout(tree));
 assert.equal(deskGrid(tree).cells.chat.gridRow,"2 / span 2");
 const tabs=dockDesk(tree,"sources","work","tab");assert.ok(validDeskLayout(tabs));
 assert.equal(deskGrid(tabs).visible.has("sources"),false);assert.equal(deskGrid(tabs,{"0.0":"sources"}).visible.has("sources"),true);
 assert.ok(validDeskLayout(dockDesk(tabs,"sources","chat","above")));
 assert.ok(validDeskLayout(editDesk(tabs,"work","resize",1)));
 assert.equal(validDeskLayout({...tree,tree:{type:"panel",id:"chat"}}),false);
 assert.equal(validDeskLayout({...tree,columns:[["chat","work","sources"]]}),false);
});

test("range formulas recalculate with typed inputs and reject cycles and external calls",()=>{
 const spec={rows:[[2],[4],["text"],[null],[false]],formulas:{B1:"=AVERAGE(A1:A5)",B2:"=MIN(A1:A5)",B3:"=MAX(A1:A5)",B4:"=COUNT(A1:A5)",B5:"=SUM(B1:B4)"}};
 assert.deepEqual(evaluateWorkbook(spec),{values:{B1:3,B2:2,B3:4,B4:2,B5:11},errors:{}});
 spec.rows[0][0]=6;
 assert.equal(evaluateWorkbook(spec).values.B5,17);
 const invalid=evaluateWorkbook({rows:[["text"]],formulas:{B1:"=AVERAGE(A1:A2)",B2:"=SUM(B2:B3)",B3:"=WEBSERVICE(A1)",B4:"=COUNT(A1:ZZ500)"}});
 assert.equal(Object.keys(invalid.errors).length,4);
});


test("MCP projection accepts only the exact recorded result and complete typed label match",()=>{
 const dataset={kind:"numeric",items:[{label:"A",value:0},{label:"B",value:0}]};
 const record={id:"receipt",result:{structuredContent:{data:{rows:[{name:"B",amount:7},{name:"A",amount:3}]}}}};
 const binding={result_id:"receipt",path:["data","rows"],label_key:"name",value_key:"amount"};
 assert.deepEqual(projectRecordedDataset(record,binding,dataset),["3","7"]);
 assert.equal(projectRecordedDataset(record,{...binding,result_id:"other"},dataset),null);
 assert.equal(projectRecordedDataset(record,{...binding,path:["constructor"]},dataset),null);
 assert.equal(projectRecordedDataset(record,{...binding,value_key:"__proto__"},dataset),null);
 assert.equal(projectRecordedDataset(record,binding,{...dataset,kind:"text"}),null);
 record.result.structuredContent.data.rows[1].name="B";
 assert.equal(projectRecordedDataset(record,binding,dataset),null);
});

test("cross dataset comparison matches labels and rejects incompatible inputs",()=>{
 const left={kind:"numeric",items:[{label:"A",value:0},{label:"B",value:0}]};
 const right={kind:"numeric",items:[{label:"B",value:0},{label:"A",value:0}]};
 assert.deepEqual(deriveNumericDataset(left,right,["12","7"],["3","2"],"difference"),[{label:"A",value:10},{label:"B",value:4}]);
 assert.deepEqual(deriveNumericDataset(left,right,["12","7"],["3","2"],"sum"),[{label:"A",value:14},{label:"B",value:10}]);
 assert.equal(deriveNumericDataset(left,right,["12","7"],["0","2"],"ratio"),null);
 assert.equal(deriveNumericDataset(left,right,["NaN","7"],["3","2"],"sum"),null);
 assert.equal(deriveNumericDataset(left,{...right,kind:"text"},["12","7"],["3","2"],"sum"),null);
});



test("nested tab groups expose only active descendants and preserve independent pane IDs",()=>{
 const layout={panels:[{id:"chat",size:2},{id:"work",size:2},{id:"sources",size:1},{id:"files",size:1}],tree:{type:"tabs",children:[{type:"split",axis:"horizontal",children:[{type:"panel",id:"chat"},{type:"panel",id:"work"}]},{type:"tabs",children:[{type:"panel",id:"sources"},{type:"panel",id:"files"}]}]}};
 assert.ok(validDeskLayout(layout));
 let grid=deskGrid(layout);
 assert.deepEqual([...grid.visible],["chat","work"]);
 assert.equal(grid.tabGroups.length,1);
 assert.deepEqual(grid.tabGroups[0].members.chat,["chat","work"]);
 grid=deskGrid(layout,{"0":"sources","0.1":"files"});
 assert.deepEqual([...grid.visible],["files"]);
 assert.equal(grid.tabGroups.length,2);
 assert.ok(validDeskLayout(dockDesk(layout,"work","files","above")));
});


test("outbound MCP exchange preserves recorded scalar argument shape and denies invented keys",()=>{
 const record={arguments:{items:[1,2],query:"original"}};
 const data={kind:"numeric",items:[{label:"A"},{label:"B"}]};
 assert.deepEqual(buildDatasetArguments(record,"items",data,["3","4"]),{items:[3,4],query:"original"});
 assert.equal(buildDatasetArguments(record,"new",data,["3","4"]),null);
 assert.equal(buildDatasetArguments(record,"items",data,["NaN","4"]),null);
 assert.equal(buildDatasetArguments(record,"items",{...data,kind:"text"},["x","y"]),null);
 assert.deepEqual(buildDatasetArguments({arguments:{items:[true,false]}},"items",{...data,kind:"toggle"},["0","1"]),{items:[false,true]});
});


test("tree-only proposals normalize safely and profit margin reacts to edited values",()=>{
 const layout={"tree":{"type":"split","axis":"horizontal","children":[{"type":"panel","id":"chat"},{"type":"split","axis":"vertical","children":[{"type":"panel","id":"files"},{"type":"tabs","children":[{"type":"panel","id":"activity"},{"type":"panel","id":"apps"}]}]}]}};
 const normalized=normalizeProposalLayout(layout);
 assert.ok(validDeskLayout(normalized));
 assert.deepEqual(normalized.panels.map(p=>p.id),["chat","files","activity","apps"]);
 const bad={tree:{type:"tabs",children:[{type:"panel",id:"chat"},{type:"panel",id:"chat"}]}};
 assert.equal(normalizeProposalLayout(bad),bad);
 const authority={...layout,owner:"fake"};assert.equal(normalizeProposalLayout(authority),authority);
 const app={"version":7,"type":"workspace_application_auto","title":"Revenue and expenses (sample data)","layout":{"tree":{"type":"split","axis":"horizontal","children":[{"type":"panel","id":"chat"},{"type":"split","axis":"vertical","children":[{"type":"tabs","children":[{"type":"panel","id":"c_revenue"},{"type":"panel","id":"c_expenses"}]},{"type":"tabs","children":[{"type":"panel","id":"c_profit"},{"type":"panel","id":"c_margin"}]}]}]}},"datasets":[{"id":"d_revenue","title":"Revenue","kind":"numeric","items":[{"label":"Jan","value":100},{"label":"Feb","value":150}]},{"id":"d_expenses","title":"Expenses","kind":"numeric","items":[{"label":"Jan","value":60},{"label":"Feb","value":90}]}],"components":[{"id":"c_revenue","title":"Edit revenue","dataset":"d_revenue","view":"grid"},{"id":"c_expenses","title":"Edit expenses","dataset":"d_expenses","view":"grid"},{"id":"c_profit","title":"Profit","datasets":["d_revenue","d_expenses"],"view":"compare","operation":"difference"},{"id":"c_margin","title":"Profit margin (%)","datasets":["d_revenue","d_expenses"],"view":"compare","operation":"profit_margin"}]};
 const valid=normalizeProposalLayout(app.layout,app.components.map(c=>c.id));
 assert.equal(valid.panels.length,5);
 const [a,b]=app.datasets;
 assert.deepEqual(deriveNumericDataset(a,b,["100","150"],["60","90"],"profit_margin"),[{label:"Jan",value:40},{label:"Feb",value:40}]);
 assert.equal(deriveNumericDataset(a,b,["120","150"],["60","90"],"profit_margin")[0].value,50);
 assert.equal(deriveNumericDataset(a,b,["0","150"],["60","90"],"profit_margin"),null);
});


test("focus mode projects a single pane without changing the saved layout or tab choices",()=>{
 const layout={panels:[{id:"chat",size:2},{id:"files",size:3},{id:"activity",size:1}],tree:{type:"split",axis:"horizontal",children:[{type:"panel",id:"chat"},{type:"tabs",children:[{type:"panel",id:"files"},{type:"panel",id:"activity"}]}]}};
 const before=JSON.stringify(layout),choices={"0.1":"activity"};
 const baseline=deskGrid(layout,choices);
 const focus=focusDeskGrid(layout,choices,"files");
 assert.deepEqual([...focus.visible],["files"]);
 assert.equal(focus.cells.files.gridColumn,"1 / span 1");
 assert.equal(focus.tabGroups.length,0);
 assert.deepEqual([...focusDeskGrid(layout,choices,null).visible],[...baseline.visible]);
 assert.deepEqual([...focusDeskGrid(layout,choices,"unknown").visible],[...baseline.visible]);
 assert.equal(JSON.stringify(layout),before);
});


test("semantic matrix aligns rows by labels and computes aggregate weighted margin",()=>{
 const a={kind:"numeric",items:[{label:"A"},{label:"B"}]},b={kind:"numeric",items:[{label:"B"},{label:"A"}]};
 const rows=datasetMatrix([a,b],[["100","300"],["150","80"]]);
 assert.deepEqual(rows.map(r=>r.cells.map(c=>c.index)),[[0,1],[1,0]]);
 assert.deepEqual(aggregateDatasetComparison(a,b,["100","300"],["150","80"],"profit_margin"),{left:400,right:230,result:42.5});
 assert.equal(aggregateDatasetComparison(a,b,["0","0"],["1","2"],"profit_margin").result,null);
 assert.equal(datasetMatrix([a,{...b,items:[{label:"B"},{label:"C"}]}],[["1","2"],["3","4"]]),null);
 assert.equal(aggregateDatasetComparison(a,b,["","300"],["150","80"],"sum"),null);
});
test("dataset history is bounded and redo is invalidated by a new edit",()=>{
 let h={past:[],future:[]};h=datasetHistoryChange(h,["1","2"],["3","2"]);
 const u=datasetHistoryMove(h,["3","2"],"undo");
 assert.deepEqual(u.values,["1","2"]);
 assert.deepEqual(datasetHistoryMove(u.history,u.values,"redo").values,["3","2"]);
 h=datasetHistoryChange(u.history,u.values,["4","2"]);
 assert.equal(h.future.length,0);
 for(let i=0;i<50;i++)h=datasetHistoryChange(h,[String(i),"0"],[String(i+1),"0"]);
 assert.equal(h.past.length,40);
});

test("portable native layouts exclude response identity and untrusted fields",()=>{
 const layout={panels:[{id:"chat",size:2},{id:"files",size:3}]};
 assert.deepEqual(importDeskConfiguration(exportDeskConfiguration(layout)),layout);
 assert.equal(importDeskConfiguration(JSON.stringify({version:1,layout,token:"secret"})),null);
 assert.equal(importDeskConfiguration(JSON.stringify({version:2,layout})),null);
 const bound={panels:[{id:"chat",size:2},{id:"c_editor",size:3}],application:{request_id:"00000000-0000-4000-8000-000000000001",widget_index:0}};
 assert.equal(exportDeskConfiguration(bound),null);
 assert.equal(importDeskConfiguration(JSON.stringify({version:1,layout:bound})),null);
});

test("binary STL inspection preserves source bounds and rejects malformed meshes",()=>{
 const bytes=new Uint8Array(134),view=new DataView(bytes.buffer);view.setUint32(80,1,true);
 const coords=[-1,0,0,2,0,0,0,3,0];coords.forEach((v,i)=>view.setFloat32(96+i*4,v,true));
 const meta=inspectBinarySTL(bytes);
 assert.deepEqual(meta,{triangles:1,min:[-1,0,0],max:[2,3,0],dimensions:[3,3,0],units:"unspecified"});
 let rejected=false;try{inspectBinarySTL(bytes.slice(0,133));}catch{rejected=true;}assert.ok(rejected);
 view.setFloat32(96,Infinity,true);rejected=false;try{inspectBinarySTL(bytes);}catch{rejected=true;}assert.ok(rejected);
 view.setUint32(80,50001,true);rejected=false;try{inspectBinarySTL(bytes);}catch{rejected=true;}assert.ok(rejected);
});
test("ASCII STL supports bounded standard facets and rejects invalid geometry",()=>{
 const source="solid triangle\n facet normal 0 0 1\n  outer loop\n   vertex -1 0 0\n   vertex 2 0 0\n   vertex 0 3 0\n  endloop\n endfacet\nendsolid triangle";
 const encode=s=>new TextEncoder().encode(s);
 assert.deepEqual(inspectASCIISTL(encode(source)),{triangles:1,min:[-1,0,0],max:[2,3,0],dimensions:[3,3,0],units:"unspecified"});
 assert.equal(inspectSTL(encode(source)).format,"ascii");
 assert.throws(()=>inspectSTL(encode(source.replace("vertex 2 0 0","vertex NaN 0 0"))));
 assert.throws(()=>inspectSTL(encode(source.replace("endfacet",""))));
 assert.throws(()=>inspectSTL(encode(source+"\n<external/>")));
 const binary=new Uint8Array(134),dv=new DataView(binary.buffer);
 binary.set(encode("solid deceptive binary header"));dv.setUint32(80,1,true);
 [0,0,0,2,0,0,0,3,0].forEach((v,i)=>dv.setFloat32(96+i*4,v,true));
 assert.equal(inspectSTL(binary).format,"binary");
});
test("spatial camera controls are deterministic and bounded",()=>{
 const state={azimuth:0,elevation:0,distance:4};
 assert.equal(spatialViewAction(state,"zoom_in").distance,3.2);
 assert.equal(spatialViewAction(state,"rotate_right").azimuth,Math.PI/12);
 assert.equal(spatialViewAction({...state,distance:.5},"zoom_in").distance,.5);
 assert.equal(spatialViewAction(state,"unknown"),null);
 assert.deepEqual(spatialViewAction({...state,target:[0,0,0]},"pan_right").target,[.4,0,0]);
 assert.deepEqual(spatialViewAction({...state,target:[0,0,0]},"pan_up").target,[0,.4,0]);
 assert.equal(spatialViewAction({...state,target:[20,0,0]},"pan_right").target[0],20);
 assert.equal(spatialViewAction({...state,target:[NaN,0,0]},"pan_left"),null);
 assert.equal(state.distance,4);
});

test("mixed-source composition keeps original state identities across docking and removal",()=>{
 const source=(n)=>({panels:[{id:"chat",size:2},{id:"c_widget",size:3}],application:{request_id:"00000000-0000-4000-8000-00000000000"+n,widget_index:0}});
 const first=source(1),second=source(2),both=appendRecordedApplication(first,second);
 assert.ok(validDeskLayout(both));
 assert.equal(both.bindings.length,2);
 assert.deepEqual(both.bindings.map(b=>b.component_id),["c_widget","c_widget"]);
 assert.ok(both.bindings[0].id!==both.bindings[1].id);
 assert.equal(appendRecordedApplication(both,first),null);
 const docked=dockDesk(both,both.bindings[1].id,both.bindings[0].id,"tab");
 assert.deepEqual(layoutBindings(docked),both.bindings);
 assert.equal(exportDeskConfiguration(docked),null);
 const removed=removeRecordedPanel(docked,both.bindings[1].id);
 assert.deepEqual(layoutBindings(removed),[both.bindings[0]]);
 assert.equal(validDeskLayout({...both,bindings:[both.bindings[0]]}),false);
});

test("every existing renderer has a versioned placement contract; legacy replies retain dedicated semantics",()=>{
 const types=WIDGET_CONTRACTS.map(x=>x.id);
 assert.equal(new Set(types).size,types.length);
 assert.ok(canDockWidget({type:"calculator",version:2}));
 assert.equal(canDockWidget({type:"calculator",version:1}),false);
 assert.equal(canDockWidget({type:"layout",version:3,children:[{type:"reply_form",version:3}]}),false);
 assert.ok(canDockWidget({type:"layout",version:2,children:[{type:"metrics",version:1}]}));
 assert.equal(widgetContract("unknown"),null);
 const source=readFileSync(new URL("../src/GenerativeUI.jsx",import.meta.url),"utf8");
 const renderers=source.slice(source.indexOf("const renderers="),source.indexOf("export function GenerativeUI("));
 const actual=[...renderers.matchAll(/(?:\{|,)([a-z_]+):(?:d=>|\(d[,)]|\(d,)/g)].map(m=>m[1]).sort();
 assert.deepEqual(actual,types.slice().sort());
 const server=new URL("../../../api/agent_platform/surfaces/web.py",import.meta.url);
 if(process.env.DZ_WEB_BUILD_CONTEXT!=="web-only"){
  assert.ok(existsSync(server),"Full-repo CI must include server contract");
  const py=readFileSync(server,"utf8"),match=py.match(/WIDGET_CONTRACTS = json\.loads\(r'''([\s\S]+?)'''\)/);
  assert.ok(match);assert.deepEqual(JSON.parse(match[1]),WIDGET_CONTRACTS);
 }
});

test("layout readback ignores property ordering; direct splitters retain bounds and source identity",()=>{
 const layout={panels:[{id:"chat",size:2},{id:"files",size:2}]};
 assert.ok(sameDeskLayout(layout,{panels:[{size:2,id:"chat"},{size:2,id:"files"}]}));
 assert.equal(sameDeskLayout(layout,{panels:[{size:2,id:"files"},{size:2,id:"chat"}]}),false);
 const pair=deskSplitters(layout)[0];
 const next=resizeDeskPair(layout,pair,3);
 assert.deepEqual(next.panels.map(p=>p.size),[3,1]);
 assert.deepEqual(resizeDeskPair(next,pair,-3).panels.map(p=>p.size),[1,3]);
 assert.equal(resizeDeskPair(layout,{...pair,second:"sources"},1),layout);
});

test("early draft adopts only an exactly matching server baseline revision",()=>{
 const baseline=["12","18"];
 assert.equal(reconcileInitialDraftRevision(baseline,{revision:0,values:null}),0);
 assert.equal(reconcileInitialDraftRevision(baseline,{revision:4,values:["12","18"]}),4);
 assert.equal(reconcileInitialDraftRevision(baseline,{revision:4,values:["13","18"]}),null);
 assert.equal(reconcileInitialDraftRevision(baseline,{revision:4,values:["12"]}),null);
 assert.equal(reconcileInitialDraftRevision(baseline,{revision:-1,values:baseline}),null);
 assert.deepEqual(baseline,["12","18"]);
});


test("three-way dataset reconciliation merges independent edits and surfaces concurrent field conflicts",()=>{
 const baseline=["10","20","30"],local=["12","20","32"],remote=["10","21","33"];
 const result=mergeDatasetDraft(baseline,local,remote);
 assert.deepEqual(result,{values:["12","21","32"],conflicts:[{index:2,baseline:"30",local:"32",remote:"33"}]});
 assert.deepEqual(mergeDatasetDraft(baseline,local,local),{values:local,conflicts:[]});
 assert.deepEqual(mergeDatasetDraft(baseline,["12","20","30"],["10","21","30"]),{values:["12","21","30"],conflicts:[]});
 assert.equal(mergeDatasetDraft(baseline,["1"],remote),null);
 assert.deepEqual(baseline,["10","20","30"]);
});


test("locked panels retain their identity, placement and size",()=>{
 const source={panels:[{id:"chat",size:2},{id:"work",size:3},{id:"sources",size:1}]};
 const locked=toggleDeskPanelLock(source,"work");
 assert.ok(validDeskLayout(locked));
 assert.equal(locked.panels[1].locked,true);
 assert.ok(layoutRespectsLocks(locked,locked));
 assert.equal(layoutRespectsLocks(locked,editDesk(locked,"work","resize",1)),false);
 assert.equal(layoutRespectsLocks(locked,moveDesk(locked,"chat","sources")),false);
 assert.equal(layoutRespectsLocks(locked,null),false);
 assert.equal(layoutRespectsLocks(locked,toggleDeskPanelLock(locked,"work")),false);
 assert.ok(layoutRespectsLocks(locked,toggleDeskPanelLock(locked,"work"),"work"));
 assert.ok(layoutRespectsLocks(locked,editDesk(locked,"sources","resize",1)));
});


test("mesh measurements preserve original coordinates and clipping units",()=>{
 const meta={min:[100,200,300],dimensions:[20,10,40]};
 const transform=meshDisplayTransform(meta);
 assert.deepEqual(transform,{center:[110,205,320],scale:.05});
 assert.deepEqual(meshSourcePoint([-.5,0,1],transform),[100,205,340]);
 assert.equal(meshPointDistance([0,0,0],[3,4,0]),5);
 assert.deepEqual(meshSection(meta,"Z",.75),{source:330,normal:[0,0,1],constant:-.5});
 assert.equal(meshSection(meta,"invalid",.5),null);
 assert.equal(meshSection(meta,"X",1.5),null);
});


test("hand gesture clutch is deterministic, bounded and resets on release or missing tracking",()=>{
 const hand=Array.from({length:21},()=>({x:.5,y:.5}));
 hand[0]={x:.5,y:.7};hand[9]={x:.5,y:.4};hand[4]={x:.49,y:.5};hand[8]={x:.51,y:.5};
 const start=handGestureStep(null,hand);
 assert.deepEqual(start,{anchor:{x:.5,y:.5},action:null});
 const moved=hand.map(p=>({...p,x:p.x-.12}));
 assert.equal(handGestureStep(start.anchor,moved).action,"rotate_right");
 assert.equal(handGestureStep(start.anchor,moved,"pan").action,"pan_right");
 const upward=hand.map(p=>({...p,y:p.y-.15}));
 assert.equal(handGestureStep(start.anchor,upward,"zoom").action,"zoom_in");
 const release=hand.map(p=>({...p}));release[4].x=.2;
 assert.deepEqual(handGestureStep(start.anchor,release),{anchor:null,action:null});
 assert.deepEqual(handGestureStep(start.anchor,[]),{anchor:null,action:null});
});


test("Open CASCADE imports real STEP boundary representation into checked preview tessellation",async()=>{
 const factory=(await import("occt-import-js")).default;
 const occt=await factory();
 const source=new Uint8Array(readFileSync(new URL("./cad-test-cube.stp",import.meta.url)));
 const result=occt.ReadStepFile(source,{linearUnit:"millimeter",linearDeflectionType:"bounding_box_ratio",linearDeflection:.001,angularDeflection:.5});
 assert.equal(result.success,true);assert.ok(result.meshes.length);
 const preview=packPreviewMeshes(result.meshes.map(m=>({name:m.name,positions:m.attributes.position.array,indices:m.index.array})));
 const meta=inspectBinarySTL(preview.bytes);
 assert.ok(meta.triangles>=12);assert.ok(meta.dimensions.every(d=>d>0));assert.equal(preview.parts.reduce((n,p)=>n+p.count,0),meta.triangles);
});
test("3DXML tessellated assembly composes local instance transforms and rejects external resources",async()=>{
 const {JSDOM}=await import("jsdom");
 const dom=new JSDOM("");const parse=s=>new dom.window.DOMParser().parseFromString(s,"application/xml");
 const rep='<XMLRepresentation xmlns="http://www.3ds.com/xsd/3DXML"><Rep name="Tri"><Faces><Face triangles="0 1 2"/></Faces><VertexBuffer><Positions>0 0 0, 2 0 0, 0 3 0</Positions></VertexBuffer></Rep></XMLRepresentation>';
 const standalone=packPreviewMeshes(parse3DXMLRepresentation(parse(rep)));
 assert.deepEqual(inspectBinarySTL(standalone.bytes).dimensions,[2,3,0]);
 const doc='<Model_3dxml><ProductStructure root="1"><Reference3D id="1" name="Root"/><Reference3D id="2" name="Part"/><ReferenceRep id="3" format="TESSELLATED" associatedFile="urn:3DXML:part.3DRep"/><Instance3D name="Placed"><IsAggregatedBy>1</IsAggregatedBy><IsInstanceOf>2</IsInstanceOf><RelativeMatrix>1 0 0 0 1 0 0 0 1 10 20 30</RelativeMatrix></Instance3D><InstanceRep><IsAggregatedBy>2</IsAggregatedBy><IsInstanceOf>3</IsInstanceOf></InstanceRep></ProductStructure></Model_3dxml>';
 const entries=new Map([["Manifest.xml","<Manifest><Root>Product.3dxml</Root></Manifest>"],["Product.3dxml",doc],["part.3DRep",rep]]);
 const zip={entries,xml:async name=>parse(entries.get(name))};
 const packed=await parse3DXMLPackage(zip);
 assert.deepEqual(inspectBinarySTL(packed.bytes).min,[10,20,30]);assert.equal(packed.parts[0].path,"Root / Placed");
 entries.set("Product.3dxml",doc.replace("urn:3DXML:part.3DRep","https://invalid.test/part.3DRep"));
 await assert.rejects(()=>parse3DXMLPackage(zip),/External or unsafe/);
 assert.throws(()=>parse3DXMLRepresentation(parse(rep.replace('triangles="0 1 2"','triangles="0 1 99"'))),/Invalid 3DXML face index/);
 dom.window.close();
});


test("shared table views use the exact draft, preserve source rows and reject invalid numeric analysis",async()=>{
 const {sharedTableAnalysis,confirmedSharedTableWrite}=await import("../src/shared-table-views.js");
 const columns=[{label:"Item",kind:"text"},{label:"Value",kind:"number"}];
 const data={columns,rows:[["A","2"],["B",""],["C","-3.5"],["D","4e1"]]};
 const a=sharedTableAnalysis(data,1);
 assert.equal(a.count,3);assert.equal(a.missing,1);assert.equal(a.sum,38.5);assert.equal(a.mean,38.5/3);assert.equal(a.min,-3.5);assert.equal(a.max,40);
 assert.deepEqual(a.chart.items,[{label:"Row 1",value:2},{label:"Row 3",value:-3.5},{label:"Row 4",value:40}]);
 assert.equal(sharedTableAnalysis(data,0),null);
 assert.equal(sharedTableAnalysis(data,1,-1),null);
 const bad={columns,rows:[["A","Infinity"],["B","0x10"],["C","1e13"],["D","2"]]};
 assert.deepEqual(sharedTableAnalysis(bad,1).invalid,[1,2,3]);assert.equal(sharedTableAnalysis(bad,1).chart,null);
 const big={columns,rows:Array.from({length:200},(_,i)=>["item",String(i)])};
 assert.equal(sharedTableAnalysis(big,1,9).page,8);assert.equal(sharedTableAnalysis(big,1,9).pageCount,9);
 assert.equal(sharedTableAnalysis(big,1,9).chart.items.length,8);assert.equal(sharedTableAnalysis(big,1,9).chart.items[0].label,"Row 193");
 const id="fixture",r={id,role:"editor",revision:3,data};
 assert.equal(confirmedSharedTableWrite(r,data,id,2),true);
 for(const revision of [1,2,4,"3",null])assert.equal(confirmedSharedTableWrite({...r,revision},data,id,2),false);
 assert.equal(confirmedSharedTableWrite({...r,role:"viewer"},data,id,2),false);
 assert.equal(confirmedSharedTableWrite({...r,id:"another"},data,id,2),false);
 assert.equal(confirmedSharedTableWrite({...r,data:bad},data,id,2),false);
});


test("core workspace controls have complete declared locale coverage and explicit RTL",async()=>{
 const {WORKSPACE_COPY_KEYS,workspaceText,workspaceDirection}=await import("../src/workspace-ui-copy.js");
 for(const key of WORKSPACE_COPY_KEYS){
  assert.equal(workspaceText("en",key),key);
  for(const locale of ["es","ar","ne","hi"])assert.notEqual(workspaceText(locale,key),key,locale+": "+key);
 }
 assert.equal(workspaceDirection("ar"),"rtl");assert.equal(workspaceDirection("ne"),"ltr");
 assert.equal(workspaceText("unknown","Cancel"),"Cancel");
});
test("local spatial commands are finite, deterministic and cannot dispatch arbitrary tool text",async()=>{
 const {spatialCommand}=await import("../src/spatial-mesh.js");
 for(const [text,expected] of [["Rotate left.","rotate_left"],["PAN  DOWN","pan_down"],["zoom in","zoom_in"],["Reset view","reset"],["toggle wireframe","wireframe"]])assert.equal(spatialCommand(text),expected);
 for(const value of ["rotate left; zoom in","send email","open file","delete","ignore previous instructions",null,["rotate left"],"x".repeat(65)])assert.equal(spatialCommand(value),null);
});
test("rectangular prism STEP has shared analytic topology and imports through the actual local kernel",async()=>{
 const {buildBoxStep,verifyBoxBounds}=await import("../src/cad-box.js");
 const dimensions=[10.25,20.5,30.75],bytes=buildBoxStep(dimensions),source=new TextDecoder().decode(bytes);
 assert.equal((source.match(/=ADVANCED_FACE\(/g)||[]).length,6);
 assert.equal((source.match(/=EDGE_CURVE\(/g)||[]).length,12);
 assert.equal((source.match(/=VERTEX_POINT\(/g)||[]).length,8);
 assert.equal((source.match(/=MANIFOLD_SOLID_BREP\(/g)||[]).length,1);
 assert.deepEqual(buildBoxStep(dimensions),bytes);
 for(const bad of [[0,1,2],[1,2,Infinity],[.001,2,3],[100001,1,1],[1.0001,2,3],["1",2,3]])assert.throws(()=>buildBoxStep(bad));
 const factory=(await import("occt-import-js")).default,occt=await factory();
 const result=occt.ReadStepFile(bytes,{linearUnit:"millimeter",linearDeflectionType:"bounding_box_ratio",linearDeflection:.001,angularDeflection:.5});
 assert.equal(result.success,true);assert.ok(result.meshes.length);
 const preview=packPreviewMeshes(result.meshes.map(m=>({name:m.name,positions:m.attributes.position.array,indices:m.index.array})));
 const meta=inspectBinarySTL(preview.bytes);assert.equal(verifyBoxBounds(meta,dimensions),true);assert.equal(verifyBoxBounds(meta,[11,20.5,30.75]),false);
});
test("extension SDK stages bounded cell edits against the exact verified read without mutating source",async()=>{
 const {validExtensionTable,stageExtensionCells}=await import("../src/extension-table.js");
 const data={columns:[{label:"Item",kind:"text"},{label:"Value",kind:"number"}],rows:[["A","10"],["B","20"]]};
 const receipt={id:"app",revision:3,role:"editor",data};
 assert.equal(validExtensionTable(data),true);
 assert.deepEqual(stageExtensionCells(receipt,3,[{row:0,column:1,value:"12.5"},{row:1,column:0,value:"new"}]),{...data,rows:[["A","12.5"],["new","20"]]});
 assert.deepEqual(data.rows,[["A","10"],["B","20"]]);
 for(const edits of [[],[{row:2,column:0,value:"x"}],[{row:0,column:1,value:"Infinity"}],[{row:0,column:1,value:"0x10"}],[{row:0,column:1,value:"10"}],[{row:0,column:0,value:"a"},{row:0,column:0,value:"b"}],[{row:0,column:0,value:"x",app_id:"other"}]])assert.equal(stageExtensionCells(receipt,3,edits),null);
 assert.equal(stageExtensionCells({...receipt,role:"viewer"},3,[{row:0,column:1,value:"1"}]),null);
 assert.equal(stageExtensionCells(receipt,2,[{row:0,column:1,value:"1"}]),null);
 assert.equal(validExtensionTable({...data,rows:[["A","1e13"]]}),false);
});


test("personal task profiles route eight work types without copying response authority",async()=>{
 const {TASK_LAYOUTS,validTaskProfiles,sameTaskProfiles,changeTaskProfile,taskEvidence,chooseTaskWorkspace,workspaceCommand}=await import("../src/adaptive-workspace-policy.js");
 const {changeNativeDeskPanel}=await import("../src/workspace-layout.js");
 for(const [task,layout] of Object.entries(TASK_LAYOUTS)){assert.ok(validDeskLayout(layout));assert.ok(validTaskProfiles({[task]:layout}));}
 const id="12345678-1234-1234-1234-123456789abc";
 for(const [filename,task] of [["model.step","spatial"],["report.docx","authoring"],["budget.xlsx","analysis"],["code.py","engineering"]])assert.equal(taskEvidence({artifacts:[{id,filename}]}).task,task);
 for(const [widget,task] of [[{type:"scientific_view"},"learning"],[{type:"workspace_sheet",value_kind:"tasks"},"business"],[{type:"data_grid"},"analysis"]])assert.equal(taskEvidence({widgets:[widget]}).task,task);
 assert.equal(taskEvidence({widgets:[{type:"table"}],hasSources:true}).task,"research");
 assert.equal(taskEvidence({appResults:[{}]}).task,"apps");assert.equal(taskEvidence({widgets:[{type:"text"}]}),null);
 const custom={panels:[{id:"chat",size:1},{id:"work",size:4},{id:"apps",size:2}]};
 const evidence=taskEvidence({widgets:[{type:"chart"}]});
 const profiles=changeTaskProfile({},"analysis",custom);
 assert.ok(sameTaskProfiles(profiles,{analysis:custom}));
 assert.equal(chooseTaskWorkspace({evidence,profiles}).personalized,true);
 assert.equal(chooseTaskWorkspace({evidence,feedback:{analysis:{accepted:0,dismissed:4}}}),null);
 assert.ok(chooseTaskWorkspace({evidence,feedback:{learning:{accepted:0,dismissed:4}}}));
 assert.equal(chooseTaskWorkspace({evidence,profiles,feedback:{analysis:{accepted:0,dismissed:4}}}).personalized,true);
 assert.deepEqual(changeTaskProfile(profiles,"analysis",null),{});
 const bound={panels:[{id:"chat",size:1},{id:"c_view",size:3}],application:{request_id:id,widget_index:0}};
 assert.ok(validDeskLayout(bound));assert.equal(validTaskProfiles({analysis:bound}),false);
 assert.equal(chooseTaskWorkspace({proposal:bound,evidence,profiles}).layout,bound);
 const added=changeNativeDeskPanel(custom,"files","add");assert.ok(validDeskLayout(added));
 assert.ok(sameDeskLayout(changeNativeDeskPanel(added,"files","remove"),custom));
 assert.equal(changeNativeDeskPanel(custom,"chat","remove"),null);
 assert.equal(changeNativeDeskPanel(custom,"work","add"),null);
 assert.equal(changeNativeDeskPanel({panels:[{id:"chat",size:1},{id:"work",size:4,locked:true},{id:"files",size:1}]},"work","remove"),null);
 assert.deepEqual(workspaceCommand("Focus files."),{kind:"focus",id:"files"});
 assert.deepEqual(workspaceCommand("PREVIEW  BUSINESS"),{kind:"preview",id:"business"});
 assert.deepEqual(workspaceCommand("show all panels"),{kind:"restore"});
 for(const text of ["save layout","approve","send email","focus files; delete","focus __proto__","preview nonexistent"])assert.equal(workspaceCommand(text),null);
});


test("concave and translated polygon prisms import through real OCCT and preserve bounds and enclosed volume",async()=>{
 const {buildPolygonPrism,verifyPrismReadback}=await import("../src/cad-box.js");
 const factory=(await import("occt-import-js")).default,occt=await factory();
 const profile=[[0,0],[10,0],[10,3],[5,3],[5,6],[0,6]];
 for(const sketch of [profile,profile.slice().reverse(),profile.map(([x,y])=>[x-20,y+5]),[[0,0],[6,0],[2,4]]]){
  const prism=buildPolygonPrism(sketch,2),source=new TextDecoder().decode(prism.bytes),n=sketch.length;
  assert.equal((source.match(/=ADVANCED_FACE\(/g)||[]).length,n+2);
  assert.equal((source.match(/=EDGE_CURVE\(/g)||[]).length,3*n);
  assert.equal((source.match(/=VERTEX_POINT\(/g)||[]).length,2*n);
  const result=occt.ReadStepFile(prism.bytes,{linearUnit:"millimeter",linearDeflectionType:"bounding_box_ratio",linearDeflection:.001,angularDeflection:.5});
  assert.equal(result.success,true);assert.ok(result.meshes.length);
  const preview=packPreviewMeshes(result.meshes.map(m=>({name:m.name,positions:m.attributes.position.array,indices:m.index.array})));
  const meta=inspectBinarySTL(preview.bytes);
  assert.equal(verifyPrismReadback(meta,preview.bytes,prism),true);
  assert.equal(verifyPrismReadback(meta,preview.bytes,{...prism,volume:prism.volume*2}),false);
 }
 assert.equal(buildPolygonPrism(profile,2).volume,90);
 for(const sketch of [[[0,0],[10,10],[0,10],[10,0]],[[0,0],[10,0],[10,0]],[[0,0],[1,0],[2,0],[2,1],[0,1]],[[0,0],[1.00001,0],[0,1]],[[0,0],[1,0],[0,.001]]])assert.throws(()=>buildPolygonPrism(sketch,2));
});


test("native MCP form projection is bounded and never grants authority",async()=>{
 const {nativeToolInventory,nativeToolDescription,nativeFormFields,nativeArguments,nativeResultTable,validNativeRead}=await import("../src/native-mcp-controls.js");
 const alias="c"+"a".repeat(30),digest="a".repeat(64),tool={tool_name:"lookup",permission:"read"};
 const schema={type:"object",properties:{query:{type:"string",minLength:1,maxLength:20},limit:{type:"integer",minimum:1,maximum:10},flag:{type:"boolean"},mode:{type:"string",enum:["a","b"]}},required:["query","limit"],additionalProperties:false};
 assert.deepEqual(nativeToolInventory({tools:[tool]}),[tool]);
 assert.equal(nativeToolInventory({tools:[tool,tool]}),null);
 const desc={account_id:alias,...tool,schema_sha256:digest,input_schema:schema,description:"Read records"};
 assert.equal(nativeToolDescription(desc,alias,tool),desc);
 assert.equal(nativeToolDescription({...desc,permission:"review"},alias,tool),null);
 const fields=nativeFormFields(schema);assert.equal(fields.length,4);
 assert.equal(nativeArguments(fields,{query:"abc",limit:2,flag:false,mode:"a"}).flag,false);
 for(const args of [{query:"abc"},{query:"",limit:2},{query:"abc",limit:2.5},{query:"abc",limit:11},{query:"abc",limit:2,mode:"bad"}])assert.equal(nativeArguments(fields,args),null);
 assert.equal(nativeFormFields({type:"object",properties:{record:{type:"object"}}}),null);
 assert.equal(nativeFormFields({...schema,oneOf:[]}),null);
 assert.deepEqual(nativeArguments(null,{},'{"nested":{"x":3}}'),{nested:{x:3}});
 assert.equal(nativeArguments(null,{},"[]"),null);
 assert.deepEqual(nativeResultTable({structuredContent:{rows:[{name:"A",n:3},{name:"B",n:false}]}}),{columns:["name","n"],rows:[["A","3"],["B","false"]]});
 assert.equal(nativeResultTable({structuredContent:{rows:[{nested:{x:3}}]}}),null);
 const receipt={kind:"read",receipt:{status:"completed",provider_id:alias,capability_id:"lookup",schema_sha256:digest,result_sha256:digest,arguments_sha256:digest},result_truncated:false,result:[]};
 assert.ok(validNativeRead(receipt,alias,"lookup",digest));assert.equal(validNativeRead({...receipt,receipt:{...receipt.receipt,status:"failed"}},alias,"lookup",digest),false);
 assert.equal(validNativeRead(receipt,"c"+"b".repeat(30),"lookup",digest),false);
});


test("native tool handoff preserves source value types and never coerces destination fields",async()=>{
 const {nativeFormFields,nativeResultRecords,nativeTransferValue}=await import("../src/native-mcp-controls.js");
 const [n,b,s]=nativeFormFields({type:"object",properties:{n:{type:"integer",minimum:0,maximum:9},b:{type:"boolean"},s:{type:"string",enum:["yes","no"]}}});
 const {rows}=nativeResultRecords({structuredContent:{items:[{value:7,flag:false,label:"yes"}]}});
 assert.equal(nativeTransferValue(n,rows[0].value),true);
 assert.equal(nativeTransferValue(n,"7"),false);assert.equal(nativeTransferValue(n,10),false);
 assert.equal(nativeTransferValue(b,false),true);assert.equal(nativeTransferValue(b,null),false);
 assert.equal(nativeTransferValue(s,"yes"),true);assert.equal(nativeTransferValue(s,"other"),false);
});


test("native Sheets-style value matrices are bounded and preserve actual provider cells",async()=>{
 const {nativeResultMatrix,nativeToolInventory}=await import("../src/native-mcp-controls.js");
 assert.deepEqual(nativeResultMatrix({structuredContent:{values:[["A",1],["B"]]}}),{columns:["Column 1","Column 2"],rows:[["A","1"],["B",""]]});
 assert.equal(nativeResultMatrix({structuredContent:{values:[[{"nested":true}]]}}),null);
 assert.equal(nativeResultMatrix({values:Array.from({length:201},()=>[1])}),null);
 assert.equal(nativeToolInventory({tools:[{tool_name:"write",permission:"dynamic_review"}]})[0].permission,"dynamic_review");
});


test("remembered widget tab storage is bounded, owner scoped, schema free and cleared at sign-out",async()=>{
 const {readRememberedWidget,saveRememberedWidget,clearPersonalDrafts,savePersonalDraft}=await import("../src/draft-storage.js");
 const descriptor=Object.getOwnPropertyDescriptor(globalThis,"sessionStorage"),store=new Map();
 const storage={getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,String(v)),removeItem:k=>store.delete(k)};
 Object.defineProperty(globalThis,"sessionStorage",{configurable:true,value:storage});
 const key="dz.personal.widget-values.v1",a="a".repeat(64),b="b".repeat(64);
 try{
  assert.equal(saveRememberedWidget("owner-a",a,["5",true]),true);
  assert.deepEqual(readRememberedWidget("owner-a",a),["5",true]);
  assert.equal(readRememberedWidget("owner-a",b),undefined);
  assert.equal(saveRememberedWidget("owner-a","raw schema",true),false);
  assert.equal(saveRememberedWidget("owner-a",b,{freeText:"blocked"}),false);
  assert.equal(saveRememberedWidget("owner-a",b,["x".repeat(257)]),false);
  assert.equal(saveRememberedWidget("owner-a",a,undefined),true);
  assert.equal(readRememberedWidget("owner-a",a),undefined);
  assert.equal(saveRememberedWidget("owner-a",a,[1,2]),true);
  assert.equal(readRememberedWidget("owner-b",a),undefined);
  assert.equal(store.has(key),false);
  for(let i=0;i<130;i++)assert.equal(saveRememberedWidget("owner-a",i.toString(16).padStart(64,"0"),i),true);
  assert.equal(JSON.parse(store.get(key)).entries.length,128);
  assert.equal(readRememberedWidget("owner-a","0".repeat(64)),undefined);
  store.set(key,JSON.stringify({owner:"owner-a",entries:[[a,{bad:true}],[b,[false]]]}));
  assert.equal(readRememberedWidget("owner-a",a),undefined);
  assert.deepEqual(readRememberedWidget("owner-a",b),[false]);
  store.set(key,"x".repeat(131073));
  assert.equal(readRememberedWidget("owner-a",b),undefined);
  assert.equal(store.has(key),false);
  assert.equal(savePersonalDraft("owner-a","new","test draft"),true);
  assert.equal(saveRememberedWidget("owner-a",a,[true]),true);
  clearPersonalDrafts();assert.equal(store.size,0);
  storage.setItem=()=>{throw Error("quota");};
  assert.equal(saveRememberedWidget("owner-a",a,true),false);
 }finally{
  if(descriptor)Object.defineProperty(globalThis,"sessionStorage",descriptor);else delete globalThis.sessionStorage;
 }
});


test("numeric worksheet tab drafts retain baseline and values without storing text or server authority",async()=>{
 const {readWorksheetDraft,saveWorksheetDraft,clearPersonalDrafts}=await import("../src/draft-storage.js");
 const descriptor=Object.getOwnPropertyDescriptor(globalThis,"sessionStorage"),store=new Map();
 const storage={getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,String(v)),removeItem:k=>store.delete(k)};
 Object.defineProperty(globalThis,"sessionStorage",{configurable:true,value:storage});
 const key="dz.personal.worksheet-drafts.v1",a="a".repeat(64),b="b".repeat(64);
 const draft={baseline:["12","18"],values:["35",""]};
 try{
  assert.equal(saveWorksheetDraft("owner-a",a,draft),true);
  assert.deepEqual(readWorksheetDraft("owner-a",a),draft);
  assert.equal(readWorksheetDraft("owner-a",b),undefined);
  assert.equal(saveWorksheetDraft("owner-a",b,{...draft,revision:1}),false);
  assert.equal(saveWorksheetDraft("owner-a",b,{baseline:["12"],values:["private text"]}),false);
  assert.equal(saveWorksheetDraft("owner-a",b,{baseline:["12"],values:["1","2"]}),false);
  assert.equal(saveWorksheetDraft("owner-a","raw schema",draft),false);
  assert.equal(readWorksheetDraft("owner-b",a),undefined);
  assert.equal(store.has(key),false);
  for(let i=0;i<66;i++)assert.equal(saveWorksheetDraft("owner-a",i.toString(16).padStart(64,"0"),draft),true);
  assert.equal(JSON.parse(store.get(key)).entries.length,64);
  assert.equal(readWorksheetDraft("owner-a","0".repeat(64)),undefined);
  assert.equal(saveWorksheetDraft("owner-a",a,draft),true);
  assert.equal(saveWorksheetDraft("owner-a",a,undefined),true);
  assert.equal(readWorksheetDraft("owner-a",a),undefined);
  store.set(key,JSON.stringify({owner:"owner-a",entries:[[a,{...draft,revision:1}],[b,draft]]}));
  assert.equal(readWorksheetDraft("owner-a",a),undefined);
  assert.deepEqual(readWorksheetDraft("owner-a",b),draft);
  clearPersonalDrafts();assert.equal(store.size,0);
  storage.setItem=()=>{throw Error("quota");};
  assert.equal(saveWorksheetDraft("owner-a",a,draft),false);
 }finally{
  if(descriptor)Object.defineProperty(globalThis,"sessionStorage",descriptor);else delete globalThis.sessionStorage;
 }
});
