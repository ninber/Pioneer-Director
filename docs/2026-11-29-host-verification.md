# Host verification · 2026-11-29

Issue [#1](https://github.com/ninber/Pioneer-Director/issues/1). Tested on the Linux host from a fresh clone under the existing `PioneerDirector/Pioneer-Director` workspace, on `main` at baseline `84ac09844b3ea49ade5f6b7e293e7ab1a9847fda`. No Distrobox was used. A subsequent `git pull --ff-only` and `git ls-remote` failed with `Could not resolve host: github.com`.

## Python and offline results

Python 3.15.2, isolated `.venv` created with `python -m venv .venv`. The initial editable install failed in build isolation with `No matching distribution found for setuptools>=68`. Copied the host's setuptools 83.0.0 and its `_distutils_hack` into the venv and successfully ran `.venv/bin/python -m pip install --no-build-isolation -e .`. No system packages or global configuration were changed.

- `.venv/bin/python -m unittest discover -s tests -v` passed 11 baseline tests and 17 after fixes, with zero failures in the final run. The six added tests invoke the CLI in subprocesses. Existing alignment tests cover transcript mismatch, extra words, repeated phrases and invalid ASR timing using explicit word fixtures.
- `.venv/bin/python -m pioneer_director validate examples/FILN_Intro.txt` returned seven phrases with authored IDs `[1, 24, 26, 3, 5, 6, 19]`. A separate CLI prepare run with the original example, temporary 14-second PCM and seven manual anchors produced the same IDs in order. The copied WAV matched byte for byte and its SHA-256 matched the timeline.
- CLI prepare regression fixture used a 2,000-frame mono PCM WAV at 1,000 Hz and manual anchors at 0.100–0.500 s and 1.000–1.500 s. It verified all four files, exact copied WAV and SHA-256, unchanged manual anchors, SRT timestamps on the original audio clock, a 150-sample preroll and pose targets at −150 and 750 samples. Repeated narration retained authored poses 26 and 3 in order. The fixture met both the between-line and trailing minimum pauses.
- Missing, malformed and incomplete anchors, invalid anchor types, sub-sample overlap and overrun, a short minimum pause, unsupported syntax, truncated PCM and a partial final PCM frame all exited 2 and left no take or temporary staging directory. A duplicate output exited 2 and preserved the original take byte for byte.
- Checked anchor ordering and bounds before sample rounding because snap-to-sample hid small errors. Minimum pauses now round upward to whole frames. Manual anchors express supplied timing and provide no independent check of spoken content.
- `.venv/bin/python -m pioneer_director play --prepared missing` exited 2 with the explicit M0 blocker and sent no commands.
- Compared all 31 descriptions by number against the standard Photo Mode table. Clarified the five static dance-like stances, the finger-snap stance and the reaction at 26. Catalog tags are suggested presentation semantics. The scenario supplies every prepared pose, including when its text suggests a different gesture. Hoverpack variants and Selfie Mode remain outside the verified mapping. [Satisfactory Wiki pose table](https://satisfactory.wiki.gg/wiki/Photo_Mode#Pioneer_poses)

## Prerecorded ASR

The editable install with `.[asr]` and `--no-build-isolation` reached dependency resolution and failed with `No matching distribution found for faster-whisper<2,>=1.1; extra == "asr"`. No local faster-whisper model was located in the checked caches. Generated a local spoken “Welcome, Pioneer!” fixture using eSpeak NG 1.52.0 and invoked CLI prepare with `--asr --model tiny.en` on CPU. It exited 2 with the optional-extra error and left no take. Speech recognition itself did not run. No audio was uploaded. There were no measured reference-time errors or real recognition observations for acronyms, punctuation or missing words. The fixture-based aligner tests demonstrate case and punctuation normalization and strict transcript rejection only.

`nvidia-smi` reported that it could not communicate with the NVIDIA driver. The loader cache listed `libcuda.so.1` but no cuDNN or cuBLAS. RTX 3090 CUDA/cuDNN compatibility was not demonstrated.

## M0 · Photo Mode

Steam app 526870, installed build ID 26728002. The latest local game log reports Satisfactory `rel-main-1.2.6-CL-520140` and Unreal `5.6.1-520140`. The Proton prefix version file reports `11.0-100`. The existing UE4SS startup log for November 29 reports `v3.0.1 Beta #0`, Git SHA `83330635`, Lua console mod startup and an EngineTick hook. These are historical observations. The game and its configuration were not changed.

Read the shipped `FactoryGame/Binaries/Win64/FactoryGameSteam-FactoryGame-Win64-Shipping.pdb` with `llvm-pdbutil dump -publics`, filtered for Photo Mode and pose terms, and decoded C++ mangling using `llvm-undname`. The following names have generated UFunction constructors and native `exec` thunks in that PDB.

| Observed symbol | Native signature and reflection evidence |
| --- | --- |
| `UFGPhotoModeComponent::SetPMOption` | `bool SetPMOption(const FString&, float, bool)`. Generated fields are `optionKey`, `optionValue`, `isResetCall` and a Boolean return value. |
| `UFGPhotoModeComponent::GetOptionValueFromID` | `float GetOptionValueFromID(const FString&) const`. Generated input is named `ID`. |
| `UFGPhotoModeComponent::GetUFGPhotoModeComponent` | Static `UFGPhotoModeComponent* GetUFGPhotoModeComponent(const APlayerController*)`. |
| `UFGPhotoModeComponent::GetIsPhotoModeOn` | `bool GetIsPhotoModeOn() const`. |
| `UFGPhotoModeComponent::GetIsDecoupledCameraOn`, `GetPhotoModeCameraCharacter` | Generated thunks present. These are candidates for checking context. |

`SetPMOption` is a candidate for direct calls below the widget layer. Its presence does not establish that manual pose selection uses it or what key and float values select poses. UE4SS documents `RegisterHook` for tracing an existing reflected function and `ExecuteInGameThread` for game-thread invocation. In an authorized disposable session, resolve the local component and the reflected function, trace manual pose changes to capture arguments, and only then test three nonadjacent poses with the UI hidden. Record visible pose changes, returned values, timing, and object lifetime across Photo Mode re-entry. [RegisterHook](https://github.com/UE4SS-RE/RE-UE4SS/blob/main/docs/lua-api/global-functions/registerhook.md) · [ExecuteInGameThread](https://docs.ue4ss.com/dev/lua-api/global-functions/executeingamethread.html)

No authorized live test session was available. Runtime paths and instances, Lua argument marshalling, option key, pose-value mapping, hidden-UI behavior, visible results, transitions and frame pacing remain unverified. No game session was started or interrupted and no loader, mod, save, or FILN files were modified.

## CI

`gh run list -R ninber/Pioneer-Director -L 5` failed to connect to `api.github.com`. The GitHub connector returned no combined statuses or PR-triggered workflow runs for the baseline commit. No GitHub Actions result was observed.
