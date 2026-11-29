from pathlib import Path
import tempfile
import json
import wave
import unittest
from unittest.mock import patch

from pioneer_director.scenario import parse
from pioneer_director.tts import assemble, RATE
from pioneer_director.playback import load_prepared


class TtsPreparationTests(unittest.TestCase):
    def test_silent_opening_and_exact_segment_bounds(self):
        scene = parse("*Pioneer Pose 0*\n*Pioneer Pose 1* Welcome!\n*Pause 0.5*\n*Pioneer Pose 19* Done.")
        spoken = []
        def render(text):
            spoken.append(text)
            return b"\0\0" * (RATE // 2)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "prepared"
            plan = assemble(scene, render, output)
            self.assertEqual(spoken, ["Welcome!", "Done."])
            self.assertEqual(plan["opening_pose"], {"line": 1, "pose": 0})
            self.assertEqual([c["pose"] for c in plan["cues"]], [1, 19])
            self.assertEqual(plan["cues"][0]["speech_start_sample"], 3600)
            self.assertEqual(plan["cues"][1]["speech_start_sample"], 27600)
            self.assertEqual(load_prepared(output).opening_pose.pose, 0)
            manifest = json.loads((output / "phrases/manifest.json").read_text())
            self.assertEqual([row["line"] for row in manifest], [2, 4])
            for row in manifest:
                with wave.open(str(output / row["file"]), "rb") as audio:
                    self.assertEqual(audio.getnframes(), RATE // 2)

    def test_invalid_pcm_fails_without_prepared_take(self):
        scene = parse("*Pioneer Pose 1* Hi")
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "prepared"
            with self.assertRaisesRegex(ValueError, "invalid synthesized PCM"):
                assemble(scene, lambda _: b"\0", output)
            self.assertFalse(output.exists())

    def test_dependency_check_without_model(self):
        from pioneer_director.tts import main
        with patch("pioneer_director.tts.load_dependencies") as dependencies, \
                patch("pioneer_director.tts.synthesize") as synthesize:
            self.assertEqual(main(["--check"]), 0)
            dependencies.assert_called_once()
            synthesize.assert_not_called()
