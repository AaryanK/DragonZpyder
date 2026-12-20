// Fixed offline guest smoke tests, not user workloads.
import {runNamespace} from "./namespace_backend.mjs";
import {parseToolArguments} from "./scope.mjs";
import assert from "node:assert/strict";

assert.throws(()=>parseToolArguments("terminal.exec",{timeout_seconds:61}));
assert.equal(parseToolArguments("terminal.exec",{timeout_seconds:120},120).timeout_seconds,120);
assert.throws(()=>parseToolArguments("terminal.exec",{timeout_seconds:121},120));
assert.throws(()=>parseToolArguments("terminal.exec",{background:true},120));

if(process.env.DRAGONZPYDER_NAMESPACE_QUALIFY_ONLY!=="1")throw new Error("Dedicated qualification only");

// ManimGL remains outside this release.
const probes={
  limits: `/usr/bin/python3 -c "import resource; assert resource.getrlimit(resource.RLIMIT_AS)==(2*1024**4,2*1024**4); assert resource.getrlimit(resource.RLIMIT_DATA)==(4*1024**3,4*1024**3); assert resource.getrlimit(resource.RLIMIT_NPROC)==(128,128); assert resource.getrlimit(resource.RLIMIT_FSIZE)==(256*1024**2,256*1024**2); assert resource.getrlimit(resource.RLIMIT_CORE)==(0,0)"`,
  wheelhouse: `/opt/operly-py/bin/python -m pip --isolated install --no-index --only-binary=:all: --find-links=/opt/dz-wheelhouse --target ./deps humanize==4.11.0 && /usr/bin/python3 -c "import sys; sys.path.insert(0,'deps'); import humanize; assert humanize.__version__=='4.11.0'"`,
  openscad: `printf 'cube([2,3,4]);' > probe.scad && QT_QPA_PLATFORM=offscreen openscad -o probe.stl probe.scad && test -s probe.stl`,
  freecad: `QT_QPA_PLATFORM=offscreen /usr/bin/python3 -c "import sys; sys.path.insert(0,'/usr/lib/freecad-python3/lib'); import FreeCAD, Part; b=Part.makeBox(2,3,4); assert abs(b.Volume-24)<1e-6; b.exportStep('probe.step')" && test -s probe.step`,
  blender: `blender -b -t 2 -noaudio --factory-startup --python-expr "import bpy, os; bpy.ops.mesh.primitive_uv_sphere_add(); bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath('probe.blend'))" && test -s probe.blend`,
  speech: `espeak-ng -w probe.wav 'The pendulum oscillates.' && ffprobe -v error -show_entries format=duration probe.wav && test -s probe.wav`,
  web: `node -e "const three=require('three'); const react=require('react'); if(!three.Vector3||!react.createElement)process.exit(1)" && vite --version && tsc --version`,
  extended: `sleep 65 && printf extended-ok`,
  durable: `sleep 125 && printf durable-ok`,
};
let failed=0;
for(const [name,command] of Object.entries(probes)){
  try{
    const seconds=name==="durable"?150:name==="extended"?90:60;
    const receipt=await runNamespace({tool:"terminal.exec",arguments:{command,timeout_seconds:seconds},workspace:[]},{timeoutSeconds:seconds+30});
    const result=receipt?.packet?.result;
    if(receipt?.cleanup!==true||result?.exit_code!==0||(name==="extended"&&result?.stdout!=="extended-ok")||(name==="durable"&&result?.stdout!=="durable-ok"))throw new Error(JSON.stringify(result??{}));
    console.log("DZ_WORKSTATION_EXTENDED "+name+"=pass");
  }catch(error){
    failed++;
    console.error("DZ_WORKSTATION_EXTENDED "+name+"=fail",String(error).slice(0,2000));
  }
}
if(failed)process.exitCode=1;
