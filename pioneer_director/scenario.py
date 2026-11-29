"""Parse authored cues; IDs are user-facing, not engine identifiers."""
from dataclasses import dataclass
from decimal import Decimal
import re
from pathlib import Path


class DirectorError(ValueError):
    pass


@dataclass(frozen=True)
class Phrase:
    line: int
    pose: int
    text: str
    pause_before: Decimal = Decimal(0)


@dataclass(frozen=True)
class OpeningPose:
    line: int
    pose: int


@dataclass(frozen=True)
class Scenario:
    phrases: tuple[Phrase, ...]
    trailing_pause: Decimal
    opening_pose: OpeningPose | None = None


def parse(text: str) -> Scenario:
    phrases = []
    pause = Decimal(0)
    opening_pose = None
    for line, raw in enumerate(text.splitlines(), 1):
        raw = raw.strip()
        if not raw:
            continue
        match = re.fullmatch(r"\*Pioneer Pose ([0-9]{1,3})\*\s*(.*)", raw)
        if match:
            pose = int(match[1])
            if not 0 <= pose <= 30:
                raise DirectorError(f"line {line}: pose outside documented Photo Mode range 0–30")
            if not match[2].strip():
                if opening_pose is not None or phrases or pause:
                    raise DirectorError(f"line {line}: a silent pose is allowed only at the opening")
                opening_pose = OpeningPose(line, pose)
                continue
            phrases.append(Phrase(line, pose, match[2].strip(), pause))
            pause = Decimal(0)
            continue
        match = re.fullmatch(r"\*Pause ([0-9]+(?:\.[0-9]+)?)\*", raw)
        if match:
            pause += Decimal(match[1])
            continue
        raise DirectorError(f"line {line}: expected *Pioneer Pose N* speech or *Pause seconds*")
    if not phrases:
        raise DirectorError("scenario has no spoken pose cues")
    return Scenario(tuple(phrases), pause, opening_pose)


def load(path: Path) -> Scenario:
    return parse(path.read_text(encoding="utf-8-sig"))
