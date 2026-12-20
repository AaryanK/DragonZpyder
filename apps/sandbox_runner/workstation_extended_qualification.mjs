// Fixed offline guest smoke tests, not user workloads.
import {runNamespace} from "./namespace_backend.mjs";
import {parseToolArguments} from "./scope.mjs";
import assert from "node:assert/strict";

assert.throws(()=>parseToolArguments("terminal.exec",{timeout_seconds:61}));
assert.equal(parseToolArguments("terminal.exec",{timeout_seconds:120},120).timeout_seconds,120);
assert.throws(()=>parseToolArguments("terminal.exec",{timeout_seconds:121},120));
assert.throws(()=>parseToolArguments("terminal.exec",{background:true},120));

if(process.env.DRAGONZPYDER_NAMESPACE_QUALIFY_ONLY!=="1")throw new Error("Dedicated qualification only");

// Default-profile gates do not exercise Blender; the specialist profile has
// a separate real Blender gate. ManimGL remains deferred.
console.log("DZ_WORKSTATION_DEFAULT_PROFILE_DEFERRED blender manimgl");
const probes={

  // All CLI probes are synthetic, offline, and must succeed inside the real guest.
  office_pdf: `printf '# Qualification\n\nOffline office rendering probe.\n' > probe.md && pandoc probe.md -o probe.docx && libreoffice -env:UserInstallation=file:///workspace/work/lo-probe --headless --nologo --nodefault --norestore --convert-to pdf --outdir . probe.docx && qpdf --check probe.pdf && pdftotext probe.pdf - | grep -F 'Offline office rendering probe.'`,
  vector: `printf 'digraph { A -> B; }' | dot -Tsvg > probe.svg && inkscape probe.svg --export-type=png --export-filename=probe.png && test -s probe.png`,
  local_formats: `sqlite3 probe.db 'CREATE TABLE t(x); INSERT INTO t VALUES(42);' && test "$(sqlite3 probe.db 'SELECT x FROM t;')" = 42 && sox -n -r 8000 -c 1 probe.wav synth 0.1 sine 440 && test -s probe.wav && tesseract --list-langs | grep -Fx nep`,
  limits: `/usr/bin/python3 -c "import resource; assert resource.getrlimit(resource.RLIMIT_AS)==(1024**3,1024**3); assert resource.getrlimit(resource.RLIMIT_NPROC)==(96,96); assert resource.getrlimit(resource.RLIMIT_FSIZE)==(32*1024**2,32*1024**2); assert resource.getrlimit(resource.RLIMIT_CORE)==(0,0)"`,
  wheelhouse: `/opt/operly-py/bin/python -m pip --isolated install --no-index --only-binary=:all: --find-links=/opt/dz-wheelhouse --target ./deps humanize==4.11.0 && /usr/bin/python3 -c "import sys; sys.path.insert(0,'deps'); import humanize; assert humanize.__version__=='4.11.0'"`,
  openscad: `printf 'cube([2,3,4]);' > probe.scad && QT_QPA_PLATFORM=offscreen openscad -o probe.stl probe.scad && test -s probe.stl`,
  freecad: `QT_QPA_PLATFORM=offscreen /usr/bin/python3 -c "import sys; sys.path.insert(0,'/usr/lib/freecad-python3/lib'); import FreeCAD, Part; b=Part.makeBox(2,3,4); assert abs(b.Volume-24)<1e-6; b.exportStep('probe.step')" && test -s probe.step`,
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

 // Each Python probe starts in a separate isolated invocation, so unrelated
 // native libraries do not accumulate in the constrained process address space.
const pythonProbes = {
  pdf: String.raw`
from weasyprint import HTML
import pikepdf
import pdfplumber
HTML(string="<h1>Offline PDF probe</h1><p>42</p>").write_pdf("probe.pdf")
with pikepdf.open("probe.pdf") as pdf:
    assert len(pdf.pages) == 1
with pdfplumber.open("probe.pdf") as pdf:
    assert "Offline PDF probe" in pdf.pages[0].extract_text()
`,
  publishing: String.raw`
import cairosvg, qrcode, barcode
from barcode.writer import ImageWriter
from PIL import Image
from pathlib import Path
from ebooklib import epub
cairosvg.svg2png(bytestring=b'<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12"><rect width="12" height="12" fill="red"/></svg>', write_to="vector.png")
assert Image.open("vector.png").getpixel((5,5))[:3] == (255,0,0)
qrcode.make("qualification").save("qr.png")
assert Image.open("qr.png").size[0] > 0
barcode_file=barcode.get("code128","123456",writer=ImageWriter()).save("barcode")
assert Image.open(barcode_file).width > 0
book=epub.EpubBook()
book.set_identifier("synthetic-probe")
book.set_title("Offline probe")
book.set_language("en")
chapter=epub.EpubHtml(title="Probe",file_name="probe.xhtml",lang="en")
chapter.content="<h1>Probe</h1>"
book.add_item(chapter)
book.toc=(chapter,)
book.add_item(epub.EpubNcx())
book.add_item(epub.EpubNav())
book.spine=["nav",chapter]
epub.write_epub("probe.epub",book)
assert epub.read_epub("probe.epub").get_metadata("DC","title")[0][0]=="Offline probe"
`,
  scientific_hdf5: String.raw`
import h5py
import numpy as np
with h5py.File("probe.h5","w") as f: f["values"]=np.arange(4)
with h5py.File("probe.h5","r") as f: assert f["values"][:].tolist()==[0,1,2,3]
`,
  scientific_netcdf: String.raw`
from netCDF4 import Dataset
with Dataset("probe.nc","w") as f:
    f.createDimension("x",3)
    f.createVariable("x","i4",("x",))[:]=[4,5,6]
with Dataset("probe.nc","r") as f:
    assert f.variables["x"][:].tolist()==[4,5,6]
`,
  scientific_root: String.raw`
import uproot
import numpy as np
with uproot.recreate("probe.root") as f: f["events"]={"x":np.array([1,2,3],dtype="int32")}
with uproot.open("probe.root") as f: assert f["events"]["x"].array(library="np").tolist()==[1,2,3]
`,
  statistics: String.raw`
import numpy as np
import statsmodels.api as sm
x=np.array([1.0,2.0,3.0,4.0])
fit=sm.OLS(1.0+2.0*x,sm.add_constant(x)).fit()
assert np.allclose(fit.params,[1.0,2.0])
`,
  gis: String.raw`
import numpy as np
import rasterio
from rasterio.transform import from_origin
with rasterio.open("probe.tif","w",driver="GTiff",width=2,height=2,count=1,dtype="uint8",crs="EPSG:4326",transform=from_origin(-1,1,.1,.1)) as f:
    f.write(np.array([[1,2],[3,4]],dtype="uint8"),1)
with rasterio.open("probe.tif") as f:
    assert f.crs.to_epsg()==4326
    assert f.read(1).tolist()==[[1,2],[3,4]]
`,
  geometry: String.raw`
import ezdxf
from shapely.geometry import box
doc=ezdxf.new()
doc.modelspace().add_line((0,0),(3,4))
doc.saveas("probe.dxf")
line=next(iter(ezdxf.readfile("probe.dxf").modelspace()))
assert line.dxf.end.x==3 and line.dxf.end.y==4
assert box(0,0,2,3).area==6
`,
  calendar_midi: String.raw`
from datetime import datetime, timezone
from icalendar import Calendar, Event
from mido import MidiFile, MidiTrack, Message
cal=Calendar()
cal.add("prodid","-//Synthetic probe//EN")
cal.add("version","2.0")
event=Event()
event.add("uid","synthetic")
event.add("summary","Offline appointment")
event.add("dtstart",datetime(2026,1,1,tzinfo=timezone.utc))
event.add("dtstamp",datetime(2026,1,1,tzinfo=timezone.utc))
cal.add_component(event)
with open("probe.ics","wb") as f: f.write(cal.to_ical())
with open("probe.ics","rb") as f: read=Calendar.from_ical(f.read())
assert str(read.walk("VEVENT")[0]["summary"])=="Offline appointment"
mid=MidiFile()
track=MidiTrack()
mid.tracks.append(track)
track.append(Message("note_on",note=60,velocity=64,time=0))
track.append(Message("note_off",note=60,time=480))
mid.save("probe.mid")
assert MidiFile("probe.mid").tracks[0][0].note==60
`
};
for (const [name,code] of Object.entries(pythonProbes)) {
  try {
    const receipt=await runNamespace({tool:"python.exec",arguments:{code:code+"\nprint('DZ_FORMAT_PROBE_PASS')",timeout_seconds:60},workspace:[]},{timeoutSeconds:90});
    const result=receipt?.packet?.result;
    if(receipt?.cleanup!==true||result?.exit_code!==0||!result?.stdout?.trim().endsWith("DZ_FORMAT_PROBE_PASS"))throw new Error(JSON.stringify(result??{}));
    console.log("DZ_WORKSTATION_FORMAT "+name+"=pass");
  } catch(error) {
    failed++;
    console.error("DZ_WORKSTATION_FORMAT "+name+"=fail",String(error).slice(0,2000));
  }
}

if(failed)process.exitCode=1;
