"""
karaoke/cli.py
--------------
Command-line interface for Karaoke Forge.

Responsibilities:
  - Provide `karaoke --help` and subcommands for running and inspecting jobs.
  - Be the headless entry point that tests and contributors without a UI can use.
  - Share the same pipeline.py that the RQ worker calls (single implementation).

Subcommands:
  karaoke run AUDIO LYRICS --lang LANG    Full pipeline, Phase 7+.
  karaoke media AUDIO                     Media stage only, Phase 1+.
  karaoke licenses                        Print model licence manifest.
  karaoke serve                           Start the FastAPI dev server.
  karaoke version                         Print version and exit.

Position in flow: the entry point registered in pyproject.toml [project.scripts].
Called by: humans, CI, integration tests.

SPRING ANALOGY (for the LEARN.md audience):
  `typer` ≈ Spring Shell or picocli.  `app` is the top-level CommandGroup;
  each function decorated with @app.command() is a @ShellMethod.

DO NOT:
  - Run ML stages inside this file; delegate to pipeline.py or individual
    stage modules.
  - Hard-code paths; read from config.py via get_settings().
"""

from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryFile
from uuid import UUID, uuid4

import typer
from rich.console import Console
from rich.table import Table

from karaoke import __version__
from karaoke.config import get_settings
from karaoke.domain.types import JobStatus, Language
from karaoke.errors import JobCancelledError, KaraogeError, KaraokeUserError, MediaError, Stage
from karaoke.jobs.store import atomic_output, create_job_dir, job_path, read_state, write_state
from karaoke.models_registry import list_models, write_license_manifest
from karaoke.pipeline import publish_job_result, run_pipeline
from karaoke.stages.media import extract_audio, validate_media
from karaoke.stages.render import check_render_environment

# ---------------------------------------------------------------------------
# App and console setup
# ---------------------------------------------------------------------------

app = typer.Typer(
    name="karaoke",
    help=(
        "Karaoke Forge — generate karaoke videos with word-level highlighting "
        "for Malayalam and Hindi songs."
    ),
    no_args_is_help=True,
    add_completion=False,
)

console = Console()
err_console = Console(stderr=True, style="bold red")


# ---------------------------------------------------------------------------
# karaoke version
# ---------------------------------------------------------------------------


@app.command()
def version() -> None:
    """Print the Karaoke Forge version and exit."""
    console.print(f"Karaoke Forge v{__version__}")


# ---------------------------------------------------------------------------
# karaoke licenses
# ---------------------------------------------------------------------------


@app.command()
def licenses(
    json_output: Path | None = typer.Option(
        None,
        "--json",
        help="Write a machine-readable JSON manifest to this path.",
    ),
) -> None:
    """
    Display licence information for all ML models used by Karaoke Forge.

    Prints a summary table to the terminal.  Use --json to write a machine-
    readable manifest (used by the Phase 11 packaging verification step).
    """
    models = list_models()

    table = Table(title="Karaoke Forge — Model Licences", show_lines=True)
    table.add_column("Model", style="cyan")
    table.add_column("Stage")
    table.add_column("Licence")
    table.add_column("Commercial?")
    table.add_column("URL", style="dim")

    for m in models:
        table.add_row(
            m.display_name,
            m.stage,
            m.license_spdx,
            "Yes" if m.is_commercial_ok else "Restricted",
            m.license_url,
        )

    console.print(table)

    if json_output:
        write_license_manifest(json_output)
        console.print(f"[green]Manifest written to {json_output}[/green]")


# ---------------------------------------------------------------------------
# karaoke media
# ---------------------------------------------------------------------------


@app.command()
def media(
    audio: Path = typer.Argument(..., help="Path to audio or video file."),
) -> None:
    """Validate media and extract its first audio track into a job's WAV file."""
    settings = get_settings()
    job_id = uuid4()
    try:
        source = validate_media(audio, settings)
        folder = create_job_dir(job_id)
        state = read_state(job_id)
    except (MediaError, OSError) as exc:
        err_console.print(str(exc), markup=False)
        raise typer.Exit(1) from exc

    output = folder / "audio.wav"
    try:
        duration = extract_audio(source, output, settings)
    except MediaError as exc:
        state.update(status=JobStatus.FAILED.value, error=exc.to_dict())
        write_state(job_id, state)
        err_console.print(str(exc), markup=False)
        if exc.hint:
            err_console.print(exc.hint, markup=False)
        raise typer.Exit(1) from exc

    state.update(
        status=JobStatus.DONE.value,
        stages_completed=[Stage.MEDIA.value],
        duration_seconds=duration,
    )
    write_state(job_id, state)
    console.print(str(output), markup=False, soft_wrap=True)


# ---------------------------------------------------------------------------
# karaoke run  (Phase 7 — stub until then)
# ---------------------------------------------------------------------------


