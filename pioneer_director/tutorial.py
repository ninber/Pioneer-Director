"""Numbered plain-text narration, deliberately separate from game pose scripts."""
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
import tempfile
import wave

from .scenario import DirectorError
from .tts import RATE, VOICES, frames_for, write_pcm


@dataclass(frozen=True)
class TutorialLine:
    number: int
    text: str


def is_performance(text):
    # A malformed pose script should still fail the strict game parser.
    return any(line.lstrip().lower().startswith("*pioneer") or
               line.lstrip().lower().startswith("*pause")
               for line in text.splitlines())


def parse_tutorial(text):
    rows = []
    explicit = []
    for raw in text.splitlines():
        raw = raw.strip()
        if not raw:
            continue
        match = re.fullmatch(r"#([1-9][0-9]*)\s+(.+)", raw)
        if raw.startswith("#") and not match:
            raise DirectorError("Numbered narration syntax: #1 text")
        explicit.append(bool(match))
        rows.append(TutorialLine(int(match[1]) if match else len(rows)+1,
                                 match[2].strip() if match else raw))
    if not rows:
        raise DirectorError("Enter narration text, one phrase per nonempty line.")
    if any(explicit) and not all(explicit):
        raise DirectorError("Use numbered tags on every line, or plain text on every line.")
    if len({r.number for r in rows}) != len(rows):
        raise DirectorError("Duplicate narration tag.")
    return rows


def assemble_tutorial(rows, render, output, *, voice="bm_george", speed=1., gap=.35):
    if voice not in VOICES or not math.isfinite(speed) or not .5 <= speed <= 2:
        raise DirectorError("Invalid voice or speed")
    if not math.isfinite(gap) or not 0 <= gap <= 10:
        raise DirectorError("Phrase gap must be 0–10 seconds")
    if output.exists():
        raise DirectorError("Output already exists")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".tutorial-", dir=output.parent) as temp:
        stage = Path(temp) / "prepared"
        clips = stage / "phrases"
        clips.mkdir(parents=True)
        manifest = []
        with wave.open(str(stage / "narration.wav"), "wb") as audio:
            audio.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
            for i, row in enumerate(rows):
                print(f"Synthesizing tag #{row.number} ({i+1}/{len(rows)})", flush=True)
                data = render(row.text)
                filename = f"{row.number:03}.wav"
                write_pcm(clips / filename, data)
                if i:
                    audio.writeframesraw(b"\0\0" * frames_for(gap))
                audio.writeframesraw(data)
                manifest.append({"number": row.number, "text": row.text, "voice": voice,
                                 "speed": speed, "frames": len(data)//2})
        (stage / "tutorial.json").write_text(json.dumps({"schema": 1, "lines": manifest},
                                                        ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if output.exists():
            raise DirectorError("Output already exists")
        stage.rename(output)
    return manifest


def read_bundle(directory):
    data = json.loads((directory / "tutorial.json").read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != 1 or not isinstance(data.get("lines"), list) or not data["lines"]:
        raise DirectorError("Invalid tutorial bundle")
    seen = set()
    for row in data["lines"]:
        if not isinstance(row, dict) or set(row) != {"number", "text", "voice", "speed", "frames"}:
            raise DirectorError("Invalid tutorial phrase")
        n = row["number"]
        if type(n) is not int or n <= 0 or n in seen or not isinstance(row["text"], str) or not row["text"].strip():
            raise DirectorError("Invalid or duplicate tutorial tag")
        seen.add(n)
        if row["voice"] not in VOICES or type(row["speed"]) not in (int, float) or not .5 <= row["speed"] <= 2:
            raise DirectorError("Invalid tutorial voice or speed")
        path = directory / "phrases" / f"{n:03}.wav"
        with wave.open(str(path), "rb") as audio:
            frames = audio.getnframes()
            if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate(), audio.getcomptype()) != (1,2,RATE,"NONE") or frames <= 0 or frames != row["frames"] or len(audio.readframes(frames)) != 2*frames:
                raise DirectorError(f"Invalid audio for tag #{n}")
    return data["lines"]
