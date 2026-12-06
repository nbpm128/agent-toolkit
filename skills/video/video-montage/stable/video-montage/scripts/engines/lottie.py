"""Lottie engine: render a Lottie JSON to a VP9 WebM with alpha through rlottie (no Node, no browser).

    uv run --project <skill> <skill>/scripts/engines/lottie.py render <anim.json> -o render.webm
    uv run --project <skill> <skill>/scripts/engines/lottie.py text "FREE" --font fonts/x.ttf --size 190 \
        --fill "#FFC83D" [--stroke "#000000" --stroke-width 6] [--per-letter] -o free.json

rlottie limits, found by running it (see references/engines/lottie.md):
  - a native text layer (ty 5) renders nothing: draw text as glyph shapes (`text` command);
  - effects (blur, glow, drop shadow) are ignored: fake a glow with wide faint strokes;
  - a property whose LAST keyframe carries easing handles (o/i) renders empty past it.
`render` refuses text layers, warns about effects, and renders a fixed copy (<name>.rlottie.json)
with easing stripped from last keyframes; the authored file is left as written.
"""
from __future__ import annotations

import argparse
import copy
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import MontageError  # noqa: E402


def _walk_props(node, fixes: list[str], path: str = ""):
    """Strip o/i from the last keyframe of every animated property."""
    if isinstance(node, dict):
        if node.get("a") == 1 and isinstance(node.get("k"), list) and node["k"] and isinstance(node["k"][-1], dict):
            last = node["k"][-1]
            if "o" in last or "i" in last:
                last.pop("o", None)
                last.pop("i", None)
                fixes.append(path or "/")
        for k, v in node.items():
            _walk_props(v, fixes, f"{path}/{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _walk_props(v, fixes, f"{path}/{i}")


def lint(doc: dict) -> tuple[dict, list[str], list[str]]:
    errors, warns = [], []

    def layers(d):
        for lay in d.get("layers", []):
            yield lay
        for asset in d.get("assets", []):
            for lay in asset.get("layers", []) or []:
                yield lay

    for lay in layers(doc):
        if lay.get("ty") == 5:
            errors.append(f"layer '{lay.get('nm', '?')}' is a text layer: rlottie draws nothing for it; "
                          "use `lottie.py text` to get glyph shapes")
        if lay.get("ef"):
            warns.append(f"layer '{lay.get('nm', '?')}' has effects ({len(lay['ef'])}); rlottie ignores them")
    fixed = copy.deepcopy(doc)
    fixes: list[str] = []
    _walk_props(fixed, fixes)
    if fixes:
        warns.append(f"stripped easing from {len(fixes)} last keyframe(s) (rlottie would empty those properties)")
    return fixed, errors, warns


def render(src: Path, out: Path) -> int:
    from rlottie_python import LottieAnimation

    doc = json.loads(src.read_text(encoding="utf-8"))
    fixed, errors, warns = lint(doc)
    for w in warns:
        print(f"warn  {w}")
    if errors:
        for e in errors:
            print(f"ERROR {e}")
        return 2
    fixed_path = src.with_suffix(".rlottie.json")
    fixed_path.write_text(json.dumps(fixed), encoding="utf-8")
    w, h, fr = int(doc["w"]), int(doc["h"]), float(doc["fr"])
    anim = LottieAnimation.from_file(str(fixed_path))
    n = int(doc["op"]) - int(doc.get("ip", 0))
    t0 = time.time()
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{w}x{h}",
                           "-r", f"{fr:g}", "-i", "-", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0",
                           "-crf", "24", "-deadline", "good", "-cpu-used", "4", str(out)], stdin=subprocess.PIPE)
    empty = 0
    for f in range(int(doc.get("ip", 0)), int(doc.get("ip", 0)) + n):
        buf = bytes(anim.lottie_animation_render(frame_num=f, width=w, height=h))
        if not any(buf[3::4 * 97]):
            empty += 1
        ff.stdin.write(buf)
    ff.stdin.close()
    if ff.wait() != 0:
        raise MontageError("ffmpeg failed to encode the Lottie frames")
    print(f"{out}: {n} frames {w}x{h} @ {fr:g} fps in {time.time() - t0:.1f} s"
          + (f"; {empty} frame(s) look empty" if empty else ""))
    if empty == n:
        print("ERROR every frame is empty: check layer in/out points, opacity keyframes and the warnings above")
        return 2
    return 0


# ---------------------------------------------------------------- text as glyph shapes


def _hexrgb(h: str) -> list[float]:
    return [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)] + [1]


