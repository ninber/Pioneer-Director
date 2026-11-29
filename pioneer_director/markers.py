"""Optional Steam recording hotkey, never used to control game poses."""
import shutil
import subprocess
import time

from .scenario import DirectorError

# Require an explicit choice: desktop shortcuts can conflict with Steam.
# Linux input-event codes: left Ctrl=29, Shift=42, Alt=56, F1–F10=59–68,
# F11=87, F12=88. Restrict the accepted syntax to modified function keys.
MODIFIERS = {"ctrl": 29, "shift": 42, "alt": 56}
FUNCTION_KEYS = {**{f"f{i}": 58 + i for i in range(1, 11)}, "f11": 87, "f12": 88}


def shortcut_events(shortcut: str):
    parts = shortcut.casefold().split("+")
    mods, key = parts[:-1], parts[-1]
    if (not mods or len(set(mods)) != len(mods) or any(m not in MODIFIERS for m in mods)
            or key not in FUNCTION_KEYS):
        raise DirectorError("marker shortcut must be modifiers plus F1–F12, e.g. Ctrl+F8")
    codes = [MODIFIERS[m] for m in mods] + [FUNCTION_KEYS[key]]
    release = tuple(f"{code}:0" for code in reversed(codes))
    return tuple(f"{code}:1" for code in codes) + release, release

TIMEOUT = 0.25
# Reserve time for the command and a best-effort release on failure.
MIN_SLACK = 0.65


class SteamMarkers:
    def __init__(self, shortcut: str):
        self.press, self.release = shortcut_events(shortcut)
        self.shortcut = shortcut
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
            result = self._run(self.press)
            if result.returncode != 0:
                raise OSError(result.stderr.strip() or f"ydotool exited {result.returncode}")
        except (OSError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
            # A partially delivered chord could leave keys pressed. Try to release
            # only the keys owned by this chord, then disable further attempts.
            try:
                self._run(self.release)
            except (OSError, subprocess.SubprocessError):
                pass
            self.disabled_reason = str(exc) or type(exc).__name__
            if isinstance(exc, KeyboardInterrupt):
                raise
            return {"status": "failed", "reason": self.disabled_reason,
                    "elapsed_ms": (time.monotonic() - started) * 1000,
                    "release": "attempted; delivery unverified"}
        return {"status": "shortcut_sent", "shortcut": self.shortcut, "elapsed_ms": (time.monotonic() - started) * 1000,
                "steam_confirmed": False}
