"""Strict offline alignment; no semantic pose selection."""
from dataclasses import dataclass
import math
import re
import unicodedata

from .scenario import DirectorError, Scenario


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float


@dataclass(frozen=True)
class Anchor:
    line: int
    start: float
    end: float


def tokens(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    return re.findall(r"[^\W_]+(?:'[^\W_]+)*", text, re.UNICODE)


def align(scenario: Scenario, words: list[Word]) -> list[Anchor]:
    """Require a complete transcript in order; refuse discrepancies rather than guess."""
    observed = []
    last_start = last_end = 0.0
    for word in words:
        if (not math.isfinite(word.start) or not math.isfinite(word.end)
                or word.start < last_start or word.end < last_end
                or word.start < 0 or word.end <= word.start):
            raise DirectorError("invalid or out-of-order ASR timestamps")
        last_start, last_end = word.start, word.end
        observed.extend((token, word.start, word.end) for token in tokens(word.text))
    result = []
    cursor = 0
    for phrase in scenario.phrases:
        expected = tokens(phrase.text)
        if not expected:
            raise DirectorError(f"line {phrase.line}: no alignable words")
        chunk = observed[cursor:cursor + len(expected)]
        if [item[0] for item in chunk] != expected:
            raise DirectorError(f"line {phrase.line}: transcript differs; review recording or supply manual anchors")
        result.append(Anchor(phrase.line, chunk[0][1], chunk[-1][2]))
        cursor += len(expected)
    if cursor != len(observed):
        raise DirectorError("extra spoken words after final scenario line")
    return result


def transcribe(path, model: str, device: str) -> list[Word]:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise DirectorError("install the optional ASR extra: pip install -e '.[asr]'") from exc
    engine = WhisperModel(model, device=device,
                          compute_type="float16" if device == "cuda" else "int8")
    segments, _ = engine.transcribe(str(path), language="en", word_timestamps=True,
                                     vad_filter=False)
    result = []
    for segment in segments:
        if segment.words is None:
            raise DirectorError("ASR did not return word timestamps")
        for word in segment.words:
            if word.start is None or word.end is None:
                raise DirectorError("ASR returned an unaligned word")
            result.append(Word(word.word, word.start, word.end))
    return result
