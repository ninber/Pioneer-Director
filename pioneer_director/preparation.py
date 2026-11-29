"""Prepare authored cues against existing PCM WAV without modifying speech."""
from dataclasses import asdict
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import wave

from .alignment import Anchor
from .scenario import DirectorError, Scenario


def read_anchors(path: Path) -> list[Anchor]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise DirectorError(f"invalid anchor JSON in {path}: {exc}") from exc
    if not isinstance(data, list):
        raise DirectorError("anchors must be a JSON array")
    result = []
    for row in data:
        if (not isinstance(row, dict) or set(row) != {"line", "start", "end"}
                or type(row["line"]) is not int
                or any(type(row[k]) not in (int, float) for k in ("start", "end"))):
            raise DirectorError("each anchor needs integer line and numeric start/end seconds")
        result.append(Anchor(**row))
    return result


def wav_info(path: Path) -> tuple[int, int]:
    try:
        with wave.open(str(path), "rb") as audio:
            rate, frames = audio.getframerate(), audio.getnframes()
            if rate <= 0 or frames <= 0 or audio.getcomptype() != "NONE":
                raise DirectorError("expected nonempty PCM WAV")
            remaining = frames
            size = audio.getnchannels() * audio.getsampwidth()
            while remaining:
                chunk = audio.readframes(min(remaining, 65536))
                if not chunk or len(chunk) % size:
                    raise DirectorError("truncated PCM WAV")
                remaining -= len(chunk) // size
            if audio.readframes(1):
                raise DirectorError("truncated PCM WAV")
            return rate, frames
    except (wave.Error, EOFError) as exc:
        raise DirectorError("expected valid PCM WAV; convert other formats with FFmpeg") from exc


def sample(seconds: Decimal, rate: int, rounding=ROUND_HALF_UP) -> int:
    return int((seconds * rate).to_integral_value(rounding=rounding))


def timeline(scene: Scenario, anchors: list[Anchor], rate: int, frames: int,
             lead_ms: int = 250) -> dict:
    if rate <= 0 or frames <= 0:
        raise DirectorError("invalid audio dimensions")
    if type(lead_ms) is not int or not -10000 <= lead_ms <= 10000:
        raise DirectorError("gesture lead must be an integer between -10000 and 10000 ms")
    if [a.line for a in anchors] != [p.line for p in scene.phrases]:
        raise DirectorError("anchors must match each scenario speech line exactly, in order")
    lead = sample(Decimal(lead_ms) / 1000, rate)
    previous_end = 0
    previous_end_seconds = Decimal(0)
    cues = []
    for phrase, anchor in zip(scene.phrases, anchors):
        start_seconds = Decimal(str(anchor.start))
        end_seconds = Decimal(str(anchor.end))
        if not start_seconds.is_finite() or not end_seconds.is_finite():
            raise DirectorError(f"line {phrase.line}: timestamps must be finite")
        if (start_seconds < previous_end_seconds or end_seconds <= start_seconds
                or end_seconds * rate > frames):
            raise DirectorError(f"line {phrase.line}: invalid, overlapping or out-of-audio anchor")
        start, end = sample(start_seconds, rate), sample(end_seconds, rate)
        if end <= start:
            raise DirectorError(f"line {phrase.line}: anchor contains no audio samples")
        gap = start - previous_end
        if gap < sample(phrase.pause_before, rate, ROUND_CEILING):
            raise DirectorError(f"line {phrase.line}: recorded pause shorter than scenario requires")
        target = start - lead
        if target >= end:
            raise DirectorError(f"line {phrase.line}: pose target falls after speech")
        cues.append({"line": phrase.line, "pose": phrase.pose, "text": phrase.text,
                     "source": "authored", "speech_start_sample": start,
                     "speech_end_sample": end, "pose_target_sample": target})
        previous_end = end
        previous_end_seconds = end_seconds
    if frames - previous_end < sample(scene.trailing_pause, rate, ROUND_CEILING):
        raise DirectorError("recorded trailing pause shorter than scenario requires")
    return {"schema": 1, "sample_rate": rate, "audio_frames": frames,
            "gesture_lead_ms": lead_ms,
            "preroll_samples": max(0, -cues[0]["pose_target_sample"]),
            "cues": cues, "game_pose_mapping_verified": False,
            **({"opening_pose": asdict(scene.opening_pose)} if scene.opening_pose else {})}


def srt_time(frames: int, rate: int) -> str:
    ms = frames * 1000 // rate
    hours, ms = divmod(ms, 3600000)
    minutes, ms = divmod(ms, 60000)
    seconds, ms = divmod(ms, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{ms:03}"


def subtitles(plan: dict) -> str:
    rate = plan["sample_rate"]
    return "\n".join(
        f"{index}\n{srt_time(cue['speech_start_sample'], rate)} --> "
        f"{srt_time(cue['speech_end_sample'], rate)}\n{cue['text']}\n"
        for index, cue in enumerate(plan["cues"], 1)
    )


def prepare(scene: Scenario, audio: Path, anchors: list[Anchor], output: Path,
            lead_ms: int = 250, *, alignment_source: str = "manual",
            phrase_audio: Path | None = None, synthesis: dict | None = None) -> dict:
    if output.exists():
        raise DirectorError("output already exists; choose a new take directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".prepare-", dir=output.parent))
    try:
        recording = stage / "narration.wav"
        shutil.copyfile(audio, recording)
        rate, frames = wav_info(recording)
        plan = timeline(scene, anchors, rate, frames, lead_ms)
        with recording.open("rb") as file:
            plan["audio_sha256"] = hashlib.file_digest(file, "sha256").hexdigest()
        plan["alignment_source"] = alignment_source
        (stage / "timeline.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (stage / "subtitles.srt").write_text(subtitles(plan), encoding="utf-8")
        (stage / "anchors.json").write_text(json.dumps([asdict(a) for a in anchors], indent=2) + "\n", encoding="utf-8")
        if phrase_audio is not None:
            shutil.copytree(phrase_audio, stage / "phrases")
        if synthesis is not None:
            (stage / "synthesis.json").write_text(json.dumps(synthesis, indent=2) + "\n", encoding="utf-8")
        if output.exists():
            raise DirectorError("output already exists")
        stage.rename(output)
        return plan
    finally:
        if stage.exists():
            shutil.rmtree(stage)
