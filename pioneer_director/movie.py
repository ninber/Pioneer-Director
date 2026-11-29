"""Persistent timestamped narration projects, no game dependencies."""
import argparse
from dataclasses import asdict, dataclass, replace
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from uuid import uuid4
import wave

from .preparation import srt_time
from .scenario import DirectorError
from .tts import RATE, VOICES, write_pcm


def parse_time(text: str) -> int:
    """Seconds, MM:SS.mmm or HH:MM:SS.mmm → integer milliseconds."""
    parts = text.strip().split(":")
    if not 1 <= len(parts) <= 3 or not all(re.fullmatch(r"\d+", p) for p in parts[:-1]):
        raise DirectorError("Timestamp must be seconds, MM:SS.mmm or HH:MM:SS.mmm")
    if not re.fullmatch(r"\d+(?:\.\d{1,3})?", parts[-1]):
        raise DirectorError("Timestamp must have at most three decimal places")
    last = Decimal(parts[-1])
    if len(parts) > 1 and (last >= 60 or (len(parts) == 3 and int(parts[1]) >= 60)):
        raise DirectorError("Minutes/seconds in timestamp must be below 60")
    total = last + sum(int(p) * 60**(len(parts)-1-i) for i, p in enumerate(parts[:-1]))
    return int((total * 1000).to_integral_value(rounding=ROUND_HALF_UP))


def format_time(ms: int) -> str:
    return srt_time(ms, 1000).replace(",", ".")


def executable(name):
    result = shutil.which(name)
    if not result:
        raise DirectorError(f"{name} is not available on the host")
    return result


def probe(video: Path):
    result = subprocess.run([executable("ffprobe"), "-v", "error", "-show_streams",
                             "-show_format", "-of", "json", str(video)],
                            capture_output=True, text=True, timeout=15)
    if result.returncode:
        raise DirectorError(result.stderr.strip() or "ffprobe failed")
    info = json.loads(result.stdout)
    stream = next((s for s in info["streams"] if s["codec_type"] == "video"
                   and not s.get("disposition", {}).get("attached_pic")), None)
    if not stream:
        raise DirectorError("File has no video stream")
    duration = stream.get("duration")
    if duration in (None, "N/A"):
        duration = info.get("format", {}).get("duration")
    try:
        seconds = float(duration)
    except (TypeError, ValueError):
        raise DirectorError("Video duration is unavailable") from None
    if not math.isfinite(seconds) or seconds <= 0:
        raise DirectorError("Invalid video duration")
    audio = next((s["index"] for s in info["streams"] if s["codec_type"] == "audio"), None)
    return round(seconds * 1000), stream["index"], audio


