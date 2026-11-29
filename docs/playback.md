# Experimental synchronized playback

Based on the live M0 evidence through commit 04e5fa1: PMO_Pose maps UI 0–30, ordinary selections use false, direct file writes 26→1→19 acknowledged, earlier hidden-UI direct calls visually verified. The owner observed a native blend estimated at 100–200 ms, not a measured duration. No custom animation implementation.

## Deploy and run

Pull main on Linux host. Run portable tests. Deploy the updated bridge/PioneerDirectorM0/Scripts/main.lua to the existing UE4SS diagnostic installation with the user's permission; reload only with approval. Confirm startup log "PDM1 guarded playback interface ready". Existing diagnostic commands remain available. The new guarded calls refuse playback on an older bridge. Create/use the existing private mailbox directory.

    mailbox="$HOME/.local/share/Steam/steamapps/compatdata/526870/pfx/drive_c/users/steamuser/AppData/Local/PioneerDirectorM0"
    python -m pioneer_director.file_bridge "$mailbox" ping
    python -m pioneer_director prepare examples/FILN_Intro.txt --audio narration.wav --anchors anchors.json --output output/take-001

Use real matching narration and reviewed anchors or --asr when available. No TTS or semantic inference is required. On host, check command -v pw-play. In decoupled Photo Mode, compose shot, hide UI, begin recording manually, then execute:

    python -m pioneer_director play --prepared output/take-001 --mailbox "$mailbox"

The original WAV is preserved; a temporary playback copy adds silence only if the prepared timeline requires preroll. First authored pose is established and held for 250 ms before audio starts. Later poses are scheduled against absolute playback-relative time, not chained delays. Ctrl+C aborts, terminates audio and logs the incomplete take. One in-flight request may already have executed or may execute before expiration; do not retry blindly. Inspect state before a new take.

The guarded commands bind the active component and camera addresses at preflight. Subsequent writes require that same active component and camera before invoking the setter; no rebind during writes. This is an identity guard, not a persistent engine session ID; exit/re-entry with reused addresses is not proven detectable. Do not change Photo Mode context or run diagnostic clients during a take.

## Calibration

pw-play uses a process-start monotonic estimate, not a device presentation clock. Startup buffering and output latency are not measured. Use a recording of an actual spoken take to measure visual vs speech timing. --audio-offset-ms adds a signed correction to subsequent pose target times (positive = later); --command-lead-ms advances dispatch (default 40 ms). Prepared gesture lead remains independent (default 250 ms). --max-late-ms (default 200) aborts when a dispatch or acknowledgment exceeds the target by this threshold. Acknowledgment is state readback, not visible pose onset. The first pose is intentionally established early, not timed to a specific word.

The Lua polling interval was reduced from 250 to 40 ms; Python waits in 10 ms increments. These are proposed latency improvements; frame-time impact and actual round-trip distribution need measurement. The bridge now accepts all 31 traced UI values; direct ordinary writes of 0 and 27–30 need runtime verification. No claim that reset-specific behavior is reproduced.

Each attempt records independent JSONL under prepared/takes. Compare dispatch, acknowledgment and target times, and the final state. A completed run means the process finished normally and the final readback matched; it does not prove recorded audio, visible transitions or sync accuracy. Capture routing, Steam markers, exact audio presentation clock, robust abort cancellation and ASR remain follow-up tasks. No game-side hooks are left active during normal playback.

## Codex runtime acceptance

Run existing and new unit tests. Check Lua syntax, deploy and reload. Use a short existing spoken recording with authored anchors, test the original sequence if available, capture video, measure cue errors and round trips, test stop/Photo Mode exit, verify no unwanted gameplay or frame-time regression. Report raw logs and observations rather than redesigning code. Do not automate UI, modify FILN or compile anything.
