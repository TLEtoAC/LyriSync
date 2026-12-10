"""
karaoke/api/routes_jobs.py
--------------------------
Job lifecycle HTTP routes.

Stub — Phase 8 implementation.

Endpoints (all prefixed /jobs):
  POST   /                       Create a new job (upload + lyrics).
  GET    /{id}                   Get job status and metadata.
  GET    /{id}/events            SSE stream of progress events.
  POST   /{id}/cancel            Request cancellation.
  PATCH  /{id}/lyrics            Edit romanized text and re-render.
  GET    /{id}/download          Download the final MP4.

TODO(Phase 8): implement all routes.
"""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(prefix="/jobs", tags=["jobs"])

# TODO(Phase 8): implement route handlers.
