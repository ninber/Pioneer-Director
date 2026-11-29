"""Correlated local file transport for the UE4SS Photo Mode diagnostic."""
import argparse
from dataclasses import asdict, dataclass
import fcntl
import json
import math
import os
from pathlib import Path
import sys
import time
from uuid import uuid4

from .scenario import DirectorError


@dataclass(frozen=True)
class PhotoModeState:
    pose: float
    component_address: str
    component_name: str
    setter_clock_ms: float | None = None
    camera_address: str | None = None


class FileBridge:
    """One outstanding request across cooperating host processes."""

    def __init__(self, directory: Path, timeout: float = 4):
        if not math.isfinite(timeout) or not 1 <= timeout <= 29:
            raise ValueError("timeout must be between 1 and 29 seconds")
        self.directory = Path(directory)
        self.timeout = timeout

    def _request(self, command: str, argument: str = "") -> str:
        end = time.monotonic() + self.timeout
        with (self.directory / ".host.lock").open("ab") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise DirectorError("another host request is in progress") from exc
            return self._exchange(command, argument, end)

    def _exchange(self, command: str, argument: str, end: float) -> str:
        token = uuid4().hex
        request = self.directory / "request"
        temp = self.directory / f"request-{token}.tmp"
        response = self.directory / f"reply-{token}"
        deadline = math.ceil(time.time() + self.timeout)
        try:
            temp.write_text(f"PDM1\n{token}\n{deadline}\n{command}\n{argument}\n", encoding="ascii")
            # Publish without replacing a request that Lua may be reading.
            try:
                os.link(temp, request)
            except FileExistsError as exc:
                raise DirectorError("an earlier mailbox request is still pending") from exc
            while True:
                try:
                    contents = response.read_text(encoding="utf-8")
                    break
                except FileNotFoundError:
                    remaining = end - time.monotonic()
                    if remaining <= 0:
                        raise DirectorError(
                            f"{command} timed out ({token}); execution outcome unknown"
                        ) from None
                    time.sleep(min(0.01, remaining))
            parts = contents.split("\n", 3)
            if len(parts) != 4 or parts[:2] != ["PDM1", token]:
                raise DirectorError("invalid mailbox acknowledgment")
            if parts[2] != "ok":
                raise DirectorError(parts[3] if parts[2] == "error" else "invalid reply status")
            return parts[3]
        finally:
            temp.unlink(missing_ok=True)
            response.unlink(missing_ok=True)

    def ping(self) -> str:
        return self._request("ping")

    def trace_start(self) -> None:
        if self._request("trace_start") != "armed":
            raise DirectorError("invalid trace acknowledgment")

    def trace_stop(self) -> dict:
        dropped, *lines = self._request("trace_stop").splitlines()
        rows = []
        for row in lines:
            key, value, reset, address, name = row.split("\t", 4)
            if reset not in ("true", "false"):
                raise DirectorError("invalid traced Boolean")
            rows.append({"key": key, "value": float(value), "is_reset_call": reset == "true",
                         "component_address": address, "component_name": self._component_name(name)})
        return {"dropped": int(dropped), "records": rows}

    @staticmethod
    def _component_name(name: str) -> str:
        # The first PDM1 Lua build appended gsub's replacement count.
        return name.partition("\t")[0]

    def get_state(self) -> PhotoModeState:
        pose, address, name = self._request("get_state").split("\t", 2)
        return PhotoModeState(float(pose), address, self._component_name(name))

    def set_pose(self, pose: int) -> PhotoModeState:
        if type(pose) is not int or not 0 <= pose <= 30:
            raise DirectorError("pose outside traced UI range 0–30")
        state, clock_ms = self._request("set_pose", str(pose)).rsplit("\t", 1)
        value, address, name = state.split("\t", 2)
        if float(value) != pose:
            raise DirectorError("unexpected pose readback")
        return PhotoModeState(float(value), address, self._component_name(name), float(clock_ms))

    @staticmethod
    def _playback_state(body: str, *, has_clock: bool = False) -> PhotoModeState:
        clock = None
        if has_clock:
            body, raw_clock = body.rsplit("\t", 1)
            clock = float(raw_clock)
        pose, address, name, camera = body.split("\t")
        if not address.isascii() or not address.isdecimal() or not camera.isascii() or not camera.isdecimal():
            raise DirectorError("invalid playback identity")
        value = float(pose)
        if not math.isfinite(value) or value != int(value) or not 0 <= value <= 30:
            raise DirectorError("invalid playback pose")
        if clock is not None and (not math.isfinite(clock) or clock < 0):
            raise DirectorError("invalid setter clock")
        return PhotoModeState(value, address, name, clock, camera)

    def play_state(self) -> PhotoModeState:
        return self._playback_state(self._request("play_state"))

    def play_pose(self, pose: int, expected: PhotoModeState) -> PhotoModeState:
        if type(pose) is not int or not 0 <= pose <= 30:
            raise DirectorError("pose outside traced UI range 0–30")
        for identity in (expected.component_address, expected.camera_address):
            if not identity or not identity.isascii() or not identity.isdecimal():
                raise DirectorError("guarded playback requires verified component and camera identity")
        state = self._playback_state(
            self._request("play_pose", f"{pose} {expected.component_address} {expected.camera_address}"),
            has_clock=True,
        )
        if (state.pose != pose or state.component_address != expected.component_address
                or state.camera_address != expected.camera_address):
            raise DirectorError("guarded pose acknowledgment did not match")
        return state


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("command", choices=("ping", "trace_start", "trace_stop", "get_state", "set_pose"))
    parser.add_argument("pose", type=int, nargs="?")
    args = parser.parse_args()
    if (args.command == "set_pose") != (args.pose is not None):
        parser.error("only set_pose requires a pose argument")
    bridge = FileBridge(args.directory)
    try:
        operation = getattr(bridge, args.command)
        result = operation() if args.pose is None else operation(args.pose)
        if isinstance(result, PhotoModeState):
            result = asdict(result)
        print(json.dumps(result))
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
