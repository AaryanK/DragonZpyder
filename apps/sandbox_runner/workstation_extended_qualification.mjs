// Fixed offline guest smoke tests, not user workloads.
import {runNamespace} from "./namespace_backend.mjs";
import {parseToolArguments} from "./scope.mjs";
import assert from "node:assert/strict";

assert.throws(()=>parseToolArguments("terminal.exec",{timeout_seconds:61}));
assert.equal(parseToolArguments("terminal.exec",{timeout_seconds:120},120).timeout_seconds,120);
assert.throws(()=>parseToolArguments("terminal.exec",{timeout_seconds:121},120));
assert.throws(()=>parseToolArguments("terminal.exec",{background:true},120));

if(process.env.DRAGONZPYDER_NAMESPACE_QUALIFY_ONLY!=="1")throw new Error("Dedicated qualification only");

const probes={
  limits: `/usr/bin/python3 -c "import resource; assert resource.getrlimit(resource.RLIMIT_AS)==(3*1024**3,3*1024**3); assert resource.getrlimit(resource.RLIMIT_NPROC)==(96,96); assert resource.getrlimit(resource.RLIMIT_FSIZE)==(32*1024**2,32*1024**2); assert resource.getrlimit(resource.RLIMIT_CORE)==(0,0)"`,
  wheelhouse: `/opt/operly-py/bin/python -m pip --isolated install --no-index --only-binary=:all: --find-links=/opt/dz-wheelhouse --target ./deps humanize==4.11.0 && /usr/bin/python3 -c "import sys; sys.path.insert(0,'deps'); import humanize; assert humanize.__version__=='4.11.0'"`,
  blender_version: `blender --version`,
  blender_startup: `blender -b --factory-startup --disable-autoexec -t 1 --python-exit-code 1 --python-expr "import bpy; assert bpy.context.scene is not None; print('DZ_BLENDER_STARTUP_PASS',flush=True)"`,
  blender: `blender -b --factory-startup --disable-autoexec -t 1 --python-exit-code 1 --python-expr "import bpy; bpy.ops.mesh.primitive_cube_add(); bpy.context.object.name='DZProbeCube'; print('DZ_BLENDER_SAVE_START',flush=True); bpy.ops.wm.save_as_mainfile(filepath='/workspace/work/probe.blend',compress=True)" && test -s probe.blend && blender -b probe.blend --disable-autoexec -t 1 --python-exit-code 1 --python-expr "import bpy; assert len(bpy.data.objects['DZProbeCube'].data.vertices)==8; print('DZ_BLENDER_READBACK_PASS',flush=True)"`,
  openscad: `printf 'cube([2,3,4]);' > probe.scad && QT_QPA_PLATFORM=offscreen openscad -o probe.stl probe.scad && test -s probe.stl`,
  freecad: `QT_QPA_PLATFORM=offscreen /usr/bin/python3 -c "import sys; sys.path.insert(0,'/usr/lib/freecad-python3/lib'); import FreeCAD, Part; b=Part.makeBox(2,3,4); assert abs(b.Volume-24)<1e-6; b.exportStep('probe.step')" && test -s probe.step`,
  egl: `LIBGL_ALWAYS_SOFTWARE=1 EGL_PLATFORM=surfaceless /opt/dz-manimgl/bin/python -c "import moderngl; c=moderngl.create_standalone_context(backend=\x27egl\x27); assert c.version_code>=330; print(c.info[\x27GL_RENDERER\x27]); c.release()"`,
  manimgl: `printf 'from manimlib import *\\nclass Probe(Scene):\\n    def construct(self):\\n        self.play(ShowCreation(Circle()), run_time=0.5)\\n        self.wait(0.5)\\n' > probe.py && LIBGL_ALWAYS_SOFTWARE=1 EGL_PLATFORM=surfaceless PYOPENGL_PLATFORM=egl PYGLET_HEADLESS=true /opt/dz-manimgl/bin/manimgl probe.py Probe -w -r 426x240 --fps 12 --video_dir ./media && video=$(find media -name '*.mp4' -print -quit) && test -n "$video" && ffmpeg -v error -i "$video" -f null -`,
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
    console.error("DZ_WORKSTATION_EXTENDED "+name+"=fail",String(error).slice(0,8000));
  }
}
if(failed)process.exitCode=1;
