import test from "node:test";
import assert from "node:assert/strict";
import {encodeMcpOperation,MAX_ARTIFACT_INPUT} from "../mcp_runner.mjs";

test("reviewed private binary route handles attachment-sized data without lifting ordinary MCP bounds",()=>{
  const arguments_={to:["fixture@example.com"],subject:"testing",body:"fixture",attachments:[
    {filename:"fixture.mp4",mimeType:"video/mp4",content:Buffer.alloc(314400).toString("base64")}
  ]};
  const operation={op:"invoke",artifact_bound:true,name:"send_message",arguments:arguments_,
    grant:{url:"https://gmailmcp.googleapis.com/mcp/v1",sdk_mode:"sdk_auto",capabilities:["send_message"]}};
  const bytes=encodeMcpOperation(operation);
  assert.ok(bytes.length>128000 && bytes.length<MAX_ARTIFACT_INPUT);
  const {artifact_bound,...ordinary}=operation;
  assert.throws(()=>encodeMcpOperation(ordinary));
  assert.throws(()=>encodeMcpOperation({...operation,audience:"app"}));
  assert.throws(()=>encodeMcpOperation({...operation,name:"other"}));
  assert.throws(()=>encodeMcpOperation({...operation,grant:{...operation.grant,url:"https://other.example"}}));
});


test("generic provider attachment uses explicit paths on the same signed grant",()=>{
  const op={op:"invoke",artifact_bound:[{path:["file","data"],encoding:"utf8"}],
    name:"upload",arguments:{file:{data:"x".repeat(300000)}},
    grant:{url:"https://files.example/mcp",sdk_mode:"sdk_auto",capabilities:["upload"]}};
  assert.ok(encodeMcpOperation(op).length>128000);
  assert.throws(()=>encodeMcpOperation({...op,name:"ungranted"}));
  assert.throws(()=>encodeMcpOperation({...op,artifact_bound:[{path:["file","data"],encoding:"unknown"}]}));
});
