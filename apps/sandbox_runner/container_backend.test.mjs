import test from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import {DockerComputerBackend,containerId,containerHostId,assertDockerHost,dockerCreateArgs} from "./container_backend.mjs";
import {coordinationScopeHash,openCoordination} from "./coordination.mjs";
import {parseScope} from "./scope.mjs";
const host="0123456789abcdef0123456789abcdef";
const image="sha256:"+"a".repeat(64);
const alice={scopeKind:"personal",principalId:"alice-123",clientSessionId:"run-123"};
const bob={...alice,principalId:"bob-123"};
test("deterministic identity binds owner, session, workspace and daemon",()=>{
  assert.equal(containerId(host,alice),"ctr-"+host+"-"+crypto.createHash("sha256").update('{"scopeKind":"personal","principalId":"alice-123","workspaceId":null,"clientSessionId":"run-123"}').digest("hex"));
  assert.notEqual(containerId(host,alice),containerId(host,bob));
  assert.notEqual(containerId(host,alice),containerId(host,{...alice,clientSessionId:"run-456"}));
  assert.notEqual(containerId(host,alice),containerId("a".repeat(32),alice));
  const b=new DockerComputerBackend({socket:"/run/user/1000/docker.sock",hostId:host,image,engine:async()=>{throw Error("no host call expected")}});
  assert.throws(()=>b.checkId(containerId(host,alice),bob),{statusCode:403});
});
test("fixed container allocation policy, no host mounts, privileged mode or forwarded secrets",()=>{
  const args=dockerCreateArgs({name:containerId(host,alice),hostId:host,
    scopeHash:coordinationScopeHash(parseScope(alice)),expiry:123456,profile:"coding",image,ttl:300});
  for(const [flag,value] of [["--network","none"],["--pull","never"],["--cap-drop","ALL"],["--cap-add","KILL"],["--pids-limit","128"],
    ["--memory","1073741824"],["--memory-swap","1073741824"],["--cpus","1"],["--ipc","private"],["--cgroupns","private"],["--restart","no"]]){
    assert.equal(args[args.indexOf(flag)+1],value);
  }
  assert.ok(args.includes("--read-only"));assert.ok(args.includes("--init"));
  assert.ok(args.includes("no-new-privileges=true"));
  for(const flag of ["--privileged","--pid=host","--network=host","--mount","--volume","-v","--env-file","--device"])assert.ok(!args.includes(flag));
  assert.ok(args.filter((v,i)=>args[i-1]==="--env").every(v=>/^(HOME|LANG|PYTHONNOUSERSITE|TMPDIR)=/.test(v)));
  assert.deepEqual(args.slice(-3),["/usr/bin/sleep",image,"300"]);
});
test("host identity and enforced cgroup limits fail closed",()=>{
  const info={ID:"fixture-daemon",CgroupVersion:"2",CgroupDriver:"systemd",SecurityOptions:["name=rootless","name=seccomp,profile=builtin"],
    MemoryLimit:true,SwapLimit:true,CpuCfsQuota:true,PidsLimit:true};
  const h=containerHostId(info.ID);assert.doesNotThrow(()=>assertDockerHost(info,h));
  for(const invalid of [{ID:"replacement"},{CgroupVersion:"1"},{CgroupDriver:"none"},{SecurityOptions:["name=seccomp,profile=builtin"]},
    {MemoryLimit:false},{PidsLimit:false},{CpuCfsQuota:false},{SwapLimit:false}])assert.throws(()=>assertDockerHost({...info,...invalid},h));
});
test("exact scoped inventory distinguishes absence from engine failure",async()=>{
  const info={ID:"fixture-daemon",CgroupVersion:"2",CgroupDriver:"systemd",SecurityOptions:["name=rootless","name=seccomp,profile=builtin"],
    MemoryLimit:true,SwapLimit:true,CpuCfsQuota:true,PidsLimit:true};
  const h=containerHostId(info.ID);let outage=false;const calls=[];
  const backend=new DockerComputerBackend({socket:"/run/user/1000/docker.sock",hostId:h,image,engine:async args=>{
    calls.push(args);
    if(args[0]==="info")return {code:0,stdout:JSON.stringify(info)};
    return {code:outage?1:0,stdout:""};
  }});
  const id=backend.expected(alice);
  assert.equal(await backend.absent(id,alice),true);
  assert.ok(calls.some(a=>a.includes("name=^/"+id+"$")));
  outage=true;await assert.rejects(backend.absent(id,alice));
  await assert.rejects(backend.absent(id,bob),{statusCode:403});
});
test("retired create fence cannot be replayed or completed with old token",{skip:!process.env.DZ_RUNNER_TEST_DSN},async()=>{
  const db=openCoordination(process.env.DZ_RUNNER_TEST_DSN);
  const key="test-container-create:"+crypto.randomUUID(),scope=coordinationScopeHash(parseScope(alice));
  try{
    await db.init();const token=await db.claim(key,scope,"create");
    assert.equal(await db.createStillClaimed(key,scope,token),true);
    assert.equal(await db.retireCreate(key,scope),false);
    assert.equal(await db.retireCreate(key,coordinationScopeHash(parseScope(bob))),false);
    await db.finish(key,token,"create",false);
    assert.equal(await db.retireCreate(key,scope),true);
    assert.equal(await db.createStillClaimed(key,scope,token),false);
    await assert.rejects(db.finish(key,token,"create",true),{statusCode:409});
    await assert.rejects(db.claim(key,scope,"create"),{statusCode:409});
  }finally{await db.close();}
});

