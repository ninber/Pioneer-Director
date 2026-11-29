"""Offline Kokoro narration worker. Never imported by the live scheduler."""
import argparse
from decimal import Decimal, ROUND_CEILING
import json
import math
from pathlib import Path
import tempfile
import wave

from .alignment import Anchor
from .preparation import prepare
from .scenario import DirectorError, load

RATE = 24000


def frames_for(seconds):
    return int((Decimal(str(seconds)) * RATE).to_integral_value(rounding=ROUND_CEILING))


def assemble(scene, render, output, *, gap=.35, lead_ms=250, metadata=None):
    """Render each spoken phrase once; anchors are real PCM segment boundaries."""
    if not math.isfinite(gap) or not 0 <= gap <= 10:
        raise DirectorError("phrase gap must be 0–10 seconds")
    with tempfile.TemporaryDirectory(prefix="pioneer-tts-") as temp:
        wav = Path(temp) / "source.wav"
        anchors = []
        position = 0
        with wave.open(str(wav), "wb") as audio:
            audio.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
            for i, phrase in enumerate(scene.phrases):
                pause = max(phrase.pause_before, Decimal(str(gap if i else .15)))
                silence = frames_for(pause)
                audio.writeframesraw(b"\0\0" * silence)
                position += silence
                data = render(phrase.text)
                if not isinstance(data, bytes) or not data or len(data) % 2:
                    raise DirectorError(f"line {phrase.line}: invalid synthesized PCM")
                start = position
                audio.writeframesraw(data)
                position += len(data) // 2
                anchors.append(Anchor(phrase.line, start / RATE, position / RATE))
                print(f"Rendered phrase {i+1}/{len(scene.phrases)} (line {phrase.line})", flush=True)
            # Keep trailing room for the last gesture and avoid rounded EOF anchors.
            audio.writeframesraw(b"\0\0" * frames_for(max(scene.trailing_pause, Decimal(".5"))))
        plan = prepare(scene, wav, anchors, output, lead_ms, alignment_source="synthesized-segment-bounds")
        (output / "synthesis.json").write_text(json.dumps(metadata or {}, indent=2) + "\n", encoding="utf-8")
        return plan


def synthesize(scene_path, output, *, voice="bm_george", speed=1., threads=4, gap=.35, lead_ms=250):
    if voice not in ("bm_george", "bm_lewis", "bf_emma", "bf_isabella", "af_heart", "am_michael"):
        raise DirectorError("unsupported voice")
    if not math.isfinite(speed) or not .5 <= speed <= 2:
        raise DirectorError("speed must be 0.5–2")
    if not 1 <= threads <= 16:
        raise DirectorError("CPU threads must be 1–16")
    scene = load(scene_path)
    if output.exists():
        raise DirectorError("output already exists")
    try:
        import torch
        import numpy as np
        from kokoro import KPipeline
    except ImportError as exc:
        raise DirectorError("Kokoro dependencies missing; use the separate TTS environment") from exc
    torch.set_num_threads(threads)
    torch.set_num_interop_threads(1)
    pipeline = KPipeline(lang_code=voice[0], device="cpu")
    def render(text):
        pieces = []
        with torch.inference_mode():
            for _, _, audio in pipeline(text, voice=voice, speed=speed):
                if audio is None:
                    raise DirectorError("Kokoro returned no audio")
                samples = audio.detach().cpu().numpy().reshape(-1)
                if not np.isfinite(samples).all():
                    raise DirectorError("Kokoro returned invalid samples")
                pieces.append((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
        return b"".join(pieces)
    return assemble(scene, render, output, gap=gap, lead_ms=lead_ms,
                    metadata={"engine": "kokoro", "voice": voice, "speed": speed,
                              "device": "cpu", "threads": threads, "gap_seconds": gap})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--voice", default="bm_george")
    parser.add_argument("--speed", type=float, default=1.)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--gap", type=float, default=.35)
    parser.add_argument("--lead-ms", type=int, default=250)
    args = parser.parse_args(argv)
    try:
        synthesize(args.scene, args.output, voice=args.voice, speed=args.speed,
                   threads=args.threads, gap=args.gap, lead_ms=args.lead_ms)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(2, f"error: {exc}\n")
    print(f"Prepared narration: {args.output}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
