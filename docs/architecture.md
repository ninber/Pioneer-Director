# Architecture and synchronization

Status: proposed architecture. All game-facing behavior is unverified until tested against a real game build.

## Components

```mermaid
flowchart TD
    Scene[Text scene] --> Prepare[External Python preparation]
    Audio[Imported WAV or local TTS] --> Prepare
    Prepare --> Timeline[Prepared audio and cue timeline]
    Timeline --> Director[External director / audio clock]
    Director --> IPC[Local command and result transport]
    IPC <--> Bridge[Minimal interpreted UE4SS Lua bridge]
    Bridge <--> Game[Photo Mode game functions]
    Director --> Playback[Audio playback]
    Director --> Steam[Optional Steam marker shortcut]
    Director --> Export[WAV / SRT / JSON / execution log]
```

The host is responsible for all high-level logic. UE4SS is a candidate prebuilt loader, not a custom compiled project deliverable. A small Lua adapter runs inside the process only to discover objects, validate context, invoke game operations on the game thread, and report results. There is no in-game editor or direct dependency on FILN, SML, an Unreal build or a cooked asset.

## Platform

First target: Linux host (Bazzite, KDE/Wayland), Steam/Proton game process. Host Python, local WAV playback (PipeWire-compatible backend), optional Kokoro or other TTS, optional FFmpeg for postproduction. Steam shortcut injection on Wayland may need a user-authorized input mechanism such as ydotool; verify focus, permissions and recorder configuration. No global root service should be required for the core pose path. Windows can be considered later.

## Bridge and game adapter

Candidate UE4SS APIs: reflected object discovery, property inspection, hook-based discovery, game-thread execution. Consult the actual installed UE4SS version. None of the proposed Director command names are actual Satisfactory UFunction names.

During research, inspect the Photo Mode object/controller and trace manual pose selection. Identify the real target object, function signature, indexing, required state and observable result. Prefer the existing game operation over writing isolated properties; verify that the visible skeletal pose actually changes. Resolve or cache handles only for the current Photo Mode session and invalidate on exit, world change or destruction.

The production bridge should expose a small allowlist, initially ping/capabilities, get-state and set-pose, plus cancel/session cleanup. Execute game operations on the game thread, never block it waiting for host I/O. Bound poll frequency and queue length; avoid broad hooks, unbounded loops and global object scans during takes. Disable diagnostic hooks after discovery. No remote endpoints or arbitrary code execution in normal playback. Do not require a persistent external server.

A pre-existing bridge may accelerate experiments if compatible, but must be reviewed for local-only operation, reliability and scope before adoption. A small shared-directory JSON mailbox is the preferred initial transport candidate because the host and Proton can access common files without a new network service. Actual path mapping, Lua I/O support and polling behavior are to be tested.

## Proposed IPC contract

Use a per-run session ID and unique request ID. Exchange UTF-8 JSON via atomic write-then-rename where supported, unique filenames and bounded timeouts. The host owns the request queue; the bridge writes responses. A new session ignores stale files. Duplicates must not execute again; reject expired, unknown or unsafe requests. Keep the mailbox in a user-private directory.

Illustrative request (not implemented):

```json
{
  "protocol": 1,
  "session_id": "take-001",
  "request_id": "cue-003",
  "command": "set_pose",
  "args": {"pose": 26}
}
```

Illustrative response:

```json
{
  "protocol": 1,
  "session_id": "take-001",
  "request_id": "cue-003",
  "status": "ok",
  "observed": {"pose": 26}
}
```

Use distinct states for accepted, executed, observed and failed where the game exposes them. A function call returning without error is not sufficient proof of visible pose change. Acknowledgment means the documented observed state was verified; where verification cannot be done programmatically, mark that limitation and require visual evidence before accepting the capability. Host timestamps measure command round-trip; do not subtract game and host clock readings unless their clocks are calibrated.

## Narration and master clock

The preparation stage emits a continuous WAV and a cue sheet with sample-index-derived or aligned speech start/end times. Segment-by-segment TTS is an easy baseline; verify natural prosody at joins. A continuous TTS recording with word timestamps or forced alignment is a later option. Imported speech is equally valid; local TTS is replaceable.

During playback use the audio backend's consumed/presented sample position when available, accounting for output buffering. A calibrated monotonic playback clock is a fallback with documented limitations. Do not use chained sleep intervals as the time authority. The script timeline is immutable for a take.

For a phrase starting at audio time S, with gesture lead L and calibrated command latency D, the target visible pose time is S - L; issue the command at approximately S - L - D. Allow pre-roll for negative times. A configurable lead of 250 ms is a starting experiment only.

Initial schedule example (illustrative, not measured):

| Event | Audio timeline |
| --- | ---: |
| Send pose command | 1.700 s |
| Desired visible pose (lead 250 ms) | 1.750 s |
| Phrase begins | 2.000 s |
| Phrase ends | 4.600 s |

Use observed results to measure late or failed cues, not to shift later narration automatically. The first pose must be established before starting playback. In strict mode, a timeout, unsupported operation or excessive lateness aborts the take and stops audio. A future cue must never silently run against the wrong scene state. Optional best-effort mode, if added, must mark misses visibly in exported logs. Manual stop has priority.

Proposed initial acceptance targets: measure and report absolute cue error; aim for confirmed pose commands within 100 ms of intended cue time and recorded speech/gesture relationship within 150 ms after calibration under normal load. These are engineering targets, not observed capabilities; validate against actual recorded video/audio frames. Test under variable FPS and repeated takes.

## Steam recording and audio routing

Steam Game Recording is optional. The user starts recording before the take. Send the configured Add Timeline Marker shortcut (commonly Ctrl+F12) after confirmed execution; log its dispatch time, not an unverified claim that Steam accepted it. Confirm overlay/recording behavior manually in the feasibility test. A shortcut marker is an editing aid, not a clock source. Direct Steamworks Timeline calls are not required.

Host narration may be absent from a game-only recording. Always export WAV and SRT. Verify PipeWire/Steam capture routing or combine game recording and WAV during editing. Avoid forcing global audio routing changes. Use a pre-roll reference cue, logged take start and optional sync beep if needed for post alignment.

## Proposed outputs and repository layout

```text
pioneer_director/    # future external CLI, parser, audio, scheduler, transport
bridge/              # future minimal Lua adapter and discovery scripts
examples/            # scene examples
docs/                # requirements, design, research evidence
tests/               # portable tests + explicit runtime test instructions
output/<take-id>/    # local generated artifacts, not committed
    narration.wav
    timeline.json
    subtitles.srt
    execution.jsonl
```

Timeline entries should include line/cue ID, pose, phrase, audio start/end, intended pose time, dispatch and acknowledgment timing relative to take start, observed status, marker dispatch result and failure reason. Preserve planned vs actual times. Logs may include the user's script, but must remain local. No credentials, model binaries, game assets or saves belong in source control.

## Failure and cleanup

Preflight bridge connectivity, game version, Photo Mode context, cue support, audio format and recording options. Abort if the game exits, Photo Mode is closed, session changes or a critical command times out. Stop audio, cancel outstanding work, invalidate the session and release bridge state. Do not terminate the game, change save files or automate menus as a hidden recovery. Record incomplete takes as incomplete. Restore only temporary settings actually changed by the tool where safe; do not overwrite user changes.
