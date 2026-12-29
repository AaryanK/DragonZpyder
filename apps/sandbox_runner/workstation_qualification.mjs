// Fixed, credential-free qualification of the real offline namespace image.
// Run only in a dedicated qualification deployment, not on a live user session.
import {runNamespace} from "./namespace_backend.mjs";

const code = String.raw`
import importlib
import importlib.metadata
import json
import subprocess
from pathlib import Path

modules = {
    "manim": "manim", "sympy": "sympy", "cv2": "opencv-python-headless",
    "sklearn": "scikit-learn", "skimage": "scikit-image", "seaborn": "seaborn",
    "plotly": "plotly", "networkx": "networkx", "trimesh": "trimesh",
    "moviepy": "moviepy", "pydub": "pydub", "xlsxwriter": "xlsxwriter",
}
versions = {}
for module, distribution in modules.items():
    importlib.import_module(module)
    versions[distribution] = importlib.metadata.version(distribution)

# Exercise the installed patched writer in the actual constrained guest.
import resource
assert subprocess.check_output(["python", "-c", "import trimesh,manim; print(trimesh.__version__)"],text=True).strip()==versions["trimesh"]
assert resource.getrlimit(resource.RLIMIT_AS)[0] == 2*1024**4
assert resource.getrlimit(resource.RLIMIT_DATA)[0] == 4*1024**3
assert resource.getrlimit(resource.RLIMIT_NPROC)[0] == 128
from manim.scene.scene_file_writer import SceneFileWriter
import inspect
assert "stream.codec_context.thread_count = 1" in inspect.getsource(SceneFileWriter.open_partial_movie_stream)
from manim import Scene, MathTex, Write, tempconfig, WHITE
class EulerProbe(Scene):
    def construct(self):
        self.play(Write(MathTex(r"e^{i\pi}+1=0", color=WHITE)), run_time=0.5)
        self.wait(0.5)

with tempconfig({
    "renderer": "cairo", "media_dir": str(Path.cwd() / "probe-media"),
    "pixel_width": 426, "pixel_height": 240, "frame_rate": 12,
    "disable_caching": True, "verbosity": "ERROR", "progress_bar": "none",
    "output_file": "euler-probe", "write_to_movie": True,
}):
    scene = EulerProbe()
    scene.render()
    movie = Path(scene.renderer.file_writer.movie_file_path)
    assert movie.is_file() and movie.stat().st_size > 0
    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(movie)
    ], text=True))
    stream = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert stream["width"] == 426 and stream["height"] == 240
    assert float(info["format"]["duration"]) >= 0.8
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(movie), "-f", "null", "-"], check=True)
print("DZ_WORKSTATION_PROBE=" + json.dumps(versions, sort_keys=True))
`;

if (process.env.DRAGONZPYDER_NAMESPACE_QUALIFY_ONLY !== "1") {
  throw new Error("Run only in a dedicated namespace qualification deployment");
}
const receipt = await runNamespace(
  {tool:"python.exec",arguments:{code,timeout_seconds:60},workspace:[]},
  {timeoutSeconds:85},
);
const result = receipt?.packet?.result;
if (receipt?.cleanup !== true || result?.exit_code !== 0 ||
    !result?.stdout?.split("\n").some(line => line.startsWith("DZ_WORKSTATION_PROBE="))) {
  console.error("CPU workstation qualification failed", JSON.stringify(result ?? {}));
  process.exitCode = 1;
} else {
  console.log(result.stdout);
  console.log("DZ_WORKSTATION_QUALIFIED imports=pass manim_cairo=pass tex=pass decode=pass");
}

// Exact API-generated synthetic static Chromium program, passed only by the
// credential-free CI workflow. No user input or URL is read by this probe.
if(process.env.DZ_STATIC_BROWSER_PREVIEW_FIXTURE){
  const preview=await runNamespace({tool:"python.exec",arguments:{
    code:process.env.DZ_STATIC_BROWSER_PREVIEW_FIXTURE,timeout_seconds:30},workspace:[]},{timeoutSeconds:55});
  const result=preview?.packet?.result;
  const bytes=Buffer.from(result?.stdout?.trim()||"","base64");
  if(preview?.cleanup!==true||result?.exit_code!==0||result?.stdout_truncated||
     bytes.length<33||bytes.length>1048576||bytes.subarray(0,8).toString("hex")!=="89504e470d0a1a0a"||
     bytes.readUInt32BE(16)!==960||bytes.readUInt32BE(20)!==640)
    throw new Error("Static Chromium snapshot qualification failed");
  console.log("DZ_STATIC_BROWSER_PREVIEW_QUALIFIED 960x640");
}