@app.command()
def run(
    audio: Path = typer.Argument(..., help="Path to the audio or video file."),
    lyrics: Path = typer.Argument(..., help="Path to the original-script lyrics file."),
    lang: Language = typer.Option(..., "--lang", "-l", help="Language code: ml or hi."),
    output: Path | None = typer.Option(None, "--output", "-o", help="Destination MP4."),
    guide_vocal: float | None = typer.Option(None, "--guide-vocal", min=0, max=1),
    resume: UUID | None = typer.Option(None, "--resume", help="Resume an existing job ID."),
    overwrite: bool = typer.Option(False, "--overwrite", help="Replace an existing output file."),
) -> None:
    """Generate a karaoke MP4 with word-level highlighting."""
    settings = get_settings()
    job_id = resume or uuid4()
    destination = output or Path(f"{audio.stem}_karaoke.mp4")
    try:
        if destination.suffix.lower() != ".mp4":
            raise KaraokeUserError("The output filename must end in .mp4.")
        destination = destination.absolute()
        if destination.resolve() in {audio.resolve(), lyrics.resolve()}:
            raise KaraokeUserError("The destination must be different from both input files.")
        if not destination.parent.is_dir():
            raise KaraokeUserError("The output directory does not exist.")
        if not overwrite and (destination.exists() or destination.is_symlink()):
            raise KaraokeUserError("The output file already exists. Use --overwrite to replace it.")
        if resume is None:
            folder = create_job_dir(job_id)
        else:
            read_state(job_id)
            folder = job_path(job_id)
            (folder / ".cancel").unlink(missing_ok=True)
        console.print(f"Job {job_id}", markup=False)
        if settings.fast_fake_mode:
            console.print("Test mode uses unseparated audio and synthetic timings.", markup=False)
        result = run_pipeline(
            folder,
            audio,
            lyrics,
            lang,
            guide_vocal=guide_vocal,
            settings=settings,
            progress_callback=lambda stage, fraction: console.print(
                f"{fraction:>4.0%}  {stage}", markup=False
            ),
        )
        publish_job_result(result, destination, overwrite=overwrite)
    except (KaraogeError, OSError) as exc:
        err_console.print(str(exc), markup=False)
        if isinstance(exc, KaraokeUserError) and exc.hint:
            err_console.print(exc.hint, markup=False)
        raise typer.Exit(130 if isinstance(exc, JobCancelledError) else 1) from exc
    console.print(str(destination), markup=False, soft_wrap=True)


@app.command()
def transcribe(
    audio: Path = typer.Argument(..., help="Path to a Hindi audio or video file."),
    lang: Language = typer.Option(Language.HINDI, "--lang", "-l"),
    output: Path | None = typer.Option(
        None, "--output", "-o", help="Write the draft to a text file."
    ),
    overwrite: bool = typer.Option(False, "--overwrite", help="Replace an existing draft."),
) -> None:
    """Draft Hindi lyrics for manual review."""
    from karaoke.stages.asr_assist import transcribe_hindi

    try:
        if output is not None:
            if output.resolve() == audio.resolve():
                raise KaraokeUserError("The draft must not replace the input media.")
            if not overwrite and (output.exists() or output.is_symlink()):
                raise KaraokeUserError("The draft already exists. Use --overwrite to replace it.")
        draft = transcribe_hindi(audio, lang, get_settings())
        if output is None:
            typer.echo(draft, nl=False)
        else:
            with atomic_output(output, overwrite=overwrite) as temporary:
                temporary.write_text(draft, encoding="utf-8")
            console.print(str(output.absolute()), markup=False, soft_wrap=True)
    except (KaraogeError, OSError) as exc:
        err_console.print(str(exc), markup=False)
        if isinstance(exc, KaraokeUserError) and exc.hint:
            err_console.print(exc.hint, markup=False)
        raise typer.Exit(1) from exc


# ---------------------------------------------------------------------------
# karaoke serve and worker
# ---------------------------------------------------------------------------


@app.command()
def serve(
    host: str | None = typer.Option(None, help="Host to bind."),
    port: int | None = typer.Option(None, min=1, max=65535, help="Port to listen on."),
    reload: bool = typer.Option(False, "--reload", help="Enable auto-reload for development."),
) -> None:
    """
    Start the Karaoke Forge API server (FastAPI + uvicorn).

    """
    try:
        import uvicorn
    except ImportError:
        err_console.print("uvicorn is not installed.  Run: pip install karaoke-forge[dev]")
        raise typer.Exit(1) from None

    settings = get_settings()
    host = host or settings.api_host
    port = port or settings.api_port
    console.print(f"[bold green]Starting Karaoke Forge API on {host}:{port}[/bold green]")
    uvicorn.run(
        "karaoke.api.app:app",
        host=host,
        port=port,
        reload=reload,
    )


@app.command()
def worker() -> None:
    """Run the Redis-backed karaoke worker."""
    from redis.exceptions import RedisError

    from karaoke.jobs.worker import run_worker

    try:
        run_worker()
    except RedisError as exc:
        err_console.print(f"Could not connect to Redis: {exc}", markup=False)
        raise typer.Exit(1) from exc


# ---------------------------------------------------------------------------
# karaoke check  (startup self-check)
# ---------------------------------------------------------------------------


@app.command()
def check() -> None:
    """Check job storage, FFmpeg with libass, fonts, and model dependencies."""
    settings = get_settings()
    try:
        settings.jobs_dir.mkdir(parents=True, exist_ok=True)
        with TemporaryFile(dir=settings.jobs_dir) as probe:
            probe.write(b"karaoke")
        check_render_environment(settings)
        if not settings.fast_fake_mode:
            missing = [
                module for module in ("demucs", "ctc_forced_aligner") if find_spec(module) is None
            ]
            if missing:
                raise KaraokeUserError(
                    "Missing model dependencies: " + ", ".join(missing),
                    hint="Install the backend with pip install -e '.[cpu]'.",
                )
    except (KaraogeError, OSError) as exc:
        err_console.print(str(exc), markup=False)
        if isinstance(exc, KaraokeUserError) and exc.hint:
            err_console.print(exc.hint, markup=False)
        raise typer.Exit(1) from exc
    console.print("Job storage, FFmpeg, and configured fonts are ready.", markup=False)
    if not settings.fast_fake_mode:
        console.print("Model weights are downloaded when first needed.", markup=False)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    app()
