"""Image-owned offline guest helpers for Debian Chromium and native CAD."""
from pathlib import Path
import os

CHROMIUM_PATH = "/usr/bin/chromium"
CHROMIUM_ARGS = (
    "--no-sandbox", "--disable-dev-shm-usage", "--no-zygote", "--disable-breakpad",
)
FREECAD_MODULE_DIR = "/usr/lib/freecad-python3/lib"


def launch_chromium(playwright, *, software_webgl=False):
    """Launch system Chromium inside the isolated offline Computer only.

    Use software_webgl=True for Three.js and verify the resulting context.
    Browser flags do not replace the Computer namespace security boundary.
    """
    if not os.access(CHROMIUM_PATH, os.X_OK):
        raise FileNotFoundError("Installed system Chromium executable is unavailable")
    args = list(CHROMIUM_ARGS)
    if software_webgl:
        args += ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
    else:
        args.append("--disable-gpu")
    return playwright.chromium.launch(
        executable_path=CHROMIUM_PATH, headless=True, args=args,
    )


def native_paths():
    """Report exact image paths; no search of user-controlled directories."""
    return {"chromium": CHROMIUM_PATH if os.access(CHROMIUM_PATH, os.X_OK) else None,
            "freecad_modules": FREECAD_MODULE_DIR if Path(FREECAD_MODULE_DIR).is_dir() else None}
