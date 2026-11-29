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

Each attempt records independent JSONL under prepared/takes. Compare dispatch, acknowledgment and target times, and the final state. A completed run means the process finished normally and the final readback matched; it does not prove recorded audio, visible transitions or sync accuracy. Capture routing, actual Steam marker delivery, exact audio presentation clock, robust abort cancellation and ASR remain follow-up tasks. No game-side hooks are left active during normal playback.

## Codex runtime acceptance

Run existing and new unit tests. Check Lua syntax, deploy and reload. Use a short existing spoken recording with authored anchors, test the original sequence if available, capture video, measure cue errors and round trips, test stop/Photo Mode exit, verify no unwanted gameplay or frame-time regression. Report raw logs and observations rather than redesigning code. Do not automate UI, modify FILN or compile anything.


## Runtime baseline and optional Steam markers

The [a7794b0 acceptance report](test-logs/a7794b0/README.md) records 25 passing host tests, all 31 pose writes, wrong-identity rejection, a complete spoken take and interruption/closed-mode rejection. All 80 measured mailbox round trips succeeded; median about 32 ms and maximum about 74 ms. Timed acknowledgments were 12.6–32.3 ms late on the estimated audio clock. Keep the 40 ms bridge poll interval until recorded timing or frame measurements justify a change. The owner's visible native blend estimate was 100–200 ms; recorded audiovisual timing remains unmeasured.

Steam markers are explicitly opt-in and require a user-specified shortcut via ydotool 1.x, with its existing ydotoold daemon. There is no implicit fallback chord. The user's KDE Ctrl+F12 Show Desktop conflict was confirmed in the [1eb079e acceptance report](test-logs/1eb079e/README.md). Steam is now configured for Ctrl+F8 on that host; verify manually before enabling. No tool installation, daemon startup, sudo, focus manipulation or game UI automation is performed by Pioneer Director. Verify Steam's shortcut and that recording is enabled. Steam's capture settings may need to include desktop/system audio for external pw-play narration; verify this in a test clip. Start recording manually. If launching from a terminal, allow a short focus delay and manually switch to the game:

    python -m pioneer_director play --prepared output/take-001 --mailbox "$mailbox" --steam-markers --marker-shortcut Ctrl+F8 --start-delay 5

The shortcut is global input to the currently focused window; keep Satisfactory focused throughout and do not hold any shortcut keys yourself. The tool cannot verify focus or Steam's receipt. The option is off by default. A marker is attempted only after a confirmed pose write (first pose before audio; later poses after timed acknowledgment). If the next dispatch is too close, skip the marker rather than jeopardize authored timing. A failed or unavailable shortcut is logged and does not abort the take; after a failed attempt the sender tries to release its chord and disables further attempts. A timeout can leave delivery uncertain. No Steam marker is ever claimed confirmed solely because ydotool exited successfully. Verify actual marker count in the recording timeline.

References: [Steam Game Recording FAQ](https://help.steampowered.com/en/faqs/view/23B7-49AD-4A28-9590), [ydotool key command source](https://github.com/ReimuNotMoe/ydotool/blob/master/Client/tool_key.c). The new marker path and start-delay option require host verification; no Lua changes are needed.

## Silent opening pose

A single bare pose command at the start of a scenario, e.g. `*Pioneer Pose 0*`, establishes the initial pose without inserting speech or requiring an anchor. The following spoken pose is timed normally; the player may add temporary leading silence so its dispatch can occur before speech. The opening pose receives an optional marker after its acknowledgment. The original source WAV, subtitles and speech anchors remain unchanged. Additional bare poses mid-scene are rejected until explicit timing syntax is designed. Existing prepared timelines without an opening pose remain compatible.

For a production voice, use an existing good-quality recording rather than the eSpeak diagnostic fixture. Import PCM WAV and supply the actual phrase anchors (or local ASR if installed). No TTS engine is required or silently substituted.