// Explicitly opt in only on the dedicated, prequalified rootless host.
// These are actual containers, not mocks; no model/provider calls or VMs.
test("live OCI acceptance: independent workspaces, UID/PID isolation, detached process cleanup, restart readback",{skip:process.env.DZ_CONTAINER_INTEGRATION!=="1",timeout:180000},async()=>{
  const backend=DockerComputerBackend.fromEnvironment();await backend.init();
  const session=()=>crypto.randomUUID();
  const a={...alice,clientSessionId:session()},b={...bob,clientSessionId:session()};
  const aid=backend.expected(a),bid=backend.expected(b);
  const invoke=(id,scope,code)=>backend.execute(id,scope,"python.exec",{code,timeout_seconds:20});
  try{
    assert.equal((await backend.create({scope:a,ttlSeconds:180})).id,aid);
    assert.equal((await backend.create({scope:b,ttlSeconds:180})).id,bid);
    await assert.rejects(backend.status(aid,b),{statusCode:403});
    await assert.rejects(backend.execute(aid,b,"python.exec",{code:"print(1)"}),{statusCode:403});
    await assert.rejects(backend.destroy(aid,b),{statusCode:403});
    const [one,two]=await Promise.all([
      invoke(aid,a,"from pathlib import Path; import os; assert os.getuid()==10001; Path('secret-a').write_text('private'); print(123*456)"),
      invoke(bid,b,"from pathlib import Path; import os; assert os.getuid()==10001; assert not Path('secret-a').exists(); assert not Path('/var/run/docker.sock').exists(); assert not any('TOKEN' in k or 'SIGNING_KEY' in k or 'DATABASE_URL' in k for k in os.environ); print('isolated')"),
    ]);
    assert.equal(one.exit_code,0);assert.equal(one.stdout.trim(),"56088");
    assert.equal(two.exit_code,0);assert.equal(two.stdout.trim(),"isolated");
    const launch=await backend.execute(aid,a,"terminal.exec",{command:"setsid bash -c 'exec -a dz-detached-test sleep 120' </dev/null >/dev/null 2>&1 & printf launched",timeout_seconds:10});
    assert.equal(launch.exit_code,0);assert.equal(launch.stdout,"launched");
    const check=await invoke(aid,a,"from pathlib import Path; assert Path('secret-a').read_text()=='private'; assert not any(b'dz-detached-test' in p.read_bytes().split(b'\\0')[:1] for p in Path('/proc').glob('[0-9]*/cmdline') if p.exists()); print('clean')");
    assert.equal(check.exit_code,0);assert.equal(check.stdout.trim(),"clean");
    const restarted=DockerComputerBackend.fromEnvironment();
    assert.equal((await restarted.status(aid,a)).state,"active");
    assert.equal((await restarted.destroy(aid,a)).destroyed,true);
    assert.equal(await restarted.absent(aid,a),true);
    assert.equal((await restarted.status(bid,b)).state,"active");
    assert.equal((await restarted.destroy(bid,b)).destroyed,true);
    assert.equal(await restarted.absent(bid,b),true);
  } finally {
    for(const [id,scope] of [[aid,a],[bid,b]]){try{if(!await backend.absent(id,scope))await backend.destroy(id,scope);}catch{console.warn("Test cleanup unconfirmed");}}
  }
});