@dataclass(frozen=True)
class Line:
    id: str
    start_ms: int | None
    text: str
    voice: str = "bm_george"
    speed: float = 1.0
    number: int = 0
    extra_ms: int = 0

    def validate(self, duration_ms):
        if not isinstance(self.id, str) or not re.fullmatch(r"[a-f0-9]{32}", self.id):
            raise DirectorError("Invalid line ID")
        if self.start_ms is not None and (type(self.start_ms) is not int or not 0 <= self.start_ms < duration_ms):
            raise DirectorError("Line timestamp outside video")
        if not isinstance(self.text, str) or self.voice not in VOICES:
            raise DirectorError("Invalid line text or voice")
        if type(self.speed) not in (int, float) or not math.isfinite(self.speed) or not .5 <= self.speed <= 2:
            raise DirectorError("Voice speed must be 0.5–2")
        if type(self.number) is not int or self.number < 0:
            raise DirectorError("Invalid marker number")
        if type(self.extra_ms) is not int or self.extra_ms < 0 or (self.start_ms is None and self.extra_ms):
            raise DirectorError("Invalid segment extension")

    def key(self):
        # Timestamp deliberately excluded: moving a marker never requires TTS.
        payload = json.dumps(["kokoro-0.9.4", self.text, self.voice, self.speed],
                             ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(payload.encode()).hexdigest()[:24]


@dataclass
class Project:
    path: Path
    video: Path
    duration_ms: int
    lines: list[Line]
    source_size: int
    source_mtime_ns: int
    video_stream: int
    audio_stream: int | None
    next_number: int = 1

    @classmethod
    def new(cls, path, video):
        video = video.resolve(strict=True)
        duration, video_index, audio_index = probe(video)
        stat = video.stat()
        project = cls(path, video, duration, [], stat.st_size, stat.st_mtime_ns,
                      video_index, audio_index)
        project.save()
        return project

    @classmethod
    def load(cls, path):
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("schema") not in (1, 2):
            raise DirectorError("Unsupported movie project")
        try:
            project = cls(path, Path(data["video"]), data["duration_ms"],
                          [Line(**row) for row in data["lines"]], data["source_size"],
                          data["source_mtime_ns"], data["video_stream"], data["audio_stream"],
                          data.get("next_number", 1))
        except (KeyError, TypeError) as exc:
            raise DirectorError("Invalid movie project") from exc
        if data['schema'] == 1:
            project.assign_numbers()
        project.validate()
        return project

    def validate(self):
        if type(self.duration_ms) is not int or self.duration_ms <= 0:
            raise DirectorError("Invalid project duration")
        if type(self.video_stream) is not int or self.video_stream < 0 or (
                self.audio_stream is not None and (type(self.audio_stream) is not int or self.audio_stream < 0)):
            raise DirectorError("Invalid stream index")
        if not self.video.is_absolute():
            raise DirectorError("Video must have an absolute path")
        ids = set()
        numbers = set()
        for line in self.lines:
            line.validate(self.duration_ms)
            if line.id in ids:
                raise DirectorError("Duplicate line ID")
            ids.add(line.id)
            if line.number <= 0 or line.number in numbers:
                raise DirectorError('Invalid or duplicate marker number')
            numbers.add(line.number)
        if type(self.next_number) is not int or self.next_number <= max(numbers, default=0):
            raise DirectorError('Invalid next marker number')

    def assign_numbers(self):
        self.next_number = max(self.next_number, 1 + max((x.number for x in self.lines), default=0))
        for line in self.ordered():
            if line.number == 0:
                self.lines[self.lines.index(line)] = replace(line, number=self.next_number)
                self.next_number += 1

    def verify_source(self):
        stat = self.video.stat()
        if (stat.st_size, stat.st_mtime_ns) != (self.source_size, self.source_mtime_ns):
            raise DirectorError("Source video changed; create a new movie project")

    def ordered(self):
        return sorted(self.lines, key=lambda line: (line.start_ms is None, line.start_ms or 0, line.number, line.id))

    def placed(self):
        return [line for line in self.ordered() if line.start_ms is not None]

    def save(self):
        self.assign_numbers()
        self.validate()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {"schema": 2, "next_number": self.next_number, "video": str(self.video), "duration_ms": self.duration_ms,
                "source_size": self.source_size, "source_mtime_ns": self.source_mtime_ns,
                "video_stream": self.video_stream, "audio_stream": self.audio_stream,
                "lines": [asdict(line) for line in self.ordered()]}
        temporary = self.path.with_name("." + self.path.name + "." + uuid4().hex)
        try:
            temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            os.replace(temporary, self.path)
        finally:
            temporary.unlink(missing_ok=True)

    def clip(self, line):
        return self.path.parent / "phrases" / f"{line.id}-{line.key()}.wav"

    def clip_frames(self, line):
        path = self.clip(line)
        if not path.is_file():
            raise DirectorError("Narration line has not been generated")
        try:
            with wave.open(str(path), "rb") as audio:
                if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate(),
                        audio.getcomptype()) != (1, 2, RATE, "NONE"):
                    raise DirectorError("Invalid phrase WAV format")
                n = audio.getnframes()
                if n <= 0 or len(audio.readframes(n)) != n*2:
                    raise DirectorError("Invalid phrase WAV data")
                return n
        except (wave.Error, EOFError) as exc:
            raise DirectorError("Invalid phrase WAV") from exc

    def add(self, start_ms, text="", voice="bm_george", speed=1.0):
        line = Line(uuid4().hex, start_ms, text, voice, speed, self.next_number)
        line.validate(self.duration_ms)
        self.next_number += 1
        self.lines.append(line)
        return line

    def import_bundle(self, directory):
        """Update matching tags, keep times and IDs; new tags start unplaced."""
        from .tutorial import read_bundle
        rows = read_bundle(directory)
        before = self.lines[:]
        next_before = self.next_number
        by_number = {line.number: line for line in self.lines}
        updated = []
        try:
            for row in rows:
                n = row["number"]
                old = by_number.get(n)
                if old is None:
                    if n < self.next_number and n < next_before:
                        raise DirectorError(f"Tag #{n} was previously allocated and deleted; use a new number.")
                    line = Line(uuid4().hex, None, row["text"], row["voice"], row["speed"], n)
                    self.lines.append(line)
                else:
                    line = replace(old, text=row["text"], voice=row["voice"], speed=row["speed"])
                    self.lines[self.lines.index(old)] = line
                self.next_number = max(self.next_number, n+1)
                line.validate(self.duration_ms)
                target = self.clip(line)
                target.parent.mkdir(exist_ok=True)
                temporary = target.with_name("." + target.name + "." + uuid4().hex)
                try:
                    shutil.copyfile(directory / "phrases" / f"{n:03}.wav", temporary)
                    os.replace(temporary, target)
                finally:
                    temporary.unlink(missing_ok=True)
                updated.append(line)
            self.save()
        except BaseException:
            self.lines = before
            self.next_number = next_before
            raise
        return updated

    def timing(self, line):
        if line.start_ms is None:
            raise DirectorError(f"Tag #{line.number} has no timestamp")
        ordered = self.placed()
        index = next(i for i, item in enumerate(ordered) if item.id == line.id)
        end = ordered[index+1].start_ms if index+1 < len(ordered) else self.duration_ms
        slot = end - line.start_ms
        frames = self.clip_frames(line)
        available = slot + line.extra_ms
        required = (frames * 1000 + RATE - 1) // RATE
        return slot, available, required, max(0, required-available)

    def output_duration_ms(self):
        return self.duration_ms + sum(line.extra_ms for line in self.lines)

    def segments(self):
        """Contiguous source ranges with explicitly approved output durations."""
        cursor = 0
        ranges = []
        ordered = self.placed()
        for i, line in enumerate(ordered):
            if not line.extra_ms:
                continue
            end = ordered[i+1].start_ms if i+1 < len(ordered) else self.duration_ms
            if end <= line.start_ms:
                raise DirectorError(f"Marker #{line.number}: cannot stretch a zero-length source interval")
            if cursor < line.start_ms:
                ranges.append((cursor, line.start_ms, line.start_ms-cursor))
            ranges.append((line.start_ms, end, end-line.start_ms+line.extra_ms))
            cursor = end
        if cursor < self.duration_ms:
            ranges.append((cursor, self.duration_ms, self.duration_ms-cursor))
        return ranges

    def schedule(self):
        if not self.lines:
            raise DirectorError("Add at least one narration line")
        missing = [f"#{line.number}" for line in self.lines if line.start_ms is None]
        if missing:
            raise DirectorError("Assign timestamps to " + ", ".join(missing))
        self.segments()
        rows = []
        offset = 0
        ordered = self.ordered()
        for i, line in enumerate(ordered):
            if not line.text.strip():
                raise DirectorError(f"Marker #{line.number} has no narration text")
            try:
                slot, available, required, shortage = self.timing(line)
                frames = self.clip_frames(line)
            except DirectorError as exc:
                raise DirectorError(f"Marker #{line.number} at {format_time(line.start_ms)}: {exc}") from exc
            if shortage:
                reason = ("overlaps the next marker" if i+1 < len(ordered)
                          else "extends beyond the end of the movie")
                raise DirectorError(f"Marker #{line.number} {reason} by {shortage/1000:.3f}s. "
                                    f"Shorten/regenerate the line or extend its video segment.")
            start = (line.start_ms + offset) * RATE // 1000
            rows.append((line, start, start+frames))
            offset += line.extra_ms
        return rows


