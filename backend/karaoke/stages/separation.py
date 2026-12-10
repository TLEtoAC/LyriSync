"""Separate a normalized mix into time-matched vocal and instrumental stems."""

from __future__ import annotations

import shutil
import wave
from pathlib import Path

from karaoke.config import Settings
from karaoke.errors import KaraokeUserError, SeparationError, Stage
from karaoke.jobs.store import atomic_output
from karaoke.models_registry import DEMUCS_CHECKPOINTS, ensure_model
from karaoke.stages.media import CHANNELS, SAMPLE_RATE, wav_duration


def separate_audio(source: Path, vocals: Path, instrumental: Path, settings: Settings) -> None:
    if settings.fast_fake_mode:
        for destination in (vocals, instrumental):
            with atomic_output(destination) as temporary:
                shutil.copyfile(source, temporary)
        return

    try:
        import numpy as np
        import torch
        from demucs.api import Separator
    except ImportError as exc:
        raise SeparationError("Install the Karaoke Forge separation extra to run Demucs.") from exc

    device = settings.separator_device
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    if device == "cpu" and wav_duration(source) > settings.cpu_duration_cap_seconds:
        raise KaraokeUserError(
            f"CPU separation is limited to {settings.cpu_duration_cap_seconds} seconds.",
            stage=Stage.SEPARATION,
            hint="Use a shorter clip, GPU, or increase KARAOKE_CPU_DURATION_CAP_SECONDS.",
        )
    model = settings.separator_model
    if model not in DEMUCS_CHECKPOINTS:
        raise SeparationError(
            f"Unsupported separator model '{model}'. Choose htdemucs or htdemucs_ft."
        )
    repo = ensure_model(model, settings=settings)

    try:
        with wave.open(str(source), "rb") as audio:
            raw = audio.readframes(audio.getnframes())
        samples = np.frombuffer(raw, dtype="<i2").reshape(-1, CHANNELS).T
        mixture = torch.from_numpy(samples.astype(np.float32) / 32768)
        separator = Separator(model=model, repo=repo, device=device, shifts=0, progress=False)
        with torch.inference_mode():
            original, stems = separator.separate_tensor(mixture, sr=SAMPLE_RATE)
            voice = stems["vocals"]
            accompaniment = torch.stack(
                [stem for name, stem in stems.items() if name != "vocals"]
            ).sum(dim=0)
        if separator.samplerate != SAMPLE_RATE or original.shape != mixture.shape:
            raise SeparationError("Demucs changed the audio sample rate or length.")
        peak = max(1.0, voice.abs().max().item(), accompaniment.abs().max().item())
        with atomic_output(vocals) as first, atomic_output(instrumental) as second:
            for path, stem in ((first, voice), (second, accompaniment)):
                if stem.shape != mixture.shape or not bool(torch.isfinite(stem).all()):
                    raise SeparationError("Demucs produced invalid audio samples.")
                values = (stem.T.cpu().numpy() * (32767 / peak)).round().astype("<i2")
                with wave.open(str(path), "wb") as stream:
                    stream.setparams((CHANNELS, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
                    stream.writeframes(values.tobytes())
    except SeparationError:
        raise
    except (KeyError, OSError, RuntimeError, ValueError, wave.Error) as exc:
        raise SeparationError(f"Demucs could not separate audio on {device}: {exc}") from exc
