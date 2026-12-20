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
  freecad: `python -c "import FreeCAD, Part; b=Part.makeBox(2,3,4); assert abs(b.Volume-24)<1e-6; b.exportStep('probe.step'); assert abs(Part.read('probe.step').Volume-24)<1e-6" && test -s probe.step`,
  cadquery: `python -c "import cadquery as cq; s=cq.Workplane('XY').box(2,3,4).faces('>Z').workplane().hole(1); assert s.val().isValid() and 20<s.val().Volume()<21; cq.exporters.export(s,'probe.step'); assert cq.importers.importStep('probe.step').val().isValid()" && test -s probe.step`,
  build123d: `python -c "from build123d import Box,Cylinder,export_step,import_step; s=Box(2,3,4)-Cylinder(.5,4); assert 20<s.volume<21; export_step(s,'probe.step'); assert abs(import_step('probe.step').volume-s.volume)<1e-6" && test -s probe.step`,
  manifold: `python -c "import trimesh; a=trimesh.creation.box(); b=trimesh.creation.box(extents=(.5,.5,2)); s=a.difference(b,engine='manifold'); assert s.is_watertight and abs(s.volume-.75)<1e-6; s.export('probe.stl'); assert trimesh.load('probe.stl').is_watertight; s.export('probe.glb')" && test -s probe.stl && test -s probe.glb`,
  webgl: `python - <<'PY'
from playwright.sync_api import sync_playwright
from dz_runtime import launch_chromium
with sync_playwright() as p:
    b = launch_chromium(p, software_webgl=True)
    page = b.new_page()
    page.set_content('<canvas id="c"></canvas>')
    assert page.evaluate("!!document.getElementById('c').getContext('webgl2')")
    b.close()
PY`,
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
// Exercise the *other* public execution interface, whose -I/-S bootstrap
// deliberately does not inherit PYTHONPATH. Shell-only success is insufficient.
try {
  const native=await runNamespace({tool:"python.exec",arguments:{code:"import FreeCAD, Part; assert abs(Part.makeBox(2,3,4).Volume-24)<1e-6; print('DZ_FREECAD_PYTHON_PASS')",timeout_seconds:30},workspace:[]},{timeoutSeconds:60});
  if(native?.cleanup!==true || native.packet?.result?.exit_code!==0 || native.packet.result.stdout.trim()!=="DZ_FREECAD_PYTHON_PASS")
    throw Error(JSON.stringify(native?.packet?.result??{}));
  console.log("DZ_WORKSTATION_EXTENDED freecad-python=pass");
  const code = `import cadquery as cq, build123d as b, OCP, manifold3d, trimesh
s=cq.Workplane('XY').box(2,3,4).faces('>Z').workplane().hole(1)
assert s.val().isValid() and 20<s.val().Volume()<21
assert 20<(b.Box(2,3,4)-b.Cylinder(.5,4)).volume<21
m=trimesh.creation.box().difference(trimesh.creation.box(extents=(.5,.5,2)),engine='manifold')
assert m.is_watertight and abs(m.volume-.75)<1e-6
print('DZ_CAD_PYTHON_PASS')`;
  const receipt=await runNamespace({tool:"python.exec",arguments:{code,timeout_seconds:90},workspace:[]},{timeoutSeconds:120});
  if(receipt?.cleanup!==true || receipt.packet?.result?.exit_code!==0 || receipt.packet.result.stdout.trim()!=="DZ_CAD_PYTHON_PASS")
    throw Error(JSON.stringify(receipt?.packet?.result??{}));
  console.log("DZ_WORKSTATION_EXTENDED cad-python=pass");
  const err=await runNamespace({tool:"python.exec",arguments:{code:"import dz_intentionally_missing_qualification_module",timeout_seconds:10},workspace:[]},{timeoutSeconds:40});
  if(err?.cleanup!==true||err.packet?.result?.exit_code!==1||err.packet.result.failure_category!=="python_module_missing"||!err.packet.result.stderr_tail.includes("ModuleNotFoundError"))
    throw Error("Missing module failure diagnostics qualification failed");
  console.log("DZ_WORKSTATION_EXTENDED diagnostics=pass");
}catch(error){
  failed++;
  console.error("DZ_WORKSTATION_EXTENDED cad-python/diagnostics=fail",String(error).slice(0,2000));
}
if(failed)process.exitCode=1;
