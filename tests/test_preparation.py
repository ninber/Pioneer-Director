import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
import wave

from pioneer_director.alignment import Anchor, Word, align
from pioneer_director.cli import main
from pioneer_director.preparation import prepare, timeline, subtitles
from pioneer_director.scenario import DirectorError, load, parse


class ScenarioTests(unittest.TestCase):
    def test_original_example(self):
        scene = load(Path(__file__).resolve().parents[1] / "examples/FILN_Intro.txt")
        self.assertEqual([p.pose for p in scene.phrases], [0, 1, 24, 26, 3, 5, 6, 19])

    def test_bad_syntax(self):
        for source in ["", "*Pioneer Pose 31* Hi", "*Pioneer Pose 1*", "*Camera* Hi",
                       "*Pause -1*", "*Pioneer Pose 1*   "]:
            with self.subTest(source=source), self.assertRaises(DirectorError):
                parse(source)

    def test_silent_opening_does_not_create_speech(self):
        scene = parse("*Pioneer Pose 0*\n*Pioneer Pose 1* Welcome!")
        self.assertEqual((scene.opening_pose.line, scene.opening_pose.pose), (1, 0))
        self.assertEqual(len(scene.phrases), 1)
        anchors = align(scene, [Word("Welcome", .1, .5)])
        plan = timeline(scene, anchors, 1000, 2000)
        self.assertEqual(plan["opening_pose"], {"line": 1, "pose": 0})
        self.assertEqual([cue["pose"] for cue in plan["cues"]], [1])
        self.assertEqual(subtitles(plan), "1\n00:00:00,100 --> 00:00:00,500\nWelcome!\n")

    def test_silent_pose_only_at_opening(self):
        for text in ("*Pioneer Pose 0*\n*Pioneer Pose 2*\n*Pioneer Pose 1* Hi",
                     "*Pioneer Pose 1* Hi\n*Pioneer Pose 0*"):
            with self.assertRaisesRegex(DirectorError, "only at the opening"):
                parse(text)

    def test_unicode_and_pauses(self):
        scene = parse("*Pause 0.25*\n*Pioneer Pose 0* It’s fine — yes!\n*Pause 0.5*")
        self.assertEqual(scene.phrases[0].pose, 0)
        self.assertEqual(scene.phrases[0].text, "It’s fine — yes!")
        self.assertEqual(str(scene.phrases[0].pause_before), "0.25")
        self.assertEqual(str(scene.trailing_pause), "0.5")


class AlignmentTests(unittest.TestCase):
    def setUp(self):
        self.scene = parse("*Pioneer Pose 24* Welcome, Pioneer!\n*Pioneer Pose 1* Welcome, Pioneer!")

    def test_repeated_phrase_is_ordered(self):
        words = [Word("Welcome", .1, .3), Word("Pioneer!", .3, .5),
                 Word("welcome", 1, 1.3), Word("pioneer", 1.3, 1.5)]
        anchors = align(self.scene, words)
        self.assertEqual(anchors, [Anchor(1, .1, .5), Anchor(2, 1, 1.5)])
        self.assertEqual([c["pose"] for c in timeline(self.scene, anchors, 1000, 2000)["cues"]], [24, 1])

    def test_mismatch_refused(self):
        with self.assertRaisesRegex(DirectorError, "line 1"):
            align(self.scene, [Word("Hello", 0, 1)])

    def test_extra_words_refused(self):
        scene = parse("*Pioneer Pose 1* Hi")
        with self.assertRaisesRegex(DirectorError, "extra"):
            align(scene, [Word("Hi", 0, .5), Word("there", .5, 1)])

    def test_invalid_word_time(self):
        with self.assertRaises(DirectorError):
            align(self.scene, [Word("welcome", float("nan"), 1)])


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.scene = parse("*Pioneer Pose 26* Hi\n*Pause 0.25*\n*Pioneer Pose 3* Again")
        self.anchors = [Anchor(1, .1, .5), Anchor(3, 1, 1.5)]

    def test_timeline_preserves_audio_and_authored_poses(self):
        plan = timeline(self.scene, self.anchors, 1000, 2000)
        self.assertEqual(plan["preroll_samples"], 150)
        self.assertEqual([c["pose_target_sample"] for c in plan["cues"]], [-150, 750])
        self.assertEqual([c["source"] for c in plan["cues"]], ["authored", "authored"])
        self.assertFalse(plan["game_pose_mapping_verified"])

    def test_invalid_anchors(self):
        for anchors in [self.anchors[::-1], self.anchors[:1],
                        [Anchor(1, .1, .9), Anchor(3, 1, 1.5)],
                        [Anchor(1, .1, .5), Anchor(3, 1, 3)],
                        [Anchor(1, -.1, .5), Anchor(3, 1, 1.5)],
                        [Anchor(1, .1, float("inf")), Anchor(3, 1, 1.5)]]:
            with self.subTest(anchors=anchors), self.assertRaises(DirectorError):
                timeline(self.scene, anchors, 1000, 2000)

    def test_prepare_exports_original_audio(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            audio = root / "source.wav"
            with wave.open(str(audio), "wb") as wav:
                wav.setparams((1, 2, 1000, 2000, "NONE", "not compressed"))
                wav.writeframes(b"\0\0" * 2000)
            out = root / "take"
            prepare(self.scene, audio, self.anchors, out)
            self.assertEqual(audio.read_bytes(), (out / "narration.wav").read_bytes())
            plan = json.loads((out / "timeline.json").read_text())
            self.assertEqual([c["pose"] for c in plan["cues"]], [26, 3])
            self.assertIn("00:00:00,100 --> 00:00:00,500", (out / "subtitles.srt").read_text())
            with self.assertRaises(DirectorError):
                prepare(self.scene, audio, self.anchors, out)

    def test_play_fails_closed(self):
        with contextlib.redirect_stderr(io.StringIO()) as output:
            self.assertEqual(main(["play", "--prepared", "missing"]), 2)
        self.assertIn("No commands were sent", output.getvalue())


if __name__ == "__main__":
    unittest.main()