def generate(project, threads=4, selected=None, force=False, renderer=None):
    lines = [line for line in project.ordered() if selected is None or line.id == selected]
    if not lines:
        raise DirectorError("No lines selected")
    if any(not line.text.strip() for line in lines):
        raise DirectorError("Enter narration text before generating")
    jobs = []
    for line in lines:
        if not force:
            try:
                project.clip_frames(line)
                continue
            except DirectorError:
                pass
        jobs.append(line)
    if not jobs:
        print("All selected phrases already generated.", flush=True)
        return
    if renderer is None:
        from .tts import make_renderer
        renderer = make_renderer(threads)
    for i, line in enumerate(jobs, 1):
        target = project.clip(line)
        target.parent.mkdir(exist_ok=True)
        temporary = target.with_name("." + target.name + "." + uuid4().hex)
        try:
            print(f"Generating {i}/{len(jobs)}: tag #{line.number}", flush=True)
            write_pcm(temporary, renderer(line.text, line.voice, line.speed))
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)


def parse_script(text, duration_ms, voice="bm_george", speed=1.0):
    lines = []
    for number, raw in enumerate(text.splitlines(), 1):
        if not raw.strip():
            continue
        timestamp, separator, speech = raw.partition("|")
        if not separator or not speech.strip():
            raise DirectorError(f"Script line {number}: expected timestamp | narration")
        try:
            line = Line(uuid4().hex, parse_time(timestamp), speech.strip(), voice, speed)
            line.validate(duration_ms)
        except DirectorError as exc:
            raise DirectorError(f"Script line {number}: {exc}") from exc
        lines.append(line)
    if not lines:
        raise DirectorError("Timestamp script is empty")
    return lines


def write_silence(audio, frames):
    while frames:
        chunk = min(frames, RATE * 10)
        audio.writeframesraw(b"\0\0" * chunk)
        frames -= chunk


