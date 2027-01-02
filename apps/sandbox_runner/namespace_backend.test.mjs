import test from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import {namespaceArgs,namespaceId,validateSnapshot,NamespaceComputerBackend,personalFilesIdentity,qualifyNamespace,makeBrowserQualificationGate,validPhysicalUid,OWNER_UID_MIN,OWNER_UID_MAX} from "./namespace_backend.mjs";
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
  const lo=args.indexOf("/etc/libreoffice");assert.ok(lo>1);assert.equal(args[lo-2],"--ro-bind-try");assert.equal(args[lo-1],"/opt/dz-libreoffice-config");assert.ok(!args.includes("/etc"));
  const config=args.indexOf("/etc/chromium.d");assert.ok(config>0);assert.equal(args[config-1],"--ro-bind-try");assert.equal(args[config+1],"/etc/chromium.d");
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


test("personal disk identity ignores conversation and binds only exact trusted mount path",()=>{
  const key=Buffer.alloc(32,42),next={...a,clientSessionId:"run-999"};
  const identity=personalFilesIdentity(a,key);
  assert.equal(identity,personalFilesIdentity(next,key));
  assert.notEqual(identity,personalFilesIdentity(b,key));
  const disk="/dz-computer-data/owners/"+identity+"/work",args=namespaceArgs(disk);
  const at=args.indexOf("--bind");
  assert.deepEqual(args.slice(at,at+3),["--bind",disk,"/workspace/work"]);
  assert.equal(args.filter(x=>x==="--bind").length,1);
  for(const bad of ["/etc","/dz-computer-data/owners/../work",disk+"/../other"])assert.throws(()=>namespaceArgs(bad));
});

test("same-owner processes concurrently access one persistent disk without snapshot copies",async()=>{
  const rows=new Map(),files=new Map(),started=[],releases=new Map();
  const key=Buffer.alloc(32,42),first={...a,clientSessionId:"run-111"},second={...a,clientSessionId:"run-222"};
  const db={
    async createNamespace(id,hash,boot,profile,ttl){const row={id,scope_hash:hash,boot_id:boot,profile,state:"idle",expires_at:new Date(Date.now()+ttl*1000)};rows.set(id,row);return row;},
    async beginNamespaceTool(id,hash,boot){const row=rows.get(id);assert.equal(row.scope_hash,hash);assert.equal(row.boot_id,boot);assert.equal(row.state,"idle");row.state="running";return id;},
    async finishNamespaceTool(id,hash,boot,token,reusable){assert.equal(token,id);rows.get(id).state=reusable?"idle":"destroyed";},
    async destroyNamespace(id){rows.get(id).state="destroyed";return true;}
  };
  const prepareDisk=async ownerKey=>"/dz-computer-data/owners/"+ownerKey+"/work";
  const execute=async (input,{ownerDisk})=>{
    assert.equal(input.persistent,true);assert.equal("workspace" in input,false);
    const code=input.arguments.code;started.push(code);
    const disk=files.get(ownerDisk)||new Map();files.set(ownerDisk,disk);
    if(code.startsWith("write")){
      await new Promise(resolve=>releases.set(code,resolve));disk.set(code,code);
    }
    return {cleanup:true,persistent:true,packet:{ok:true,result:{stdout:[...disk.keys()].sort().join(",")}}};
  };
  const runtime=new NamespaceComputerBackend({host,coordination:db,execute,maxSessions:2,personalFilesKey:key,prepareDisk});
  await assert.rejects(runtime.create({scope:first}),{statusCode:409});
  const [one,two]=await Promise.all([runtime.create({scope:first,personalFiles:true}),runtime.create({scope:second,personalFiles:true})]);
  const p=runtime.execute(one.id,first,"python.exec",{code:"write-a"}),q=runtime.execute(two.id,second,"python.exec",{code:"write-b"});
  await new Promise(resolve=>setImmediate(resolve));
  assert.deepEqual(started,["write-a","write-b"]);
  releases.get("write-a")();releases.get("write-b")();await Promise.all([p,q]);
  assert.equal((await runtime.execute(two.id,second,"python.exec",{code:"read"})).stdout,"write-a,write-b");
  await runtime.destroy(one.id,first);await runtime.destroy(two.id,second);
  const restarted=new NamespaceComputerBackend({host,coordination:db,execute,maxSessions:2,personalFilesKey:key,prepareDisk});
  const third={...a,clientSessionId:"run-333"},three=await restarted.create({scope:third,personalFiles:true});
  assert.equal((await restarted.execute(three.id,third,"python.exec",{code:"read"})).stdout,"write-a,write-b");
  const outsider=await restarted.create({scope:b,personalFiles:true});
  assert.equal((await restarted.execute(outsider.id,b,"python.exec",{code:"read"})).stdout,"");
  await restarted.destroy(three.id,third);await restarted.destroy(outsider.id,b);
});

