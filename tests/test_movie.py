import json
from dataclasses import replace
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import wave

from pioneer_director.movie import (Project, parse_time, format_time, parse_script,
                                    generate, build_track, export)
from pioneer_director.scenario import DirectorError
from pioneer_director.tts import RATE


class MovieTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.video = self.root / "source.mkv"
        self.video.write_bytes(b"fixture")
        stat = self.video.stat()
        self.project = Project(self.root / "project.json", self.video, 5000, [],
                               stat.st_size, stat.st_mtime_ns, 0, None)
        self.project.save()

    def render(self, text, voice, speed):
        return b"\x01\x00" * (RATE//2)

    def test_timestamp_formats(self):
        for value, expected in [("12.5", 12500), ("01:02.003", 62003),
                                ("01:02:03.004", 3723004), ("0", 0)]:
            self.assertEqual(parse_time(value), expected)
            self.assertEqual(parse_time(format_time(expected)), expected)
        for value in ("-1", "nan", "00:60", "1:60:00", "1.0001", "1::2", ""):
            with self.subTest(value=value), self.assertRaises(DirectorError):
                parse_time(value)

    def test_cache_move_and_text_change(self):
        first = self.project.add(500, "Welcome")
        second = self.project.add(2000, "Next")
        generate(self.project, renderer=self.render)
        self.assertTrue(self.project.clip(first).exists())
        moved = replace(first, start_ms=1000)
        self.assertEqual(self.project.clip(first), self.project.clip(moved))
        changed = replace(first, text="New speech")
        self.assertNotEqual(self.project.clip(first), self.project.clip(changed))
        self.project.lines = [moved, second]
        self.project.save()
        reopened = Project.load(self.project.path)
        self.assertEqual(reopened.ordered(), [moved, second])
        self.assertEqual(reopened.clip_frames(moved), RATE//2)
        generate(reopened, renderer=lambda *_: self.fail("cache should be reused"))
        called = []
        generate(reopened, selected=second.id, force=True,
                 renderer=lambda *args: called.append(args[0]) or self.render(*args))
        self.assertEqual(called, ["Next"])

    def test_track_has_exact_manual_positions(self):
        self.project.add(500, "Welcome")
        self.project.add(2500, "Done")
        generate(self.project, renderer=self.render)
        output = self.root / "output"
        path = build_track(self.project, output)
        with wave.open(str(path), "rb") as audio:
            self.assertEqual(audio.getnframes(), RATE*5)
            audio.setpos(RATE//2-1)
            self.assertEqual(audio.readframes(2), b"\0\0\x01\0")
            audio.setpos(RATE)
            self.assertEqual(audio.readframes(1), b"\0\0")
            audio.setpos(5*RATE//2)
            self.assertEqual(audio.readframes(1), b"\x01\0")
        self.assertIn("00:00:02,500 --> 00:00:03,000", (output/"narration.srt").read_text())

    def test_overlap_end_and_missing_rejected(self):
        first = self.project.add(1000, "First")
        second = self.project.add(1200, "Second")
        with self.assertRaisesRegex(DirectorError, "not been generated"):
            self.project.schedule()
        generate(self.project, renderer=self.render)
        with self.assertRaisesRegex(DirectorError, "overlaps"):
            self.project.schedule()
        self.project.lines = [first, replace(second, start_ms=4800)]
        with self.assertRaisesRegex(DirectorError, "beyond"):
            self.project.schedule()
        self.assertFalse((self.root/"out").exists())
        with self.assertRaises(DirectorError):
            export(self.project, self.root/"out")
        self.assertFalse((self.root/"out").exists())

    def test_import_script(self):
        lines = parse_script("00:00.500 | Welcome\n2.25 | Done\n", 5000)
        self.assertEqual([(x.start_ms, x.text) for x in lines], [(500,"Welcome"),(2250,"Done")])
        for bad in ("5.0 | Past end", "0.5 No separator", "0.5 | "):
            with self.assertRaises(DirectorError):
                parse_script(bad, 5000)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg unavailable")
    def test_real_mux_with_original_audio(self):
        video = self.root/"actual.mkv"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "color=c=black:s=64x64:r=10:d=2", "-f", "lavfi", "-i",
                        "sine=frequency=440:duration=2", "-c:v", "ffv1", "-c:a", "pcm_s16le",
                        str(video)], check=True)
        project = Project.new(self.root/"actual-project"/"project.json", video)
        project.add(500, "Test")
        generate(project, renderer=self.render)
        destination = self.root/"mux"
        export(project, destination, movie=True)
        self.assertTrue((destination/"narrated.mkv").exists())
        info = subprocess.check_output(["ffprobe", "-v", "error", "-show_streams",
                                        "-of", "json", str(destination/"narrated.mkv")])
        streams = json.loads(info)["streams"]
        self.assertTrue(any(s["codec_name"] == "ffv1" for s in streams))
        self.assertTrue(any(s["codec_name"] == "aac" for s in streams))


    def test_stable_tags_and_extension_mapping(self):
        first = self.project.add(1000, "First")
        second = self.project.add(1200, "Second")
        generate(self.project, renderer=self.render)
        self.assertEqual(self.project.timing(first), (200,200,500,300))
        extended = replace(first, extra_ms=300)
        self.project.lines = [extended, second]
        self.project.save()
        reopened = Project.load(self.project.path)
        self.assertEqual([line.number for line in reopened.ordered()], [1,2])
        self.assertEqual(reopened.clip(first), reopened.clip(extended))
        self.assertEqual(reopened.timing(extended), (200,500,500,0))
        self.assertEqual(reopened.output_duration_ms(), 5300)
        self.assertEqual([start for _,start,_ in reopened.schedule()], [RATE, RATE*3//2])
        track = build_track(reopened, self.root/"extended")
        with wave.open(str(track), "rb") as audio:
            self.assertEqual(audio.getnframes(), 5300*RATE//1000)
        reopened.lines.remove(second)
        reopened.save()
        third = reopened.add(500, "Earlier")
        self.assertEqual(third.number, 3)
        self.assertEqual([x.number for x in reopened.ordered()], [3,1])

    def test_load_legacy_marker_numbers(self):
        self.project.add(1000, "First")
        self.project.add(2000, "Second")
        self.project.save()
        data = json.loads(self.project.path.read_text())
        data["schema"] = 1
        del data["next_number"]
        for line in data["lines"]:
            del line["number"]
            del line["extra_ms"]
        self.project.path.write_text(json.dumps(data))
        loaded = Project.load(self.project.path)
        self.assertEqual([x.number for x in loaded.ordered()], [1,2])
        loaded.save()
        self.assertEqual(Project.load(self.project.path).next_number, 3)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg unavailable")
    def test_real_retimed_mux(self):
        video = self.root/"retime.mkv"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=s=64x64:r=20:d=2", "-f", "lavfi", "-i",
                        "sine=frequency=440:duration=2", "-c:v", "ffv1", "-c:a", "pcm_s16le",
                        str(video)], check=True)
        project = Project.new(self.root/"retime-project"/"project.json", video)
        first = project.add(500, "First")
        second = project.add(750, "Second")
        generate(project, renderer=self.render)
        project.lines = [replace(first, extra_ms=250), second]
        output = self.root/"retimed"
        export(project, output, movie=True)
        info = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_format",
                                                   "-of", "json", str(output/"narrated.mkv")]))
        self.assertAlmostEqual(float(info["format"]["duration"]), 2.25, delta=.15)
        self.assertEqual([start for _,start,_ in project.schedule()], [12000,24000])
