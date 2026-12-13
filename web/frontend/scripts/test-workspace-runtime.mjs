import test from "node:test";
import assert from "node:assert/strict";
import {validDeskLayout,deskGrid,dockDesk,editDesk,DEFAULT_DESK} from "../src/workspace-layout.js";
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
