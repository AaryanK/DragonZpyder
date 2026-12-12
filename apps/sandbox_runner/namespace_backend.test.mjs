import test from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import {namespaceArgs,namespaceId,validateSnapshot,NamespaceComputerBackend,personalFilesIdentity,sealPersonalFiles,openPersonalFiles} from "./namespace_backend.mjs";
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


test("independent same-owner sessions overlap and isolate snapshots and failure",async()=>{
  const rows=new Map(), started=[], releases=new Map();
  const db={
    async createNamespace(id,hash,boot,profile,ttl,cap){
      assert.equal(cap,2);
      const row={id,scope_hash:hash,boot_id:boot,profile,state:"idle",expires_at:new Date(Date.now()+ttl*1000)};
      rows.set(id,row);return row;
    },
    async namespaceStatus(id,hash){const row=rows.get(id);return row?.scope_hash===hash?row:null;},
    async beginNamespaceTool(id,hash,boot){const row=rows.get(id);assert.equal(row.scope_hash,hash);assert.equal(row.boot_id,boot);assert.equal(row.state,"idle");row.state="running";return id;},
    async finishNamespaceTool(id,hash,boot,token,reusable){assert.equal(token,id);rows.get(id).state=reusable?"idle":"destroyed";},
    async destroyNamespace(id){const row=rows.get(id);if(row?.state==="running")return false;if(row)row.state="destroyed";return true;},
    async namespaceAbsent(id){return !rows.has(id)||rows.get(id).state==="destroyed";}
  };
  const execute=async ({arguments:args,workspace})=>{
    const code=args.code;started.push(code);
    if(code.startsWith("write")){
      await new Promise(resolve=>releases.set(code,resolve));
      return {cleanup:true,packet:{ok:true,result:{stdout:code}},workspace:[{path:"result.txt",kind:"file",data:Buffer.from(code).toString("base64"),executable:false}]};
    }
    if(code==="fail")throw Object.assign(new Error("synthetic exit"),{exited:true});
    return {cleanup:true,packet:{ok:true,result:{stdout:Buffer.from(workspace[0].data,"base64").toString()}},workspace};
  };
  const runtime=new NamespaceComputerBackend({host,coordination:db,execute,maxSessions:2});
  const second={...a,clientSessionId:"run-456"},third={...a,clientSessionId:"run-789"};
  const [one,two]=await Promise.all([runtime.create({scope:a}),runtime.create({scope:second})]);
  await assert.rejects(runtime.create({scope:third}),{statusCode:409});
  await assert.rejects(runtime.execute(one.id,b,"python.exec",{code:"read"}),{statusCode:403});
  const first=runtime.execute(one.id,a,"python.exec",{code:"write-a"});
  const other=runtime.execute(two.id,second,"python.exec",{code:"write-b"});
  await new Promise(resolve=>setImmediate(resolve));
  assert.deepEqual(started,["write-a","write-b"]);
  await assert.rejects(runtime.execute(one.id,a,"python.exec",{code:"read"}),{statusCode:409});
  await assert.rejects(runtime.destroy(one.id,a),{statusCode:409});
  releases.get("write-a")();releases.get("write-b")();
  await Promise.all([first,other]);
  assert.equal((await runtime.execute(one.id,a,"python.exec",{code:"read"})).stdout,"write-a");
  assert.equal((await runtime.execute(two.id,second,"python.exec",{code:"read"})).stdout,"write-b");
  await assert.rejects(runtime.execute(one.id,a,"python.exec",{code:"fail"}));
  assert.equal((await runtime.execute(two.id,second,"python.exec",{code:"read"})).stdout,"write-b");
  const next=await runtime.create({scope:third});
  assert.notEqual(next.id,one.id);
  await runtime.destroy(two.id,second);
  await runtime.destroy(next.id,third);
  assert.equal(runtime.sessions.size,0);
});

