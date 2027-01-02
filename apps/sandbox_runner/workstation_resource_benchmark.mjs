// Credential-free offline fixture: one fixed application per container.
// The optional A/B repeats one workload after advisory eviction; it does not
// force a cold host cache or claim exact per-process accounting.
import {runNamespace} from "./namespace_backend.mjs";
import {measureMemory,resourceCounters,observeNamespaceWorkload,adviseImageCache} from "./resource_telemetry.mjs";
if(process.env.DRAGONZPYDER_NAMESPACE_QUALIFY_ONLY!=="1")throw Error("Dedicated qualification only");
const probes={
  chromium: `from playwright.sync_api import sync_playwright
from dz_runtime import launch_chromium
with sync_playwright() as p:
    browser=launch_chromium(p)
    page=browser.new_page()
    page.set_content('<h1>Probe</h1>')
    assert page.locator('h1').inner_text()=='Probe'
    assert page.screenshot()[:8]==b'\\x89PNG\\r\\n\\x1a\\n'
    browser.close()`,
  libreoffice: `import subprocess, os
from pathlib import Path
assert Path('/etc/libreoffice/registry/main.xcd').is_file()
assert not os.access('/etc/libreoffice/registry/main.xcd',os.W_OK)
Path('probe.txt').write_text('Resource benchmark')
subprocess.run(['libreoffice','-env:UserInstallation=file:///tmp/dz-lo-probe','--headless','--convert-to','pdf','--outdir','.','probe.txt'],check=True,timeout=45)
assert Path('probe.pdf').read_bytes().startswith(b'%PDF')
assert 'Resource benchmark' in subprocess.check_output(['pdftotext','probe.pdf','-'],text=True)`,
  blender: `import subprocess
subprocess.run(['blender','-b','-t','2','-noaudio','--factory-startup','--python-expr','import bpy, os; bpy.ops.mesh.primitive_uv_sphere_add(); bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath("probe.blend"))'],check=True,timeout=45)
from pathlib import Path
assert Path('probe.blend').stat().st_size>0`,
  freecad: `import FreeCAD, Part
b=Part.makeBox(2,3,4)
assert abs(b.Volume-24)<1e-6
b.exportStep('probe.step')
assert abs(Part.read('probe.step').Volume-24)<1e-6`,
  cadquery: `import cadquery as cq
s=cq.Workplane('XY').box(2,3,4)
assert s.val().isValid()
cq.exporters.export(s,'probe.step')
assert cq.importers.importStep('probe.step').val().isValid()`,
  build123d: `from build123d import Box,export_step,import_step
s=Box(2,3,4)
assert abs(s.volume-24)<1e-6
export_step(s,'probe.step')
assert abs(import_step('probe.step').volume-24)<1e-6`,
  openscad: `import subprocess,os
from pathlib import Path
Path('probe.scad').write_text('cube([2,3,4]);')
subprocess.run(['openscad','-o','probe.stl','probe.scad'],env=dict(os.environ,QT_QPA_PLATFORM='offscreen'),check=True,timeout=45)
assert Path('probe.stl').stat().st_size>0`,
  ffmpeg: `import subprocess
from pathlib import Path
subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=c=blue:s=320x240:r=12','-t','1','-threads','1','-c:v','libx264','probe.mp4'],check=True,timeout=30)
assert Path('probe.mp4').stat().st_size>0
subprocess.run(['ffmpeg','-v','error','-i','probe.mp4','-f','null','-'],check=True,timeout=30)`,
  scientific: `import numpy as np, scipy.linalg, pandas as pd
assert np.allclose(scipy.linalg.solve(np.eye(2), [1,2]), [1,2])
assert pd.Series([1,2]).sum()==3`,
  manim: `from manim import Scene, Circle, tempconfig
from pathlib import Path
class Probe(Scene):
    def construct(self):
        self.add(Circle())
        self.wait(0.5)
with tempconfig(dict(renderer='cairo',pixel_width=426,pixel_height=240,frame_rate=12,media_dir='probe-media',verbosity='ERROR',progress_bar='none',write_to_movie=True)):
    scene=Probe()
    scene.render()
    assert Path(scene.renderer.file_writer.movie_file_path).stat().st_size>0`,
  tex: String.raw`import subprocess
from pathlib import Path
Path('probe.tex').write_text(r'\documentclass{article}\begin{document}Probe\end{document}')
subprocess.run(['pdflatex','-interaction=nonstopmode','-halt-on-error','probe.tex'],check=True,timeout=45)
assert Path('probe.pdf').read_bytes().startswith(b'%PDF')`,
};
const app=process.argv[2],ab=process.argv[3]==="--ab";
if(!Object.hasOwn(probes,app)||(!ab&&process.argv.length!==3)||(ab&&(process.argv.length!==4||!["chromium","blender"].includes(app))))throw Error("Select one fixed application");
let failed=false;
async function workload(phase){
  const {measurement,result,failed:invocationFailed}=await measureMemory(
    ()=>observeNamespaceWorkload("python.exec",onStart=>runNamespace({tool:"python.exec",arguments:{code:probes[app],timeout_seconds:60},workspace:[]},{timeoutSeconds:90,onStart}),{enabled:true}),
    {snapshot:resourceCounters,settleMs:5000});
  const r=result?.packet?.result;
  const outcome=!invocationFailed&&result?.cleanup===true&&result?.packet?.ok===true&&r?.exit_code===0?"pass":"fail";
  console.log("DZ_WORKSTATION_RESOURCE_BENCHMARK "+JSON.stringify({app,phase,outcome,...measurement,
    cleanup:result?.cleanup===true,exit_code:r?.exit_code??null,timed_out:r?.timed_out??null,
    failure_category:r?.failure_category??null,stderr_tail:outcome==="fail"?String(r?.stderr_tail||r?.stderr||"").slice(-1500):undefined}));
  if(outcome!=="pass"||measurement.before.memory_current===null||measurement.settled.memory_current===null)failed=true;
  return measurement.duration_ms;
}
await workload("initial");
if(ab&&!failed){
  const warm=await workload("warm");
  if(!failed){
    const before=await resourceCounters();
    // Only a fixed range in the credential-free image; accepted advice need
    // not decrease this container's accounting when host pages are shared.
    const requested_bytes=await adviseImageCache(app);
    const after=await resourceCounters();
    const post=await workload("post_eviction");
    console.log("DZ_WORKSTATION_RESOURCE_AB "+JSON.stringify({app,valid:!failed,requested_bytes,before,after,warm_ms:warm,post_ms:post}));
  }
}
if(failed)process.exitCode=1;
