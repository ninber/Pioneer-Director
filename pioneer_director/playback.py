"""First live scheduler: absolute clock, guarded pose calls, independent take logs.

pw-play is a dependency-free Linux baseline. Its process-start clock is an
estimate, NOT a hardware presentation clock. Calibrate against recorded audio.
"""
from dataclasses import asdict, dataclass, replace
import fcntl
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from uuid import uuid4
import wave

from .file_bridge import FileBridge
from .markers import MIN_SLACK, SteamMarkers, shortcut_events
from .preparation import wav_info
from .scenario import DirectorError, OpeningPose


@dataclass(frozen=True)
class Cue:
    line: int
    pose: int
    target: int
    speech_start: int
    speech_end: int


@dataclass(frozen=True)
class Prepared:
    audio: Path
    rate: int
    frames: int
    preroll: int
    cues: tuple[Cue, ...]
    opening_pose: OpeningPose | None = None


def load_prepared(directory: Path) -> Prepared:
    audio = directory / "narration.wav"
    plan = json.loads((directory / "timeline.json").read_text(encoding="utf-8"))
    rate, frames = wav_info(audio)
    if not isinstance(plan, dict) or plan.get("schema") != 1:
        raise DirectorError("unsupported prepared timeline")
    if (plan.get("sample_rate"), plan.get("audio_frames")) != (rate, frames):
        raise DirectorError("timeline audio dimensions do not match")
    with audio.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != plan.get("audio_sha256"):
            raise DirectorError("prepared audio hash mismatch")
    rows = plan.get("cues")
    preroll = plan.get("preroll_samples")
    if not isinstance(rows, list) or not rows or type(preroll) is not int or preroll < 0:
        raise DirectorError("invalid prepared cue list or preroll")
    previous_line, previous_end = 0, 0
    previous_target = None
    cues = []
    for row in rows:
        keys = ("line", "pose", "pose_target_sample", "speech_start_sample", "speech_end_sample")
        if (not isinstance(row, dict) or row.get("source") != "authored"
                or any(type(row.get(key)) is not int for key in keys)):
            raise DirectorError("expected integer authored cue fields")
        cue = Cue(*(row[key] for key in keys))
        if (cue.line <= previous_line or not 0 <= cue.pose <= 30
                or not previous_end <= cue.speech_start < cue.speech_end <= frames
                or not -preroll <= cue.target < cue.speech_end
                or (previous_target is not None and cue.target <= previous_target)):
            raise DirectorError(f"invalid or unordered prepared cue at line {cue.line}")
        cues.append(cue)
        previous_line, previous_end, previous_target = cue.line, cue.speech_end, cue.target
    if preroll != max(0, -cues[0].target):
        raise DirectorError("prepared preroll does not match first cue")
    opening = None
    if "opening_pose" in plan:
        raw = plan["opening_pose"]
        if (not isinstance(raw, dict) or set(raw) != {"line", "pose"}
                or type(raw["line"]) is not int or type(raw["pose"]) is not int
                or not 0 < raw["line"] < cues[0].line or not 0 <= raw["pose"] <= 30):
            raise DirectorError("invalid opening pose")
        opening = OpeningPose(**raw)
    return Prepared(audio, rate, frames, preroll, tuple(cues), opening)


