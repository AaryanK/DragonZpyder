"""Fixed, bounded static Chromium snapshots of explicitly selected owner HTML."""
import base64
import hashlib
import struct
import zlib

MAX_HTML = 65536
MAX_PNG = 1024 * 1024
WIDTH, HEIGHT = 960, 640


def preview_program(html: bytes) -> str:
    if not isinstance(html, bytes) or not 0 < len(html) <= MAX_HTML:
        raise ValueError("HTML preview exceeds source bound")
    html.decode("utf-8", errors="strict")
    # Only an encoded literal is interpolated. The source is never Python code,
    # an application URL, or a path in the Computer's persistent filesystem.
    encoded = base64.b64encode(html).decode("ascii")
    return f"""import base64
from playwright.sync_api import sync_playwright
from dz_runtime import launch_chromium
source = base64.b64decode({encoded!r}).decode("utf-8", errors="strict")
policy = '''<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:; frame-src 'none'; object-src 'none'; form-action 'none'; base-uri 'none'">'''
with sync_playwright() as p:
    browser = launch_chromium(p)
    try:
        context = browser.new_context(viewport={{"width": {WIDTH}, "height": {HEIGHT}}},
            device_scale_factor=1, java_script_enabled=False, offline=True,
            service_workers="block", accept_downloads=False)
        context.route("**/*", lambda route: route.abort())
        page = context.new_page()
        unexpected = []
        page.on("framenavigated", lambda frame: unexpected.append(True) if frame.url != "about:blank" else None)
        page.set_content(policy + source, wait_until="domcontentloaded", timeout=8000)
        if unexpected or page.url != "about:blank" or len(page.frames) != 1:
            raise RuntimeError("Unexpected preview navigation")
        image = page.screenshot(type="png", timeout=8000, animations="disabled", full_page=False)
        if unexpected or page.url != "about:blank" or len(page.frames) != 1:
            raise RuntimeError("Unexpected preview navigation")
        if len(image) > {MAX_PNG}: raise RuntimeError("Preview image too large")
        print(base64.b64encode(image).decode("ascii"))
    finally:
        browser.close()
"""


def verified_preview(receipt):
    """Validate exact successful runner output and bounded PNG structure."""
    if not isinstance(receipt, dict) or receipt.get("ok") is not True or receipt.get("exit_code") != 0:
        raise ValueError("Preview unsuccessful")
    if receipt.get("timed_out") or receipt.get("stdout_truncated") or receipt.get("output_limit_exceeded"):
        raise ValueError("Preview incomplete")
    raw = receipt.get("stdout")
    if not isinstance(raw, str) or not 1 <= len(raw) <= 4 * ((MAX_PNG + 2) // 3) + 1:
        raise ValueError("Preview outside output bound")
    data = base64.b64decode(raw.strip(), validate=True)
    if not 0 < len(data) <= MAX_PNG or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Expected bounded PNG")
    offset, header, image, end = 8, False, False, False
    while offset + 12 <= len(data):
        size, kind = struct.unpack_from(">I4s", data, offset)
        tail = offset + 8 + size
        if tail + 4 > len(data):
            raise ValueError("Truncated PNG")
        chunk = data[offset+8:tail]
        if zlib.crc32(kind + chunk) != struct.unpack_from(">I", data, tail)[0]:
            raise ValueError("PNG integrity mismatch")
        if not header:
            if kind != b"IHDR" or size != 13 or struct.unpack_from(">II", chunk) != (WIDTH, HEIGHT):
                raise ValueError("Unexpected viewport")
            header = True
        elif kind == b"IHDR":
            raise ValueError("Duplicate header")
        elif kind == b"IDAT":
            image = True
        elif kind == b"IEND":
            end = size == 0 and image and tail + 4 == len(data)
            break
        offset = tail + 4
    if not end:
        raise ValueError("PNG completion unconfirmed")
    return data, hashlib.sha256(data).hexdigest()
