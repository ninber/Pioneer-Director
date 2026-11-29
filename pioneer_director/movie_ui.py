"""Independent movie narration tab using the existing worker/log infrastructure."""
from dataclasses import replace
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from uuid import uuid4

from .movie import Project, parse_time, format_time, parse_script, executable
from .movie_player import MoviePlayer
from .scenario import DirectorError
from .tts import RATE, VOICES


class MovieTab:
    def __init__(self, app, frame):
        self.app = app
        self.frame = frame
        self.project = None
        self.player = MoviePlayer()
        self.position_ms = 0
        self.selected = None
        self.loading = False
        self.last_export = None
        self.clip_lengths = {}
        self.source_label = tk.StringVar(value="Open a video or existing narration project.")
        self.clock = tk.StringVar(value="00:00:00.000")
        self.new_time = tk.StringVar(value="0.000")
        self.edit_time = tk.StringVar(value="0.000")
        self.voice = tk.StringVar(value="bm_george")
        self.speed = tk.StringVar(value="1.0")
        self.original_volume = tk.StringVar(value="0.25")
        self.timing_detail = tk.StringVar(value="Select a marker to see its timing budget.")
        self.detail = tk.StringVar(value="Left-click timeline to seek; right-click to add a marker.")
        app.heading(frame, "Movie narration", "Existing video only. Add timed lines, audition each WAV, then export narration or a new mixed movie. No game connection.")
        row = ttk.Frame(frame)
        row.pack(fill="x")
        for label, command in (("Open video…", self.new), ("Open project…", self.open_project),
                               ("Import timestamps…", self.import_script), ("Show source video", self.show_source)):
            app.button(row, label, command)
        row = ttk.Frame(frame)
        row.pack(fill="x")
        app.button(row, "Use Stage 2 narration", self.import_current)
        app.button(row, "Open narration bundle…", self.import_saved)
        ttk.Label(frame, textvariable=self.source_label, wraplength=860).pack(anchor="w")
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=(2, 0))
        app.button(row, "Play / pause", self.toggle)
        app.button(row, "Mark current position", self.mark_current)
        ttk.Label(row, textvariable=self.clock, width=17).pack(side="left")
        ttk.Entry(row, textvariable=self.new_time, width=15).pack(side="left", padx=3)
        app.button(row, "Add at time", self.add_manual)
        self.timeline = tk.Canvas(frame, height=48, background="#252b35", highlightthickness=0)
        self.timeline.pack(fill="x", pady=(3, 2))
        self.timeline.bind("<Configure>", lambda event: self.draw())
        self.timeline.bind("<Button-1>", lambda event: app.action(lambda: self.seek_click(event.x)))
        self.timeline.bind("<Button-3>", lambda event: app.action(lambda: self.mark_click(event.x)))
        ttk.Label(frame, textvariable=self.detail, wraplength=860).pack(anchor="w")
        # Keep the editor and actions visible even when the table shrinks.
        actions = ttk.Frame(frame)
        actions.pack(side="bottom", fill="x", pady=(4, 0))
        app.button(actions, "Generate missing", self.generate_missing)
        app.button(actions, "Regenerate line", self.generate_one)
        app.button(actions, "Listen to line", self.listen)
        app.button(actions, "Export WAV/SRT", lambda: self.export(False))
        app.button(actions, "Render movie & preview", lambda: self.export(True))
        mix = ttk.Frame(frame)
        mix.pack(side="bottom", fill="x")
        ttk.Label(mix, text="Original audio relative volume (0–1)").pack(side="left")
        ttk.Entry(mix, textvariable=self.original_volume, width=6).pack(side="left", padx=6)
        app.button(mix, "Open last export", self.open_export)
        edit = ttk.Frame(frame)
        edit.pack(side="bottom", fill="x")
        row = ttk.Frame(edit)
        row.pack(fill="x")
        ttk.Label(row, text="Time").pack(side="left")
        ttk.Entry(row, textvariable=self.edit_time, width=15).pack(side="left", padx=4)
        ttk.Combobox(row, textvariable=self.voice, values=VOICES, width=12, state="readonly").pack(side="left", padx=4)
        ttk.Label(row, text="Speed").pack(side="left")
        ttk.Entry(row, textvariable=self.speed, width=5).pack(side="left", padx=4)
        app.button(row, "Apply line", self.apply)
        app.button(row, "Seek to line", self.seek_selected)
        app.button(row, "Use playhead", self.move_selected)
        app.button(row, "Delete line", self.delete)
        timing = ttk.Frame(edit)
        timing.pack(fill="x")
        app.button(timing, "Stretch video to fit", self.stretch)
        app.button(timing, "Reset stretch", self.reset_stretch)
        ttk.Label(timing, textvariable=self.timing_detail, wraplength=570).pack(side="left", fill="x", expand=True)
        self.text = tk.Text(edit, height=3, wrap="word", undo=True)
        self.text.pack(fill="x")
        table_frame = ttk.Frame(frame)
        table_frame.pack(fill="both", expand=True, pady=3)
        columns = ("number", "time", "length", "voice", "text", "state")
        self.table = ttk.Treeview(table_frame, columns=columns, show="headings", height=4, selectmode="browse")
        for column, title, width in zip(columns, ("Tag", "Source start", "Length", "Voice", "Narration", "Timing"),
                                        (48, 118, 75, 98, 300, 125)):
            self.table.heading(column, text=title)
            self.table.column(column, width=width, minwidth=45, stretch=column == "text")
        scroll = ttk.Scrollbar(table_frame, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", self.selection)
        self.table.bind("<Double-1>", lambda event: app.action(self.seek_selected))
        self.app.root.after(200, self.poll)

    def require(self):
        if self.project is None:
            raise DirectorError("Open a movie or project first.")
        return self.project

    def line(self):
        p = self.require()
        line = next((row for row in p.lines if row.id == self.selected), None)
        if line is None:
            raise DirectorError("Select a narration line first.")
        return line

    def load_editor(self, line):
        self.selected = line.id if line else None
        self.edit_time.set(format_time(line.start_ms) if line and line.start_ms is not None else "")
        self.voice.set(line.voice if line else "bm_george")
        self.speed.set(str(line.speed) if line else "1.0")
        self.text.delete("1.0", "end")
        if line:
            self.text.insert("1.0", line.text)
        self.update_budget()

    def draft(self):
        line = self.line()
        raw = self.edit_time.get().strip()
        value = replace(line, start_ms=parse_time(raw) if raw else None,
                        text=self.text.get("1.0", "end-1c").strip(),
                        voice=self.voice.get(), speed=float(self.speed.get()))
        value.validate(self.project.duration_ms)
        return value

    def apply(self, refresh=True):
        if self.selected is None:
            return
        value = self.draft()
        old = self.line()
        if value != old:
            self.app.idle()
            self.project.lines[self.project.lines.index(old)] = value
            try:
                self.project.save()
            except BaseException:
                self.project.lines[self.project.lines.index(value)] = old
                raise
        if refresh:
            self.refresh()

    def selection(self, _):
        if self.loading:
            return
        ids = self.table.selection()
        if not ids or ids[0] == self.selected:
            return
        try:
            self.apply(refresh=False)
        except (OSError, ValueError, RuntimeError) as exc:
            if self.selected:
                self.table.selection_set(self.selected)
            self.app.action(lambda: self.raise_error(exc))
            return
        target = next((line for line in self.project.lines if line.id == ids[0]), None)
        self.load_editor(target)
        self.refresh()

    @staticmethod
    def raise_error(exc):
        raise exc

    def set_project(self, project):
        self.player.close()
        self.project = project
        self.last_export = None
        self.position_ms = 0
        self.clock.set(format_time(0))
        self.source_label.set(f"{project.video.name}  |  {format_time(project.duration_ms)}  |  Project saved at {project.path}")
        self.load_editor(None)
        self.refresh()
        self.app.status.set("Movie project loaded. Show source video or enter timestamps manually.")

    def new(self):
        self.app.idle()
        self.apply()
        path = filedialog.askopenfilename(title="Select source video", parent=self.app.root)
        if not path:
            return
        destination = self.app.work / ("movie-" + uuid4().hex) / "project.json"
        project = Project.new(destination, Path(path))
        self.set_project(project)
        self.show_source()

    def open_project(self):
        self.app.idle()
        self.apply()
        path = filedialog.askopenfilename(title="Open movie project", filetypes=[("Movie project", "*.json")], parent=self.app.root)
        if path:
            self.set_project(Project.load(Path(path)))

    def import_current(self):
        self.app.idle()
        self.import_bundle(self.app.current_take())

    def import_saved(self):
        self.app.idle()
        path = filedialog.askdirectory(title="Select prepared tutorial narration folder", parent=self.app.root)
        if path:
            self.import_bundle(Path(path))

    def import_bundle(self, path):
        self.app.idle()
        self.apply()
        project = self.require()
        if not (path / "tutorial.json").is_file():
            raise DirectorError("Generate plain tutorial narration in Stage 2 first.")
        if project.lines and not messagebox.askyesno("Import numbered narration",
                "Update matching numbered tags with Stage 2 text and audio? Existing timestamps, extensions and other tags are retained.",
                parent=self.app.root):
            return
        updated = project.import_bundle(path)
        first = next((line for line in updated if line.start_ms is None), updated[0])
        self.load_editor(first)
        self.refresh()
        self.app.status.set("Narration imported. Select unplaced tags and assign timestamps; no TTS needed.")

    def import_script(self):
        self.app.idle()
        self.apply()
        project = self.require()
        path = filedialog.askopenfilename(title="Timestamp script: time | narration", parent=self.app.root)
        if path:
            lines = parse_script(Path(path).read_text(encoding="utf-8-sig"),
                                 project.duration_ms, self.app.voice.get(), float(self.app.speed.get()))
            added = [project.add(line.start_ms, line.text, line.voice, line.speed) for line in lines]
            project.save()
            self.load_editor(added[0])
            self.refresh()

    def show_source(self):
        project = self.require()
        project.verify_source()
        self.player.open(project.video, self.position_ms)
        self.detail.set("Source video opened in mpv. Left-click timeline to seek; right-click to mark.")

    def toggle(self):
        self.require()
        if not self.player.alive():
            self.show_source()
        else:
            self.player.toggle()

    def pause_if_open(self):
        if self.player.alive():
            self.player.pause()

    def seek(self, ms):
        project = self.require()
        ms = max(0, min(project.duration_ms-1, ms))
        if self.player.alive():
            self.player.seek(ms)
        self.position_ms = ms
        self.clock.set(format_time(ms))
        self.draw()

    def seek_selected(self):
        self.apply()
        line = self.line()
        if line.start_ms is None:
            raise DirectorError("Assign this tag a timestamp first.")
        self.seek(line.start_ms)

    def x_time(self, x):
        width = max(1, self.timeline.winfo_width())
        return min(self.require().duration_ms - 1, max(0, round(x/width * self.project.duration_ms)))

    def seek_click(self, x):
        ms = self.x_time(x)
        width = max(1, self.timeline.winfo_width())
        near = min(self.project.placed(), key=lambda line: abs(line.start_ms-ms), default=None)
        if near is not None and abs(near.start_ms-ms) * width / self.project.duration_ms <= 6:
            self.apply(refresh=False)
            # Applying the current draft can replace this very line.
            near = next(line for line in self.project.lines if line.id == near.id)
            self.load_editor(near)
            self.refresh()
            ms = near.start_ms
        self.seek(ms)

    def mark_click(self, x):
        position = self.x_time(x)
        self.pause_if_open()
        self.seek(position)
        self.add(position)

    def mark_current(self):
        self.require()
        if self.player.alive():
            self.player.pause()
            self.position_ms = self.player.position()
        self.add(min(self.project.duration_ms-1, self.position_ms))

    def move_selected(self):
        self.app.idle()
        self.line()
        if self.player.alive():
            self.player.pause()
            self.position_ms = self.player.position()
        self.edit_time.set(format_time(min(self.project.duration_ms-1, self.position_ms)))
        self.apply()

    def add_manual(self):
        self.add(parse_time(self.new_time.get()))

    def add(self, ms):
        self.app.idle()
        self.apply()
        project = self.require()
        pending = [line for line in project.ordered() if line.start_ms is None]
        selected = next((line for line in pending if line.id == self.selected), None)
        if pending:
            original = selected or pending[0]
            line = replace(original, start_ms=ms)
            project.lines[project.lines.index(original)] = line
        else:
            line = project.add(ms, voice=self.app.voice.get(), speed=float(self.app.speed.get()))
        project.save()
        self.load_editor(line)
        self.refresh()
        self.text.focus_set()

    def delete(self):
        self.app.idle()
        line = self.line()
        if not messagebox.askyesno("Delete marker", "Delete the selected narration line? Cached audio is kept.", parent=self.app.root):
            return
        self.project.lines.remove(line)
        self.project.save()
        self.load_editor(None)
        self.refresh()

    def update_budget(self):
        if self.project is None or self.selected is None:
            self.timing_detail.set("Select a marker to see its timing budget.")
            return
        line = self.line()
        if line.start_ms is None:
            self.timing_detail.set(f"#{line.number}: assign a timestamp using the playhead or manual time.")
            return
        try:
            slot, available, required, shortage = self.project.timing(line)
        except (OSError, ValueError):
            self.timing_detail.set(f"#{line.number}: generate audio to check timing.")
            return
        info = (f"#{line.number}: voice {required/1000:.3f}s / available {available/1000:.3f}s")
        if shortage:
            info += f" — exceeds by {shortage/1000:.3f}s. Shorten text + regenerate, or stretch."
        elif line.extra_ms:
            info += f" — source extended {line.extra_ms/1000:.3f}s."
        else:
            info += " — fits."
        self.timing_detail.set(info)

    def change_extension(self, line, extra):
        index = self.project.lines.index(line)
        self.project.lines[index] = replace(line, extra_ms=extra)
        try:
            self.project.save()
        except BaseException:
            self.project.lines[index] = line
            raise
        self.refresh()

    def stretch(self):
        self.app.idle()
        self.apply()
        line = self.line()
        slot, available, required, shortage = self.project.timing(line)
        if not shortage:
            self.app.status.set(f"Marker #{line.number} already fits.")
            return
        if slot <= 0:
            raise DirectorError("Cannot stretch a zero-length source interval; choose distinct marker timestamps.")
        extra = max(0, required-slot)
        speed = slot/(slot+extra)
        if messagebox.askyesno("Extend video segment",
                f"Marker #{line.number}: extend its source segment by {extra/1000:.3f}s total "
                f"(video speed {speed*100:.1f}%). Later output times shift; source markers and WAVs stay fixed. "
                "The movie must be re-encoded. Apply?", parent=self.app.root):
            self.change_extension(line, extra)

    def reset_stretch(self):
        self.app.idle()
        self.apply()
        self.change_extension(self.line(), 0)

    def refresh(self):
        if self.project is None:
            return
        self.loading = True
        try:
            children = self.table.get_children()
            if children:
                self.table.delete(*children)
            self.clip_lengths = {}
            for line in self.project.ordered():
                frames = 0
                state = "Empty" if not line.text.strip() else "Not generated"
                if line.text.strip():
                    try:
                        frames = self.project.clip_frames(line)
                        if line.start_ms is None:
                            state = "Unplaced"
                        else:
                            slot, available, required, shortage = self.project.timing(line)
                            state = f"+{shortage/1000:.3f}s over" if shortage else ("Stretched" if line.extra_ms else "Ready")
                    except (OSError, ValueError):
                        pass
                if frames:
                    self.clip_lengths[line.id] = (frames, state)
                self.table.insert("", "end", iid=line.id, values=(
                    f"#{line.number}", format_time(line.start_ms) if line.start_ms is not None else "Unplaced", f"{frames/RATE:.2f} s" if frames else "—",
                    line.voice, line.text.replace("\n", " "), state))
            if self.selected and self.table.exists(self.selected):
                self.table.selection_set(self.selected)
                self.table.see(self.selected)
        finally:
            self.loading = False
        self.update_budget()
        self.draw()

    def draw(self):
        canvas = self.timeline
        canvas.delete("all")
        if self.project is None:
            return
        width = max(1, canvas.winfo_width())
        total = self.project.duration_ms
        for line in self.project.placed():
            x = line.start_ms / total * width
            clip = self.clip_lengths.get(line.id)
            color = "#60c9a4" if clip else "#e5aa52"
            if clip:
                frames, state = clip
                # Timeline stays in source coordinates; extended time is shown in the budget.
                effective = max(0, frames * 1000 / RATE - line.extra_ms)
                end_x = min(width, x + effective / total * width)
                canvas.create_rectangle(x, 17, max(x+1, end_x), 26,
                                        fill="#ef6c6c" if state not in ("Ready", "Stretched") else color, outline="")
            if line.id == self.selected:
                color = "#f6f6f6"
            canvas.create_line(x, 8, x, 43, fill=color, width=2)
            canvas.create_polygon(x-4, 7, x+4, 7, x, 15, fill=color, outline="")
            canvas.create_text(min(width-12, x+5), 0, anchor="nw", text=f"#{line.number}", fill=color, font=("TkDefaultFont", 8))
        for i in range(5):
            x = width * i/4
            anchor = "nw" if i == 0 else "ne" if i == 4 else "n"
            canvas.create_text(x, 29, anchor=anchor, fill="#a8b0bc",
                               text=format_time(round(total*i/4))[0:8], font=("TkDefaultFont", 8))
        x = min(width, self.position_ms / total * width)
        canvas.create_line(x, 0, x, 48, fill="#ef6c6c", width=2)

    def poll(self):
        try:
            if self.project and self.player.alive() and self.app.tabs.select() == str(self.frame):
                ms = min(self.project.duration_ms-1, self.player.position())
                if ms != self.position_ms:
                    self.position_ms = ms
                    self.clock.set(format_time(ms))
                    self.draw()
        except (OSError, ValueError):
            # Loading and EOF can temporarily make time-pos unavailable.
            pass
        finally:
            self.app.root.after(200, self.poll)

    def generate_missing(self):
        self.generate(False)

    def generate_one(self):
        self.generate(True)

    def generate(self, selected):
        self.app.idle()
        self.apply()
        project = self.require()
        if not project.lines:
            raise DirectorError("Add narration markers first.")
        self.pause_if_open()
        command = [self.app.tts_executable(), "-m", "pioneer_director.movie", str(project.path),
                   "generate", "--threads", self.app.threads.get()]
        if selected:
            command += ["--line", self.line().id, "--force"]
        self.app.launch(command, "Movie TTS", self.refresh)

    def listen(self):
        self.app.idle()
        self.apply()
        line = self.line()
        self.project.clip_frames(line)
        self.pause_if_open()
        self.app.launch([executable("pw-play"), str(self.project.clip(line))], "Phrase preview")

    def export(self, movie):
        self.app.idle()
        self.apply()
        project = self.require()
        self.pause_if_open()
        output = project.path.parent / "exports" / uuid4().hex
        command = [sys.executable, "-m", "pioneer_director.movie", str(project.path),
                   "export", "--output", str(output), "--original-volume", self.original_volume.get()]
        if movie:
            command.append("--movie")
        def completed():
            self.last_export = output
            self.detail.set(f"Export saved: {output}")
            if movie:
                # Keep the source-coordinate editor player separate from the retimed preview.
                import subprocess
                subprocess.Popen([executable("mpv"), "--no-config", "--", str(output / "narrated.mkv")], start_new_session=True)
        self.app.launch(command, "Movie export" if movie else "Narration export", completed)

    def open_export(self):
        if self.last_export is None:
            raise DirectorError("No export in this session. Find previous exports in the project directory.")
        # Open a directory, not an arbitrary URL or shell command.
        import subprocess
        subprocess.Popen([executable("xdg-open"), str(self.last_export)], start_new_session=True)