class PipeWirePlayer:
    clock_kind = "pw-play process-start estimate; not measured audio presentation"

    def __init__(self, prepared: Prepared):
        self.prepared = prepared
        self.process = None
        self.started = None
        self.executable = shutil.which("pw-play")
        if self.executable is None:
            raise DirectorError("pw-play not found; install PipeWire tools on host")
        self.temp = None
        self.path = prepared.audio

    def __enter__(self):
        if self.prepared.preroll:
            self.temp = tempfile.TemporaryDirectory(prefix="pioneer-play-")
            self.path = Path(self.temp.name) / "preroll.wav"
            try:
                with wave.open(str(self.prepared.audio), "rb") as src, wave.open(str(self.path), "wb") as dst:
                    dst.setparams(src.getparams())
                    width, channels = src.getsampwidth(), src.getnchannels()
                    silence = b"\x80" if width == 1 else b"\0" * width
                    remaining = self.prepared.preroll
                    while remaining:
                        n = min(remaining, 65536)
                        dst.writeframesraw(silence * channels * n)
                        remaining -= n
                    while chunk := src.readframes(65536):
                        dst.writeframesraw(chunk)
            except BaseException:
                self.temp.cleanup()
                raise
        return self

    def start(self):
        self.started = time.monotonic()
        self.process = subprocess.Popen(
            [self.executable, str(self.path)], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
        )

    def position(self) -> float:
        return time.monotonic() - self.started - self.prepared.preroll / self.prepared.rate

    def check_running(self):
        result = self.process.poll()
        if result is not None:
            raise DirectorError(f"audio player exited before remaining pose cues (status {result})")

    def finish(self):
        # pw-play must finish normally; never report success from elapsed time alone.
        remaining = max(0, self.prepared.frames / self.prepared.rate - self.position())
        try:
            code = self.process.wait(timeout=remaining + 5)
        except subprocess.TimeoutExpired as exc:
            raise DirectorError("audio player failed to finish") from exc
        if code:
            raise DirectorError(f"audio player failed (status {code})")
        if self.position() < self.prepared.frames / self.prepared.rate - 0.25:
            raise DirectorError("audio player ended unexpectedly early")

    def __exit__(self, *_):
        try:
            if self.process is not None and self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait()
        finally:
            if self.temp:
                self.temp.cleanup()


def wait_until(player, target: float, sleep=time.sleep):
    while True:
        player.check_running()
        remaining = target - player.position()
        if remaining <= 0:
            return
        sleep(min(0.01, remaining))


def perform(prepared: Prepared, bridge, player, emit, *,
            command_lead_ms: int = 40, audio_offset_ms: int = 0,
            max_late_ms: int = 200, sleep=time.sleep, markers=None):
    """Execute exactly the authored cues; no semantic selector is involved.

    Timing error is acknowledgment relative to target on the estimated clock,
    not visible animation latency. First pose is explicitly established in advance.
    """
    initial = bridge.play_state()
    emit("preflight", state=asdict(initial), clock=player.clock_kind)
    first = prepared.opening_pose or prepared.cues[0]
    before = time.monotonic()
    state = bridge.play_pose(first.pose, initial)
    emit("initial_pose", line=first.line, pose=first.pose,
         target_sample=getattr(first, "target", None), roundtrip_ms=(time.monotonic()-before)*1000,
         state=asdict(state), timing="established before audio")
    if markers is not None:
        emit("marker", line=first.line, pose=first.pose, **markers.send())
    # Allow the native blend to settle. The actual transition is not measured.
    sleep(0.25)
    player.start()
    emit("audio_start", position_seconds=player.position())
    first_timed = 0 if prepared.opening_pose else 1
    for index, cue in enumerate(prepared.cues[first_timed:], first_timed):
        target = cue.target / prepared.rate + audio_offset_ms / 1000
        dispatch = target - command_lead_ms / 1000
        wait_until(player, dispatch, sleep)
        sent = player.position()
        if (sent - target) * 1000 > max_late_ms:
            raise DirectorError(f"line {cue.line}: missed dispatch deadline; no pose sent")
        emit("dispatch", line=cue.line, pose=cue.pose, target_seconds=target, sent_seconds=sent)
        state = bridge.play_pose(cue.pose, initial)
        ack = player.position()
        late = (ack - target) * 1000
        emit("ack", line=cue.line, pose=cue.pose, acknowledged_seconds=ack,
             roundtrip_ms=(ack-sent)*1000, acknowledgment_error_ms=late, state=asdict(state))
        if late > max_late_ms:
            raise DirectorError(f"line {cue.line}: pose acknowledgment late by {late:.1f} ms")
        if markers is not None:
            if index + 1 < len(prepared.cues):
                next_dispatch = (prepared.cues[index + 1].target / prepared.rate
                                 + (audio_offset_ms - command_lead_ms) / 1000)
            else:
                next_dispatch = float("inf")
            if next_dispatch - player.position() < MIN_SLACK:
                emit("marker", line=cue.line, pose=cue.pose, status="skipped",
                     reason="preserve next authored pose deadline")
            else:
                emit("marker", line=cue.line, pose=cue.pose, **markers.send())
    player.finish()
    emit("audio_finished")
    final = bridge.play_state()
    if (final.pose != prepared.cues[-1].pose
            or final.component_address != initial.component_address
            or final.camera_address != initial.camera_address):
        raise DirectorError("final game state no longer matches this take")
    emit("final_state", state=asdict(final))


