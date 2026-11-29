# Desktop studio (initial implementation)

Three performance stages: scenario → narration → recording; independent fourth tab for existing movie narration. Linux host, no compiled mod or Distrobox. Python's Tk/ttk provides the UI (host Python may need a matching tkinter package). The existing CLI remains usable. The desktop app is intentionally not a game UI.

From the checkout run:

    python -m pioneer_director.gui

For TTS use a separate Python 3.11 or 3.12 environment if available (the host's 3.15 may not have compatible neural inference wheels). Create .venv-tts in user space with uv and install the repository's requirements.txt:

    uv python install 3.12
    uv venv --python 3.12 .venv-tts
    uv pip install --python .venv-tts/bin/python -r requirements.txt
    .venv-tts/bin/python -m pioneer_director.tts --check

requirements.txt is the source of truth for the Linux x86_64 CPU narration environment and selects a CPU-only PyTorch build. Tkinter and PipeWire remain host dependencies; optional ASR remains separate. The file pins direct model dependencies but is not a complete transitive lockfile. Verify installation on this host. Kokoro may need its English G2P dependencies and model weights on first run. Do not install system packages, modify the host OS or download large model weights without user approval. Select the exact TTS Python interpreter in the UI. Kokoro uses CPU, defaults to bm_george, speed 1.0 and four threads. See https://github.com/hexgrad/kokoro and https://huggingface.co/hexgrad/Kokoro-82M . Actual installation/inference has not yet been verified.

Stage 1: open/save a text scenario, insert pose tags and pauses, validate. The example button loads the repository example with an optional silent opening pose 0. Only the opening may be silent. The scenario remains authoritative.

Stage 2: generate speech per spoken phrase with real PCM segment boundaries; use Listen to audition, adjust speed/voice/gaps and regenerate. Explicit pauses are minimums; the source WAV and cue artifacts are saved in unique output/studio directories. No eSpeak fallback. Alternatively import an existing PCM WAV with reviewed anchor JSON (physical scenario line numbers). Approve the current narration before starting a performance. All four tabs are always accessible, regardless of scenario validity or approval. Only actions requiring valid inputs check prerequisites. Editing the scenario or synthesis settings requires regeneration/import and approval. The worker process exits before approval; no model inference occurs during gameplay. Avoid simultaneous game and TTS operation.

Stage 3: compose the shot and start Steam recording manually. Set the existing Proton mailbox directory, optional Steam shortcut (default field Ctrl+F8; markers off by default), and focus countdown. Start performance, switch focus to game manually. The existing guarded CLI handles pose timing, audio and take logs. Stop sends SIGINT to the scheduler. It does not stop Steam recording. An in-flight game request may already have executed. No UE4SS update required.

Limitations for the original performance workflow: no per-line regeneration UI yet, no waveform editor, no automatic game launch or recording control, no persistent project settings, no audio-only ASR UI yet, no exact audio presentation clock. The UI and real Kokoro backend need a host smoke test; portable tests use synthetic PCM, not neural inference. UI layout is not yet visually verified. Keep the CLI and prior verified bridge unchanged.

CLI worker can also be invoked directly:

    .venv-tts/bin/python -m pioneer_director.tts examples/FILN_Intro.txt --voice bm_george --threads 4 --output output/filn-intro

### Narration diagnostics

Use **Check TTS** to test the selected interpreter's dependency imports without loading the model. Generate narration reports the interpreter, dependency imports, model initialization and each phrase in the visible log, with an elapsed-time status. Failed workers display their actual error and log path. From a terminal, run the exact selected interpreter with `-m pioneer_director.tts --check`. Passing the dependency check does not prove that model weights are cached or that real synthesis succeeds. No system package changes or automatic installs are performed.

The English spaCy tagger is explicitly installed by requirements.txt and validated by Check TTS before model initialization. This avoids runtime installation inside Misaki. If an older environment already attempted an automatic download, reinstall requirements.txt and retry in a new worker process. The task log is scrollable and remains visible below the tabs; dialogs show only a concise error summary. Full tracebacks remain in output/studio/*.log.

See [Movie narration](movie-narration.md) for the independent fourth tab, individual WAV assets and timestamped movie export.
