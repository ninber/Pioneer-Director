"""Optional Steam recording hotkey, never used to control game poses."""
import shutil
import subprocess
import time

# Linux input-event codes: KEY_LEFTCTRL = 29, KEY_F12 = 88.
# ydotool 1.x sends raw key down/up events via its existing daemon.
PRESS = ("29:1", "88:1", "88:0", "29:0")
RELEASE = ("88:0", "29:0")
TIMEOUT = 0.25
# Reserve time for the command and a best-effort release on failure.
MIN_SLACK = 0.65


class SteamMarkers:
    def __init__(self):
        self.executable = shutil.which("ydotool")
        self.disabled_reason = None if self.executable else "ydotool not installed"

    def _run(self, events):
        return subprocess.run(
            [self.executable, "key", "--key-delay=12", *events],
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=TIMEOUT, check=False,
        )

    def send(self):
        if self.disabled_reason:
            return {"status": "unavailable", "reason": self.disabled_reason}
        started = time.monotonic()
        try:
            result = self._run(PRESS)
            if result.returncode != 0:
                raise OSError(result.stderr.strip() or f"ydotool exited {result.returncode}")
        except (OSError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
            # A partially delivered chord could leave keys pressed. Try to release
            # only the keys owned by this chord, then disable further attempts.
            try:
                self._run(RELEASE)
            except (OSError, subprocess.SubprocessError):
                pass
            self.disabled_reason = str(exc) or type(exc).__name__
            if isinstance(exc, KeyboardInterrupt):
                raise
            return {"status": "failed", "reason": self.disabled_reason,
                    "elapsed_ms": (time.monotonic() - started) * 1000,
                    "release": "attempted; delivery unverified"}
        return {"status": "shortcut_sent", "elapsed_ms": (time.monotonic() - started) * 1000,
                "steam_confirmed": False}
