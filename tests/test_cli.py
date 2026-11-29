import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import wave


class PrepareCLITests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.scene = self.root / "scene.txt"
        self.scene.write_text(
            "*Pioneer Pose 26* Welcome!\n*Pause 0.25*\n"
            "*Pioneer Pose 3* Welcome!\n*Pause 0.5*\n", encoding="utf-8",
        )
        self.audio = self.root / "source.wav"
        with wave.open(str(self.audio), "wb") as audio:
            audio.setparams((1, 2, 1000, 0, "NONE", "not compressed"))
            audio.writeframes(struct.pack("<2000h", *range(2000)))
        self.anchors = self.root / "anchors.json"
        self.rows = [{"line": 1, "start": .1, "end": .5},
                     {"line": 3, "start": 1, "end": 1.5}]
        self.anchors.write_text(json.dumps(self.rows), encoding="utf-8")
        self.take = self.root / "take"

    def prepare(self):
        return subprocess.run(
            [sys.executable, "-m", "pioneer_director", "prepare", str(self.scene),
             "--audio", str(self.audio), "--anchors", str(self.anchors),
             "--output", str(self.take)],
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True, text=True, encoding="utf-8",
        )

    def assert_failed(self, message):
        result = self.prepare()
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn(message, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertFalse(self.take.exists())
        self.assertEqual(list(self.root.glob(".prepare-*")), [])

    def test_prepare_and_duplicate(self):
        result = self.prepare()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual({path.name for path in self.take.iterdir()},
                         {"narration.wav", "timeline.json", "anchors.json", "subtitles.srt"})
        original = self.audio.read_bytes()
        self.assertEqual((self.take / "narration.wav").read_bytes(), original)
        self.assertEqual(json.loads((self.take / "anchors.json").read_text()), self.rows)
        plan = json.loads((self.take / "timeline.json").read_text())
        self.assertEqual(plan["audio_sha256"], hashlib.sha256(original).hexdigest())
        self.assertEqual((plan["sample_rate"], plan["audio_frames"]), (1000, 2000))
        self.assertEqual(plan["preroll_samples"], 150)
        self.assertEqual([
            (cue["line"], cue["pose"], cue["speech_start_sample"],
             cue["speech_end_sample"], cue["pose_target_sample"], cue["source"])
            for cue in plan["cues"]
        ], [(1, 26, 100, 500, -150, "authored"), (3, 3, 1000, 1500, 750, "authored")])
        self.assertEqual((self.take / "subtitles.srt").read_text(),
                         "1\n00:00:00,100 --> 00:00:00,500\nWelcome!\n\n"
                         "2\n00:00:01,000 --> 00:00:01,500\nWelcome!\n")
        files = {path.name: path.read_bytes() for path in self.take.iterdir()}
        duplicate = self.prepare()
        self.assertEqual(duplicate.returncode, 2)
        self.assertIn("output already exists", duplicate.stderr)
        self.assertEqual({path.name: path.read_bytes() for path in self.take.iterdir()}, files)

    def test_missing_and_malformed_anchors(self):
        self.anchors.unlink()
        self.assert_failed("No such file")
        self.anchors.write_text("{", encoding="utf-8")
        self.assert_failed("JSON")
        self.anchors.write_text(json.dumps(self.rows[:1]), encoding="utf-8")
        self.assert_failed("match each scenario speech line")
        self.rows[0]["start"] = True
        self.anchors.write_text(json.dumps(self.rows), encoding="utf-8")
        self.assert_failed("numeric start/end")

    def test_subsample_anchor_errors(self):
        self.scene.write_text("*Pioneer Pose 1* Hi\n\n*Pioneer Pose 3* Again\n")
        for start, end in [(0.4999, 1.5), (1, 2.0001)]:
            with self.subTest(start=start, end=end):
                self.rows[1].update(start=start, end=end)
                self.anchors.write_text(json.dumps(self.rows), encoding="utf-8")
                self.assert_failed("invalid, overlapping or out-of-audio anchor")

    def test_minimum_pause_rounds_up(self):
        self.scene.write_text(
            "*Pioneer Pose 1* Hi\n*Pause 0.5001*\n*Pioneer Pose 3* Again\n"
        )
        self.assert_failed("recorded pause shorter")

    def test_unsupported_syntax(self):
        self.scene.write_text("*Camera* Hi\n")
        self.assert_failed("line 1: expected")

    def test_truncated_audio(self):
        original = self.audio.read_bytes()
        self.audio.write_bytes(original[:-2])
        self.assert_failed("truncated PCM WAV")
        # The chunk itself declares half a final PCM frame.
        partial = bytearray(original[:-1])
        struct.pack_into("<I", partial, 40, len(partial) - 44)
        self.audio.write_bytes(partial)
        self.assert_failed("truncated PCM WAV")