test("shared database admits two namespaces but fences a third across boots",{skip:!process.env.DZ_RUNNER_TEST_DSN},async()=>{
  const db=openCoordination(process.env.DZ_RUNNER_TEST_DSN),generation=crypto.randomBytes(16).toString("hex");
  const scopes=[a,b,{...a,clientSessionId:"run-456"}],ids=scopes.map(s=>namespaceId(generation,s));
  const hashes=scopes.map(s=>coordinationScopeHash(parseScope(s))),boots=scopes.map(()=>crypto.randomUUID());
  try{
    await db.init();await db.initNamespace();
    await Promise.all([0,1].map(i=>db.createNamespace(ids[i],hashes[i],boots[i],"coding",120,2)));
    await assert.rejects(db.createNamespace(ids[2],hashes[2],boots[2],"coding",120,2),{statusCode:409});
    const tokens=await Promise.all([0,1].map(i=>db.beginNamespaceTool(ids[i],hashes[i],boots[i])));
    assert.equal(await db.destroyNamespace(ids[0],hashes[0],boots[2]),false);
    await db.finishNamespaceTool(ids[0],hashes[0],boots[0],tokens[0],false);
    await db.createNamespace(ids[2],hashes[2],boots[2],"coding",120,2);
    await db.finishNamespaceTool(ids[1],hashes[1],boots[1],tokens[1],true);
    for(const i of [1,2])assert.equal(await db.destroyNamespace(ids[i],hashes[i],boots[i]),true);
  }finally{await db.close();}
});


test("personal filesystem identity is stable across conversations and isolated by owner",()=>{
  const key=Buffer.alloc(32,42),next={...a,clientSessionId:"run-999"};
  const identity=personalFilesIdentity(a,key);
  assert.equal(identity,personalFilesIdentity(next,key));
  assert.notEqual(identity,personalFilesIdentity(b,key));
  const data=[{path:"notes.txt",kind:"file",data:"YQ==",executable:false}];
  const sealed=sealPersonalFiles(data,key,identity);
  assert.deepEqual(openPersonalFiles(sealed,key,identity),data);
  assert.notDeepEqual(sealed,sealPersonalFiles(data,key,identity));
  assert.throws(()=>openPersonalFiles(sealed,key,personalFilesIdentity(b,key)));
  assert.throws(()=>openPersonalFiles(sealed,Buffer.alloc(32,43),identity));
  sealed[sealed.length-1]^=1;
  assert.throws(()=>openPersonalFiles(sealed,key,identity));
});

test("encrypted personal files survive separate allocations and runner boots",{skip:!process.env.DZ_RUNNER_TEST_DSN},async()=>{
  const db=openCoordination(process.env.DZ_RUNNER_TEST_DSN),generation=crypto.randomBytes(16).toString("hex"),key=Buffer.alloc(32,42);
  const first={...a,principalId:"alice-"+generation},second={...first,clientSessionId:"run-456"},outsider={...b,principalId:"bob-"+generation};
  const executor=async ({arguments:args,workspace})=>{
    if(args.code==="write")return {cleanup:true,packet:{ok:true,result:{stdout:"saved"}},workspace:[{path:"notes.txt",kind:"file",data:"YQ==",executable:false}]};
    if(args.code==="fail")throw Object.assign(new Error("synthetic failure"),{exited:true});
    return {cleanup:true,packet:{ok:true,result:{stdout:workspace.length?workspace[0].data:"empty"}},workspace};
  };
  try{
    await db.init();await db.initNamespace();
    const fingerprint=crypto.createHmac("sha256",key).update("dz-personal-files-key-check-v1").digest("hex");
    await db.initPersonalFiles(fingerprint);
    await assert.rejects(db.initPersonalFiles("0".repeat(64)));
    const old=new NamespaceComputerBackend({host:generation,coordination:db,execute:executor,personalFilesKey:key});
    await assert.rejects(old.create({scope:first}),{statusCode:409});
    const one=await old.create({scope:first,personalFiles:true});
    assert.equal(one.personal_files,true);
    assert.equal((await old.execute(one.id,first,"python.exec",{code:"write"})).stdout,"saved");
    await old.destroy(one.id,first);
    const restarted=new NamespaceComputerBackend({host:generation,coordination:db,execute:executor,personalFilesKey:key});
    const two=await restarted.create({scope:second,personalFiles:true});
    assert.equal((await restarted.execute(two.id,second,"python.exec",{code:"read"})).stdout,"YQ==");
    await assert.rejects(restarted.execute(two.id,second,"python.exec",{code:"fail"}));
    const third={...first,clientSessionId:"run-789"},three=await restarted.create({scope:third,personalFiles:true});
    assert.equal((await restarted.execute(three.id,third,"python.exec",{code:"read"})).stdout,"YQ==");
    await restarted.destroy(three.id,third);
    const stranger=await restarted.create({scope:outsider,personalFiles:true});
    assert.equal((await restarted.execute(stranger.id,outsider,"python.exec",{code:"read"})).stdout,"empty");
    await restarted.destroy(stranger.id,outsider);
  }finally{await db.close();}
});
