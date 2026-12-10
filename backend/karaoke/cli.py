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

from pathlib import Path
from uuid import uuid4

import typer
from rich.console import Console
from rich.table import Table

from karaoke import __version__
from karaoke.config import get_settings
from karaoke.domain.types import JobStatus, Language
from karaoke.errors import MediaError, Stage
from karaoke.jobs.store import create_job_dir, read_state, write_state
from karaoke.models_registry import list_models, write_license_manifest
from karaoke.stages.media import extract_audio, validate_media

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
            "✓" if m.is_commercial_ok else "✗ NC only",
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
    lyrics: Path = typer.Argument(..., help="Path to the lyrics text file (original script)."),
    lang: Language = typer.Option(
        ..., "--lang", "-l", help="Language code: ml (Malayalam) or hi (Hindi)."
    ),
    output: Path | None = typer.Option(
        None, "--output", "-o", help="Output MP4 path. Defaults to <audio stem>_karaoke.mp4."
    ),
    guide_vocal: float = typer.Option(0.0, "--guide-vocal", help="Guide vocal volume 0.0–1.0."),
) -> None:
    """
    Run the full Karaoke Forge pipeline and produce a karaoke MP4.

    This is the main headless entry point.  Example:
        karaoke run song.mp3 lyrics.txt --lang ml -o out.mp4

    TODO(Phase 7): implement using pipeline.py.
    """
    _not_yet_implemented("run", phase=7)


# ---------------------------------------------------------------------------
# karaoke serve  (Phase 8 — stub until then)
# ---------------------------------------------------------------------------


@app.command()
def serve(
    host: str = typer.Option("0.0.0.0", help="Host to bind."),
    port: int = typer.Option(8000, help="Port to listen on."),
    reload: bool = typer.Option(False, "--reload", help="Enable auto-reload for development."),
) -> None:
    """
    Start the Karaoke Forge API server (FastAPI + uvicorn).

    TODO(Phase 8): add worker-check, Redis-check on startup.
    """
    try:
        import uvicorn
    except ImportError:
        err_console.print("uvicorn is not installed.  Run: pip install karaoke-forge[dev]")
        raise typer.Exit(1) from None

    console.print(f"[bold green]Starting Karaoke Forge API on {host}:{port}[/bold green]")
    uvicorn.run(
        "karaoke.api.app:app",
        host=host,
        port=port,
        reload=reload,
    )


# ---------------------------------------------------------------------------
# karaoke check  (startup self-check)
# ---------------------------------------------------------------------------


@app.command()
def check() -> None:
    """
    Run startup self-checks: config load, font presence, model cache status.

    Exit code 0 = all checks pass.  Useful for Docker HEALTHCHECK.

    TODO(Phase 7): add font self-check; TODO(Phase 2/4): add model cache check.
    """
    settings = get_settings()
    ok = True

    console.print("[bold]Karaoke Forge startup checks[/bold]")

    # Config load
    console.print(f"  [green]✓[/green] Config loaded (jobs_dir={settings.jobs_dir})")

    # Jobs dir writeable
    try:
        jobs_dir = settings.jobs_dir.resolve()
        jobs_dir.mkdir(parents=True, exist_ok=True)
        console.print(f"  [green]✓[/green] jobs_dir is writable: {jobs_dir}")
    except OSError as exc:
        err_console.print(f"  [red]✗[/red] jobs_dir not writable: {exc}")
        ok = False

    # Font self-check placeholder
    console.print("  [yellow]~[/yellow] Font self-check: TODO(Phase 7)")

    # Model cache placeholder
    console.print("  [yellow]~[/yellow] Model cache check: TODO(Phase 2/4)")

    if not ok:
        raise typer.Exit(1)

    console.print("[bold green]All checks passed.[/bold green]")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _not_yet_implemented(cmd: str, phase: int) -> None:
    """
    Print a friendly message for stub commands and exit non-zero.

    This is better than raising NotImplementedError because it shows the user
    which phase will implement the feature, rather than a raw traceback.
    """
    err_console.print(
        f"The '{cmd}' command is not yet implemented. "
        f"It will be available in Phase {phase}. "
        "See FLOW.md and CHANGELOG.md for the development roadmap."
    )
    raise typer.Exit(2)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    app()