test("direct personal process completes and releases its lease; same-owner work overlaps",async()=>{
  const rows=new Map(),started=[],release=new Map();
  const db={
    async createNamespace(id,hash,boot,profile,ttl){const row={id,scope_hash:hash,boot_id:boot,profile,state:"idle",expires_at:new Date(Date.now()+ttl*1000)};rows.set(id,row);return row;},
    async beginNamespaceTool(id,hash,boot){const row=rows.get(id);assert.equal(row.state,"idle");row.state="running";return id;},
    async finishNamespaceTool(id,hash,boot,token,reusable){assert.equal(token,id);rows.get(id).state=reusable?"idle":"destroyed";},
    async destroyNamespace(id){assert.notEqual(rows.get(id).state,"running");rows.get(id).state="destroyed";return true;}
  };
  const execute=async (input,{ownerDisk})=>{
    assert.equal(input.persistent,true);
    started.push(ownerDisk);
    await new Promise(resolve=>release.set(input.arguments.code,resolve));
    return {persistent:true,cleanup:true,packet:{ok:true,result:{stdout:input.arguments.code}}};
  };
  const runtime=new NamespaceComputerBackend({host,coordination:db,execute,maxSessions:2,personalFilesKey:Buffer.alloc(32,42),prepareDisk:async key=>"/dz-computer-data/owners/"+key+"/work"});
  const p=runtime.runPersonalProcess({scope:a,tool:"python.exec",arguments:{code:"first"}});
  const q=runtime.runPersonalProcess({scope:{...a,clientSessionId:"run-222"},tool:"python.exec",arguments:{code:"second"}});
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(started.length,2);assert.equal(started[0],started[1]);
  release.get("first")();release.get("second")();
  for(const result of await Promise.all([p,q])){assert.equal(result.destroyed,true);assert.equal(result.personal_files,true);}
  assert.equal(runtime.sessions.size,0);
  assert.ok([...rows.values()].every(row=>row.state==="destroyed"));
});


test("workflow isolation is available alongside personal disk support",async()=>{
  const rows=new Map();
  const db={async createNamespace(id,hash,boot,profile,ttl){
    const row={id,scope_hash:hash,boot_id:boot,profile,state:"idle",expires_at:new Date(Date.now()+ttl*1000)};
    rows.set(id,row);return row;
  }};
  const runtime=new NamespaceComputerBackend({host,coordination:db,maxSessions:2,
      personalFilesKey:Buffer.alloc(32,42)});
  const isolated=await runtime.create({scope:a,personalFiles:false});
  const persistent=await runtime.create({scope:{...a,clientSessionId:"run-456"},personalFiles:true});
  assert.equal(isolated.personal_files,false);
  assert.equal(persistent.personal_files,true);
  assert.equal(runtime.sessions.get(isolated.id).ownerKey,null);
  assert.equal(runtime.sessions.get(persistent.id).ownerKey,personalFilesIdentity(a,Buffer.alloc(32,42)));
});


test("signed namespace status distinguishes active running, idle, expired and unknown records",async()=>{
  const id=namespaceId(host,a);
  let row;
  const runtime=new NamespaceComputerBackend({host,coordination:{async namespaceStatus(){return row;}}});
  row={id,boot_id:runtime.boot,state:"running",profile:"coding",expires_at:new Date(Date.now()+60000)};
  runtime.sessions.set(id,{id});
  runtime.busy.add(id);
  assert.equal((await runtime.status(id,a)).state,"running");
  runtime.busy.delete(id);
  assert.equal((await runtime.status(id,a)).state,"unknown");
  row.state="idle";
  assert.equal((await runtime.status(id,a)).state,"active");
  row.expires_at=new Date(Date.now()-1000);
  assert.equal((await runtime.status(id,a)).state,"expired");
  row.state="destroyed";
  assert.equal((await runtime.status(id,a)).state,"stopped");
});

