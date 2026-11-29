# Playback and Steam marker acceptance for 1eb079e

- Pulled the requested revision by fast-forward. All 32 Python tests passed. The Lua bridge was unchanged from the previous acceptance run, and UE4SS was left running without a reload.
- Verified the interruption-message fix in the real CLI. SIGINT during the 15-second start delay returned exit status 2. Stderr and the take JSONL both included `KeyboardInterrupt`. The take logged no pose or audio events.
- Prepared the original FILN example with pose order `1, 24, 26, 3, 5, 6, 19`. Generated each line with eSpeak NG 1.52.0 (`en-us`), then joined the 22,050 Hz mono PCM segments with 100 ms initial silence, 1.2 s gaps and 1 s trailing silence. Segment boundaries supplied the manual anchors. These are generated clip bounds and may include voice-engine trailing silence. The 34.121-second source and prepared WAV matched SHA-256 `bbda1a978ecba936e4126eb127650f82fa53e566308431b5df0524c4189da635`. The local audio and prepared take are retained under `output/acceptance-1eb079e/prepared/`.
- Host package ydotool 1.0.4 provided both `/usr/bin/ydotool` and `/usr/bin/ydotoold`. At the check, no daemon process, active user service or listening socket was found, and `YDOTOOL_SOCKET` was unset. The daemon was not started as a workaround.
## Live recorded take

The user started ydotoold and framed the Pioneer. The host found ydotoold PID 19766 listening on the user's default socket. With the already loaded UE4SS bridge, `play --steam-markers --start-delay 5` completed the exact seven authored poses. All seven marker attempts reported `shortcut_sent`; the implementation marked each `steam_confirmed=false`. Steam's active timeline metadata contained recording segments and no significant events at the check. No actual Steam marker was verified.

**Observed blocker.** The user reported that the desktop and fullscreen game toggled at each pose switch. The take sent Ctrl+F12 after each acknowledgment. The host's KDE global shortcut configuration maps Ctrl+F12 to `Show Desktop` (the `show dashboard` action). This binding conflicts with the requested Steam marker chord and explains the observed desktop toggles. No rerun was made and no desktop or Steam settings were changed.

| Metric | Samples | Min ms | Mean ms | Median ms | Max ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Timed pose acknowledgment relative to target | 6 | −17.60 | −4.53 | −2.91 | +2.23 |
| Pose mailbox round trip | 7 | 22.25 | 37.82 | 41.95 | 52.54 |
| Shortcut send duration | 7 | 50.09 | 50.54 | 50.46 | 51.27 |

The take used the estimated audio clock. These timings do not measure picture or audio presentation. The native Steam capture crossed five recording segments during the take. Source chunks, initialization files, manifests and per-segment remuxes are preserved in the ignored local directory `output/acceptance-1eb079e/steam-capture/`. The reference WAV remains in `output/acceptance-1eb079e/prepared/narration.wav`. This capture includes the reported desktop toggles and is unsuitable as a clean synchronization reference. The presence and alignment of the spoken narration in the capture were not verified. Raw take and Steam metadata summaries are included here. The original Steam metadata snapshot and media stay local.