def play(directory: Path, mailbox: Path, *, command_lead_ms=40,
         audio_offset_ms=0, max_late_ms=200, steam_markers=False, start_delay=0, marker_shortcut=None):
    for value, low, high, name in (
        (command_lead_ms, 0, 1000, "command lead"),
        (audio_offset_ms, -1000, 1000, "audio offset"),
        (max_late_ms, 1, 2000, "late threshold"),
    ):
        if type(value) is not int or not low <= value <= high:
            raise DirectorError(f"{name} must be {low}–{high} ms")
    if type(start_delay) is not int or not 0 <= start_delay <= 60:
        raise DirectorError("start delay must be 0–60 seconds")
    if steam_markers:
        if marker_shortcut is None:
            raise DirectorError("--steam-markers requires --marker-shortcut (e.g. Ctrl+F8); no shortcut sent")
        shortcut_events(marker_shortcut)
    elif marker_shortcut is not None:
        raise DirectorError("--marker-shortcut requires --steam-markers")
    prepared = load_prepared(directory)
    if prepared.opening_pose:
        # Ensure even a negative first speech cue can be dispatched on time.
        # Extend only temporary playback silence, never the prepared WAV.
        needed = math.ceil((command_lead_ms - audio_offset_ms + 50)
                           * prepared.rate / 1000) - prepared.cues[0].target
        prepared = replace(prepared, preroll=max(prepared.preroll, needed))
    bridge = FileBridge(mailbox, timeout=1)
    # Prevent cooperating director takes from overlapping. Diagnostic clients
    # still use their own per-request lock; do not run them during recording.
    with (mailbox / ".take.lock").open("ab") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise DirectorError("another director take is active") from exc
        logdir = directory / "takes"
        logdir.mkdir(exist_ok=True)
        logpath = logdir / f"{uuid4().hex}.jsonl"
        with logpath.open("x", encoding="utf-8") as log:
            def emit(event, **fields):
                log.write(json.dumps({"event": event, "host_monotonic": time.monotonic(),
                                      **fields}, ensure_ascii=False) + "\n")
                log.flush()

            emit("start", command_lead_ms=command_lead_ms, audio_offset_ms=audio_offset_ms,
                 max_late_ms=max_late_ms, source="authored", steam_markers=steam_markers,
                 start_delay_seconds=start_delay, marker_shortcut=marker_shortcut,
                 playback_preroll_samples=prepared.preroll)
            try:
                with PipeWirePlayer(prepared) as player:
                    markers = SteamMarkers(marker_shortcut) if steam_markers else None
                    if start_delay:
                        emit("start_delay", seconds=start_delay)
                        print(f"Starting in {start_delay} seconds. Focus the game now.", flush=True)
                        time.sleep(start_delay)
                    perform(prepared, bridge, player, emit, command_lead_ms=command_lead_ms,
                            audio_offset_ms=audio_offset_ms, max_late_ms=max_late_ms, markers=markers)
            except (Exception, KeyboardInterrupt) as exc:
                detail = str(exc) or type(exc).__name__
                emit("aborted", error=detail,
                     warning="in-flight game request may have executed; inspect state before retry")
                raise DirectorError(f"take aborted; log: {logpath}: {detail}") from exc
            emit("complete")
        return logpath
