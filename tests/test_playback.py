import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import wave
from unittest.mock import Mock, patch

from pioneer_director.file_bridge import FileBridge, PhotoModeState
from pioneer_director.playback import Cue, Prepared, load_prepared, perform, play
from pioneer_director.scenario import DirectorError, OpeningPose


class PlaybackTests(unittest.TestCase):
    def setUp(self):
        self.initial = PhotoModeState(0, "123", "component", camera_address="456")
        self.bridge = Mock()
        self.bridge.play_state.side_effect = [
            self.initial, PhotoModeState(19, "123", "component", camera_address="456")
        ]
        self.bridge.play_pose.side_effect = lambda pose, expected: PhotoModeState(
            pose, expected.component_address, expected.component_name,
            1, expected.camera_address)
        self.player = Mock()
        self.player.clock_kind = "test clock"
        self.now = -0.25
        self.player.position.side_effect = lambda: self.now
        self.events = []
        self.prepared = Prepared(Path("unused.wav"), 1000, 4000, 250, (
            Cue(1, 26, -250, 0, 500), Cue(2, 1, 750, 1000, 1500),
            Cue(3, 19, 1750, 2000, 2500),
        ))

    def sleep(self, value):
        self.now += value

    def emit(self, name, **fields):
        self.events.append((name, fields))

    def test_authored_order_absolute_clock(self):
        self.player.start.side_effect = lambda: setattr(self, "now", -0.25)
        perform(self.prepared, self.bridge, self.player, self.emit, sleep=self.sleep)
        self.assertEqual([call.args[0] for call in self.bridge.play_pose.call_args_list], [26, 1, 19])
        self.assertTrue(all(call.args[1] == self.initial for call in self.bridge.play_pose.call_args_list))
        self.assertEqual([name for name, _ in self.events if name == "ack"], ["ack", "ack"])
        for (_, event), target in zip([e for e in self.events if e[0] == "dispatch"], [.71, 1.71]):
            self.assertAlmostEqual(event["sent_seconds"], target)
        self.player.finish.assert_called_once()

    def test_late_ack_aborts_no_more_poses(self):
        def delayed(pose, expected):
            if pose == 1:
                self.now += .5
            return self.initial
        self.bridge.play_pose.side_effect = delayed
        self.player.start.side_effect = lambda: setattr(self, "now", -0.25)
        with self.assertRaisesRegex(DirectorError, "acknowledgment late"):
            perform(self.prepared, self.bridge, self.player, self.emit, sleep=self.sleep)
        self.assertEqual([call.args[0] for call in self.bridge.play_pose.call_args_list], [26, 1])
        self.player.finish.assert_not_called()

    def test_initial_failure_prevents_audio(self):
        self.bridge.play_pose.side_effect = DirectorError("camera changed")
        with self.assertRaisesRegex(DirectorError, "camera changed"):
            perform(self.prepared, self.bridge, self.player, self.emit, sleep=self.sleep)
        self.player.start.assert_not_called()

    def test_prepared_hash_and_order(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            audio = root / "narration.wav"
            with wave.open(str(audio), "wb") as wav:
                wav.setparams((1, 2, 1000, 0, "NONE", "not compressed"))
                wav.writeframes(b"\0\0" * 4000)
            plan = {"schema": 1, "sample_rate": 1000, "audio_frames": 4000,
                    "preroll_samples": 250, "audio_sha256": hashlib.sha256(audio.read_bytes()).hexdigest(),
                    "cues": [{"line": c.line, "pose": c.pose, "source": "authored",
                              "pose_target_sample": c.target, "speech_start_sample": c.speech_start,
                              "speech_end_sample": c.speech_end} for c in self.prepared.cues]}
            path = root / "timeline.json"
            path.write_text(json.dumps(plan))
            self.assertEqual(load_prepared(root).cues, self.prepared.cues)
            plan["cues"].reverse()
            path.write_text(json.dumps(plan))
            with self.assertRaises(DirectorError):
                load_prepared(root)
            plan["cues"].reverse()
            path.write_text(json.dumps(plan))
            plan["audio_sha256"] = "bad"
            path.write_text(json.dumps(plan))
            with self.assertRaisesRegex(DirectorError, "hash mismatch"):
                load_prepared(root)

    def test_guarded_wire_and_full_range(self):
        bridge = FileBridge(Path("unused"))
        bridge._request = Mock(return_value="30\t123\tcomponent\t456\t1.0")
        state = bridge.play_pose(30, self.initial)
        bridge._request.assert_called_once_with("play_pose", "30 123 456")
        self.assertEqual(state.pose, 30)
        bridge._request.return_value = "0\t123\tcomponent\t999\t1.0"
        with self.assertRaisesRegex(DirectorError, "did not match"):
            bridge.play_pose(0, self.initial)


    def test_markers_after_ack_and_failure_nonfatal(self):
        marker = Mock()
        marker.send.return_value = {"status": "failed", "reason": "no daemon"}
        self.player.start.side_effect = lambda: setattr(self, "now", -0.25)
        perform(self.prepared, self.bridge, self.player, self.emit,
                sleep=self.sleep, markers=marker)
        self.assertEqual(marker.send.call_count, 3)
        events = [name for name, _ in self.events]
        self.assertEqual(events, ["preflight", "initial_pose", "marker", "audio_start",
                                  "dispatch", "ack", "marker", "dispatch", "ack",
                                  "marker", "audio_finished", "final_state"])
        self.player.finish.assert_called_once()

    def test_close_cues_skip_marker(self):
        self.prepared = Prepared(Path("unused.wav"), 1000, 4000, 250, (
            Cue(1, 26, -250, 0, 500), Cue(2, 1, 750, 1000, 1100),
            Cue(3, 19, 850, 1100, 2500),
        ))
        marker = Mock()
        marker.send.return_value = {"status": "shortcut_sent"}
        self.player.start.side_effect = lambda: setattr(self, "now", -0.25)
        perform(self.prepared, self.bridge, self.player, self.emit,
                sleep=self.sleep, markers=marker)
        self.assertEqual(marker.send.call_count, 2)
        self.assertEqual([fields["status"] for event, fields in self.events if event == "marker"],
                         ["shortcut_sent", "skipped", "shortcut_sent"])

    def test_interrupt_has_terminal_detail_and_log(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch("pioneer_director.playback.load_prepared", return_value=self.prepared), \
                    patch("pioneer_director.playback.PipeWirePlayer"), \
                    patch("pioneer_director.playback.perform", side_effect=KeyboardInterrupt):
                with self.assertRaisesRegex(DirectorError, "KeyboardInterrupt"):
                    play(root, root)
            log = next((root / "takes").glob("*.jsonl"))
            self.assertEqual(json.loads(log.read_text().splitlines()[-1])["error"], "KeyboardInterrupt")


    def test_opening_pose_before_first_timed_cue(self):
        self.prepared = Prepared(Path("unused.wav"), 1000, 4000, 400, (
            Cue(2, 26, -250, 0, 500), Cue(3, 1, 750, 1000, 1500),
            Cue(4, 19, 1750, 2000, 2500),
        ), OpeningPose(1, 0))
        self.player.start.side_effect = lambda: setattr(self, "now", -0.4)
        perform(self.prepared, self.bridge, self.player, self.emit, sleep=self.sleep)
        self.assertEqual([call.args[0] for call in self.bridge.play_pose.call_args_list], [0, 26, 1, 19])
        self.assertEqual([fields["pose"] for name, fields in self.events if name == "ack"], [26, 1, 19])

    def test_markers_require_explicit_shortcut_before_io(self):
        with self.assertRaisesRegex(DirectorError, "requires --marker-shortcut"):
            play(Path("missing"), Path("missing"), steam_markers=True)
        with self.assertRaisesRegex(DirectorError, "requires --steam-markers"):
            play(Path("missing"), Path("missing"), marker_shortcut="Ctrl+F8")
