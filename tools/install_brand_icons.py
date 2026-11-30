"""Put the owner's icon pack (assets/brand/) where each part of VisionGuard looks for it.

The pack is the source of truth. It was drawn by the owner (Nov 2026): the green tile with the
mist "drop" mark (the app), the sliders variant (the console), the arrow badge (the installer),
and a dark version of each. This script copies and resizes from it, so a new pack dropped into
`assets/brand/` is one command away from being everywhere:

    python tools/install_brand_icons.py

What it writes (nothing is drawn here, nothing is edited by hand):

    website/assets/        logo.svg, favicon.svg, favicon-dark.svg, favicon.ico, apple-touch-icon.png
    website/               favicon.ico, apple-touch-icon.png (the default lookup)
    web/public/            the PC console: console icon for install + favicon, brand mark for the UI
    mobile/public/         the phone app: app icon for install + favicon, brand mark, notification badge
    assets/                Windows shortcut icons (.ico) and the Jetson desktop pictures (.png)

Choices made here (change them in the tables below, then run it again):
  - The console (PC) uses the sliders icon; the phone app uses the classic mark.
  - "VisionGuard Jetson" and "VisionGuard Jetson Mobile" use the DARK variants, so they differ at
    a glance from the ones that run the engine on this PC.
  - On the Jetson, "VisionGuard" (the app) uses the classic mark and "VisionGuard Control" uses
    the sliders icon; the Ubuntu user picture is the classic mark on a full-bleed green square.

The pack's SVGs carry about 8 KB of content-credentials metadata each; the copies served on the
web have it stripped (the shapes are untouched). The originals stay in assets/brand/.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
PACK = ROOT / "assets" / "brand"
APP, CONSOLE = PACK / "1-app", PACK / "2-console"

GREEN = (0x2F, 0x75, 0x60, 255)     # the pack's tile colour


def svg_clean(src: Path, dst: Path) -> None:
    text = src.read_text(encoding="utf-8")
    text = re.sub(r"<metadata>.*?</metadata>", "", text, flags=re.S)
    text = text.replace(' xmlns:c2pa="http://c2pa.org/manifest"', "")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(text, encoding="utf-8", newline="\n")


def copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)


def resized(src: Path, dst: Path, size: int) -> None:
    im = Image.open(src).convert("RGBA")
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.resize((size, size), Image.LANCZOS).save(dst, optimize=True)


def full_bleed(src: Path, dst: Path, size: int) -> None:
    """The rounded tile on a green square: for maskable / apple-touch icons, which the system
    crops itself (the mark sits well inside the safe zone)."""
    tile = Image.open(src).convert("RGBA").resize((size, size), Image.LANCZOS)
    base = Image.new("RGBA", (size, size), GREEN)
    base.alpha_composite(tile)
    dst.parent.mkdir(parents=True, exist_ok=True)
    base.convert("RGB").save(dst, optimize=True)


def main() -> None:
    if not PACK.is_dir():
        raise SystemExit(f"The icon pack is not at {PACK}")

    # ---- the website
    site = ROOT / "website" / "assets"
    svg_clean(APP / "visionguard.svg", site / "logo.svg")
    svg_clean(APP / "web" / "favicon.svg", site / "favicon.svg")
    svg_clean(APP / "dark" / "web" / "favicon-dark.svg", site / "favicon-dark.svg")
    copy(APP / "web" / "favicon.ico", site / "favicon.ico")
    copy(APP / "web" / "apple-touch-icon.png", site / "apple-touch-icon.png")
    # the pages that keep their own <head> (privacy, security, terms) rely on the default lookup
    copy(APP / "web" / "favicon.ico", ROOT / "website" / "favicon.ico")
    copy(APP / "web" / "apple-touch-icon.png", ROOT / "website" / "apple-touch-icon.png")

    # ---- the PC console (web/public): the sliders icon installs; the brand mark is for the page
    web = ROOT / "web" / "public"
    resized(CONSOLE / "png" / "visionguard-console-256.png", web / "icon-192.png", 192)
    resized(CONSOLE / "png" / "visionguard-console-512.png", web / "icon-512.png", 512)
    full_bleed(CONSOLE / "png" / "visionguard-console-1024.png", web / "icon-maskable-512.png", 512)
    full_bleed(CONSOLE / "png" / "visionguard-console-1024.png", web / "apple-touch-icon.png", 180)
    copy(CONSOLE / "visionguard-console.ico", web / "favicon.ico")
    svg_clean(APP / "visionguard.svg", web / "logo.svg")

    # ---- the phone app (mobile/public): the classic mark
    mob = ROOT / "mobile" / "public"
    resized(APP / "png" / "visionguard-256.png", mob / "icon-192.png", 192)
    resized(APP / "png" / "visionguard-512.png", mob / "icon-512.png", 512)
    full_bleed(APP / "ios" / "AppIcon-1024.png", mob / "icon-maskable-512.png", 512)
    copy(APP / "web" / "apple-touch-icon.png", mob / "apple-touch-icon.png")
    copy(APP / "web" / "favicon.ico", mob / "favicon.ico")
    svg_clean(APP / "web" / "favicon.svg", mob / "favicon.svg")
    svg_clean(APP / "dark" / "web" / "favicon-dark.svg", mob / "favicon-dark.svg")
    svg_clean(APP / "visionguard.svg", mob / "logo.svg")
    # the small single-colour badge phones draw in the status bar
    copy(APP / "notification" / "android" / "drawable-xxxhdpi" / "ic_stat_visionguard.png",
         mob / "badge-96.png")

    # ---- Windows shortcuts and the Jetson's desktop pictures
    out = ROOT / "assets"
    copy(CONSOLE / "visionguard-console.ico", out / "visionguard.ico")                       # PC: engine + console here
    copy(APP / "windows" / "visionguard.ico", out / "visionguard-mobile.ico")                # PC: phone app, engine here
    copy(CONSOLE / "dark" / "visionguard-console-dark.ico", out / "visionguard-jetson.ico")  # console of the Jetson
    copy(APP / "dark" / "windows" / "visionguard-dark.ico", out / "visionguard-jetson-mobile.ico")
    resized(APP / "png" / "visionguard-256.png", out / "visionguard.png", 256)                # Jetson: VisionGuard (the app)
    resized(CONSOLE / "png" / "visionguard-console-256.png", out / "visionguard-control.png", 256)  # Jetson: VisionGuard Control
    # the Ubuntu user picture: Ubuntu crops it to a circle, so a full-bleed green square
    full_bleed(APP / "ios" / "AppIcon-1024.png", out / "visionguard-avatar.png", 512)

    print("Brand icons installed from", PACK)


if __name__ == "__main__":
    main()
