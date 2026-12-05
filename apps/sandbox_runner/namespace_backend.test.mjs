import test from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import {namespaceArgs,namespaceId,validateSnapshot,NamespaceComputerBackend} from "./namespace_backend.mjs";
import {openCoordination,coordinationScopeHash} from "./coordination.mjs";
import {parseScope} from "./scope.mjs";
const host="0123456789abcdef0123456789abcdef";
const a={scopeKind:"personal",principalId:"alice-123",clientSessionId:"run-123"};
const b={...a,principalId:"bob-123"};
test("fixed namespaces, no writable host binds or forwarded service credentials",()=>{
  const args=namespaceArgs();
  for(const x of ["--unshare-user","--unshare-pid","--unshare-net","--unshare-ipc","--unshare-uts","--disable-userns","--as-pid-1","--die-with-parent","--new-session","--clearenv","--remount-ro"])assert.ok(args.includes(x),x);
  assert.ok(!args.includes("--bind"));assert.ok(!args.includes("--share-net"));
  assert.ok(!args.includes("/app"));assert.ok(!args.includes("/var/run/docker.sock"));
  assert.equal(args[args.indexOf("--uid")+1],"10001");
  assert.equal(args[args.indexOf("--cap-drop")+1],"ALL");
  assert.notEqual(namespaceId(host,a),namespaceId(host,b));
  assert.equal(namespaceId(host,a),"ns-"+host+"-"+crypto.createHash("sha256").update('{"scopeKind":"personal","principalId":"alice-123","workspaceId":null,"clientSessionId":"run-123"}').digest("hex"));
  const runtime=new NamespaceComputerBackend({host,coordination:{}});
  assert.throws(()=>runtime.identity(namespaceId(host,a),b),{statusCode:403});
});
test("snapshot validation rejects traversal, links, duplicates and oversized bytes",()=>{
  const valid={path:"nested/file.txt",kind:"file",data:"YQ==",executable:false};
  assert.deepEqual(validateSnapshot([valid]),[valid]);
  for(const invalid of [{...valid,path:"../secret"},{...valid,path:"/etc/passwd"},{...valid,kind:"symlink"},{...valid,data:"a"},{...valid,extra:true}])assert.throws(()=>validateSnapshot([invalid]));
  assert.throws(()=>validateSnapshot([valid,valid]));
  assert.throws(()=>validateSnapshot(Array.from({length:1025},(_,i)=>({path:"d"+i,kind:"dir"}))));
});
test("durable namespace capacity, exact scope, no replay and tombstone fencing",{skip:!process.env.DZ_RUNNER_TEST_DSN},async()=>{
  const db=openCoordination(process.env.DZ_RUNNER_TEST_DSN),generation=crypto.randomBytes(16).toString("hex"),boot=crypto.randomUUID(),nextBoot=crypto.randomUUID();
  const one=namespaceId(generation,a),two=namespaceId(generation,b),ah=coordinationScopeHash(parseScope(a)),bh=coordinationScopeHash(parseScope(b));
  try{
    await db.init();await db.initNamespace();
    const row=await db.createNamespace(one,ah,boot,"coding",120);
    assert.equal(row.state,"idle");
    await assert.rejects(db.createNamespace(two,bh,nextBoot,"coding",120),{statusCode:409});
    await assert.rejects(db.beginNamespaceTool(one,bh,boot),{statusCode:409});
    const token=await db.beginNamespaceTool(one,ah,boot);
    assert.equal(await db.destroyNamespace(one,ah,nextBoot),false);
    assert.equal(await db.namespaceAbsent(one,ah,nextBoot),false);
    await assert.rejects(db.finishNamespaceTool(one,ah,boot,crypto.randomUUID(),true),{statusCode:409});
    await db.finishNamespaceTool(one,ah,boot,token,true);
    assert.equal(await db.destroyNamespace(one,ah,nextBoot),true);
    assert.equal(await db.namespaceAbsent(one,ah,nextBoot),true);
    await assert.rejects(db.beginNamespaceTool(one,ah,boot),{statusCode:409});
    await assert.rejects(db.createNamespace(one,ah,nextBoot,"coding",120),{statusCode:409});
    assert.equal(await db.namespaceAbsent(two,bh,nextBoot),true);
    await assert.rejects(db.createNamespace(two,bh,nextBoot,"coding",120),{statusCode:409});
  }finally{await db.close();}
});