def build_track(project, directory):
    rows = project.schedule()
    directory.mkdir(parents=True, exist_ok=False)
    track = directory / "narration.wav"
    subtitles = directory / "narration.srt"
    pos = 0
    with wave.open(str(track), "wb") as output:
        output.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        for line, start, end in rows:
            write_silence(output, start - pos)
            with wave.open(str(project.clip(line)), "rb") as source:
                output.writeframesraw(source.readframes(end-start))
            pos = end
        write_silence(output, project.output_duration_ms() * RATE // 1000 - pos)
    subtitles.write_text("\n".join(
        f"{i}\n{srt_time(start, RATE)} --> {srt_time(end, RATE)}\n{line.text}\n"
        for i, (line, start, end) in enumerate(rows, 1)), encoding="utf-8")
    (directory / "timing.json").write_text(json.dumps({"duration_ms": project.output_duration_ms(),
        "segments": [{"source_start_ms": a, "source_end_ms": b, "output_duration_ms": d} for a,b,d in project.segments()],
        "markers": [{"number": line.number, "source_ms": line.start_ms, "output_sample": start,
                     "end_sample": end} for line,start,end in rows], "sample_rate": RATE}, indent=2) + "\n")
    return track


def export(project, directory, *, movie=False, original_volume=.25):
    project.verify_source()
    if not math.isfinite(original_volume) or not 0 <= original_volume <= 1:
        raise DirectorError("Original audio volume must be 0–1")
    if directory.exists():
        raise DirectorError("Export destination already exists")
    if movie:
        ffmpeg = executable("ffmpeg")
    directory.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".movie-export-", dir=directory.parent) as temporary:
        staging = Path(temporary) / "result"
        track = build_track(project, staging)
        if movie:
            command = [ffmpeg, "-nostdin", "-n", "-i", str(project.video), "-i", str(track)]
            filters = []
            stretched = any(line.extra_ms for line in project.lines)
            if stretched:
                # One piecewise timestamp transform. Preserve every source frame;
                # stretched frames are held longer (no optical interpolation).
                terms = ["PTS-STARTPTS"]
                for a,b,d in project.segments():
                    if d != b-a:
                        terms.append(f"clip((PTS-STARTPTS)*TB-{a/1000:.6f},0,{(b-a)/1000:.6f})*{(d-(b-a))/(b-a):.12f}/TB")
                filters.append(f"[0:{project.video_stream}]settb=AVTB,setpts='{'+'.join(terms)}'[video]")
            if project.audio_stream is not None and original_volume > 0:
                if stretched:
                    from .movie_retime import audio_filters
                    filters.extend(audio_filters(project.audio_stream, project.segments()))
                    original = "[retimed]"
                else:
                    original = f"[0:{project.audio_stream}]"
                filters.extend([
                    f"{original}aresample=48000:async=1:first_pts=0,aformat=channel_layouts=stereo,volume={original_volume/(1+original_volume)}[original]",
                    f"[1:a]aresample=48000,aformat=channel_layouts=stereo,volume={1/(1+original_volume)}[voice]",
                    "[voice][original]amix=inputs=2:duration=first:normalize=0[mix]",
                ])
                audio_map = "[mix]"
            else:
                audio_map = "1:a:0"
            if filters:
                command += ["-filter_complex", ";".join(filters)]
            command += ["-map", audio_map, "-map", "[video]" if stretched else f"0:{project.video_stream}"]
            if stretched:
                command += ["-c:v", "libx264", "-preset", "fast", "-crf", "18", "-fps_mode", "vfr"]
                print("Rendering retimed video; approved segment extensions require video re-encoding.", flush=True)
            else:
                command += ["-c:v", "copy"]
                print("Muxing narrated movie; source video is not re-encoded.", flush=True)
            command += ["-c:a", "aac", "-b:a", "192k", str(staging / "narrated.mkv")]
            process = subprocess.Popen(command)
            try:
                code = process.wait()
            except BaseException:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                raise
            if code:
                raise DirectorError(f"FFmpeg export failed (exit {code})")
        if directory.exists():
            raise DirectorError("Export destination already exists")
        staging.rename(directory)
    print(f"Export complete: {directory}", flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate")
    gen.add_argument("--threads", type=int, default=4)
    gen.add_argument("--line")
    gen.add_argument("--force", action="store_true")
    out = sub.add_parser("export")
    out.add_argument("--output", type=Path, required=True)
    out.add_argument("--movie", action="store_true")
    out.add_argument("--original-volume", type=float, default=.25)
    args = parser.parse_args(argv)
    try:
        project = Project.load(args.project)
        if args.command == "generate":
            generate(project, args.threads, args.line, args.force)
        else:
            export(project, args.output, movie=args.movie, original_volume=args.original_volume)
    except KeyboardInterrupt:
        parser.exit(130, "Interrupted.\n")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        parser.exit(2, f"error: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
