// Credential-free real namespace qualification; never request more production
// admission slots. This exercises the exact guest and direct owner-disk path,
// not a mocked namespace or a shared persistent PID supervisor.
import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs/promises";
import {qualifyPersonalDisk,preparePersonalDisk,personalFilesIdentity,runNamespace,OWNER_UID_MIN,qualifyOwnerUidRange} from "./namespace_backend.mjs";
if(process.env.DRAGONZPYDER_NAMESPACE_QUALIFY_ONLY!=="1")throw new Error("Dedicated qualification only");
const key=Buffer.alloc(32,0x42);
await qualifyPersonalDisk(key);
const scope={scopeKind:"personal",principalId:"multishell-alice",clientSessionId:"qualification-one"};
await qualifyOwnerUidRange();
const physicalUids=[OWNER_UID_MIN,OWNER_UID_MIN+1];
const owners=await Promise.all([scope,{...scope,principalId:"multishell-bob"}].map((s,i)=>preparePersonalDisk(personalFilesIdentity(s,key),physicalUids[i])));
for(let owner=0;owner<2;owner++)assert.equal((await fs.stat(owners[owner])).uid,physicalUids[owner]);
const run=async (owner,tool,args)=>{
  const begin=performance.now();
  const receipt=await runNamespace({tool,arguments:args,persistent:true},{ownerDisk:owners[owner],physicalUid:physicalUids[owner],timeoutSeconds:60});
  assert.equal(receipt.cleanup,true);
  assert.equal(receipt.persistent,true);
  assert.equal(receipt.packet.ok,true);
  return {result:receipt.packet.result,ms:performance.now()-begin};
};
for(let owner=0;owner<2;owner++){
  const setup=await run(owner,"terminal.exec",{command:`mkdir -p dz-multishell; printf '%s' ${owner} > dz-multishell/owner; printf 'ready'`,timeout_seconds:15});
  assert.equal(setup.result.exit_code,0);assert.equal(setup.result.stdout,"ready");
}
const start=performance.now();
const commands=owners.flatMap((_,owner)=>Array.from({length:5},(_,shell)=>{
  // Five commands per owner must see one another's *actual* workspace files
  // before any can finish, proving concurrent independent guest execution.
  // The distinct owner marker catches accidental mount mixing.
  const command=`set -eu
test "$(cat dz-multishell/owner)" = "${owner}"
printf '%s' "${owner}-${shell}" > dz-multishell/ready-${shell}
for i in $(seq 1 120); do
  [ "$(find dz-multishell -maxdepth 1 -name 'ready-*' -type f | wc -l)" -eq 5 ] && break
  sleep .1
done
test "$(find dz-multishell -maxdepth 1 -name 'ready-*' -type f | wc -l)" -eq 5
/usr/bin/python3 -c "from pathlib import Path; import os; assert os.getuid()==10001 and os.getgid()==10001; assert all(Path('dz-multishell/ready-'+str(i)).read_text().startswith('${owner}-') for i in range(5)); print(os.readlink('/proc/self/ns/pid')); print(os.readlink('/proc/self/ns/mnt')); print(os.readlink('/proc/self/ns/net')); argv=Path('/proc/1/cmdline'); assert b'/dz-computer-data/owners/' not in argv.read_bytes() if os.access(argv,os.R_OK) else True"
node -e "console.log('node-ok')"
printf '%s' "${owner}-${shell}" >&2`;
  return run(owner,"terminal.exec",{command,timeout_seconds:22,shell_id:crypto.randomUUID()}).then(({result,ms})=>({owner,shell,result,ms}));
}));
const settled=await Promise.all(commands);
const namespaces=[new Set(),new Set(),new Set()];
for(const {owner,shell,result} of settled){
  assert.equal(result.exit_code,0,JSON.stringify({owner,shell,failure:result.failure_reason,stderr:result.stderr}));
  assert.equal(result.stderr,`${owner}-${shell}`);
  const lines=result.stdout.trim().split("\n");
  assert.equal(lines.length,4);assert.equal(lines[3],"node-ok");
  for(let n=0;n<3;n++)namespaces[n].add(lines[n]);
}
for(const ids of namespaces)assert.equal(ids.size,10);
const duration=performance.now()-start;
// The trusted qualification process reads only synthetic fixture ownership.
for(let owner=0;owner<2;owner++)for(let shell=0;shell<5;shell++){
  const info=await fs.stat(owners[owner]+"/dz-multishell/ready-"+shell);
  assert.equal(info.uid,physicalUids[owner]);assert.equal(info.gid,physicalUids[owner]);
}
const [timed,peer]=await Promise.all([
  run(0,"terminal.exec",{command:"sleep 5",timeout_seconds:1}),
  run(1,"terminal.exec",{command:"sleep 2; printf peer-finished",timeout_seconds:8})
]);
assert.equal(timed.result.timed_out,true);
assert.equal(timed.result.failure_reason,"deadline");
assert.equal(peer.result.exit_code,0);
assert.equal(peer.result.stdout,"peer-finished");
// Real trusted supervisor cancellation (not just the outer deadline).
// Wait for an actual partial workspace write before cancelling; ensure a
// different owner can still complete and the affected file is preserved.
let requestCancel;const controlReady=new Promise(resolve=>{requestCancel=resolve;});
const cancelledRun=runNamespace({tool:"terminal.exec",arguments:{command:"printf partial > dz-multishell/cancelled-write; setsid /bin/bash -c 'sleep 30' </dev/null >/dev/null 2>&1 & sleep 30",timeout_seconds:40},persistent:true},
  {ownerDisk:owners[0],physicalUid:physicalUids[0],timeoutSeconds:75,onCancelReady:requestCancel});
const cancel=await controlReady;
const otherRun=run(1,"terminal.exec",{command:"sleep 2; printf other-survived",timeout_seconds:8});
const waitUntil=Date.now()+12000;
let wrote=false;
while(Date.now()<waitUntil){
  try{await fs.stat(owners[0]+"/dz-multishell/cancelled-write");wrote=true;break;}catch{}
  await new Promise(resolve=>setTimeout(resolve,25));
}
assert.equal(wrote,true);assert.equal(cancel(),true);
const cancelled=await cancelledRun;
assert.equal(cancelled.cleanup,true);assert.equal(cancelled.persistent,true);
assert.equal(cancelled.packet.error_type,"HelperCancelled");
assert.equal(cancelled.packet.cancelled,true);
assert.equal(cancelled.packet.failure_evidence,"supervisor_cancel");
assert.equal(await fs.readFile(owners[0]+"/dz-multishell/cancelled-write","utf8"),"partial");
assert.equal((await otherRun).result.stdout,"other-survived");
for(let owner=0;owner<2;owner++){
  const verify=await run(owner,"terminal.exec",{command:`test "$(cat dz-multishell/owner)" = "${owner}"; test "$(find dz-multishell -maxdepth 1 -name 'ready-*' -type f | wc -l)" = 5; rm -r dz-multishell; printf verified`,timeout_seconds:10});
  assert.equal(verify.result.exit_code,0);assert.equal(verify.result.stdout,"verified");
}
const times=settled.map(x=>x.ms).sort((a,b)=>a-b);
console.log(JSON.stringify({qualification:"ten-independent-namespace-shells",count:10,owners:2,
  wall_ms:Math.round(duration),median_ms:Math.round((times[4]+times[5])/2),p95_ms:Math.round(times[9]),
  private_pid_namespaces:10,private_mount_namespaces:10,private_network_namespaces:10,distinct_physical_uids:2,consistent_virtual_uid:true,selective_timeout:true,verified_supervisor_cancellation:true}));
