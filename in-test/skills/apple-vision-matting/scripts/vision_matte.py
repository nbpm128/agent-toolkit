# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy<2", "pillow",
#                 "pyobjc-framework-Vision; sys_platform == 'darwin'",
#                 "pyobjc-framework-Quartz; sys_platform == 'darwin'"]
# ///
"""Apple Vision (macOS only): remove or replace the background with the matting models built into macOS.

Nothing to download but PyObjC. Two subjects:
    --subject person   all people, soft matte (VNGeneratePersonSegmentationRequest, macOS 12+)
    --subject object   the salient foreground objects (VNGenerateForegroundInstanceMaskRequest, macOS 14+)

    uv run --script vision_matte.py --doctor
    uv run --script vision_matte.py IN.mp4 --trial [--subject person|object] [--quality accurate] [--bg ...]
    uv run --script vision_matte.py --from <trial record>.json --no-trial

UNTESTED: written on Windows; the first run on a Mac is the first real test.
"""
from __future__ import annotations

import argparse
import platform
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _media as m  # noqa: E402

SKILL = "vision"
MIN_MACOS = {"person": 12, "object": 14}
QUALITY = ("fast", "balanced", "accurate")
PIXEL_FORMAT_ONE_COMPONENT_8 = 0x4C303038  # 'L008', kCVPixelFormatType_OneComponent8
LOCK_READ_ONLY = 1                          # kCVPixelBufferLock_ReadOnly


def macos_major() -> int | None:
    if sys.platform != "darwin":
        return None
    try:
        return int(platform.mac_ver()[0].split(".")[0])
    except ValueError:
        return None


def gate(subject: str) -> None:
    major = macos_major()
    if major is None:
        m.die("Apple Vision runs only on macOS. On Windows or Linux use rvm-matting (people) or sam-matting "
              "(a chosen person or object).", m.EXIT_SETUP)
    if major < MIN_MACOS[subject]:
        m.die(f"--subject {subject} needs macOS {MIN_MACOS[subject]}+, this is macOS {major}"
              + ("; --subject person works here" if subject == "object" and major >= MIN_MACOS["person"] else ""),
              m.EXIT_SETUP)


def doctor() -> None:
    rows = m.doctor_common()
    major = macos_major()
    rows.append(("macOS", str(major) if major else "not macOS: this skill cannot run here"))
    for subject, need in MIN_MACOS.items():
        rows.append((f"--subject {subject}", "available" if major and major >= need else f"needs macOS {need}+"))
    m.print_doctor(rows)


def to_cgimage(frame: np.ndarray):
    import Quartz

    h, w = frame.shape[:2]
    rgbx = np.dstack([frame, np.full((h, w), 255, np.uint8)]).tobytes()
    provider = Quartz.CGDataProviderCreateWithData(None, rgbx, len(rgbx), None)
    return Quartz.CGImageCreate(w, h, 8, 32, w * 4, Quartz.CGColorSpaceCreateDeviceRGB(),
                                Quartz.kCGImageAlphaNoneSkipLast, provider, None, False,
                                Quartz.kCGRenderingIntentDefault), rgbx  # keep bytes alive with the image


def read_pixel_buffer(pb, dtype) -> np.ndarray:
    import Quartz

    Quartz.CVPixelBufferLockBaseAddress(pb, LOCK_READ_ONLY)
    try:
        h, w = Quartz.CVPixelBufferGetHeight(pb), Quartz.CVPixelBufferGetWidth(pb)
        bpr = Quartz.CVPixelBufferGetBytesPerRow(pb)
        raw = Quartz.CVPixelBufferGetBaseAddress(pb).as_buffer(bpr * h)
        item = np.dtype(dtype).itemsize
        arr = np.frombuffer(raw, dtype=dtype).reshape(h, bpr // item)[:, :w].copy()
    finally:
        Quartz.CVPixelBufferUnlockBaseAddress(pb, LOCK_READ_ONLY)
    return arr


def resize(alpha: np.ndarray, w: int, h: int) -> np.ndarray:
    from PIL import Image

    if alpha.shape == (h, w):
        return alpha
    return np.asarray(Image.fromarray(alpha).resize((w, h), Image.BILINEAR))


class PersonMatte:
    """Soft matte of all people. One request and one sequence handler for the whole video (Apple's video path)."""

    def __init__(self, quality: str):
        import Vision

        self.req = Vision.VNGeneratePersonSegmentationRequest.alloc().init()
        self.req.setQualityLevel_({
            "fast": Vision.VNGeneratePersonSegmentationRequestQualityLevelFast,
            "balanced": Vision.VNGeneratePersonSegmentationRequestQualityLevelBalanced,
            "accurate": Vision.VNGeneratePersonSegmentationRequestQualityLevelAccurate}[quality])
        self.req.setOutputPixelFormat_(PIXEL_FORMAT_ONE_COMPONENT_8)
        self.seq = Vision.VNSequenceRequestHandler.alloc().init()

    def __call__(self, frame: np.ndarray) -> np.ndarray:
        cg, _keep = to_cgimage(frame)
        ok, err = self.seq.performRequests_onCGImage_error_([self.req], cg, None)
        if not ok or not self.req.results():
            m.die(f"Vision person segmentation failed: {err}")
        a = read_pixel_buffer(self.req.results()[0].pixelBuffer(), np.uint8)
        return resize(a, frame.shape[1], frame.shape[0])


class ObjectMatte:
    """Masks of all salient foreground instances, scaled to the frame (macOS 14+)."""

    def __call__(self, frame: np.ndarray) -> np.ndarray:
        import Vision

        cg, _keep = to_cgimage(frame)
        req = Vision.VNGenerateForegroundInstanceMaskRequest.alloc().init()
        handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg, {})
        ok, err = handler.performRequests_error_([req], None)
        if not ok:
            m.die(f"Vision foreground mask failed: {err}")
        if not req.results():
            return np.zeros(frame.shape[:2], np.uint8)  # nothing salient in this frame; the record counts it
        obs = req.results()[0]
        pb, err = obs.generateScaledMaskForImageForInstances_fromRequestHandler_error_(obs.allInstances(), handler, None)
        if pb is None:
            m.die(f"Vision could not scale the mask: {err}")
        a = read_pixel_buffer(pb, np.float32)
        return resize((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8), frame.shape[1], frame.shape[0])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    m.add_common_args(ap)
    ap.add_argument("--subject", choices=tuple(MIN_MACOS), default="person")
    ap.add_argument("--quality", choices=QUALITY, default="accurate", help="person mode only")
    ap.add_argument("--doctor", action="store_true", help="show the macOS version and what is available, then exit")
    a = m.parse(ap)
    if a.doctor:
        return doctor()
    gate(a.subject)
    matte = PersonMatte(a.quality) if a.subject == "person" else ObjectMatte()
    job = m.Job(SKILL, f"{a.subject}-" + m.bg_variant(a), a,
                f"Apple Vision {a.subject}" + (f" ({a.quality})" if a.subject == "person" else ""))
    reader = job.reader()
    for frame in reader:
        job.write(frame, matte(frame))
    reader.close()
    job.finish({"subject": a.subject, "quality": a.quality if a.subject == "person" else None,
                "macos": platform.mac_ver()[0], "tested": False})


if __name__ == "__main__":
    main()
