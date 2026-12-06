"""HyperFrames engine: a slot (or the whole picture) authored as an HTML/CSS/GSAP page.

    uv run --project <skill> <skill>/scripts/engines/hyperframes.py new <edit>/animations/<id> --duration 4 \
        [--size 1080x1920] [--fps 30] [--font fonts/x.ttf]
    uv run --project <skill> <skill>/scripts/engines/hyperframes.py new <edit>/animations/_composition \
        --composition                               # after `render.py --base-only`
    uv run --project <skill> <skill>/scripts/engines/hyperframes.py render <slot_dir>

`new` copies the template with the runtime rules already in place (transparent page, an inner wrapper
to animate, CSS initial states, a font load assertion) and a local GSAP, so rendering needs no network.
`render` runs `hyperframes check` first and stops on errors; an overlay renders to render.webm (VP9 with
alpha), a composition to render.mp4 (SDR forced: HDR sources make HyperFrames drop DOM layers).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import ASSETS, SCRIPTS, MontageError, duration, need_tool  # noqa: E402

ENGINE = json.loads((SCRIPTS / "engines.json").read_text(encoding="utf-8"))["engines"]["hyperframes"]
VERSION = ENGINE["version"]
GSAP_VERSION = "3.15.0"
GSAP_URL = f"https://cdn.jsdelivr.net/npm/gsap@{GSAP_VERSION}/dist/gsap.min.js"


def npx() -> list[str]:
    need_tool("node")
    exe = shutil.which("npx") or shutil.which("npx.cmd")
    if not exe:
        raise MontageError("npx not found (Node.js >= 22 ships it)")
    return [exe, "--yes", f"hyperframes@{VERSION}"]


def vendor_gsap(slot: Path) -> None:
    """GSAP is fetched once per edit folder into animations/_vendor and copied into each slot."""
    vendor = slot.parent / "_vendor" / f"gsap-{GSAP_VERSION}.min.js"
    if not vendor.exists():
        vendor.parent.mkdir(parents=True, exist_ok=True)
        print(f"fetching GSAP {GSAP_VERSION} once -> {vendor}")
        with urllib.request.urlopen(GSAP_URL, timeout=60) as r:  # noqa: S310 (fixed https URL)
            vendor.write_bytes(r.read())
    shutil.copy(vendor, slot / "gsap.min.js")


def cmd_new(a) -> int:
    slot = a.slot.resolve()
    if (slot / "index.html").exists():
        raise MontageError(f"{slot}/index.html exists; edit it instead of scaffolding over it")
    slot.mkdir(parents=True, exist_ok=True)
    w, h = map(int, a.size.split("x"))
    font_name = ""
    if a.font:
        f = Path(a.font)
        if not f.is_absolute():
            f = (slot.parent.parent / f) if not f.exists() else f.resolve()
        if not f.exists():
            raise MontageError(f"font not found: {a.font}")
        shutil.copy(f, slot / f.name)
        font_name = f.name
    if a.composition:
        base = slot / "base.mp4"
        if not base.exists():
            raise MontageError(f"{base} missing: run render.py <edit> --base-only first")
        a.duration = a.duration or round(duration(base), 3)  # the page lasts exactly as long as the cut
    if not a.duration:
        raise MontageError("--duration is required for an overlay slot (the slot's window length)")
    tpl = (ASSETS / "hyperframes" / ("composition.html" if a.composition else "overlay.html")).read_text(encoding="utf-8")
    html = (tpl.replace("{{W}}", str(w)).replace("{{H}}", str(h)).replace("{{FPS}}", str(a.fps))
            .replace("{{DURATION}}", f"{a.duration:g}").replace("{{FONT_FILE}}", font_name or "missing-font.ttf"))
    (slot / "index.html").write_text(html, encoding="utf-8")
    for name in ("hyperframes.json", "package.json", "meta.json"):
        shutil.copy(ASSETS / "hyperframes" / name, slot / name)
    vendor_gsap(slot)
    kind = "composition" if a.composition else "overlay"
    print(f"{kind} slot ready: {slot / 'index.html'} ({w}x{h}, {a.duration:g} s, {a.fps} fps"
          + (f", font {font_name}" if font_name else ", NO FONT: pass --font or the text falls back silently") + ")")
    return 0


def cmd_render(a) -> int:
    slot = a.slot.resolve()
    html = (slot / "index.html").read_text(encoding="utf-8")
    composition = 'id="base"' in html
    base = npx()
    t0 = time.time()
    chk = subprocess.run(base + ["check"], cwd=slot, capture_output=True, text=True, encoding="utf-8", errors="replace")
    tail = "\n".join(ln for ln in (chk.stdout + chk.stderr).splitlines() if re.search(r"error|warn|✗|⚠|passed|failed", ln, re.I))
    print(tail[-3000:])
    if chk.returncode != 0 or re.search(r"\b[1-9]\d* error\(s\)", chk.stdout):
        print("hyperframes check reports errors: fix index.html before rendering")
        return 2
    out = a.output or slot / ("render.mp4" if composition else "render.webm")
    cmd = base + ["render", ".", "-o", str(out), "--quiet"]
    cmd += ["--format", "mp4", "--sdr"] if composition else ["--format", "webm"]
    r = subprocess.run(cmd, cwd=slot, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not out.exists():
        print((r.stdout + r.stderr)[-2000:])
        return 2
    print(f"{out} in {time.time() - t0:.1f} s (check + render). A passing check does not prove the motion: "
          f"QC looks at frames of the final render.")
    return 0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new")
    n.add_argument("slot", type=Path)
    n.add_argument("--duration", type=float, help="seconds; a composition defaults to its base length")
    n.add_argument("--size", default="1080x1920")
    n.add_argument("--fps", default="30")
    n.add_argument("--font", help="font file, relative to the edit folder or absolute")
    n.add_argument("--composition", action="store_true")
    n.set_defaults(func=cmd_new)
    r = sub.add_parser("render")
    r.add_argument("slot", type=Path)
    r.add_argument("-o", "--output", type=Path)
    r.set_defaults(func=cmd_render)
    a = ap.parse_args()
    sys.exit(a.func(a))


if __name__ == "__main__":
    main()
