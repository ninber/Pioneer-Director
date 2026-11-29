from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pioneer_director.file_bridge import FileBridge
from pioneer_director.scenario import DirectorError


class FileBridgeSafetyTests(unittest.TestCase):
    def test_timeout_leaves_request_for_lua_to_expire(self):
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            with self.assertRaisesRegex(DirectorError, "execution outcome unknown"):
                FileBridge(directory, timeout=1).ping()
            version, request_id, expiry, command, argument = (
                directory / "request"
            ).read_text().splitlines()
            self.assertEqual((version, command, argument), ("PDM1", "ping", ""))
            self.assertEqual(len(request_id), 32)
            self.assertTrue(expiry.isdigit())
            self.assertEqual(list(directory.glob("*.tmp")), [])

    def test_existing_request_is_never_overwritten(self):
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            request = directory / "request"
            request.write_bytes(b"existing request")
            with self.assertRaisesRegex(DirectorError, "still pending"):
                FileBridge(directory).ping()
            self.assertEqual(request.read_bytes(), b"existing request")

    def test_unverified_pose_never_publishes(self):
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            bridge = FileBridge(directory)
            for pose in (-1, 31, True, 1.5):
                with self.subTest(pose=pose), self.assertRaises(DirectorError):
                    bridge.set_pose(pose)
            self.assertEqual(list(directory.iterdir()), [])