def glyph_paths(text: str, font: Path, size: float) -> list[tuple[str, float, list[dict]]]:
    """[(char, centre x, paths)] with the line centred on x=0 and the cap height centred on y=0."""
    from fontTools.pens.basePen import BasePen
    from fontTools.ttLib import TTFont

    tt = TTFont(str(font), fontNumber=0)
    upem, cmap, gs, hmtx = tt["head"].unitsPerEm, tt.getBestCmap(), tt.getGlyphSet(), tt["hmtx"]
    cap = getattr(tt["OS/2"], "sCapHeight", 0) or int(upem * 0.7)
    s = size / upem

    class Pen(BasePen):
        def __init__(self, dx):
            super().__init__(gs)
            self.dx, self.paths, self.cur = dx, [], None

        def pt(self, p):
            return [self.dx + p[0] * s, -p[1] * s + cap * s / 2]

        def _moveTo(self, p):
            self.cur = {"v": [self.pt(p)], "i": [[0, 0]], "o": [[0, 0]]}

        def _lineTo(self, p):
            self.cur["v"].append(self.pt(p))
            self.cur["i"].append([0, 0])
            self.cur["o"].append([0, 0])

        def _curveToOne(self, c1, c2, p):
            v0 = self.cur["v"][-1]
            a, b, e = self.pt(c1), self.pt(c2), self.pt(p)
            self.cur["o"][-1] = [a[0] - v0[0], a[1] - v0[1]]
            self.cur["v"].append(e)
            self.cur["i"].append([b[0] - e[0], b[1] - e[1]])
            self.cur["o"].append([0, 0])

        def _qCurveToOne(self, q, p):
            p0 = self._getCurrentPoint()
            self._curveToOne((p0[0] + 2 / 3 * (q[0] - p0[0]), p0[1] + 2 / 3 * (q[1] - p0[1])),
                             (p[0] + 2 / 3 * (q[0] - p[0]), p[1] + 2 / 3 * (q[1] - p[1])), p)

        def _closePath(self):
            c = self.cur
            if c and len(c["v"]) > 1 and c["v"][0] == c["v"][-1]:
                c["i"][0] = c["i"].pop()
                c["v"].pop()
                c["o"].pop()
            if c:
                self.paths.append({"c": True, **c})
            self.cur = None

        _endPath = _closePath

    missing = [c for c in text if c != " " and ord(c) not in cmap]
    if missing:
        raise MontageError(f"font {font.name} has no glyph for: {''.join(missing)}")
    adv = [hmtx[cmap[ord(c)]][0] * s if ord(c) in cmap else size * 0.3 for c in text]
    x = -sum(adv) / 2
    out = []
    for c, a in zip(text, adv):
        pen = Pen(x)
        if c != " ":
            gs[cmap[ord(c)]].draw(pen)
        out.append((c, x + a / 2, pen.paths))
        x += a
    return out


def shape_group(paths: list[dict], fill: str | None, stroke: str | None, stroke_w: float, name: str) -> dict:
    st = lambda v: {"a": 0, "k": v}  # noqa: E731
    items = [{"ty": "sh", "nm": f"p{i}", "ks": st(p)} for i, p in enumerate(paths)]
    if fill:  # Lottie draws the LAST item first: fill listed before the stroke lands on top of it
        items.append({"ty": "fl", "c": st(_hexrgb(fill)), "o": st(100), "r": 1})
    if stroke:
        items.append({"ty": "st", "c": st(_hexrgb(stroke)), "o": st(100), "w": st(stroke_w), "lc": 2, "lj": 2})
    items.append({"ty": "tr", "p": st([0, 0]), "a": st([0, 0]), "s": st([100, 100]), "r": st(0), "o": st(100)})
    return {"ty": "gr", "nm": name, "it": items}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("render")
    r.add_argument("json", type=Path)
    r.add_argument("-o", "--output", type=Path, required=True)
    t = sub.add_parser("text")
    t.add_argument("text")
    t.add_argument("--font", type=Path, required=True)
    t.add_argument("--size", type=float, required=True)
    t.add_argument("--fill", default="#FFFFFF")
    t.add_argument("--stroke")
    t.add_argument("--stroke-width", type=float, default=0)
    t.add_argument("--per-letter", action="store_true", help="one group per letter with its centre x, for staggering")
    t.add_argument("-o", "--output", type=Path, required=True)
    a = ap.parse_args()
    if a.cmd == "render":
        sys.exit(render(a.json, a.output))
    letters = glyph_paths(a.text, a.font, a.size)
    if a.per_letter:
        out = [{"char": c, "x": round(x, 2),
                "group": shape_group([{**p, "v": [[v[0] - x, v[1]] for v in p["v"]]} for p in paths],
                                     a.fill, a.stroke, a.stroke_width, c)}
               for c, x, paths in letters if c != " "]
    else:
        out = shape_group([p for _c, _x, ps in letters for p in ps], a.fill, a.stroke, a.stroke_width, a.text)
    a.output.write_text(json.dumps(out), encoding="utf-8")
    print(f"{a.output}: {'%d letters' % len(out) if a.per_letter else 'one group'}, centred on (0, 0)")


if __name__ == "__main__":
    main()
