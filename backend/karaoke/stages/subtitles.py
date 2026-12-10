"""Write libass karaoke events anchored to absolute word times."""

from __future__ import annotations

from pathlib import Path

from karaoke.config import Settings
from karaoke.domain.types import RomanizedLine
from karaoke.errors import SubtitleError
from karaoke.jobs.store import atomic_output

_LITERAL_TEXT = str.maketrans({"\\": "\\\u2060", "{": r"\{", "}": r"\}"})


def _ass_clock(centiseconds: int) -> str:
    seconds, fraction = divmod(centiseconds, 100)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}.{fraction:02}"


def _header(settings: Settings) -> str:
    width, height = settings.video_dimensions
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
ScaledBorderAndShadow: yes
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Karaoke,{settings.karaoke_font_name},{round(height * 0.072)},{settings.karaoke_sung_colour},{settings.karaoke_unsung_colour},{settings.karaoke_outline_colour},&H80000000,0,0,0,0,100,100,0,0,1,{height * 0.0025:.2f},0,2,{round(width * 0.05)},{round(width * 0.05)},{round(height * 0.11)},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def build_ass(lines: list[RomanizedLine], duration: float, settings: Settings) -> str:
    events = []
    previous_end = 0.0
    for line in lines:
        if not line.words:
            continue
        last_end = previous_end
        for word in line.words:
            if not 0 <= last_end <= word.start < word.end <= duration:
                raise SubtitleError(f"Invalid word timing on line {line.line_index + 1}.")
            last_end = word.end
        start = round(max(previous_end, line.start - settings.karaoke_lead_in_seconds) * 100)
        end = round(min(duration, line.end + settings.karaoke_tail_seconds) * 100)
        events.append((line, start, end))
        previous_end = last_end

    if not events:
        raise SubtitleError("There are no timed lyrics to render.")

    output = [_header(settings)]
    for index, (line, start, end) in enumerate(events):
        if index + 1 < len(events):
            end = min(end, events[index + 1][1])
        if start >= end:
            raise SubtitleError(f"Lyric line {line.line_index + 1} is too short to render.")
        text = []
        for word in line.words:
            onset = round(word.start * 100)
            length = round(word.end * 100) - onset
            literal = " ".join(word.final_text.splitlines()).translate(_LITERAL_TEXT)
            if literal:
                text.append(rf"{{\kt{onset - start}\kf{length}}}{literal}")
        if text:
            output.append(
                f"Dialogue: 0,{_ass_clock(start)},{_ass_clock(end)},Karaoke,,0,0,0,,"
                + " ".join(text)
                + "\n"
            )
    return "".join(output)


def write_subtitles(
    destination: Path, lines: list[RomanizedLine], duration: float, settings: Settings
) -> None:
    content = build_ass(lines, duration, settings)
    with atomic_output(destination) as temporary:
        temporary.write_text(content, encoding="utf-8")
