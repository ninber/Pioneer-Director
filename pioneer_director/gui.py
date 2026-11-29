"""Host desktop studio; movie narration is independent of game control."""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
import traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from uuid import uuid4

from .scenario import parse, DirectorError
from .playback import load_prepared
from .diagnostics import worker_error_summary
from .movie_ui import MovieTab
from .tutorial import is_performance, parse_tutorial, read_bundle

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MAILBOX = Path.home() / ".local/share/Steam/steamapps/compatdata/526870/pfx/drive_c/users/steamuser/AppData/Local/PioneerDirectorM0"


def pose_choices():
    try:
        data = json.loads((ROOT / "data/pose_catalog.json").read_text(encoding="utf-8"))
        return [f"{row['id']} — {row['description']}" for row in data["poses"]]
    except (OSError, ValueError, KeyError):
        return [str(i) for i in range(31)]


class DirectorUI:
    def __init__(self, root):
        self.root = root
        root.title("Pioneer Director")
        root.geometry("1000x730")
        root.minsize(760, 550)
        self.path = None
        self.prepared = None
        self.generated_signature = None
        self.approved = None
        self.process = None
        self.process_kind = None
        self.log_reader = None
        self.log_writer = None
        self.on_success = None
        self.started_at = None
        self.worker_log = None
        self.last_output = ""
        self.work = Path.cwd() / "output" / "studio"
        self.work.mkdir(parents=True, exist_ok=True)
        self.status = tk.StringVar(value="Write or open a scenario.")
        self.narration_status = tk.StringVar(value="Generate or import narration, then approve it before recording.")
        self.pose = tk.StringVar()
        self.delay = tk.StringVar(value="0.5")
        self.voice = tk.StringVar(value="bm_george")
        self.speed = tk.StringVar(value="1.0")
        self.threads = tk.StringVar(value="4")
        self.gap = tk.StringVar(value="0.35")
        tts_python = Path.cwd() / ".venv-tts/bin/python"
        self.tts_python = tk.StringVar(value=str(tts_python if tts_python.exists() else Path(sys.executable)))
        self.mailbox = tk.StringVar(value=str(DEFAULT_MAILBOX))
        self.markers = tk.BooleanVar(value=False)
        self.shortcut = tk.StringVar(value="Ctrl+F8")
        self.start_delay = tk.StringVar(value="5")
        self.lead = tk.StringVar(value="250")
        self.audio_offset = tk.StringVar(value="0")
        self.tabs = ttk.Notebook(root)
        self.stage1 = ttk.Frame(self.tabs, padding=12)
        self.stage2 = ttk.Frame(self.tabs, padding=12)
        self.stage3 = ttk.Frame(self.tabs, padding=12)
        self.stage4 = ttk.Frame(self.tabs, padding=12)
        for frame, title in ((self.stage1, "1  Scenario"), (self.stage2, "2  Narration"),
                             (self.stage3, "3  Recording"), (self.stage4, "4  Movie narration")):
            self.tabs.add(frame, text=title)
        self.build_scenario()
        self.build_narration()
        self.build_recording()
        self.movie = MovieTab(self, self.stage4)
        footer = ttk.Frame(root, padding=(12, 4))
        footer.pack(side="bottom", fill="x")
        ttk.Label(footer, textvariable=self.status, wraplength=750).pack(side="left", fill="x", expand=True)
        ttk.Button(footer, text="Stop active task", command=self.stop).pack(side="right")
        log_frame = ttk.LabelFrame(root, text="Task log", padding=4)
        log_frame.pack(side="bottom", fill="x", padx=12, pady=(4, 0))
        self.log = tk.Text(log_frame, height=7, wrap="word", state="disabled")
        scroll = ttk.Scrollbar(log_frame, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)
        self.tabs.pack(fill="both", expand=True, padx=12, pady=(12, 4))
        root.report_callback_exception = self.callback_error
        for var in (self.voice, self.speed, self.threads, self.gap, self.tts_python, self.lead):
            var.trace_add("write", self.invalidate)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.editor.bind("<<Modified>>", self.edited)

    def heading(self, frame, title, description):
        ttk.Label(frame, text=title, font=("TkDefaultFont", 16, "bold")).pack(anchor="w")
        ttk.Label(frame, text=description, wraplength=880, justify="left").pack(anchor="w", pady=(4, 14))

    def button(self, parent, label, command):
        button = ttk.Button(parent, text=label, command=lambda: self.action(command))
        button.pack(side="left", padx=(0, 6), pady=3)
        return button

    def action(self, command):
        try:
            command()
        except (OSError, ValueError, RuntimeError) as exc:
            self.status.set(str(exc))
            messagebox.showerror("Pioneer Director", str(exc), parent=self.root)

    def callback_error(self, exc_type, exc, tb):
        detail = "".join(traceback.format_exception(exc_type, exc, tb))
        self.append_log(detail)
        self.status.set(f"Application error: {exc}")
        messagebox.showerror("Pioneer Director", f"{exc_type.__name__}: {exc}", parent=self.root)

    def build_scenario(self):
        f = self.stage1
        self.heading(f, "Write the performance", "Write a pose-tagged performance, or plain tutorial narration (one phrase per nonempty line). Use #1, #2, … for permanent tutorial tags.")
        row = ttk.Frame(f)
        row.pack(fill="x")
        self.button(row, "Open…", self.open_scene)
        self.button(row, "Save…", self.save_scene)
        self.button(row, "Example", self.example)
        row = ttk.Frame(f)
        row.pack(fill="x", pady=(5, 5))
        poses = pose_choices()
        self.pose.set(poses[0])
        ttk.Combobox(row, textvariable=self.pose, values=poses, state="readonly", width=30).pack(side="left", padx=(0, 6))
        self.button(row, "Insert pose", self.insert_pose)
        ttk.Entry(row, textvariable=self.delay, width=6).pack(side="left", padx=(8, 4))
        self.button(row, "Insert pause", self.insert_pause)
        self.button(row, "Number tutorial lines", self.number_tutorial)
        text_frame = ttk.Frame(f)
        text_frame.pack(fill="both", expand=True)
        self.editor = tk.Text(text_frame, wrap="word", undo=True, font=("TkFixedFont", 12))
        scroll = ttk.Scrollbar(text_frame, command=self.editor.yview)
        self.editor.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.editor.pack(side="left", fill="both", expand=True)
        row = ttk.Frame(f)
        row.pack(fill="x", pady=(8, 0))
        self.button(row, "Validate", self.validate)
        self.button(row, "Continue to narration →", self.next_stage)

    def field(self, parent, label, variable, width=22, browse=None):
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text=label, width=24).pack(side="left")
        ttk.Entry(row, textvariable=variable, width=width).pack(side="left", fill="x", expand=width>30)
        if browse:
            ttk.Button(row, text="Browse…", command=browse).pack(side="left", padx=5)

    def build_narration(self):
        f = self.stage2
        self.heading(f, "Generate and audition narration", "Close Satisfactory while generating TTS if possible. CPU inference can still compete with the game. The model runs in a separate process and exits before recording.")
        self.field(f, "TTS Python interpreter", self.tts_python, 55,
                   lambda: self.choose_file(self.tts_python))
        row = ttk.Frame(f)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text="Kokoro voice", width=24).pack(side="left")
        ttk.Combobox(row, textvariable=self.voice, state="readonly",
                     values=("bm_george", "bm_lewis", "bf_emma", "bf_isabella", "af_heart", "am_michael")).pack(side="left")
        self.field(f, "Speech speed", self.speed)
        self.field(f, "CPU threads", self.threads)
        self.field(f, "Phrase gap (seconds)", self.gap)
        self.field(f, "Gesture anticipation (ms)", self.lead)
        row = ttk.Frame(f)
        row.pack(fill="x", pady=10)
        self.button(row, "Generate narration", self.generate)
        self.button(row, "Check TTS", self.check_tts)
        self.button(row, "Import WAV + anchors…", self.import_audio)
        self.button(row, "Listen", self.preview)
        self.button(row, "Approve →", self.approve)
        ttk.Label(f, textvariable=self.status, wraplength=850).pack(anchor="w", pady=4)
        ttk.Label(f, text="Adjust voice, speed or scenario and generate again until satisfied. Each generation is a separate take; prior WAVs are retained.", wraplength=850).pack(anchor="w", pady=8)

    def build_recording(self):
        f = self.stage3
        self.heading(f, "Record in Satisfactory", "Start the game with the verified UE4SS bridge. Enter decoupled Photo Mode, frame the Pioneer, hide the interface and start Steam recording manually. No TTS runs in this stage.")
        ttk.Label(f, textvariable=self.narration_status, wraplength=850).pack(anchor="w", pady=(0, 8))
        self.field(f, "Proton mailbox directory", self.mailbox, 55,
                   lambda: self.choose_dir(self.mailbox))
        ttk.Checkbutton(f, text="Send Steam timeline markers (optional)", variable=self.markers).pack(anchor="w", pady=5)
        self.field(f, "Steam marker shortcut", self.shortcut)
        self.field(f, "Focus countdown (seconds)", self.start_delay)
        self.field(f, "Audio offset (ms)", self.audio_offset)
        ttk.Label(f, text="Verify Steam owns the shortcut and KDE has no conflicting binding. Keep the game focused during playback. The recorder is not started or stopped automatically.", wraplength=850).pack(anchor="w", pady=10)
        row = ttk.Frame(f)
        row.pack(fill="x")
        self.button(row, "Start performance", self.record)
        self.button(row, "Stop performance", self.stop)

    def choose_file(self, var):
        path = filedialog.askopenfilename(parent=self.root)
        if path:
            var.set(path)

    def choose_dir(self, var):
        path = filedialog.askdirectory(parent=self.root)
        if path:
            var.set(path)

    def idle(self):
        if self.process is not None:
            raise DirectorError("Stop or finish the active task first.")

    def text(self):
        return self.editor.get("1.0", "end-1c")

    def signature(self):
        return (self.text(), self.voice.get(), self.speed.get(), self.threads.get(),
                self.gap.get(), self.tts_python.get(), self.lead.get())

    def invalidate(self, *_):
        self.approved = None
        self.narration_status.set("Narration needs preparation or approval for the current scenario.")

    def edited(self, _):
        if self.editor.edit_modified():
            self.editor.edit_modified(False)
            self.invalidate()

    def replace_text(self, text):
        self.idle()
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", text)
        self.invalidate()

    def open_scene(self):
        self.idle()
        path = filedialog.askopenfilename(filetypes=[("Scenario", "*.txt"), ("All files", "*")])
        if path:
            self.replace_text(Path(path).read_text(encoding="utf-8-sig"))
            self.path = Path(path)

    def save_scene(self):
        path = filedialog.asksaveasfilename(defaultextension=".txt", initialfile=self.path.name if self.path else "scene.txt")
        if path:
            Path(path).write_text(self.text(), encoding="utf-8")
            self.path = Path(path)

    def example(self):
        self.path = None
        self.replace_text((ROOT / "examples/FILN_Intro.txt").read_text(encoding="utf-8"))
        if not self.text().lstrip().startswith("*Pioneer Pose 0*"):
            self.editor.insert("1.0", "*Pioneer Pose 0*\n")

    def insert_pose(self):
        self.idle()
        pos = self.editor.index("insert linestart")
        self.editor.insert(pos, f"*Pioneer Pose {self.pose.get().split()[0]}* ")
        self.editor.mark_set("insert", f"{pos}+{len('*Pioneer Pose ' + self.pose.get().split()[0] + '* ')}c")
        self.editor.focus_set()

    def insert_pause(self):
        self.idle()
        raw = self.delay.get()
        import re
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", raw):
            raise DirectorError("Pause must be a nonnegative decimal.")
        self.editor.insert("insert linestart", f"*Pause {raw}*\n")

    def number_tutorial(self):
        self.idle()
        if is_performance(self.text()):
            raise DirectorError("Pose-tagged performances do not need tutorial numbers.")
        self.replace_text("\n".join(f"#{row.number} {row.text}" for row in parse_tutorial(self.text())))

    def validate(self):
        if not is_performance(self.text()):
            rows = parse_tutorial(self.text())
            self.status.set(f"Valid tutorial: {len(rows)} numbered narration phrases. No poses needed.")
            return rows
        scene = parse(self.text())
        self.status.set(f"Valid scenario: {len(scene.phrases)} spoken cues; opening pose {'yes' if scene.opening_pose else 'no'}.")
        return scene

    def next_stage(self):
        self.validate()
        self.tabs.select(self.stage2)

    def snapshot(self):
        self.validate()
        directory = self.work / uuid4().hex
        directory.mkdir()
        scene = directory / "scene.txt"
        scene.write_text(self.text(), encoding="utf-8")
        return directory, scene

    def generated(self, output, signature):
        self.validate_take(output)
        self.prepared = output
        self.generated_signature = signature
        if signature == self.signature():
            self.narration_status.set("Narration ready. Approve it in the Narration tab before recording.")
            self.status.set("Narration ready. Listen and approve, or regenerate.")
        else:
            self.narration_status.set("Scenario or settings changed during preparation. Prepare narration again.")
            self.status.set("Previous narration retained; current scenario needs preparation.")

    def tts_executable(self):
        raw = self.tts_python.get().strip()
        if not raw:
            raise DirectorError("Select the TTS Python interpreter first.")
        # Preserve the virtualenv symlink; resolving it would bypass the venv.
        exe = shutil.which(os.path.expanduser(raw))
        if not exe:
            raise DirectorError(f"TTS Python not executable: {raw}")
        return exe

    def check_tts(self):
        self.idle()
        self.launch([self.tts_executable(), "-m", "pioneer_director.tts", "--check"],
                    "TTS check")

    def generate(self):
        self.idle()
        exe = self.tts_executable()
        self.invalidate()
        if not is_performance(self.text()):
            self.number_tutorial()
        directory, scene = self.snapshot()
        output = directory / "prepared"
        signature = self.signature()
        self.launch([exe, "-m", "pioneer_director.tts", str(scene), "--output", str(output),
                     "--voice", self.voice.get(), "--speed", self.speed.get(), "--threads", self.threads.get(),
                     "--gap", self.gap.get(), "--lead-ms", self.lead.get()],
                    "TTS", lambda: self.generated(output, signature))

    def import_audio(self):
        self.idle()
        if not is_performance(self.text()):
            raise DirectorError("WAV + anchors is for pose scripts. Generate tutorial narration or use Stage 4.")
        wav = filedialog.askopenfilename(title="Select PCM WAV", filetypes=[("WAV", "*.wav")])
        if not wav:
            return
        anchors = filedialog.askopenfilename(title="Select reviewed anchors JSON", filetypes=[("JSON", "*.json")])
        if not anchors:
            return
        self.invalidate()
        directory, scene = self.snapshot()
        output = directory / "prepared"
        signature = self.signature()
        self.launch([sys.executable, "-m", "pioneer_director", "prepare", str(scene),
                     "--audio", wav, "--anchors", anchors, "--output", str(output),
                     "--lead-ms", self.lead.get()], "Import", lambda: self.generated(output, signature))

    @staticmethod
    def validate_take(output):
        if (output / "tutorial.json").is_file():
            read_bundle(output)
        else:
            load_prepared(output)

    def current_take(self):
        if self.prepared is None or self.generated_signature != self.signature():
            raise DirectorError("Generate or import narration for the current scenario and settings first.")
        self.validate_take(self.prepared)
        return self.prepared

    def preview(self):
        self.idle()
        output = self.current_take()
        player = shutil.which("pw-play")
        if not player:
            raise DirectorError("pw-play not found")
        self.launch([player, str(output / "narration.wav")], "Preview")

    def approve(self):
        self.idle()
        self.approved = self.current_take()
        if (self.approved / "tutorial.json").is_file():
            self.tabs.select(self.stage4)
            self.narration_status.set("Tutorial narration ready for movie timing, not game recording.")
            self.status.set("Open your movie and click Use Stage 2 narration.")
            return
        self.tabs.select(self.stage3)
        self.narration_status.set("Narration approved. Ready for performance.")
        self.status.set("Narration approved. Prepare the game and start recording manually.")

    def record(self):
        self.idle()
        output = self.current_take()
        if (output / "tutorial.json").is_file():
            raise DirectorError("Tutorial narration belongs in Stage 4, not game recording.")
        if output != self.approved:
            raise DirectorError("Approve the current narration before recording.")
        if not messagebox.askokcancel("Record performance", "Is the game in decoupled Photo Mode, UI hidden, and Steam recording ready?", parent=self.root):
            return
        command = [sys.executable, "-m", "pioneer_director", "play", "--prepared", str(output),
                   "--mailbox", self.mailbox.get(), "--start-delay", self.start_delay.get(),
                   "--audio-offset-ms", self.audio_offset.get()]
        if self.markers.get():
            command += ["--steam-markers", "--marker-shortcut", self.shortcut.get()]
        self.launch(command, "Recording")

    def append_log(self, value):
        self.log.configure(state="normal")
        self.log.insert("end", value)
        self.log.see("end")
        self.log.configure(state="disabled")

    def launch(self, command, kind, on_success=None):
        self.idle()
        log_path = self.work / (uuid4().hex + ".log")
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
        env["PYTHONUNBUFFERED"] = "1"
        self.worker_log = log_path
        self.last_output = ""
        self.started_at = time.monotonic()
        self.log_writer = log_path.open("wb")
        try:
            self.process = subprocess.Popen(command, stdout=self.log_writer, stderr=subprocess.STDOUT,
                                            stdin=subprocess.DEVNULL, env=env, start_new_session=True)
            self.log_reader = log_path.open("r", encoding="utf-8", errors="replace")
        except BaseException:
            self.log_writer.close()
            raise
        self.process_kind = kind
        self.on_success = on_success
        self.status.set(f"{kind} running…")
        self.append_log(f"\n[{kind}] {log_path}\nInterpreter/command: {command[0]}\n")
        self.root.after(100, self.poll)

    def read_worker_output(self):
        chunk = self.log_reader.read()
        if chunk:
            self.last_output = (self.last_output + chunk)[-12000:]
            self.append_log(chunk)

    def poll(self):
        if self.process is None:
            return
        self.read_worker_output()
        code = self.process.poll()
        if code is None:
            elapsed = int(time.monotonic() - self.started_at)
            self.status.set(f"{self.process_kind} running ({elapsed}s). See output log below.")
            self.root.after(100, self.poll)
            return
        self.read_worker_output()
        self.log_reader.close()
        self.log_writer.close()
        kind, callback = self.process_kind, self.on_success
        self.process = None
        self.on_success = None
        self.status.set(f"{kind} finished (exit {code}).")
        if code == 0 and callback:
            self.action(callback)
        elif code != 0:
            detail = worker_error_summary(self.last_output)
            self.status.set(f"{kind} failed (exit {code}). See log below.")
            messagebox.showerror("Pioneer Director",
                                 f"{kind} failed (exit {code}).\n\n{detail}\n\nFull details are in the task log.",
                                 parent=self.root)

    def stop(self):
        if self.process is not None and self.process.poll() is None:
            # Signal the scheduler itself so it can abort and reap its audio child.
            self.process.send_signal(signal.SIGINT)
            self.status.set(f"Stopping {self.process_kind}…")

    def close(self):
        if self.process is not None:
            self.stop()
            self.status.set("Waiting for the active task to stop; close again after it exits.")
            return
        try:
            self.movie.apply()
        except (OSError, ValueError, RuntimeError) as exc:
            if not messagebox.askyesno("Unsaved movie line", f"{exc}\nDiscard unsaved changes and close?", parent=self.root):
                return
        self.movie.player.close()
        self.root.destroy()


def main():
    root = tk.Tk()
    DirectorUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
