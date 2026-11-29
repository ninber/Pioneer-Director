"""External CLI; offline preparation works without the game or TTS."""
import argparse
import json
from pathlib import Path
import sys

from .alignment import align, transcribe
from .bridge import require_game_adapter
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
    play = sub.add_parser("play", help="blocked until real game adapter is verified")
    play.add_argument("--prepared", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "play":
            require_game_adapter()
            raise DirectorError("live scheduler is not implemented")
        scene = load(args.scene)
        if args.command == "validate":
            print(json.dumps({"syntax_valid": True, "poses": [p.pose for p in scene.phrases],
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
