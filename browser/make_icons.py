#!/usr/bin/env python3
"""Render the AEGIS mark (extension/icons/aegis.svg) into every icon the extension, dashboard and browser branding use.
Needs GdkPixbuf with the librsvg loader (python3-gi) and Pillow.  Usage: python3 browser/make_icons.py"""
import io, shutil, sys
from pathlib import Path
import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf
from PIL import Image

REPO = Path(__file__).resolve().parent.parent
SVG = REPO / "extension/icons/aegis.svg"
ART = REPO / "browser/branding-art"


def mark(size: int) -> Image.Image:
    ok, buf = GdkPixbuf.Pixbuf.new_from_file_at_size(str(SVG), size, size).save_to_bufferv("png", [], [])
    assert ok
    return Image.open(io.BytesIO(buf)).convert("RGBA")


def tile(size: int, bg: str, scale: float) -> Image.Image:
    """The mark centred on a solid tile (Windows start-menu tiles, about logo background)."""
    im = Image.new("RGBA", (size, size), bg)
    m = mark(round(size * scale))
    im.alpha_composite(m, ((size - m.width) // 2, (size - m.height) // 2))
    return im


for s in (16, 32, 48, 64, 128):
    mark(s).save(REPO / f"extension/icons/aegis-{s}.png")
shutil.copy(SVG, REPO / "dashboard/public/aegis.svg")
for s in (16, 32, 48, 64, 128, 256):
    mark(s).save(ART / f"default{s}.png")
mark(192).save(ART / "content/about-logo.png")
mark(384).save(ART / "content/about-logo@2x.png")
for s in (70, 150):
    tile(s, "#0B2F39", 0.62).save(ART / f"VisualElements_{s}.png")
tile(512, "#0B2F39", 0.5).save(ART / "background.png")
for name, top in (("firefox.ico", 256), ("document.ico", 256), ("firefox64.ico", 64), ("document_pdf.ico", 64),
                  ("newtab.ico", 64), ("newwindow.ico", 64), ("pbmode.ico", 64)):
    sizes = [s for s in (16, 32, 48, 64, 256) if s <= top]
    mark(top).save(ART / name, sizes=[(s, s) for s in sizes])
print("icons written", file=sys.stderr)