test("read-only reaper polling does not lock a live session against publication",async()=>{
  const rows=new Map();
  let enterStatus, releaseStatus;
  const entered=new Promise(resolve=>enterStatus=resolve);
  const statusGate=new Promise(resolve=>releaseStatus=resolve);
  const db={
    async createNamespace(id,hash,boot,profile,ttl){
      const row={id,scope_hash:hash,boot_id:boot,profile,state:"idle",expires_at:new Date(Date.now()+ttl*1000)};
      rows.set(id,row);return row;
    },
    async namespaceStatus(id){enterStatus();await statusGate;return rows.get(id);},
    async beginNamespaceTool(id){const row=rows.get(id);assert.equal(row.state,"idle");row.state="running";return id;},
    async finishNamespaceTool(id,hash,boot,token,reusable){assert.equal(token,id);rows.get(id).state=reusable?"idle":"destroyed";},
    async destroyNamespace(id){rows.get(id).state="destroyed";return true;}
  };
  const runtime=new NamespaceComputerBackend({host,coordination:db,execute:async ({tool,arguments:args,workspace})=>{
    if(tool==="python.exec")return {cleanup:true,packet:{ok:true,result:{stdout:"created"}},workspace:[{path:"chart.txt",kind:"file",data:"YQ==",executable:false}]};
    assert.equal(tool,"artifact.export");assert.equal(args.path,"chart.txt");
    assert.equal(workspace[0].data,"YQ==");
    return {cleanup:true,packet:{ok:true,result:{path:args.path,size_bytes:1}},workspace};
  }});
  const one=await runtime.create({scope:a});
  await runtime.execute(one.id,a,"python.exec",{code:"write"});
  const reaper=runtime.reap();
  await entered;
  try{
    const published=await runtime.execute(one.id,a,"artifact.export",{path:"chart.txt",max_bytes:1024});
    assert.equal(published.ok,true);
    assert.equal(published.size_bytes,1);
  }finally{releaseStatus();await reaper;}
  assert.equal(runtime.sessions.size,1);
  await runtime.destroy(one.id,a);
});

// Synthetic receipts exercise the whole startup workflow, not the live kernel.
// The real namespace image CI still executes these exact guest probes.
function qualificationFixture(failedStage=-1,fullPackages=true,deferred=false){
  const aSnapshot=[{path:"user-a.txt",kind:"file",data:Buffer.from("synthetic A").toString("base64"),executable:false}];
  let calls=0;
  const run=async (input,options)=>{
    const index=calls++;
    let result;
    const ok=(stdout,workspace)=>({cleanup:true,workspace,packet:{ok:true,result:{stdout,exit_code:0}}});
    switch(index){
      case 0:
        assert.deepEqual(input,{probe:fullPackages?true:"core"});
        result={probe:true,pid:1,uid:10001,cleanup:true,namespaces:Object.fromEntries(["pid","mnt","net","ipc","user","uts"].map(n=>[n,"synthetic-"+n]))};break;
      case 1:
        assert.match(input.arguments.code,/user-a.txt/);
        assert.deepEqual(input.workspace,[]);
        result=ok("56088",aSnapshot);break;
      case 2:
        assert.match(input.arguments.code,/assert not Path\('user-a.txt'\)/);
        assert.match(input.arguments.code,/assert not Path\('\/app'\)/);
        assert.match(input.arguments.code,/docker.sock/);
        if(deferred){assert.doesNotMatch(input.arguments.code,/playwright/);assert.equal(options.timeoutSeconds,35);assert.deepEqual(input.workspace,[]);result=ok("isolated",[]);break;}
        assert.match(input.arguments.code,/page.screenshot/);
        assert.match(input.arguments.code,/127\.0\.0\.1/);
        assert.equal(options.timeoutSeconds,60);
        assert.deepEqual(input.workspace,[]);
        result=ok("isolated\nbrowser-qualified",[]);break;
      case 3:
        assert.match(input.arguments.command,/setsid/);assert.deepEqual(input.workspace,aSnapshot);
        result=ok("launched",aSnapshot);break;
      case 4:
        assert.match(input.arguments.code,/read_text/);assert.deepEqual(input.workspace,aSnapshot);
        result=ok("restored",aSnapshot);break;
      case 5:
        assert.match(input.arguments.code,/symlink_to/);assert.deepEqual(input.workspace,aSnapshot);
        result={cleanup:true,workspace:aSnapshot,packet:{ok:false,error_type:"WorkspaceSnapshotRejected"}};break;
      default:assert.fail("unexpected qualification call");
    }
    if(index===failedStage)result.cleanup=false;
    return result;
  };
  return {run,calls:()=>calls};
}
test("startup preserves isolation, browser, cleanup and rollback with one fewer guest launch",async()=>{
  const fixture=qualificationFixture();
  await qualifyNamespace(fixture.run);
  assert.equal(fixture.calls(),6);
});
test("each startup gate fails closed without continuing after an unconfirmed cleanup receipt",async()=>{
  for(let stage=0;stage<6;stage++){
    const fixture=qualificationFixture(stage);
    await assert.rejects(qualifyNamespace(fixture.run),/qualification failed/);
    assert.equal(fixture.calls(),stage+1);
  }
});
test("a fresh guest cannot be accepted on a browser-only or cross-user-only receipt",async()=>{
  for(const stdout of ["isolated","browser-qualified","isolated\nbrowser-qualified\nextra"]){
    const fixture=qualificationFixture();
    await assert.rejects(qualifyNamespace(async(input,options)=>{
      const r=await fixture.run(input,options);
      if(fixture.calls()===3)r.packet.result.stdout=stdout;
      return r;
    }),/cross-user filesystem or Chromium/);
    assert.equal(fixture.calls(),3);
  }
});

