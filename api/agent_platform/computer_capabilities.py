"""Model-facing guidance for the existing, authorized computer runtime.

This is a description of the declared runner template, not a live inventory,
new entitlement, or proof of successful execution. Keep this metadata aligned
with apps/sandbox_runner/server.mjs. No secrets, network URLs or runtime IDs.
"""
import os


def enabled() -> bool:
    # Operator-controlled A/B baseline. Only wording changes.
    return os.getenv("DRAGONZPYDER_COMPUTER_CAPABILITY_CONTEXT_ENABLED", "1") == "1"


TOOL_DESCRIPTIONS = {
    "computer_python": (
        "Execute real Python programs in the authorized isolated Linux task workspace, "
        "not on the user device or API host. Use for computations, scientific simulations, "
        "data cleaning and analysis, charts, image processing, software and tests, and "
        "generating or modifying actual PDF, DOCX, XLSX, PPTX, CSV, JSON and other files "
        "using available Python libraries. Programs can read/write relative workspace "
        "paths and reuse files from earlier computer calls in this run. Use the supplied "
        "environment manifest to choose libraries; verify imports if uncertain. "
        "Print concise evidence or save large results to files. Network disabled; "
        "deadline 1-60 seconds. Check exit code and outputs; publication requires "
        "an authorized artifact tool."
    ),
    "computer_shell": (
        "Run Bash commands in the authorized isolated Linux task workspace, not on the "
        "user device or API host. Use local CLI tools, Node.js and scripts for compiling "
        "and testing code, file processing, archive handling, PDF extraction/rendering, "
        "OCR, audio/video conversion and procedural video rendering with FFmpeg. "
        "Use command -v or version checks when availability is uncertain. "
        "Python libraries are exposed by computer_python; do not assume shell python3 "
        "uses the same environment. pip and npm are declared, but network is disabled: "
        "do not attempt network downloads or package installation from registries. "
        "On the expanded namespace image, install cached wheels into a task-local directory "
        "with /opt/operly-py/bin/python -m pip --isolated install --no-index "
        "--only-binary=:all: --find-links=/opt/dz-wheelhouse --target ./deps PACKAGE; "
        "verify the cache exists first and add the directory to sys.path explicitly. "
        "Relative workspace paths; 1-60 second deadline. Check exit code and outputs. "
        "Files persist within this run; a later request may reuse them only under "
        "an authorized warm-session policy. Publish durable outputs through an authorized tool."
    ),
    "computer_read_file": (
        "Read a bounded UTF-8 text preview from an actual file in the current isolated "
        "task workspace (relative path). Use for code, logs, CSV, JSON, Markdown and "
        "other text. Maximum 24000 bytes before response bounds; check truncation. "
        "For binary or structured files use a suitable parser with computer_python "
        "or an authorized format-aware inspection tool."
    ),
    "computer_write_file": (
        "Write UTF-8 text (up to 200000 bytes) to an actual relative path in the "
        "isolated task workspace. Create scripts, source files, notes and small "
        "structured text inputs for subsequent Python or shell execution. Replaces "
        "the target file; use Python for precise edits or binary output. This is "
        "not the virtual planning filesystem or downloadable artifact storage."
    ),
    "computer_list_files": (
        "List actual files and directories in the current isolated task workspace "
        "using a relative path. Inspect outputs and discover paths before reading, "
        "processing or publishing; results are bounded to 200 entries."
    ),
    "computer_search_files": (
        "Search filenames and text content of actual files in a relative directory "
        "or file within the isolated task workspace. Useful for locating code, "
        "data and logs; results are bounded to 100 matches. Use format-aware parsers "
        "for binary files and structured documents."
    ),
}


