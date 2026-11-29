# Research and implementation roadmap

This is an ordered feasibility-first plan, not an implementation report. All milestone gates remain open; a partial M2 offline skeleton is now present. Do not add features just because they appear in this document; establish the smallest working path first.

## M0 — Direct game control (blocking)

- [ ] Identify installed Satisfactory build, UE4SS version and Proton configuration. Verify loader startup in a disposable local test environment; do not alter the user's production save.
- [ ] Open Photo Mode and inspect relevant runtime objects, properties and reflected function signatures.
- [ ] Trace manual pose selection and record actual callable function, required target and parameters, user-facing number to internal value mapping and context lifetime.
- [ ] Call the discovered operation directly on the game thread. Select three nonadjacent poses in arbitrary order while Photo Mode UI is hidden. Verify visually and via observable state where possible.
- [ ] Verify no unintended menu opening, camera movement, gameplay/save changes or sustained performance degradation. Test exit/re-entry and stale handles.
- [ ] Check whether the game already blends transitions; determine whether static poses suffice. Do not implement custom animation blending for this milestone.

**Gate:** record exact environment, commands, outcomes and screenshots/video/log evidence. If no reflected operation is accessible or the loader fails, document the blocker and candidate noncompiled alternatives. Do not substitute mouse macros, an invented UFunction or a compiled mod and call M0 successful.

## M1 — Minimal external bridge

- [ ] Evaluate an existing UE4SS bridge versus a small purpose-built Lua mailbox; select the simplest compatible, auditable local option.
- [ ] Prove host/Proton shared-directory access, game-thread execution, capability and state checks, correlated results and bounded timeout.
- [ ] Test invalid IDs, Photo Mode exit, stale sessions, duplicates, cancellation and game disconnect.
- [ ] Compare frame pacing with bridge idle and active; remove broad discovery hooks from normal playback.

**Gate:** an external CLI can run a three-pose test without mouse/keyboard manipulation of Photo Mode; each operation is verified or explicitly rejected.

## M2 — External scene and narration preparation

- [ ] Verify initial parser and validation for the sample scene (skeleton implemented). Keep parser and cue data independent from the game adapter.
- [ ] Support imported WAV plus cue sheet first; optional local TTS adapter can generate audio and exact segment durations.
- [ ] Build sample-aligned cue timeline with pauses and configurable gesture lead.
- [ ] Export WAV, SRT and planned JSON. Test invalid syntax, unsupported IDs, Unicode, timing boundaries and empty scenes.
- [ ] Keep generation separate from live recording; cache/reuse prepared narration.

**Gate:** the example scene produces seven ordered spoken segments and seven pose cues without the game running. Portable tests alone do not prove game integration.

## M3 — Synchronized recording take

- [ ] Implement audio-clock-driven scheduler, preflight, pre-roll, strict failure/abort, actual timing log and repeatable session handling.
- [ ] Integrate optional Steam marker shortcut; verify recording and focus behavior on target desktop. Confirm which audio sources Steam captures.
- [ ] Record the full FILN example with hidden UI. Compare actual visible pose transitions and speech against cue targets using recorded frames/audio.
- [ ] Repeat at least three takes, including variable FPS and simulated missing/late responses; record maximum and typical errors rather than assuming zero drift.
- [ ] Document the minimal user workflow, dependencies, setup and troubleshooting based on tested behavior.

**Gate:** a repeatable single-take introduction with all seven confirmed poses, intelligible narration, no manual pose intervention and usable editing artifacts. Steam marker failure must be reported independently and must not prevent an otherwise useful take.

## M4 — Conditional improvements

Only after the MVP:
- [ ] Optional audio-only semantic pose selection using the reference catalog; never override authored scenarios.
- [ ] Optional real-time microphone interpretation, outside the primary workflow.
- [ ] Explore exposed existing animations/emotes, natural pose transitions and look-at-camera.
- [ ] Explore word-level anchors and gesture anticipation.
- [ ] Explore camera settings and paths using game functions, where supported.
- [ ] Consider Windows and alternative recording tools if demand justifies them.

## Open decisions and blockers

| Item | Current status |
| --- | --- |
| Actual Photo Mode object, function, pose indexing | Unknown — M0 blocker |
| Hidden UI direct-call behavior | Unknown — M0 blocker |
| UE4SS compatibility with installed game and Proton | Unknown — M0 blocker |
| Smooth transition/animation support | Unknown — optional |
| Shared-file transport and Lua I/O | Proposed — verify M1 |
| Existing bridge suitability | Unverified — do not depend on it yet |
| TTS engine and alignment | Kokoro candidate; imported audio baseline |
| Audio latency and Steam capture routing | Unknown — measure M3 |
| Steam marker delivery | Shortcut candidate; verify M3 |
| License/distribution | Undecided by owner |

## Research references

Starting points, not proof of Satisfactory compatibility:

- [UE4SS documentation](https://docs.ue4ss.com/) and [UE4SS source/releases](https://github.com/UE4SS-RE/RE-UE4SS): reflected functions, Lua API and runtime tooling.
- [Satisfactory modding documentation](https://docs.ficsit.app/): game build and modding context; no SML dependency is planned.
- [Kokoro](https://github.com/hexgrad/kokoro): candidate local text-to-speech.
- [Steam Game Recording](https://store.steampowered.com/gamerecording): recording and markers.
- [Steamworks Timeline API](https://partner.steamgames.com/doc/api/ISteamTimeline): optional reference only; direct integration is not required.
- [FFmpeg](https://ffmpeg.org/): optional editing and audio alignment.
- [ydotool](https://github.com/ReimuNotMoe/ydotool): optional Linux input for the Steam shortcut, not for pose control.

When implementing, record source links, versions, actual game symbols, experiment steps, observed outputs and limitations in a dated research note under docs/. Update this roadmap from evidence. Never label an untested runtime behavior as implemented or verified.