test("core startup keeps every live namespace and browser gate without full package probe",async()=>{
  const fixture=qualificationFixture(-1,false);
  await qualifyNamespace(fixture.run,{fullPackages:false});
  assert.equal(fixture.calls(),6);
  for(let stage=0;stage<6;stage++){
    const failing=qualificationFixture(stage,false);
    await assert.rejects(qualifyNamespace(failing.run,{fullPackages:false}),/qualification failed/);
    assert.equal(failing.calls(),stage+1);
  }
});

test("owner identity range is dedicated and rejects arbitrary host IDs",()=>{
  for(const uid of [10001,OWNER_UID_MIN,OWNER_UID_MAX])assert.equal(validPhysicalUid(uid),true);
  for(const uid of [0,10000,10002,OWNER_UID_MIN-1,OWNER_UID_MAX+1,"2000000000"])assert.equal(validPhysicalUid(uid),false);
  assert.throws(()=>new NamespaceComputerBackend({host,coordination:{},ownerUids:true}));
});

test("durable owner UIDs are stable across connections and distinct under concurrent allocation",{skip:!process.env.DZ_RUNNER_TEST_DSN},async()=>{
  const one=openCoordination(process.env.DZ_RUNNER_TEST_DSN),two=openCoordination(process.env.DZ_RUNNER_TEST_DSN);
  const a=crypto.randomBytes(32).toString("hex"),b=crypto.randomBytes(32).toString("hex");
  try{
    await Promise.all([one.initOwnerIdentities(),two.initOwnerIdentities()]);
    const [x,y,z]=await Promise.all([one.ownerIdentity(a),two.ownerIdentity(a),two.ownerIdentity(b)]);
    assert.equal(x,y);assert.notEqual(x,z);assert.ok(validPhysicalUid(x)&&validPhysicalUid(z));
    assert.equal(await one.ownerIdentity(b),z);
    await assert.rejects(two.ownerIdentity("other"),{statusCode:503});
  }finally{await Promise.all([one.close(),two.close()]);}
});


