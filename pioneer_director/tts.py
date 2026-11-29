"""Offline Kokoro narration worker. Never imported by the live scheduler."""
import argparse
from decimal import Decimal, ROUND_CEILING
import json
import math
import sys
import traceback
from pathlib import Path
import tempfile
import wave

from .alignment import Anchor
from .preparation import prepare
from .scenario import DirectorError, load

RATE = 24000
VOICES = ("bm_george", "bm_lewis", "bf_emma", "bf_isabella", "af_heart", "am_michael")


def write_pcm(path, data):
    if not isinstance(data, bytes) or not data or len(data) % 2:
        raise DirectorError("invalid synthesized PCM")
    with wave.open(str(path), "wb") as audio:
        audio.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        audio.writeframes(data)


def frames_for(seconds):
    return int((Decimal(str(seconds)) * RATE).to_integral_value(rounding=ROUND_CEILING))


def assemble(scene, render, output, *, gap=.35, lead_ms=250, metadata=None):
    """Render each spoken phrase once; anchors are real PCM segment boundaries."""
    if not math.isfinite(gap) or not 0 <= gap <= 10:
        raise DirectorError("phrase gap must be 0–10 seconds")
    with tempfile.TemporaryDirectory(prefix="pioneer-tts-") as temp:
        wav = Path(temp) / "source.wav"
        anchors = []
        clips = Path(temp) / "phrases"
        clips.mkdir()
        manifest = []
        position = 0
        with wave.open(str(wav), "wb") as audio:
            audio.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
            for i, phrase in enumerate(scene.phrases):
                pause = max(phrase.pause_before, Decimal(str(gap if i else .15)))
                silence = frames_for(pause)
                audio.writeframesraw(b"\0\0" * silence)
                position += silence
                print(f"Synthesizing phrase {i+1}/{len(scene.phrases)} (line {phrase.line})…", flush=True)
                data = render(phrase.text)
                if not isinstance(data, bytes) or not data or len(data) % 2:
                    raise DirectorError(f"line {phrase.line}: invalid synthesized PCM")
                filename = f"{i+1:03}_pose{phrase.pose:02}.wav"
                write_pcm(clips / filename, data)
                manifest.append({"line": phrase.line, "pose": phrase.pose, "text": phrase.text,
                                 "file": f"phrases/{filename}", "frames": len(data)//2})
                start = position
                audio.writeframesraw(data)
                position += len(data) // 2
                anchors.append(Anchor(phrase.line, start / RATE, position / RATE))
                print(f"Rendered phrase {i+1}/{len(scene.phrases)} (line {phrase.line})", flush=True)
            # Keep trailing room for the last gesture and avoid rounded EOF anchors.
            audio.writeframesraw(b"\0\0" * frames_for(max(scene.trailing_pause, Decimal(".5"))))
        (clips / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        plan = prepare(scene, wav, anchors, output, lead_ms, alignment_source="synthesized-segment-bounds",
                       phrase_audio=clips, synthesis=metadata or {})
        return plan


def load_dependencies():
    print(f"TTS Python: {sys.executable} ({sys.version.split()[0]})", flush=True)
    try:
        print("Importing PyTorch…", flush=True)
        import torch
        print(f"PyTorch {torch.__version__}; importing NumPy and Kokoro…", flush=True)
        import numpy as np
        from kokoro import KPipeline
        import spacy
        print("Checking installed English pronunciation model…", flush=True)
        if not spacy.util.is_package("en_core_web_sm"):
            raise DirectorError("English language model is missing; reinstall requirements.txt in the TTS environment.")
        spacy.load("en_core_web_sm")
    except Exception as exc:
        raise DirectorError(
            f"TTS dependencies failed in {sys.executable}: {type(exc).__name__}: {exc}. "
            "Select a compatible Python environment with Kokoro, NumPy and CPU PyTorch installed."
        ) from exc
    print("TTS imports and English language model OK.", flush=True)
    return torch, np, KPipeline


def make_renderer(threads=4):
    if type(threads) is not int or not 1 <= threads <= 16:
        raise DirectorError("CPU threads must be 1–16")
    torch, np, KPipeline = load_dependencies()
    torch.set_num_threads(threads)
    torch.set_num_interop_threads(1)
    pipelines = {}
    def render(text, voice, speed):
        if voice not in VOICES or not math.isfinite(speed) or not .5 <= speed <= 2:
            raise DirectorError("unsupported voice or speed outside 0.5–2")
        lang = voice[0]
        if lang not in pipelines:
            print(f"Loading Kokoro {lang} pronunciation pipeline on CPU ({threads} threads)…", flush=True)
            pipelines[lang] = KPipeline(lang_code=lang, device="cpu")
        pipeline = pipelines[lang]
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
    return render


def synthesize(scene_path, output, *, voice="bm_george", speed=1., threads=4, gap=.35, lead_ms=250):
    from .tutorial import is_performance, parse_tutorial, assemble_tutorial
    text = scene_path.read_text(encoding="utf-8-sig")
    if not is_performance(text):
        rows = parse_tutorial(text)
        if output.exists():
            raise DirectorError("output already exists")
        render = make_renderer(threads)
        return assemble_tutorial(rows, lambda text: render(text, voice, speed), output,
                                 voice=voice, speed=speed, gap=gap)
    scene = load(scene_path)
    if output.exists():
        raise DirectorError("output already exists")
    render = make_renderer(threads)
    return assemble(scene, lambda text: render(text, voice, speed), output, gap=gap, lead_ms=lead_ms,
                    metadata={"engine": "kokoro", "voice": voice, "speed": speed,
                              "device": "cpu", "threads": threads, "gap_seconds": gap})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path, nargs="?")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check", action="store_true", help="test dependency imports without loading model weights")
    parser.add_argument("--voice", default="bm_george")
    parser.add_argument("--speed", type=float, default=1.)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--gap", type=float, default=.35)
    parser.add_argument("--lead-ms", type=int, default=250)
    args = parser.parse_args(argv)
    if not args.check and (args.scene is None or args.output is None):
        parser.error("scene and --output are required for synthesis")
    try:
        if args.check:
            load_dependencies()
            print("Dependency check passed; model inference not tested.", flush=True)
            return 0
        synthesize(args.scene, args.output, voice=args.voice, speed=args.speed,
                   threads=args.threads, gap=args.gap, lead_ms=args.lead_ms)
    except KeyboardInterrupt:
        parser.exit(130, "TTS interrupted.\n")
    except Exception as exc:
        traceback.print_exc()
        parser.exit(2, f"error: {type(exc).__name__}: {exc}\n")
    print(f"Prepared narration: {args.output}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
