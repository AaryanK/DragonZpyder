import {evaluateWorkbook} from "../src/workbook-calc.js";
import test from "node:test";
import assert from "node:assert/strict";
import {buildDatasetArguments,deriveNumericDataset,projectRecordedDataset,validDeskLayout,deskGrid,dockDesk,editDesk,DEFAULT_DESK} from "../src/workspace-layout.js";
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
