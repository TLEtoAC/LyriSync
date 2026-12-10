"""
karaoke/__init__.py
-------------------
Package root for Karaoke Forge backend.

Responsibilities:
  - Expose package-level version string.
  - Nothing else; keep this file minimal so imports stay predictable.

Position in flow: imported as a side-effect whenever any `karaoke.*` module
is used, by both the CLI entrypoint and the FastAPI worker process.
"""

__version__ = "0.1.0"
