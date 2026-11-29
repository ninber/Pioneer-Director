"""External CLI; offline preparation works without the game or TTS."""
import argparse
import json
from pathlib import Path
import sys

from .alignment import align, transcribe
from .playback import play as play_take
from .preparation import prepare, read_anchors, wav_info
from .scenario import DirectorError, load


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="pioneer-director")
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate", help="validate scenario syntax (not game support)")
    validate.add_argument("scene", type=Path)
    prep = sub.add_parser("prepare", help="align existing PCM WAV to authored scene")
    prep.add_argument("scene", type=Path)
    prep.add_argument("--audio", required=True, type=Path)
    prep.add_argument("--output", required=True, type=Path)
    source = prep.add_mutually_exclusive_group(required=True)
    source.add_argument("--anchors", type=Path, help="manual JSON cue times")
    source.add_argument("--asr", action="store_true", help="optional local faster-whisper")
    prep.add_argument("--model", default="small.en")
    prep.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    prep.add_argument("--lead-ms", type=int, default=250)
    play = sub.add_parser("play", help="experimental guarded playback of a prepared take")
    play.add_argument("--prepared", required=True, type=Path)
    play.add_argument("--mailbox", type=Path, help="PioneerDirectorM0 directory in Proton LOCALAPPDATA")
    play.add_argument("--command-lead-ms", type=int, default=40)
    play.add_argument("--audio-offset-ms", type=int, default=0)
    play.add_argument("--max-late-ms", type=int, default=200)
    play.add_argument("--steam-markers", action="store_true", help="opt in to Steam shortcut via ydotool; keep game focused")
    play.add_argument("--marker-shortcut", help="explicit Steam shortcut, e.g. Ctrl+F8")
    play.add_argument("--start-delay", type=int, default=0, metavar="SECONDS", help="delay preflight to let you focus the game")
    args = parser.parse_args(argv)
    try:
        if args.command == "play":
            if args.mailbox is None:
                raise DirectorError("play requires --mailbox; No commands were sent.")
            log = play_take(args.prepared, args.mailbox, command_lead_ms=args.command_lead_ms,
                            audio_offset_ms=args.audio_offset_ms, max_late_ms=args.max_late_ms,
                            steam_markers=args.steam_markers, start_delay=args.start_delay,
                            marker_shortcut=args.marker_shortcut)
            print(f"Take completed; execution log: {log}")
            return 0
        scene = load(args.scene)
        if args.command == "validate":
            print(json.dumps({"syntax_valid": True, "poses": ([scene.opening_pose.pose] if scene.opening_pose else []) + [p.pose for p in scene.phrases],
                              "phrases": len(scene.phrases), "game_support_verified": False}))
            return 0
        wav_info(args.audio)
        if args.anchors:
            anchors = read_anchors(args.anchors)
            source_name = "manual"
        else:
            anchors = align(scene, transcribe(args.audio, args.model, args.device))
            source_name = f"faster-whisper:{args.model}"
        plan = prepare(scene, args.audio, anchors, args.output, args.lead_ms,
                       alignment_source=source_name)
        print(f"Prepared {len(plan['cues'])} authored cues in {args.output}; game support unverified.")
        return 0
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
