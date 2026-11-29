import subprocess
import unittest
from unittest.mock import patch

from pioneer_director.markers import PRESS, RELEASE, SteamMarkers


class SteamMarkerTests(unittest.TestCase):
    @patch("pioneer_director.markers.shutil.which", return_value=None)
    @patch("pioneer_director.markers.subprocess.run")
    def test_missing_tool_never_sends(self, run, which):
        self.assertEqual(SteamMarkers().send()["status"], "unavailable")
        run.assert_not_called()

    @patch("pioneer_director.markers.shutil.which", return_value="/usr/bin/ydotool")
    @patch("pioneer_director.markers.subprocess.run")
    def test_exact_chord_not_claimed_as_steam_confirmation(self, run, which):
        run.return_value = subprocess.CompletedProcess([], 0, "", "")
        result = SteamMarkers().send()
        self.assertEqual(result["status"], "shortcut_sent")
        self.assertFalse(result["steam_confirmed"])
        self.assertEqual(run.call_args.args[0], ["/usr/bin/ydotool", "key", "--key-delay=12", *PRESS])

    @patch("pioneer_director.markers.shutil.which", return_value="/usr/bin/ydotool")
    @patch("pioneer_director.markers.subprocess.run")
    def test_timeout_attempts_release_and_disables(self, run, which):
        run.side_effect = [subprocess.TimeoutExpired("ydotool", .25),
                           subprocess.CompletedProcess([], 0, "", "")]
        sender = SteamMarkers()
        self.assertEqual(sender.send()["status"], "failed")
        self.assertEqual(run.call_args.args[0][-2:], list(RELEASE))
        self.assertEqual(sender.send()["status"], "unavailable")
        self.assertEqual(run.call_count, 2)

    @patch("pioneer_director.markers.shutil.which", return_value="/usr/bin/ydotool")
    @patch("pioneer_director.markers.subprocess.run")
    def test_interrupt_attempts_release_then_propagates(self, run, which):
        run.side_effect = [KeyboardInterrupt(), subprocess.CompletedProcess([], 0, "", "")]
        with self.assertRaises(KeyboardInterrupt):
            SteamMarkers().send()
        self.assertEqual(run.call_args.args[0][-2:], list(RELEASE))
