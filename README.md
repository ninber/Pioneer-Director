# Pioneer Director

**Scripted performances and narration for Satisfactory's Photo Mode.**

Pioneer Director is a proposed external, script-driven filmmaking tool for Satisfactory. It turns a human-readable scene script into a coordinated performance by the Pioneer, with English narration, timed poses and gestures, and recording markers.

**Status:** offline preparation and verified Photo Mode control; guarded playback passed a live spoken fixture; recorded audiovisual sync remains unverified. ASR remains unverified.

## Why

Creating a narrated demonstration should not require manually switching poses, operating menus, recording each line separately, or matching speech to video in an editor. The initial use case is a presentation of [FicsIt Logistics Network (FILN)](https://github.com/ninber/FicsItLogisticsNetwork), but Pioneer Director must remain an independent tool usable with any factory or mod demonstration.

## Goals

- Invoke existing game functions directly to control the Pioneer in Photo Mode, including with its UI hidden. Mouse/keyboard macros are not an acceptable primary mechanism for pose changes.
- Keep scene interpretation, timing, audio, recording coordination and configuration outside the game.
- Require no custom compiled mod, Unreal SDK, Blueprint authoring, SML packaging or game rebuild. A minimal interpreted UE4SS Lua bridge is a candidate, subject to runtime verification.
- Synchronize changes to real narration timing, not estimated reading speed. A helmeted Pioneer needs speech-to-gesture synchronization rather than facial lip sync.
- Provide reproducible takes, optional Steam recording markers and independent editing artifacts.
- Prefer local operation, a simple CLI, user-supplied audio and optional local speech synthesis. No compulsory cloud account or in-game editor.

## Intended workflow

1. Write a plain-text scene.
2. Prepare narration from a local TTS engine or imported audio.
3. Resolve narration and cue timings; validate the scene against available game capabilities.
4. Enter Photo Mode, compose the shot and start a recording.
5. Run the external director. It invokes game functions and coordinates the performance with the audio clock.
6. Review the recording, subtitles, cue log and narration track. Repeat the take if necessary.

### Example

```text
*Pioneer Pose 1* Welcome, Pioneer!
*Pioneer Pose 24* Managing dozens of individual truck routes can be a time-consuming task.
*Pioneer Pose 26* Sometimes it's frustrating.
*Pioneer Pose 3* But what if your transportation network could manage itself?
*Pioneer Pose 5* Introducing FicsIt Logistics Network — an automated transportation system for your growing factory.
*Pioneer Pose 6* Instead of assigning vehicles to fixed routes, you simply tell the network where resources are available and where they are needed.
*Pioneer Pose 19* The dispatcher takes care of the rest.
```

Pose numbers are author-selected examples, not verified engine identifiers. The exact mapping must be discovered and checked in-game.

Initial offline CLI (requires Python 3.11+; see development guide for setup):

```bash
python -m pioneer_director validate examples/FILN_Intro.txt
python -m pioneer_director prepare examples/FILN_Intro.txt --audio narration.wav --asr --output output/take-001
python -m unittest discover -s tests -v
```

## Priority

An authored scenario always takes precedence over inferred gestures. Existing narration is the primary audio input. Automatic pose selection without a scenario, live microphone processing and optional TTS are later extensions. The game bridge is verified for direct pose calls; the guarded scheduler completed a live spoken fixture; recording-based sync and optional Steam markers remain unverified.

## Planned functionality

| Initial proof of concept | Later, only if useful and supported |
| --- | --- |
| Direct pose calls with hidden Photo Mode UI | Head and body orientation, look-at-camera |
| External command/acknowledgment transport | Existing animations, smooth transitions if exposed |
| Text scene parser and prepared audio | Word-level cues, optional camera choreography |
| Audio-clock-driven cue scheduler and abort | Reusable shots and camera paths |
| Cue logs and SRT subtitles | Editing integrations beyond portable exports |
| Optional Steam timeline shortcut after confirmed cue | Direct Steam Timeline integration only if justified |

## Documentation

- [Goals and functional requirements](docs/requirements.md)
- [Architecture and synchronization](docs/architecture.md)
- [Research and implementation roadmap](docs/roadmap.md)
- [Existing narration alignment and automatic pose selection](docs/audio-driven-poses.md)
- [Development and local CLI](docs/development.md)
- [Experimental live playback](docs/playback.md)
- [Pose catalog reference](docs/pose-catalog.md)
- [Example scene](examples/FILN_Intro.txt)

## Target environment and boundaries

Initial target: Satisfactory on Steam under Proton, on Linux (Bazzite/KDE Wayland). Windows support may follow, but is not a prerequisite for the first usable version. UE4SS compatibility, actual callable game functions, hidden-UI behavior, animation transitions and recording behavior are all research items. No multiplayer automation, factory gameplay automation, save modification or FILN dependency is planned.

The tool is unofficial and not affiliated with Coffee Stain Studios or Valve. No license choice is implied by this planning document; select a license explicitly before distributing implementation code.

## Desktop studio

Run `python -m pioneer_director.gui` for the initial three-stage desktop workflow (scenario, narration approval, recording). Kokoro CPU speech synthesis defaults to `bm_george` and runs in a separate worker; the recording process uses prepared WAV only. See [setup and limitations](docs/studio.md). Host UI and real TTS still require verification.

Install the optional CPU narration dependencies in a separate Python 3.12 environment using `uv pip install --python .venv-tts/bin/python -r requirements.txt` after creating the environment. See the studio guide for the complete setup. Do not install them into system Python.

## Movie narration

The independent fourth studio tab adds timed voice-over to existing tutorial videos: place markers, edit timestamps, generate and audition separate WAVs, reuse clips, export WAV/SRT or mux a new narrated MKV. See [movie narration](docs/movie-narration.md). No running game required.
