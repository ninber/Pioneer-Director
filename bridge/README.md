# Game bridge — M0 blocked

The Python-side interface lives in `pioneer_director/bridge.py`. No Lua runtime adapter is installed or claimed to work. The bridge is not a compiled mod.

Before writing a set-pose adapter, use a compatible UE4SS build in a local test session. Inspect Photo Mode's live objects and reflected functions, trace a manual pose selection, record actual target class/function/signature and index mapping, then test direct invocation on the game thread with UI hidden. Verify at least three nonadjacent poses visually and record observable state. The opt-in [M0 diagnostic and manual procedure](../docs/2026-11-29-m0-photo-mode.md) cover this investigation.

Use a minimal local-only allowlisted mailbox when M0 succeeds. No broad hooks during recording, no guessed symbols, no arbitrary Lua commands in scenario input. Unknown versions or invalid context must fail. The live CLI intentionally refuses execution until a real adapter and scheduler exist.
