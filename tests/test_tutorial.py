from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from pioneer_director.tutorial import parse_tutorial, is_performance, assemble_tutorial
from pioneer_director.movie import Project
from pioneer_director.tts import RATE
from pioneer_director.scenario import DirectorError


class TutorialTests(unittest.TestCase):
    def test_plain_and_numbered(self):
        self.assertFalse(is_performance("Open the menu.\nSelect the item."))
        self.assertTrue(is_performance("*Pioneer Pose 1* Hi"))
        self.assertEqual([x.number for x in parse_tutorial("First\n\nSecond")], [1,2])
        self.assertEqual([x.number for x in parse_tutorial("#7 First\n#2 Second")], [7,2])
        for bad in ("#1 Hi\n#1 Bye", "#1 Hi\nBye"):
            with self.assertRaises(DirectorError):
                parse_tutorial(bad)

    def test_transfer_and_regeneration_keep_markers(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root/"video"
            source.touch()
            project = Project(root/"movie"/"project.json", source, 5000, [], 0, 0, 0, None)
            project.save()
            def render(text):
                return b"\x01\x00" * (RATE//2)
            first = root/"bundle"
            assemble_tutorial(parse_tutorial("First\nSecond"), render, first)
            imported = project.import_bundle(first)
            self.assertEqual([x.start_ms for x in imported], [None,None])
            self.assertEqual(project.clip_frames(imported[0]), RATE//2)
            with self.assertRaisesRegex(DirectorError, "Assign timestamps"):
                project.schedule()
            project.lines = [replace(imported[0], start_ms=500), replace(imported[1], start_ms=2000)]
            project.save()
            second = root/"new"
            assemble_tutorial(parse_tutorial("#1 Shorter\n#2 Second"), render, second)
            reopened = Project.load(project.path)
            updated = reopened.import_bundle(second)
            self.assertEqual([x.start_ms for x in updated], [500,2000])
            self.assertEqual([x.id for x in updated], [x.id for x in imported])
            self.assertEqual(updated[0].text, "Shorter")
            self.assertEqual(len(reopened.schedule()),2)
