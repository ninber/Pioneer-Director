# Existing narration to Pioneer poses

Research note — 2026-11-29. Proposed functionality, not a tested implementation. Existing game pose access remains the M0 prerequisite.

## Objective

Accept an existing voice recording (human or synthesized) as the source of truth for a performance. Do not require regeneration, manual timing entry or a custom compiled game mod. Preserve original speech and pauses. Produce a deterministic editable scene before recording, then execute it with the existing external director/bridge architecture.

## Priority

Authored alignment with prerecorded narration is the primary workflow. Automatic audio-only selection is optional and must never override a scenario. Live microphone generation is deferred. The initial implementation uses strict transcript matching, not fuzzy alignment; see the development guide.

## Input modes

1. **Authored alignment:** audio plus the existing pose-tagged scene. Match the spoken text to the scene's narration and preserve explicitly chosen poses. No TTS or LLM required.
2. **Automatic:** audio alone. Transcribe, segment, classify speech intent, select poses from the verified catalog and export a reviewable scene.
3. **Hybrid:** audio plus partial pose overrides or corrected transcript. Preserve explicit choices, suggest only missing cues.

Accept WAV first, optionally MP3/FLAC/M4A or a selected audio stream from video via FFmpeg. Keep source file untouched. Decode to a consistent playback WAV and separate analysis copy, preserving the time origin. Do not trim silence or modify speed unless explicitly requested and regenerate alignment if audio changes.

## Research and candidate tools

- [faster-whisper](https://github.com/SYSTRAN/faster-whisper): local ASR, word timestamps, optional VAD. Simple baseline; verify original-audio timestamp mapping when VAD is enabled.
- [WhisperX](https://github.com/m-bain/whisperX) and [paper](https://arxiv.org/abs/2303.00747): ASR followed by language-specific phoneme alignment; useful for improved word boundaries. Missing/unalignable words, proper nouns, numerals and long silence require explicit validation.
- [Montreal Forced Aligner](https://montreal-forced-aligner.readthedocs.io/en/latest/user_guide/index.html): alternative when the transcript is known; uses pronunciation dictionaries and acoustic models. Custom terms may need dictionary entries.
- [Gesticulator](https://arxiv.org/abs/2001.09326): research supporting both semantic and acoustic speech features in gesture generation. Continuous skeletal-motion generation is unnecessary for a finite game pose catalog.
- [Co-speech gesture review](https://doi.org/10.1111/cgf.14776) and [ExpressGesture](https://doi.org/10.1002/cav.2016): research context for rule-based, data-driven and database-matching approaches.

Recommend faster-whisper as the initial baseline and compare against WhisperX/MFA only when accuracy justifies extra dependencies. All analysis runs before gameplay, locally when models are installed. No online AI service required. Model download, licenses, CUDA/runtime compatibility and measured accuracy remain to be verified.

## Authored alignment algorithm

- Parse the scene and extract speech lines, keeping stable cue IDs and original pose tags.
- Transcribe the recording with word timestamps; normalize comparison text separately from displayed text (case, punctuation, number expansion, FicsIt/FICSIT and known acronyms).
- Match expected tokens to recognized tokens using monotonic sequence alignment; optionally refine boundaries with forced alignment on matched transcript spans.
- Derive phrase start/end from matched first/last words. Retain the recording's real gaps; explicit Pause directives are constraints to review, not permission to insert silence into imported speech.
- Detect omissions, additions, reordered or repeated lines, low alignment confidence and missing timestamps. Report the affected line and block strict preparation until corrected or manually anchored. Do not fabricate matches.
- Apply gesture lead and calibrated command latency using the audio-clock scheduler. Pre-roll for negative cue times.

## Automatic pose selection

Use the [wiki-based pose reference](pose-catalog.md) as an initial catalog; verify actual runtime IDs and appearances in-game. Each entry records verified game pose ID, screenshot or human description, semantic tags (greeting, questioning, explanation, frustration, presentation, conclusion, neutral, etc.), intensity, approximate hold duration and transition limitations. Do not assume example pose numbers have these meanings until visually verified. A neutral pose must also be verified.

Analyze recognized clauses/sentences with neighboring context, punctuation and optional acoustic features (relative energy, pitch contour, speech rate, pause length). Acoustic cues suggest emphasis or timing; they cannot reliably identify intent on their own. A lightweight deterministic rule classifier is sufficient for an initial prototype; optional local LLM (e.g. Ollama) may return structured intent and anchor word proposals. Validate all proposals against actual word timestamps and allowed pose catalog. Never accept arbitrary commands or timestamps invented by a model.

Choose the best allowed pose for each selected phrase, weighted by semantic match, continuity, repetition avoidance, available hold time and transition cost. Prefer holding a suitable pose rather than changing at every word; suppress very short/conflicting cues. If no good match, use verified neutral/current pose or mark for review. Initial minimum hold (e.g. 1.5–2 s) is a tunable heuristic, not a measured constraint. No custom skeleton animation or emotion inference claims.

For example, the FILN introduction may suggest greeting, concern, frustration, question, presentation, explanation and conclusion. Map these to actual pose IDs only after M0 catalog verification. When the user supplies the original seven pose numbers, retain them instead of guessing.

## Proposed CLI (not implemented)

    python -m pioneer_director prepare --audio narration.mp3 --scene examples/FILN_Intro.txt
    python -m pioneer_director prepare --audio narration.mp3 --auto-poses
    python -m pioneer_director play --prepared output/take-001

Preparation generates a reviewable scene, transcript with word times, cue timeline, SRT, original/decoded audio references and analysis report. Playback consumes the frozen result; ASR/LLM never run during the take. Export audio hash, catalog version, source of every cue (authored/automatic/override), word anchor, confidence, intended cue time and warnings. Repeated preparation should be reproducible or preserve the frozen generated plan. Manual edits need validation but must not require retranscription.

## Acceptance and sequencing

Add authored alignment after the M2 imported-audio/manual-cue baseline; automatic selection is an optional preparation-stage extension and does not block the first scripted take. Test with the original seven-line intro recorded naturally, including leading silence, pauses, varying speech speed, abbreviations and intentional deviations from the script. Compare matched phrase starts to manually annotated reference audio, report median and worst errors and missing matches. Initial target: phrase onset alignment within 150 ms for clear speech where feasible; measure rather than promise. Test repeated phrases, misrecognition and low-confidence fallback. Verify every generated pose against catalog, prevent rapid switching, preserve user overrides, and check recorded visible pose/speech relationship separately from alignment accuracy. If hidden UI pose access fails, document the game-side blocker; audio preparation can still be tested separately.

## Limitations

No actual narration file or pose inventory was supplied for this investigation, so no audio alignment, pose classification or game execution has been benchmarked. No claim of automatic natural body movement: available game poses may be static or have abrupt transitions. Automatic results are editable suggestions, not guaranteed expressive performances.
