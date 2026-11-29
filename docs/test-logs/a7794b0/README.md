# Guarded playback acceptance for a7794b0

The exact Lua bridge was loaded in the existing Satisfactory process at 12:48:18 UTC on November 29, 2026. The deployed script matched the repository copy (SHA-256 `407d0899a0d5ab6fe5d2e3b24df600769d355717395e8d883c0e619aeaf47b11`). Python passed 25 tests, Lua 5.5 accepted the source, and the host PipeWire session and pw-play reported version 1.6.11.

- Ordinary direct writes acknowledged all 31 IDs 0–30 with exact readbacks. The extra guarded writes for 0 and 27–30 also matched, and the probe restored the prior pose 19. Wrong camera and component identities each returned an explicit game-side error and left the original pose unchanged.
- The fixture was generated locally with eSpeak NG and four authored phrases. Anchors mark the starts and ends of the generated PCM segments. These are segment bounds, with no word-level timing calibration. The unmodified play CLI completed `1 → 30 → 0 → 27`, and its final guarded state matched pose 27. Estimated acknowledgment errors for the three timed cues were +12.86, +12.56 and +32.25 ms. These are estimates against the process clock and do not measure audible or visible presentation time.
- Sending SIGINT to the Python playback process after the `audio_start` event produced exit 2 and an `aborted` record. The tracked pw-play PID was gone when Python exited. No later pose was dispatched. The stderr summary ends with a blank detail after the log path. The take JSONL correctly records `KeyboardInterrupt`.
- The live log establishes game state and normal pw-play completion. Visual and audible confirmation and recording-based timing are separate observations.

| Operation | Count | Min ms | Mean ms | Median ms | p95 ms | Max ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Mailbox ping | 40 | 31.33 | 42.59 | 31.83 | 63.33 | 72.48 |
| Guarded state | 40 | 31.45 | 41.45 | 31.89 | 72.47 | 73.70 |

Round trips were measured sequentially from the host with the monotonic clock. The p95 uses the inclusive interpolated percentile. All 80 requests completed. The directory contains the individual raw results, playback and interruption output, take event logs, and the fixture's scenario and timing inputs. Generated audio was kept out of Git.

After the user exited Photo Mode, the play CLI rejected the take with exit status 2 and the game-side error `no active decoupled Photo Mode component`. The take JSONL contains only `start` and `aborted`, confirming that no pose was sent and audio never started.
