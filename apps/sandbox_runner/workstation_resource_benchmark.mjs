// Dedicated credential-free probe: one fixed application per fresh container.
// Shared host cache state is uncontrolled; these are observed, not absolute peaks.
import {runNamespace} from "./namespace_backend.mjs";
import {measureMemory} from "./resource_telemetry.mjs";
if(process.env.DRAGONZPYDER_NAMESPACE_QUALIFY_ONLY!=="1")throw Error("Dedicated qualification only");
const probes={
  chromium: `set -e; python - <<'PY'
from playwright.sync_api import sync_playwright
from dz_runtime import launch_chromium
with sync_playwright() as p:
    b=launch_chromium(p)
    page=b.new_page()
    page.set_content('<h1>Probe</h1>')
    assert page.locator('h1').inner_text()=='Probe'
    page.screenshot(path='probe.png')
    b.close()
PY
test -s probe.png`,
  libreoffice: `printf 'Resource probe\n' > probe.txt && libreoffice --headless -env:UserInstallation=file:///tmp/dz-lo-probe --convert-to pdf --outdir . probe.txt && test -s probe.pdf`,
  blender: `blender -b -t 2 -noaudio --factory-startup --python-expr "import bpy, os; bpy.ops.mesh.primitive_uv_sphere_add(); bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath('probe.blend'))" && test -s probe.blend`,
  freecad: `python -c "import FreeCAD, Part; b=Part.makeBox(2,3,4); assert abs(b.Volume-24)<1e-6; b.exportStep('probe.step')" && test -s probe.step`,
  cadquery: `python -c "import cadquery as cq; s=cq.Workplane('XY').box(2,3,4); assert s.val().isValid(); cq.exporters.export(s,'probe.step')" && test -s probe.step`,
  build123d: `python -c "from build123d import Box,export_step; s=Box(2,3,4); assert abs(s.volume-24)<1e-6; export_step(s,'probe.step')" && test -s probe.step`,
  openscad: `printf 'cube([2,3,4]);' > probe.scad && QT_QPA_PLATFORM=offscreen openscad -o probe.stl probe.scad && test -s probe.stl`,
  ffmpeg: `ffmpeg -v error -f lavfi -i color=c=blue:s=320x240:r=12 -t 1 -threads 1 -c:v libx264 probe.mp4 && test -s probe.mp4`,
  scientific: `python -c "import numpy as np, scipy.linalg, pandas as pd; assert np.allclose(scipy.linalg.solve(np.eye(2), [1,2]), [1,2]); assert pd.Series([1,2]).sum()==3"`,
  manim: `python -c "from manim import Scene, Circle, tempconfig; exec('class P(Scene):\\n def construct(self): self.add(Circle()); self.wait(0.5)'); ctx=tempconfig(dict(renderer='cairo',pixel_width=426,pixel_height=240,frame_rate=12,media_dir='probe-media',verbosity='ERROR',progress_bar='none')); ctx.__enter__(); P().render(); ctx.__exit__(None,None,None)" && find probe-media -name '*.mp4' -size +0c | grep -q .`,
  tex: String.raw`printf '%s\n' '\documentclass{article}' '\begin{document}Probe\end{document}' > probe.tex && pdflatex -interaction=nonstopmode -halt-on-error probe.tex && test -s probe.pdf`,
};
const app=process.argv[2];
if(!Object.hasOwn(probes,app)||process.argv.length!==3)throw Error("Select one fixed application");
const {measurement,result,failed}=await measureMemory(async()=>{
  const receipt=await runNamespace({tool:"terminal.exec",arguments:{command:probes[app],timeout_seconds:60},workspace:[]},{timeoutSeconds:90});
  if(receipt?.cleanup!==true||receipt?.packet?.ok!==true||receipt.packet.result?.exit_code!==0)
    throw Error("Workload or cleanup failed");
  return true;
},{settleMs:5000});
const outcome=!failed&&result===true?"pass":"fail";
console.log("DZ_WORKSTATION_RESOURCE_BENCHMARK "+JSON.stringify({app,outcome,...measurement}));
if(outcome!=="pass"||measurement.before.memory_current===null||measurement.settled.memory_current===null)process.exitCode=1;
