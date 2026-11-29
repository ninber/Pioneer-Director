# Movie narration

Use the fourth tab for an existing tutorial or other video. No Satisfactory, FILN or UE4SS connection is required. Host tools: mpv (video playback in a separate window via private local IPC), ffprobe (inspect input), FFmpeg (mux video and narration), pw-play (listen to individual WAVs). Check their availability with command -v; no automatic package installation, reboot or game restart. TTS uses the existing .venv-tts and requirements.txt, CPU and the selected voice (bm_george by default).

1. Open video. A project.json is created under output/studio/movie-<id>/ and edits are saved automatically when applied or switching lines. Open project to continue later. The source video remains untouched.
2. Use Play / pause and Mark current position (pauses video and reads actual mpv time), left-click timeline to seek (click near a marker to select it), right-click timeline to add a marker, or type a timestamp and Add at time. Manual timestamps accept seconds, MM:SS.mmm or HH:MM:SS.mmm. Double-click a line to seek to it. Use playhead moves the selected line to the current video position. Colored blocks show generated clip lengths; red blocks indicate a conflict.
3. Select a marker and enter narration in the text box. Edit its start time, voice or speed; Apply line saves it. New lines inherit the Narration tab's voice and speed. Alternatively import a UTF-8 text file with one timestamp | narration per line, e.g.:

       00:00:03.500 | Open the logistics station.
       00:00:12.000 | Select the requested resource.

4. Generate missing renders only missing/changed text and voice/speed combinations. Regenerate line forces only the selected line. Listen to line auditions its WAV. Moving timestamps does not invalidate audio; older versions are retained in phrases/. Empty markers are permitted while editing but generation/export reports missing text. Overlapping clips and clips beyond the video duration must be corrected before export, never silently moved, truncated or time-stretched.
5. Export WAV/SRT creates a full-length narration WAV with sample-aligned silence and matching subtitles. Render movie & preview also muxes a new narrated.mkv using the source video stream without re-encoding it and an AAC audio mix. Original audio relative volume is 0–1 (0 = mute, 0.25 default); only the first original audio stream is mixed, with fixed gain to leave headroom. Original video/audio files are never changed. The preview is opened in the separate mpv window. Each export is kept in a new exports/<id>/ directory; Open last export opens the folder. Previous exports remain available on disk.

Project layout:

    project.json
    phrases/<line-id>-<text-and-voice-hash>.wav
    exports/<id>/narration.wav
    exports/<id>/narration.srt
    exports/<id>/narrated.mkv

The original scenario narration worker now also saves prepared/phrases/NNN_poseXX.wav and a manifest while retaining the combined narration.wav. Existing prepared takes remain compatible. No separate TTS installation for the movie tab.

This is an initial implementation. The preview is a separate mpv window rather than an embedded editor, and mixed preview requires rendering a new export. Timeline markers are not a multitrack NLE; no drag resize, waveform, automatic ducking, subtitle burn-in or multiple original audio-track mixing yet. Video duration and stream indices come from ffprobe; unusual input timestamp offsets, discontinuities, HDR/codec/container combinations and exact A/V mux timing require real-video validation. Source changes detected by size/mtime cause export rejection. Real mpv/KDE behavior and GUI layout require host testing.

References: https://mpv.io/manual/stable/ and https://ffmpeg.org/ffmpeg-filters.html .

## Numbered markers and timing conflicts

Every marker has a persistent number (#1, #2, …), independent of its time or text; numbers are never reused after deletion. Older projects acquire numbers in source-time order. The source timeline remains unchanged when exporting retimed video. A selected line displays its actual synthesized duration, available time and overrun, including the final line's remaining movie time. Shorten text and regenerate the line to keep the original video speed. Alternatively use **Stretch video to fit**, which asks for confirmation and stores an explicit extension of the source interval from that marker to the next marker (or end). Reset stretch removes it. Moving/editing other markers may change the interval; review approved extensions after such edits. Later output times shift by the accumulated extensions, while source timestamps and audio cache keys stay fixed. Exports include timing.json with both coordinates. Retimed export re-encodes video with libx264 and VFR timestamps (no interpolation), and stretches the original soundtrack with pitch-preserving atempo, then mixes the unchanged voice clips. Standard non-retimed export still copies video. Exact presentation is frame-granular and depends on source timestamps; HDR/odd timebases and real footage require verification. WAV/SRT exports with extensions are for the retimed timeline, not the untouched source video.

## Write tutorial narration in Stages 1–2

Plain text is accepted in the Scenario editor, one phrase per nonempty line. Generate narration automatically inserts numbered tags (#1 text, #2 text, etc.); keep these tags when editing to preserve mappings. Pose-tagged scenarios remain strictly validated. Stage 2 generates separate WAVs and a listening track; Approve opens Stage 4 for tutorials. Open the video and choose Use Stage 2 narration (or Open narration bundle to reopen saved prepared/tutorial.json bundles). New tags are unplaced until assigned a timestamp. Right-click the timeline, Mark current position or Add at time assigns the selected unplaced tag, or the next unplaced tag if none is selected. Use playhead or the selected time field edits existing tags. Reimport updates matching numbers and retains timestamps and extensions; unrelated tags are not deleted. Export refuses unplaced lines. No game connection or dummy poses are needed. Save the numbered script if you want to edit and regenerate later. Stage 3 still requires a real pose script.