test("scoped cancellation requires the exact owner execution and waits for trusted descendant cleanup",async()=>{
  const rows=new Map(), started=new Map(), released=new Map();
  const db={
    async createNamespace(id,hash,boot,profile,ttl){const row={id,scope_hash:hash,boot_id:boot,profile,state:"idle",expires_at:new Date(Date.now()+ttl*1000)};rows.set(id,row);return row;},
    async beginNamespaceTool(id,hash,boot){const row=rows.get(id);assert.equal(row.scope_hash,hash);assert.equal(row.state,"idle");row.state="running";return id;},
    async finishNamespaceTool(id,hash,boot,token,reusable){assert.equal(token,id);rows.get(id).state=reusable?"idle":"destroyed";},
    async destroyNamespace(id){assert.notEqual(rows.get(id).state,"running");rows.get(id).state="destroyed";return true;}
  };
  const execute=async (input,{onCancelReady})=>{
    const shell=input.arguments.shell_id;
    let cancelled=false;
    onCancelReady(()=>{cancelled=true;started.get(shell).cancel();return true;});
    let cancel;
    const signalled=new Promise(resolve=>{cancel=resolve;});
    let release;
    const cleanup=new Promise(resolve=>{release=resolve;});
    started.set(shell,{cancel,signalled});released.set(shell,release);
    await cleanup;
    return {persistent:true,cleanup:true,packet:cancelled?{ok:false,error_type:"HelperCancelled",error:"cancelled",cancelled:true,failure_evidence:"supervisor_cancel"}:{ok:true,result:{stdout:"peer-ok"}}};
  };
  const runtime=new NamespaceComputerBackend({host,coordination:db,execute,maxSessions:2,personalFilesKey:Buffer.alloc(32,1),prepareDisk:async key=>"/dz-computer-data/owners/"+key+"/work"});
  const s1=crypto.randomUUID(),s2=crypto.randomUUID(),scope2={...a,clientSessionId:"run-cancel-peer"};
  const first=runtime.runPersonalProcess({scope:a,tool:"terminal.exec",arguments:{command:"sleep 30",shell_id:s1}});
  const peer=runtime.runPersonalProcess({scope:scope2,tool:"terminal.exec",arguments:{command:"printf peer",shell_id:s2}});
  await new Promise(r=>setImmediate(r));
  assert.equal(started.size,2);
  const id=namespaceId(host,a);
  await assert.rejects(runtime.cancelShell(id,b,s1),{statusCode:403});
  await assert.rejects(runtime.cancelShell(id,a,s2),{statusCode:403});
  let settled=false;
  const cancellation=runtime.cancelShell(id,a,s1).then(r=>{settled=true;return r;});
  await started.get(s1).signalled;assert.equal(settled,false);
  released.get(s1)();
  const receipt=await cancellation;
  const operation=await first;
  assert.equal(receipt.state,"cancelled");assert.equal(receipt.cleanup_confirmed,true);
  assert.equal(operation.destroyed,true);assert.equal(operation.output.execution_id,receipt.execution_id);
  assert.equal(operation.output.cancelled,true);assert.equal(operation.output.failure_reason,"cancelled");
  assert.equal(rows.get(namespaceId(host,scope2)).state,"running");
  released.get(s2)();
  assert.equal((await peer).output.stdout,"peer-ok");
  assert.deepEqual(await runtime.cancelShell(id,a,s1),{state:"not_active",cancelled:false,cleanup_confirmed:false});
});

test("deferred boot preserves every non-browser gate",async()=>{
  const opts={fullPackages:false,deferBrowser:true};
  const fixture=qualificationFixture(-1,false,true);
  await qualifyNamespace(fixture.run,opts);
  assert.equal(fixture.calls(),6);
  for(let stage=0;stage<6;stage++){
    const failing=qualificationFixture(stage,false,true);
    await assert.rejects(qualifyNamespace(failing.run,opts),/qualification failed/);
    assert.equal(failing.calls(),stage+1);
  }
  await assert.rejects(qualifyNamespace(fixture.run,{fullPackages:true,deferBrowser:true}),/cannot defer/);
});
test("concurrent deferred allocations share a single gate; failure never claims a session",async()=>{
  let calls=0,claims=0,reject;
  const runtime=new NamespaceComputerBackend({host,coordination:{async createNamespace(){claims++;}},maxSessions:2});
  runtime.browserGate=makeBrowserQualificationGate(()=>{calls++;return new Promise((_,no)=>{reject=no;});});
  const one=runtime.create({scope:a}),two=runtime.create({scope:b});
  const results=Promise.allSettled([one,two]);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(calls,1);assert.equal(claims,0);
  reject(Error("synthetic"));
  assert.ok((await results).every(r=>r.status==="rejected"&&r.reason.statusCode===503));
  await assert.rejects(runtime.create({scope:a}),{statusCode:503});
  assert.equal(runtime.browserGate.state,"failed");assert.equal(calls,1);assert.equal(claims,0);
});
test("successful browser gate is shared and cached for this boot",async()=>{
  let calls=0;
  const gate=makeBrowserQualificationGate(async()=>{calls++;});
  assert.equal(gate.state,"deferred");
  await Promise.all([gate.ensure(),gate.ensure()]);
  await gate.ensure();
  assert.equal(gate.state,"ready");assert.equal(calls,1);
});
