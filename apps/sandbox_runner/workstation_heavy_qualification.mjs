// Credential-free specialist workload qualification. Never run against user data.
import {runNamespace,guestAddressSpaceMiB} from "./namespace_backend.mjs";

if(process.env.DRAGONZPYDER_NAMESPACE_QUALIFY_ONLY!=="1"||guestAddressSpaceMiB()!==3072)
  throw new Error("Run only in a dedicated 3 GiB single-session qualification deployment");

const python={
  resource: `
import resource
assert resource.getrlimit(resource.RLIMIT_AS)==(3072*1024**2,3072*1024**2)
assert resource.getrlimit(resource.RLIMIT_FSIZE)==(32*1024**2,32*1024**2)
assert resource.getrlimit(resource.RLIMIT_NPROC)==(96,96)
assert resource.getrlimit(resource.RLIMIT_CORE)==(0,0)
`,
  cadquery: `
import cadquery as cq
solid=cq.Workplane("XY").box(2,3,4)
assert abs(solid.val().Volume()-24)<1e-6
cq.exporters.export(solid,"probe.step")
assert abs(cq.importers.importStep("probe.step").val().Volume()-24)<1e-6
`,
  build123d: `
from build123d import Box, export_step, import_step
part=Box(2,3,4)
assert abs(part.volume-24)<1e-6
export_step(part,"probe.step")
assert abs(import_step("probe.step").volume-24)<1e-6
`,
  pyroot_alpha: `
import ROOT
ROOT.gROOT.SetBatch(True)
f=ROOT.TFile("probe.root","RECREATE")
assert not f.IsZombie()
h=ROOT.TH1D("h","Synthetic histogram",10,0,10)
h.Fill(3)
h.Fill(3)
h.Write()
f.Close()
f=ROOT.TFile.Open("probe.root")
assert not f.IsZombie()
assert f.Get("h").GetBinContent(4)==2
f.Close()
`,
  music: `
import subprocess
from music21 import stream, note, meter
from pikepdf import Pdf
score=stream.Score()
part=stream.Part()
part.append(meter.TimeSignature("4/4"))
for pitch in ["C4","E4","G4","C5"]:
    part.append(note.Note(pitch,quarterLength=1))
score.append(part)
score.write("musicxml",fp="probe.musicxml")
subprocess.run(["musescore3","-o","probe.pdf","probe.musicxml"],env={**__import__("os").environ,"QT_QPA_PLATFORM":"offscreen"},check=True,timeout=55)
with Pdf.open("probe.pdf") as pdf:
    assert len(pdf.pages)>=1
`
};

const shell={
  blender: String.raw`blender --background --factory-startup --threads 2 --python-expr 'import bpy; s=bpy.context.scene; s.render.engine="CYCLES"; s.cycles.device="CPU"; s.cycles.samples=1; s.render.resolution_x=64; s.render.resolution_y=64; s.render.resolution_percentage=100; s.render.filepath="probe.png"; bpy.ops.wm.save_as_mainfile(filepath="probe.blend",compress=True); bpy.ops.render.render(write_still=True)' && test -s probe.blend && identify -format '%wx%h' probe.png | grep -x 64x64`,
  r: String.raw`Rscript --vanilla -e 'library(ggplot2); library(data.table); library(jsonlite); d=data.table(x=1:4,y=1+2*(1:4)); m=lm(y~x,data=d); stopifnot(all(abs(coef(m)-c(1,2))<1e-6)); ggsave("probe.png",ggplot(d,aes(x,y))+geom_point(),width=2,height=2,dpi=72); write_json(list(slope=unname(coef(m)[2])),"probe.json",auto_unbox=TRUE)' && test -s probe.png && jq -e '.slope > 1.999 and .slope < 2.001' probe.json`,
  qgis: String.raw`QT_QPA_PLATFORM=offscreen /usr/bin/python3 -c 'from qgis.core import QgsApplication,QgsGeometry; QgsApplication.setPrefixPath("/usr",True); app=QgsApplication([],False); app.initQgis(); g=QgsGeometry.fromWkt("POLYGON((0 0,2 0,2 3,0 3,0 0))"); assert abs(g.area()-6)<1e-9; open("probe.geojson","w").write(g.asJson()); app.exitQgis()' && jq -e '.type=="Polygon"' probe.geojson`,
  kicad: String.raw`/usr/bin/python3 -c 'import pcbnew; b=pcbnew.BOARD(); t=pcbnew.PCB_TRACK(b); p=getattr(pcbnew,"VECTOR2I",None) or pcbnew.wxPoint; t.SetStart(p(0,0)); t.SetEnd(p(10000000,0)); t.SetWidth(200000); b.Add(t); pcbnew.SaveBoard("probe.kicad_pcb",b); c=pcbnew.LoadBoard("probe.kicad_pcb"); tracks=list(c.GetTracks()); assert len(tracks)==1 and abs(tracks[0].GetLength()-10000000)<1' && test -s probe.kicad_pcb`,
  pptxgenjs: String.raw`node -e 'const PptxGenJS=require("/usr/local/share/dz-js/node_modules/pptxgenjs"); const p=new PptxGenJS(); const s=p.addSlide(); s.addText("Offline editable presentation",{x:1,y:1,w:8,h:1}); p.writeFile({fileName:"probe.pptx"}).catch(e=>{console.error(e);process.exitCode=1})' && unzip -t probe.pptx && unzip -p probe.pptx ppt/slides/slide1.xml | grep -F 'Offline editable presentation'`,
  electronics: String.raw`printf '* divider\nV1 in 0 10\nR1 in out 1k\nR2 out 0 1k\n.control\nop\nprint v(out)\nquit\n.endc\n.end\n' > probe.cir && ngspice -b probe.cir > result.txt && grep -Ei 'v\(out\)[[:space:]]*=[[:space:]]*5(\.0+)?e\+0+' result.txt && printf 'module probe; initial begin $display("hdl-ok"); end endmodule\n' > probe.v && iverilog -o probe.vvp probe.v && vvp probe.vvp | grep -x hdl-ok`
};
let failed=0;
async function qualify(name,tool,args,expected){
  try{
    const receipt=await runNamespace({tool,arguments:{...args,timeout_seconds:60},workspace:[]},{timeoutSeconds:90});
    const result=receipt?.packet?.result;
    if(receipt?.cleanup!==true||receipt?.packet?.ok!==true||result?.exit_code!==0||
       (expected&&!result?.stdout?.trim().endsWith(expected)))throw new Error(JSON.stringify(result??{}));
    console.log("DZ_SPECIALIST "+name+"=pass");
  }catch(error){
    failed++;
    console.error("DZ_SPECIALIST "+name+"=fail",String(error).slice(0,2000));
  }
}
for(const [name,code] of Object.entries(python))
  await qualify(name,"python.exec",{code:code+"\nprint('DZ_SPECIALIST_PROBE_PASS')"},"DZ_SPECIALIST_PROBE_PASS");
for(const [name,command] of Object.entries(shell))
  await qualify(name,"terminal.exec",{command},null);
if(failed)process.exitCode=1;