ENVIRONMENT_CONTEXT = """
Computer capability manifest (declared sandbox template; not live verification):
- Runtimes: Python (computer_python exposes the reviewed packages), Bash, Node.js.
  npm and pip are present in the template, but network access is disabled.
- Numerical/scientific work: numpy, scipy; data: pandas, polars, duckdb, pyarrow.
- Charts and image processing: matplotlib (use a noninteractive backend), Pillow.
- Native editable Office: python-docx (docx), openpyxl, python-pptx (pptx);
  PDF: reportlab, PyMuPDF (pymupdf/fitz), pypdf, Poppler (pdftotext/pdftoppm).
- Local text extraction and OCR: beautifulsoup4 (bs4), lxml, Tesseract (English).
- Media: FFmpeg/ffprobe, imageio, soundfile; render animated charts, educational
  videos, captions, audio/video compositions and validate actual streams.
- Development: Git, build tools, ripgrep (rg), jq, file, zip/unzip.
  Chromium/Playwright are declared dependencies, not a grant of live browsing.
- Expanded CPU namespace image (availability depends on deployed image; verify first):
  sympy, scikit-learn (sklearn), scikit-image (skimage), opencv-python-headless
  (cv2), seaborn, plotly, networkx, trimesh, moviepy, pydub, xlsxwriter.
  Manim Community (manim), Cairo renderer, LaTeX, dvisvgm, ImageMagick and Pandoc.
  Use computer_python to probe imports and importlib.metadata for installed
  versions; use command -v for native binaries. Prefer the requested engine;
  never silently substitute Manim Community for ManimGL (manimlib).
  For substantial renders, validate video dimensions, duration, decoding and
  actual visible frames before claiming completion. Headless CPU only; no
  GPU or graphical desktop entitlement. Online package installs remain unavailable.
- Additional CPU applications: OpenSCAD CLI and FreeCAD's command-line engine.
  Verify executable availability and actual output before promising results.
  Blender is in the specialist candidate below; ManimGL remains deferred.
- Extended open-source CPU toolkit (candidate image, verify locally first):
  LibreOffice headless, QPDF, Ghostscript, Inkscape, Graphviz, Noto fonts and
  multilingual Tesseract (English, Spanish, French, German, Hindi, Nepali,
  Arabic and Simplified Chinese). Use command -v and a small real output probe.
  PDF/HTML/SVG/publishing: pdfplumber, pikepdf, WeasyPrint, CairoSVG, SVGWrite,
  qrcode, python-barcode, EbookLib, Markdown, Jinja2, pytesseract, python-magic.
  Data/business: statsmodels, pyreadstat, RapidFuzz, sqlite3 CLI, icalendar,
  vobject, ofxparse, XMLStarlet and 7z. Audio/MIDI: SoX, mutagen, mido.
  GIS/CAD exchange: GDAL/PROJ CLI, rasterio, geopandas, shapely, pyproj, gpxpy,
  ezdxf, meshio. Scientific files: h5py, xarray, netCDF4, uproot, astropy,
  Bio (Biopython), pydicom and nibabel. Use format-specific readback; file
  access does not certify clinical, engineering or financial conclusions.
  Keep commands small and offline. These applications may still fail under
  the current process/memory/socket restrictions; never bypass them.
- Specialist CPU toolkit (separate candidate; availability and sandbox readback
  must be verified): Blender background CPU rendering, R/Rscript with ggplot2,
  data.table and jsonlite, QGIS/PyQGIS, KiCad 6 pcbnew Python, ngspice, Icarus
  Verilog, CadQuery, build123d, music21, MuseScore 3 and experimental PyROOT
  (alpha package; use uproot for routine ROOT file I/O). PptxGenJS:
  require('/usr/local/share/dz-js/node_modules/pptxgenjs') from Node.
  Use /usr/bin/python3 from shell for Debian QGIS/pcbnew bindings.
  Expanded address space is operator-only and single-session; check actual
  resource.getrlimit, don't try to change limits. No desktop/GPU/network grant.
  A missing executable, resource limit, or failed receipt is not success.
- For cached Python installation use the exact offline pip command above.
  User-supplied authorized local wheels can be installed into a project directory
  with --no-index. Never install into the image or attempt privileged installation.
  Persist project dependencies only when the authorized persistent disk is active.
- For video review use computer_review_render on the finished video when bound.
  Review the returned sampled-frame findings, correct defects and rerender.
  Verify audio separately and do not describe sampling as full-video validation.
- Check required imports/commands as needed; report missing dependencies honestly.
  Do not claim engines not listed are installed, or bypass offline restrictions.
- The same task-scoped workspace is shared by computer tools within this run.
  It is separate from checkpointed virtual /workspace drafts and durable storage.
- For substantial computer tasks, choose an appropriate local engine and compose
  operations: obtain authorized input, compute/render, independently reopen or
  validate actual outputs, and publish using the authorized artifact tool if bound.
  For example, analyze a CSV with pandas and render a chart with matplotlib;
  create an editable slide deck with python-pptx; render video with FFmpeg.
- Prefer inexpensive direct answers, JavaScript for lightweight calculations
  if available, or native artifact tools for straightforward supported files.
  Do not allocate a computer merely to answer a simple question.
""".strip()
