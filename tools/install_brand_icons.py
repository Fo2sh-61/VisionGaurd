"""Put the owner's icon pack (assets/brand/) where each part of VisionGuard looks for it.

The pack is the source of truth. It was drawn by the owner (Nov 2026): the green tile with the
mist "drop" mark (the app), the sliders variant (the console), the arrow badge (the installer),
and a dark version of each. This script copies and resizes from it, so a new pack dropped into
`assets/brand/` is one command away from being everywhere:

    python tools/install_brand_icons.py

What it writes (nothing is drawn here, nothing is edited by hand):

    website/assets/        logo.svg, favicon.svg, favicon-dark.svg, favicon.ico, apple-touch-icon.png
    website/               favicon.ico, apple-touch-icon.png (the default lookup)
    web/public/            the PC console: the classic mark (install icon, favicon, brand mark)
    web/src/devconsole/    the developer console's tab icon: the sliders mark
    mobile/public/         the phone app: app icon for install + favicon, brand mark, notification badge
    assets/                the Jetson desktop pictures (.png), the phone app's Windows shortcut icons (.ico)

Choices made here (change them in the tables below, then run it again):
  - The console (PC) and the phone app use the classic mark. The sliders mark is the developer
    console's only (owner, 17 Dec 2026: the console tab showed the developer icon).
  - Windows shortcuts: "VisionGuard" is the plain mark, "VisionGuard Mobile" the mark on a tall
    phone-shaped tile,
    and the sliders belong to "Control" only.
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

from PIL import Image, ImageDraw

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


def phone_ico(src: Path, dst: Path) -> None:
    """The phone app's Windows icon: the pack's mark on a tall, phone-shaped tile with a speaker
    slot (the shape the September icon had). The mark is cut from the pack's iPhone icon, never
    redrawn; the tile and slot take their colours from that same picture."""
    app = Image.open(src).convert("RGBA")
    tile_colour = app.getpixel((8, 8))
    mark_colour = app.getpixel((app.width // 2, app.height // 2))
    # the mark's box: every pixel that differs from the tile
    diff = Image.eval(app.convert("L"), lambda v, bg=app.convert("L").getpixel((8, 8)): 255 if abs(v - bg) > 8 else 0)
    l, t, r, b = diff.getbbox()
    side = max(r - l, b - t)
    cx, cy = (l + r) // 2, (t + b) // 2
    mark = app.crop((cx - side // 2, cy - side // 2, cx + side // 2, cy + side // 2))

    frames = []
    for size in (16, 24, 32, 48, 64, 128, 256):
        big = size * 8
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        draw = ImageDraw.Draw(im)
        inset = big * 0.06
        square = big - 2 * inset
        body = square * 0.62                         # narrower than tall: a phone
        edge = inset + (square - body) / 2
        draw.rounded_rectangle([edge, inset, edge + body, inset + square], radius=body * 0.32,
                               fill=tile_colour)
        m = round(square * 0.36)
        im.alpha_composite(mark.resize((m, m), Image.LANCZOS), ((big - m) // 2, (big - m) // 2))
        if size >= 32:                               # below that the slot is only a smudge
            sw, sh, st = body * 0.26, square * 0.04, inset + square * 0.09
            draw.rounded_rectangle([big / 2 - sw / 2, st, big / 2 + sw / 2, st + sh], radius=sh / 2,
                                   fill=mark_colour)
        frames.append(im.resize((size, size), Image.LANCZOS))
    dst.parent.mkdir(parents=True, exist_ok=True)
    frames[-1].save(dst, format="ICO", sizes=[f.size for f in frames], append_images=frames[:-1])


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

    # ---- the PC console (web/public): the classic mark, like the phone app. The sliders mark
    # belongs to the developer console only (owner, 17 Dec 2026).
    web = ROOT / "web" / "public"
    resized(APP / "png" / "visionguard-256.png", web / "icon-192.png", 192)
    resized(APP / "png" / "visionguard-512.png", web / "icon-512.png", 512)
    full_bleed(APP / "ios" / "AppIcon-1024.png", web / "icon-maskable-512.png", 512)
    copy(APP / "web" / "apple-touch-icon.png", web / "apple-touch-icon.png")
    copy(APP / "web" / "favicon.ico", web / "favicon.ico")
    svg_clean(APP / "web" / "favicon.svg", web / "favicon.svg")
    svg_clean(APP / "dark" / "web" / "favicon-dark.svg", web / "favicon-dark.svg")
    svg_clean(APP / "visionguard.svg", web / "logo.svg")
    # the developer console's tab (web/dev-console.html links it; Vite bundles it into assets/)
    svg_clean(CONSOLE / "visionguard-console.svg", ROOT / "web" / "src" / "devconsole" / "console-icon.svg")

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

    # ---- the Jetson's desktop pictures
    out = ROOT / "assets"
    # Windows shortcuts (tools/install-shortcut.ps1; run it again after a new pack, it refreshes
    # Windows' icon cache too). VisionGuard and VisionGuard Jetson take the plain mark's .ico
    # straight from the pack. The pack has no phone-shaped icon, so the two Mobile shortcuts get
    # one made here: the pack's mark on a tall tile, light and dark.
    phone_ico(APP / "ios" / "AppIcon-1024.png", out / "visionguard-phone-tile.ico")
    phone_ico(APP / "dark" / "ios" / "AppIcon-Dark-1024.png", out / "visionguard-phone-tile-dark.ico")
    resized(APP / "png" / "visionguard-256.png", out / "visionguard.png", 256)                # Jetson: VisionGuard (the app)
    resized(CONSOLE / "png" / "visionguard-console-256.png", out / "visionguard-control.png", 256)  # Jetson: VisionGuard Control
    # the Ubuntu user picture: Ubuntu crops it to a circle, so a full-bleed green square
    full_bleed(APP / "ios" / "AppIcon-1024.png", out / "visionguard-avatar.png", 512)

    print("Brand icons installed from", PACK)


if __name__ == "__main__":
    main()
