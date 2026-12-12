"""
karaoke/domain/types.py
-----------------------
Core domain dataclasses shared across all pipeline stages.

Responsibilities:
  - Define the data shapes that flow between pipeline stages.
  - Be importable with zero side effects (no ML, no I/O).

Position in flow: imported by every stage module as the common vocabulary.
Think of these as the DTOs (Data Transfer Objects) of the pipeline.

SPRING ANALOGY (for the LEARN.md audience):
  Each dataclass here ≈ an immutable @Value-annotated DTO in Java.
  `frozen=True` ≈ making all fields `final`.

Language codes:
  We use the two-letter ISO 639-1 codes (`ml`, `hi`) throughout the
  public-facing API and config, and convert to ISO 639-3 (`mal`, `hin`)
  only when calling ctc-forced-aligner, which requires three-letter codes.

DO NOT:
  - Import from stages/ or jobs/ here (would create circular dependencies).
  - Add methods with side effects (file I/O, model calls) to these classes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

# ---------------------------------------------------------------------------
# Language code
# ---------------------------------------------------------------------------


class Language(str, Enum):
    """
    Supported language codes (ISO 639-1).

    Supports Malayalam, Hindi, and English.  Adding a new language
    requires: (1) adding an entry here, (2) adding ISO 639-3 mapping in
    stages/alignment.py, (3) adding a Romanizer in stages/transliteration.py,
    and (4) updating DOCUMENTATION.md § Supported Languages.
    """

    MALAYALAM = "ml"
    HINDI = "hi"
    ENGLISH = "en"

    def to_iso639_3(self) -> str:
        """
        Return the ISO 639-3 code required by ctc-forced-aligner.

        ctc-forced-aligner uses three-letter codes.  We store two-letter
        codes elsewhere to match the user-facing API.
        """
        mapping = {
            Language.MALAYALAM: "mal",
            Language.HINDI: "hin",
            Language.ENGLISH: "eng",
        }
        return mapping[self]


# ---------------------------------------------------------------------------
# Job state
# ---------------------------------------------------------------------------


class JobStatus(str, Enum):
    """
    Lifecycle states of a Karaoke Forge job.

    Stored in state.json.  The API and UI map these to progress indicators.

    Transitions:
      pending → running → (stage completions) → done
                       ↘ failed
                       ↘ cancelled
    """

    PENDING = "pending"  # Enqueued in RQ, not yet started.
    RUNNING = "running"  # Worker has picked it up; at least one stage active.
    REVIEW = "review"
    DONE = "done"  # All stages completed; output file is ready.
    FAILED = "failed"  # An unrecoverable error occurred; see state.json.
    CANCELLED = "cancelled"  # User requested cancellation; worker cleaned up.


# ---------------------------------------------------------------------------
# Lyric structures
# ---------------------------------------------------------------------------


@dataclass
class LyricWord:
    """
    One word from the user-supplied lyrics, after normalization.

    `text` is in the original script (Malayalam or Devanagari).
    `line_index` and `word_index` are stable identifiers used to match
    this word back to its AlignedWord after alignment.

    `is_latin` is True when the word is already in Latin script (code-mixed
    English words inside otherwise Indic lyrics).  Latin words pass through
    transliteration unchanged.
    """

    text: str  # Original-script word text (NFC-normalized).
    line_index: int  # 0-based index of the lyric line this word belongs to.
    word_index: int  # 0-based index of this word within its line.
    is_latin: bool = False  # True for code-mixed English tokens.


@dataclass
class LyricLine:
    """
    One lyric line (a row in the input text file) after normalization.

    `words` contains the per-word breakdown.  Blank lines (section breaks)
    are represented by a LyricLine with an empty `words` list; they are
    preserved for downstream gap-handling in subtitles.py.

    `line_index` is the 0-based position in the full lyrics list,
    including blank-line separators.
    """

    text: str  # Full normalized line text.
    line_index: int  # 0-based position in full lyrics list.
    words: list[LyricWord] = field(default_factory=list)
    is_blank: bool = False  # True for section-break blank lines.


# ---------------------------------------------------------------------------
# Alignment output
# ---------------------------------------------------------------------------


@dataclass
class AlignedWord:
    """
    One word after ctc-forced-aligner has assigned timing.

    Timestamps are in seconds (float), not centiseconds.
    centisecond conversion happens only in subtitles.py to avoid
    intermediate rounding accumulating across a line (see DECISIONS.md
    § ASS centisecond drift).

    `score` is the alignment confidence in [0.0, 1.0].  Scores below
    `config.aligner_low_score_threshold` are flagged for user review.

    `is_flagged` is set by the alignment stage based on score and gap checks.
    It is NOT set here; alignment.py sets it after scoring.
    """

    text: str  # Original-script word text (same as LyricWord.text).
    start: float  # Word start time in seconds.
    end: float  # Word end time in seconds.
    score: float  # Confidence in [0.0, 1.0]; lower = less certain.
    line_index: int  # Matches LyricWord.line_index.
    word_index: int  # Matches LyricWord.word_index.
    is_flagged: bool = False  # True if below threshold or gap check fails.


@dataclass
class AlignedLine:
    """
    A LyricLine with its words replaced by AlignedWords.

    Used by subtitles.py to generate one ASS Dialogue event per line.
    """

    text: str  # Normalized original-script line text.
    line_index: int
    words: list[AlignedWord] = field(default_factory=list)
    is_blank: bool = False


# ---------------------------------------------------------------------------
# Transliterated (display) structures
# ---------------------------------------------------------------------------


@dataclass
class RomanizedWord:
    """
    One word ready for display on-screen, with its timing attached.

    `display_text` is the romanized form of `source_text`.
    For Latin tokens, `display_text == source_text`.

    `override_text` is the user-edited display text, if the user changed
    the automatic romanization in the UI.  `None` means no override.
    The final rendered text is `override_text if override_text else display_text`.
    """

    source_text: str  # Original-script word.
    display_text: str  # Automatic transliteration.
    override_text: str | None  # User-supplied replacement; None = use automatic.
    start: float
    end: float
    score: float
    line_index: int
    word_index: int
    is_flagged: bool = False

    @property
    def final_text(self) -> str:
        """The text that will appear in the rendered video."""
        return self.override_text if self.override_text is not None else self.display_text


@dataclass
class RomanizedLine:
    """
    A line of RomanizedWords ready for subtitle generation.
    """

    line_index: int
    words: list[RomanizedWord] = field(default_factory=list)
    is_blank: bool = False

    @property
    def display_text(self) -> str:
        """Space-joined display string for the whole line."""
        return " ".join(w.final_text for w in self.words)

    @property
    def start(self) -> float:
        """Start time of the first word in this line (seconds)."""
        if not self.words:
            return 0.0
        return self.words[0].start

    @property
    def end(self) -> float:
        """End time of the last word in this line (seconds)."""
        if not self.words:
            return 0.0
        return self.words[-1].end
