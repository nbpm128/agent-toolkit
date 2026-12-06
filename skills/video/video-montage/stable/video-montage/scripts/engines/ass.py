"""ASS engine: text titles and captions burned by libass in the final ffmpeg pass.

    uv run --project <skill> <skill>/scripts/engines/ass.py preview <spec.json> --at 0 -o title.ass

render.py calls `title_ass()` for every `ass` slot and `captions_ass()` for the captions, with the
slot's output window; the agent writes only the spec. Spec (times relative to the slot start):

{
  "font_file": "fonts/ariblk.ttf",          # relative to edit/ or absolute; the family is read from the file
  "elements": [
    {"text": "FIRST EPISODES", "size": 88, "x": 540, "y": 360, "color": "#FFFFFF", "outline": 3,
     "enter": {"effect": "letters-rise", "at": 0.0, "dur": 0.30, "stagger": 0.035, "rise": 40}},
    {"text": "FREE", "size": 190, "x": 540, "y": 520, "color": "#FFC83D", "outline": 3,
     "enter": {"effect": "pop", "at": 1.0, "dur": 0.30, "overshoot": 1.15},
     "glow": {"color": "#FF8A00", "radius": 18, "blur": 22, "breathe": true}}
  ],
  "exit": {"effect": "rise-fade", "at": 3.55, "dur": 0.40, "rise": 90}
}

Effects: enter = letters-rise | typewriter | pop | fade; exit = rise-fade | fade | none.
`size` is the em size in pixels (as in CSS); libass sizes fonts by win ascent+descent, converted here.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import MontageError  # noqa: E402

ENTER = ("letters-rise", "typewriter", "pop", "fade")
EXIT = ("rise-fade", "fade", "none")


class Font:
    def __init__(self, path: Path):
        from fontTools.ttLib import TTFont
        from PIL import ImageFont

        if not path.exists():
            raise MontageError(f"font file not found: {path}")
        self.path = path
        tt = TTFont(str(path), fontNumber=0)
        self.upem = tt["head"].unitsPerEm
        self.win = tt["OS/2"].usWinAscent + tt["OS/2"].usWinDescent
        names = tt["name"]
        self.family = (names.getDebugName(1) or path.stem).strip()
        self._pil = ImageFont

    def fs(self, em: float) -> int:
        """libass font size for a CSS-like em size."""
        return round(em * self.win / self.upem)

    def advance(self, text: str, em: float) -> float:
        return self._pil.truetype(str(self.path), round(em)).getlength(text)


def col(hex_rgb: str, alpha: int = 0) -> str:
    r, g, b = hex_rgb[1:3], hex_rgb[3:5], hex_rgb[5:7]
    return f"&H{alpha:02X}{b}{g}{r}&".upper()


def ts(t: float) -> str:
    t = max(0.0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def ms(t: float) -> int:
    return int(round(t * 1000))


def header(w: int, h: int) -> str:
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,48,&H00FFFFFF&,&H00FFFFFF&,&H00000000&,&HFF000000&,0,0,0,0,100,100,0,0,1,3,0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def ev(layer: int, a: float, b: float, text: str) -> str:
    return f"Dialogue: {layer},{ts(a)},{ts(b)},Default,,0,0,0,,{text}"


def _base_tags(font: Font, el: dict) -> str:
    outline = el.get("outline", 0)
    return (f"\\fn{font.family}\\fs{font.fs(el['size'])}\\1c{col(el.get('color', '#FFFFFF'))}"
            f"\\3c{col(el.get('outline_color', '#000000'), 0x60)}\\bord{outline}\\shad0")


def title_events(spec: dict, edit: Path, start: float, end: float) -> tuple[list[str], Font]:
    fp = Path(spec["font_file"])
    font = Font(fp if fp.is_absolute() else edit / fp)
    ex = spec.get("exit", {"effect": "none"})
    if ex["effect"] not in EXIT:
        raise MontageError(f"exit effect {ex['effect']} unknown; use {', '.join(EXIT)}")
    ex_at = start + ex.get("at", end - start) if ex["effect"] != "none" else end
    ex_dur = ex.get("dur", 0.4)
    ex_end = min(end, ex_at + ex_dur) if ex["effect"] != "none" else end
    out: list[str] = []

    def exit_part(x: float, y: float, tags: str, text: str, layer: int, glow: str = "") -> None:
        if ex["effect"] == "none":
            return
        d = ms(ex_dur)
        rise = ex.get("rise", 90) if ex["effect"] == "rise-fade" else 0
        alpha_tag = "\\3a" if glow else "\\alpha"
        out.append(ev(layer, ex_at, ex_end, f"{{\\an5\\move({x:.1f},{y:.1f},{x:.1f},{y - rise:.1f},0,{d}){tags}{glow}"
                                             f"\\t(0,{d},2,{alpha_tag}&HFF&)}}{text}"))

    for el in spec["elements"]:
        en = el.get("enter", {"effect": "fade", "at": 0.0, "dur": 0.2})
        if en["effect"] not in ENTER:
            raise MontageError(f"enter effect {en['effect']} unknown; use {', '.join(ENTER)}")
        x, y = float(el.get("x", 0)), float(el["y"])
        tags = _base_tags(font, el)
        t0 = start + en.get("at", 0.0)
        d = ms(en.get("dur", 0.3))
        if en["effect"] in ("letters-rise", "typewriter"):
            text = el["text"]
            total = font.advance(text, el["size"])
            x0 = x - total / 2
            prefix = ""
            for i, ch in enumerate(text):
                cx = x0 + font.advance(prefix, el["size"]) + font.advance(ch, el["size"]) / 2
                prefix += ch
                if ch == " ":
                    continue
                ti = t0 + i * en.get("stagger", 0.035)
                if en["effect"] == "letters-rise":
                    rise = en.get("rise", 40)
                    body = (f"\\an5\\move({cx:.1f},{y + rise:.1f},{cx:.1f},{y:.1f},0,{d}){tags}\\alpha&HFF&"
                            f"\\fscx60\\fscy60\\t(0,{d},0.5,\\alpha&H00&\\fscx100\\fscy100)")
                else:
                    body = f"\\an5\\pos({cx:.1f},{y:.1f}){tags}"
                out.append(ev(2, ti, ex_at, f"{{{body}}}{ch}"))
                exit_part(cx, y, tags, ch, 2)
            continue
        if en["effect"] == "pop":
            over = int(round(en.get("overshoot", 1.15) * 100))
            settle = ms(en.get("dur", 0.3) + 0.12)
            anim = f"\\fscx0\\fscy0\\t(0,{d},0.6,\\fscx{over}\\fscy{over})\\t({d},{settle},\\fscx100\\fscy100)"
        else:  # fade
            anim = f"\\alpha&HFF&\\t(0,{d},\\alpha&H00&)"
        pos = f"\\an5\\pos({x:.1f},{y:.1f})"
        g = el.get("glow")
        if g:
            glow = f"\\1a&HFF&\\3c{col(g['color'])}\\bord{g.get('radius', 18)}\\blur{g.get('blur', 22)}\\3a&H20&"
            breathe = ""
            if g.get("breathe"):
                k, t = 0, en.get("dur", 0.3) + 0.1
                while t + 0.45 < ex_at - t0:
                    breathe += f"\\t({ms(t)},{ms(t + 0.45)},\\3a&H{'60' if k % 2 == 0 else '20'}&)"
                    t += 0.45
                    k += 1
            out.append(ev(0, t0, ex_at, f"{{{pos}{tags}{anim}{glow}{breathe}}}{el['text']}"))
            exit_part(x, y, tags, el["text"], 0, glow)
        out.append(ev(1, t0, ex_at, f"{{{pos}{tags}{anim}}}{el['text']}"))
        exit_part(x, y, tags, el["text"], 1)
    return out, font


def title_ass(spec_path: Path, edit: Path, start: float, end: float, w: int, h: int, out: Path) -> Path:
    """Write the ASS file of one title slot placed at [start, end] on the output timeline; returns
    the fonts folder libass needs."""
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    events, font = title_events(spec, edit, start, end)
    out.write_text(header(w, h) + "\n".join(events) + "\n", encoding="utf-8")
    return font.path.parent


def caption_chunks(words: list[dict], max_words: int) -> list[list[dict]]:
    cur, res = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        gap = (nxt["start"] - w["end"]) if nxt else 0.0
        if len(cur) >= max_words or w["text"][-1:] in ",.!?;:" or gap >= 0.3 or nxt is None:
            res.append(cur)
            cur = []
    return res


def captions_ass(words: list[dict], cfg: dict, edit: Path, w: int, h: int, total: float, out: Path) -> Path | None:
    """Captions from output-timeline words. Returns the fonts folder (None = system fonts)."""
    style = cfg.get("style", "karaoke")
    fdir = None
    family = cfg.get("font_family", "Arial")
    em = cfg.get("size", 64)
    fs = em
    if cfg.get("font_file"):
        fp = Path(cfg["font_file"])
        font = Font(fp if fp.is_absolute() else edit / fp)
        family, fs, fdir = font.family, font.fs(em), font.path.parent
    color, accent = cfg.get("color", "#FFFFFF"), cfg.get("accent", "#FFC83D")
    upper = cfg.get("uppercase", True)
    y = cfg.get("y", round(h * 0.77))
    base = f"\\an2\\pos({w / 2:.0f},{y})\\fn{family}\\fs{fs}\\bord{cfg.get('outline', 6)}\\shad0\\1c{col(color)}\\3c{col('#000000')}"
    lines = []
    chunks = caption_chunks(words, cfg.get("max_words", 3))
    for ci, ch in enumerate(chunks):
        end = min(ch[-1]["end"] + 0.25, chunks[ci + 1][0]["start"] if ci + 1 < len(chunks) else total)
        txt = [(x["text"].upper() if upper else x["text"]) for x in ch]
        if style == "chunks":
            lines.append(ev(3, ch[0]["start"], end, f"{{{base}}}{' '.join(txt)}"))
            continue
        for wi, x in enumerate(ch):
            a = x["start"]
            b = ch[wi + 1]["start"] if wi + 1 < len(ch) else end
            body = " ".join(f"{{\\1c{col(accent)}}}{t}{{\\1c{col(color)}}}" if j == wi else t for j, t in enumerate(txt))
            lines.append(ev(3, a, b, f"{{{base}}}{body}"))
    out.write_text(header(w, h) + "\n".join(lines) + "\n", encoding="utf-8")
    return fdir


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser(description="Write one ASS title slot from its spec (for a quick look)")
    ap.add_argument("cmd", choices=["preview"])
    ap.add_argument("spec", type=Path)
    ap.add_argument("--edit", type=Path, default=Path("."), help="edit folder the spec's paths are relative to")
    ap.add_argument("--at", type=float, default=0.0)
    ap.add_argument("--duration", type=float, default=5.0)
    ap.add_argument("--size", default="1080x1920")
    ap.add_argument("-o", "--output", type=Path, required=True)
    a = ap.parse_args()
    w, h = map(int, a.size.split("x"))
    fdir = title_ass(a.spec, a.edit.resolve(), a.at, a.at + a.duration, w, h, a.output)
    print(f"{a.output} (fonts: {fdir})")


if __name__ == "__main__":
    main()
