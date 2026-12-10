import test from "node:test";
import assert from "node:assert/strict";
import {encodeMcpOperation,decodeMcpReceipt} from "./mcp_runner.mjs";

test("MCP operation contract excludes arbitrary commands and limits input",()=>{
  assert.equal(encodeMcpOperation({op:"check"}).toString(),'{"op":"check"}');
  assert.equal(encodeMcpOperation({op:"catalog"}).toString(),'{"op":"catalog"}');
  for(const op of [null,[],{op:"shell",command:"id"},{op:"invoke",args:"x".repeat(128001)}])
    assert.throws(()=>encodeMcpOperation(op));
});
test("MCP response requires bounded successful receipt",()=>{
  assert.deepEqual(decodeMcpReceipt(Buffer.from('{"ok":true,"value":{"ready":true}}')),{ok:true,value:{ready:true}});
  for(const raw of ['{"ok":false,"value":1}','{"ok":true}',"x".repeat(256001)])
    assert.throws(()=>decodeMcpReceipt(Buffer.from(raw)));
});
