# Development skeleton

## Scope and priority

1. Authored scenario + existing narration: primary workflow. Never infer, reorder, substitute or suppress explicitly authored poses.
2. Audio-only prerecorded generation and the semantic catalog: optional later workflow.
3. Live microphone interpretation: future research, not MVP.
4. TTS: optional; existing recordings are first-class inputs.

## Run locally (host; no game SDK)

Python 3.11 or later. From the repo root:

    python -m unittest discover -s tests -v
    python -m pioneer_director validate examples/FILN_Intro.txt

For a real recording, use PCM WAV. To convert another format:

    ffmpeg -i narration.mp3 -c:a pcm_s16le narration.wav

Optional ASR setup in a virtual environment:

    python -m venv .venv
    source .venv/bin/activate
    pip install -e '.[asr]'
    python -m pioneer_director prepare examples/FILN_Intro.txt --audio narration.wav --asr --output output/take-001

CPU is default; --device cuda is optional and requires compatible CUDA/cuDNN dependencies. First run may download model weights. Actual model execution has not been verified here.

The baseline aligner requires the complete recognized transcript to match normalized scenario text in order. It does not guess mismatches, including misrecognized acronyms or additional words. A real recording can instead use manually reviewed anchors (JSON array, physical script line numbers, seconds from start of source audio):

    python -m pioneer_director prepare examples/FILN_Intro.txt --audio narration.wav --anchors anchors.json --output output/take-002

Each anchor has the shape {"line": 1, "start": 0.5, "end": 1.9}; supply one per spoken line. These numbers are examples, not measured narration. Pauses are minimum constraints, not audio edits. Default gesture lead is 250 ms; --lead-ms accepts a signed integer.

Outputs: exact copied narration.wav, timeline.json with sample indices and audio hash, anchors.json and subtitles.srt. Prepared data is NOT runtime verification. An experimental live scheduler now exists; see [playback instructions](playback.md). Optional Steam marker shortcuts are implemented but not yet verified in the Steam timeline. No automatic semantic selector or real-time processing is implemented.

## Next steps

M0 pose access and the initial guarded scheduler passed live host tests; recorded audiovisual timing and optional Steam markers still need validation. Improve ASR alignment against real recordings (confidence, acronyms, word boundary errors, user review). Implement bridge transport and scheduler only against verified game symbols. The current tests use synthetic audio and supplied timestamps; they do not demonstrate real ASR or game compatibility.
