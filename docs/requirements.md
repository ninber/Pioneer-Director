# Goals and functional requirements

Status: design baseline, not implementation evidence. MUST denotes a project constraint or intended acceptance requirement. SHOULD denotes a preferred design. Later features are not release promises.

## Product definition

An external director for filming Satisfactory performances. The user composes a shot manually, supplies a script and narration, and runs a repeatable take. The Pioneer performs actions using actual game functions while speech and recording cues stay synchronized.

## Hard boundaries

- R01: No custom compiled game mod, native plugin, Unreal build pipeline or Blueprint asset creation is required.
- R02: Pose changes MUST use callable game functions (or the same reflected game-side operation as the UI), not a sequence of mouse clicks or keystrokes. A keyboard shortcut for Steam markers is acceptable.
- R03: All scene parsing, scheduling, speech preparation, editing exports and configuration MUST remain external. An interpreted in-process bridge may be used exclusively for minimal game access.
- R04: The game must not require an additional in-game interface. The recording MUST be possible with Photo Mode UI hidden. The tool must not deliberately alter saved factory state.
- R05: Standalone repository, no FILN runtime dependency. The FILN intro is an example only.
- R06: Local single-player use. No gameplay automation, remote control service, public network listener or mandatory online TTS. The user starts and stops a take explicitly.
- R07: Unsupported operations MUST fail explicitly with evidence. Do not claim a working pose, animation, marker or game build based on a stub, guessed function or successful unit test.

- R08: An authored scenario is authoritative. Preserve every explicit pose ID and order; semantic inference must never override it. Prerecorded audio is primary; live voice and automatic pose generation are future options.

## MVP functionality

| ID | Requirement | Acceptance |
| --- | --- | --- |
| F01 | Read a UTF-8 text scene with inline pose commands and narration. | Example scene parses into seven ordered pose cues and seven spoken segments; invalid syntax reports line and reason. |
| F02 | Discover and map Photo Mode pose numbers to validated game operations. | At least three nonadjacent poses can be invoked directly, in arbitrary order, with the UI hidden; compare against manual pose selection. |
| F03 | External control interface with game-thread execution and results. | Each command receives a correlated result or bounded timeout; unavailable Photo Mode, stale objects and out-of-range poses are rejected. |
| F04 | Prepare narration before recording. | Imported WAV with authored/aligned cue times works; optional local TTS creates WAV and actual segment timings. Do not infer timings from character count. |
| F05 | Audio-driven scene playback. | Pose changes follow the actual playback clock; signed gesture offsets are configurable; no cumulative timer drift. |
| F06 | Preflight, start, stop and repeat takes. | Invalid scenes cannot start; stop cancels queued commands and audio; a new take cannot consume old commands. |
| F07 | Optional Steam markers. | Ctrl+F12 (or user-configured shortcut) is sent after the matching pose is confirmed, when Steam recording is active and supported. Failure is nonfatal by default and recorded. |
| F08 | Portable outputs. | Export narration WAV, planned and actual cue JSON, SRT captions and execution log for editing. |
| F09 | Clean operation. | No routine global scanning or broad hooks during recording; no unsolicited game input or automatic game launch/exit. |
| F10 | Reproducibility and diagnostics. | Report game/bridge versions, capability map, timing errors and execution results per take; preserve audio and logs if a take fails. |

## Script format (proposed v1)

Each nonblank line begins with an asterisk-delimited command, optionally followed by spoken text. Pose cue is mandatory for the initial example, but narration-only and explicit pause/marker lines may be supported as documented extensions. UTF-8 punctuation is preserved. Photo Mode UI IDs are integers 0–30 per the [wiki](https://satisfactory.wiki.gg/wiki/Photo_Mode#Pioneer_poses); runtime mapping and support are still to be verified.

```text
*Pioneer Pose 1* Welcome, Pioneer!
*Pioneer Pose 24* Managing dozens of individual truck routes can be a time-consuming task.
*Pause 0.5*
*Pioneer Pose 26* Sometimes it's frustrating.
```

Proposed extension commands: Pause (seconds, nonnegative), Marker (optional label), Look At Camera, Head Rotation, Pioneer Rotation, Play Animation, Camera Position/Rotation/FOV and Hide UI. Only implement after verifying underlying game capabilities. Avoid inventing API names. Unknown/unsupported commands fail validation; they are never silently ignored. Commands are data, not executable code.

Initial parser rules: normalize line endings, ignore empty lines, preserve narration verbatim after trimming outer whitespace, reject malformed tags, report line numbers. No arbitrary Lua or shell expressions in scene files.

## Timing and audio

- Narration is prepared once before the take; voice, speed, sample rate and audio source are recorded.
- Use actual rendered segment lengths or validated word/phoneme alignment. Preserve intentional gaps. Imported continuous audio requires an explicit cue sheet or alignment step.
- A pose can lead a phrase by a configurable amount (initial experiment: 250 ms, not a fixed requirement).
- Do not pause or stretch narration silently to conceal missed game cues. If the first pose needs lead time, pre-roll before speech begins.
- The first usable version can use static poses. Smooth blending, dynamic gestures and word-level cues are conditional enhancements, not blockers for a useful static-pose tool.
- Keep narration as a separate lossless track regardless of whether the recorder captures it. Verify game recording routing or add narration in post.

## Later functionality

Consider camera paths, existing emotes/animations, head orientation, look-at-camera and cue anchors inside sentences only after direct pose calls and reliable audio synchronization are proven. Avoid building a video editor, animation authoring environment, cinematic engine or extensive configuration UI. Steam integration beyond the shortcut is optional.

## Definition of a usable MVP

The user can record the sample seven-pose FILN introduction in one take, with hidden Photo Mode UI, without manually clicking pose controls between lines. The voice and cues remain aligned, the actual take is logged, and a second take produces the same command order. If direct hidden-UI control cannot be proven, the project remains blocked rather than falling back to a compiled mod or fragile UI macro.
