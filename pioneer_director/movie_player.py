"""Own a separate mpv video window via private Unix-socket JSON IPC."""
import json
import math
from pathlib import Path
import socket
import subprocess
import tempfile
import time
from uuid import uuid4

from .movie import executable
from .scenario import DirectorError


class MoviePlayer:
    def __init__(self):
        self.process = None
        self.temp = None
        self.path = None

    def alive(self):
        return self.process is not None and self.process.poll() is None

    def open(self, path, start_ms=0):
        mpv = executable("mpv")
        self.close()
        self.temp = tempfile.TemporaryDirectory(prefix="pioneer-mpv-")
        self.path = Path(self.temp.name) / "ipc"
        try:
            self.process = subprocess.Popen([
                mpv, "--no-config", "--terminal=no", "--pause=yes", "--keep-open=yes",
                "--force-window=yes", f"--input-ipc-server={self.path}",
                f"--start={start_ms / 1000:.3f}", "--", str(path),
            ], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except BaseException:
            self.close()
            raise

    def request(self, *command):
        if not self.alive() or not self.path.is_socket():
            raise DirectorError("Video player is not ready. Open video or wait for it to load.")
        token = uuid4().int & ((1 << 63) - 1)
        payload = json.dumps({"command": list(command), "request_id": token}).encode() + b"\n"
        deadline = time.monotonic() + .25
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
                connection.settimeout(.25)
                connection.connect(str(self.path))
                connection.sendall(payload)
                buffer = b""
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError("mpv reply timeout")
                    connection.settimeout(remaining)
                    data = connection.recv(16384)
                    if not data:
                        raise DirectorError("Video player closed its IPC connection")
                    buffer += data
                    if len(buffer) > 262144:
                        raise DirectorError("Oversized video player reply")
                    while b"\n" in buffer:
                        raw, buffer = buffer.split(b"\n", 1)
                        row = json.loads(raw)
                        if row.get("request_id") != token:
                            continue
                        if row.get("error") != "success":
                            raise DirectorError(f"Video player: {row.get('error', 'unknown error')}")
                        return row.get("data")
        except (OSError, ValueError) as exc:
            raise DirectorError(f"Video player IPC: {exc}") from exc

    def position(self):
        value = self.request("get_property", "time-pos")
        if type(value) not in (int, float) or not math.isfinite(value):
            raise DirectorError("Video position not available")
        return max(0, round(value * 1000))

    def seek(self, ms):
        self.request("seek", ms/1000, "absolute+exact")

    def pause(self):
        self.request("set_property", "pause", True)

    def toggle(self):
        self.request("cycle", "pause")

    def close(self):
        try:
            if self.alive():
                self.process.terminate()
                try:
                    self.process.wait(timeout=.75)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait()
        finally:
            self.process = None
            if self.temp:
                self.temp.cleanup()
            self.temp = None
            self.path = None
