// Only synthetic data in an isolated qualification deployment.
import assert from "node:assert/strict";
import {qualifyPersonalDisk,preparePersonalDisk,personalFilesIdentity,runNamespace} from "./namespace_backend.mjs";
if(process.env.DRAGONZPYDER_NAMESPACE_QUALIFY_ONLY!=="1")throw new Error("Dedicated qualification only");
const phase=process.argv[2];
if(!["write","read"].includes(phase))throw new Error("Specify a qualification phase");
// Stable synthetic key for two disposable containers. Never use in production.
const key=Buffer.alloc(32,0x42);
await qualifyPersonalDisk(key);
const scope={scopeKind:"personal",principalId:"qualification-alice",clientSessionId:"qualification-one"};
const owner=await preparePersonalDisk(personalFilesIdentity(scope,key));
const other=await preparePersonalDisk(personalFilesIdentity({...scope,principalId:"qualification-bob"},key));
const run=(disk,code)=>runNamespace({tool:"python.exec",arguments:{code,timeout_seconds:20},persistent:true},{ownerDisk:disk,timeoutSeconds:45});
if(phase==="write"){
  const interrupted=await run(owner,`from pathlib import Path
import os, signal
Path('build.py').write_text('print(42)')
with open('video-test.bin','wb') as stream:
    for _ in range(40):
        stream.write(b'x' * 1024 * 1024)
os.kill(os.getpid(), signal.SIGKILL)`);
  assert.equal(interrupted.cleanup,true);
  assert.equal(interrupted.persistent,true);
  assert.equal(interrupted.packet.result.termination_signal,9);
  assert.equal(interrupted.packet.result.failure_reason,"process_killed");
  console.log("DZ_PERSISTENT_INTERRUPTED_WRITE_CONFIRMED");
}else{
  const isolated=await run(other,"from pathlib import Path; assert not Path('build.py').exists(); assert not Path('video-test.bin').exists(); print('isolated')");
  assert.equal(isolated.packet.result.exit_code,0);
  assert.equal(isolated.packet.result.stdout.trim(),"isolated");
  const recovered=await run(owner,`from pathlib import Path
import hashlib
assert Path('build.py').read_text() == 'print(42)'
p=Path('video-test.bin')
assert p.stat().st_size == 40*1024**2
with p.open('rb') as stream:
    actual=hashlib.file_digest(stream,'sha256').hexdigest()
expected=hashlib.sha256()
for _ in range(40): expected.update(b'x'*1024*1024)
assert actual == expected.hexdigest()
p.unlink(); Path('build.py').unlink()
print('recovered')`);
  assert.equal(recovered.cleanup,true);
  assert.equal(recovered.packet.result.exit_code,0);
  assert.equal(recovered.packet.result.stdout.trim(),"recovered");
  console.log("DZ_PERSISTENT_RESTART_RECOVERY_QUALIFIED");
}
