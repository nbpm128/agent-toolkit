"""Sound effects and music: generation through a provider, and local checks on any sound file.

    uv run --project <skill> <skill>/scripts/sound.py providers
    uv run --project <skill> <skill>/scripts/sound.py sfx   --provider elevenlabs --prompt "soft whoosh" --seconds 1.0 -o <edit>/sounds/whoosh.mp3 [--confirm-cost]
    uv run --project <skill> <skill>/scripts/sound.py music --provider elevenlabs --prompt "warm lo-fi bed, 90 bpm, no vocals" --seconds 30 -o <edit>/sounds/bed.mp3 [--confirm-cost]
    uv run --project <skill> <skill>/scripts/sound.py audit <file>...        # near-silent duds, levels
    uv run --project <skill> <skill>/scripts/sound.py normalize <in> -o <out> [--peak -3]
    uv run --project <skill> <skill>/scripts/sound.py attack <file>          # seconds before the transient

Generation spends the provider's credits. Without --confirm-cost the command prints what it would
call and what it costs, and exits 3 without calling. A provider is a class with `sfx`, `music` and
`cost`; a new one (an open-source model, a local server) is added to PROVIDERS without touching the rest.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import SKILL_DIR, MontageError, run  # noqa: E402

DUD_MEAN_DB, DUD_MAX_DB = -45.0, -25.0


def setting(name: str) -> str:
    if os.environ.get(name):
        return os.environ[name]
    env = SKILL_DIR / ".env"
    if env.exists():
        for ln in env.read_text(encoding="utf-8").splitlines():
            if ln.strip().startswith(f"{name}="):
                return ln.split("=", 1)[1].strip()
    return ""


class ElevenLabs:
    """ElevenLabs sound-generation and music endpoints (paid, cloud)."""

    name = "elevenlabs"
    key_env = "ELEVENLABS_API_KEY"
    SFX = "https://api.elevenlabs.io/v1/sound-generation"
    MUSIC = "https://api.elevenlabs.io/v1/music"

    def cost(self, kind: str, seconds: float) -> str:
        return (f"ElevenLabs {kind}, {seconds:g} s: spends account credits (sound effects are billed per "
                f"generation, music per length); check the plan's pricing page for the current rate")

    def _post(self, url: str, body: dict, out: Path) -> None:
        import requests

        key = setting(self.key_env)
        if not key:
            raise MontageError(f"{self.key_env} is not set (environment or <skill>/.env)")
        r = requests.post(url, json=body, headers={"xi-api-key": key, "Content-Type": "application/json"}, timeout=300)
        if r.status_code != 200:
            raise MontageError(f"ElevenLabs {r.status_code}: {r.text[:400]}")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(r.content)

    def sfx(self, prompt: str, seconds: float, out: Path) -> None:
        # the API refuses durations under 0.5 s
        self._post(self.SFX, {"text": prompt, "duration_seconds": max(0.5, seconds), "prompt_influence": 0.6}, out)

    def music(self, prompt: str, seconds: float, out: Path) -> None:
        # artist names in the prompt are refused: describe the style instead
        self._post(self.MUSIC, {"prompt": prompt, "music_length_ms": int(round(seconds * 1000))}, out)


PROVIDERS = {p.name: p for p in (ElevenLabs(),)}


def volume(path: Path) -> tuple[float, float]:
    p = run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af", "volumedetect", "-f", "null", "-"])
    mean = re.findall(r"mean_volume: (-?[0-9.]+) dB", p.stderr)
    mx = re.findall(r"max_volume: (-?[0-9.]+) dB", p.stderr)
    if not mean or not mx:
        raise MontageError(f"could not measure {path}")
    return float(mean[-1]), float(mx[-1])


def cmd_generate(a, kind: str) -> int:
    prov = PROVIDERS.get(a.provider)
    if not prov:
        raise MontageError(f"unknown provider {a.provider}; known: {', '.join(PROVIDERS)}")
    print(f"cost: {prov.cost(kind, a.seconds)}")
    if not a.confirm_cost:
        print("not called: ask the user for a go-ahead on this cost, then repeat with --confirm-cost")
        return 3
    getattr(prov, kind)(a.prompt, a.seconds, a.output)
    mean, mx = volume(a.output)
    dud = mean < DUD_MEAN_DB or mx < DUD_MAX_DB
    print(f"{a.output}: mean {mean:.1f} dB, max {mx:.1f} dB" + ("  DUD (near-silent): regenerate with a punchier prompt" if dud else ""))
    return 1 if dud else 0


def cmd_audit(a) -> int:
    bad = 0
    for f in a.files:
        mean, mx = volume(Path(f))
        dud = mean < DUD_MEAN_DB or mx < DUD_MAX_DB
        bad += dud
        print(f"{'DUD ' if dud else 'ok  '} mean {mean:6.1f} dB  max {mx:6.1f} dB  {f}")
    return 1 if bad else 0


def cmd_normalize(a) -> int:
    _mean, mx = volume(a.input)
    gain = a.peak - mx
    p = run(["ffmpeg", "-v", "error", "-y", "-i", a.input, "-af", f"volume={gain:.2f}dB", a.output])
    if p.returncode != 0:
        raise MontageError(p.stderr[-400:])
    print(f"{a.output}: peak {mx:.1f} -> {a.peak:.1f} dB ({gain:+.1f} dB)")
    return 0


def cmd_attack(a) -> int:
    """Seconds from the file start to the first sample within 30 dB of its peak: start the file this
    much before the frame it must hit."""
    import subprocess

    import numpy as np

    p = subprocess.run(["ffmpeg", "-v", "error", "-i", str(a.file), "-ac", "1", "-ar", "48000", "-f", "f32le", "-"],
                       capture_output=True)
    x = np.abs(np.frombuffer(p.stdout, dtype=np.float32))
    if x.size == 0 or p.returncode != 0:
        raise MontageError(f"could not decode {a.file}")
    thr = x.max() * 10 ** (-30 / 20)
    t = float(np.argmax(x >= thr)) / 48000
    print(f"{a.file}: attack {t:.3f} s (use it as the sound's `attack` in the EDL)")
    return 0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("providers")
    for kind in ("sfx", "music"):
        g = sub.add_parser(kind)
        g.add_argument("--provider", default="elevenlabs")
        g.add_argument("--prompt", required=True)
        g.add_argument("--seconds", type=float, required=True)
        g.add_argument("-o", "--output", type=Path, required=True)
        g.add_argument("--confirm-cost", action="store_true")
    au = sub.add_parser("audit")
    au.add_argument("files", nargs="+")
    no = sub.add_parser("normalize")
    no.add_argument("input", type=Path)
    no.add_argument("-o", "--output", type=Path, required=True)
    no.add_argument("--peak", type=float, default=-3.0)
    at = sub.add_parser("attack")
    at.add_argument("file", type=Path)
    a = ap.parse_args()
    if a.cmd == "providers":
        for n, p in PROVIDERS.items():
            print(f"{n}: key {p.key_env} {'set' if setting(p.key_env) else 'NOT set'}; {p.__doc__}")
        sys.exit(0)
    sys.exit({"sfx": lambda: cmd_generate(a, "sfx"), "music": lambda: cmd_generate(a, "music"),
              "audit": lambda: cmd_audit(a), "normalize": lambda: cmd_normalize(a),
              "attack": lambda: cmd_attack(a)}[a.cmd]())


if __name__ == "__main__":
    main()
