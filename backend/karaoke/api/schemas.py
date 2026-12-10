"""
karaoke/api/schemas.py
----------------------
Pydantic request/response models for the Karaoke Forge API.

Stub — Phase 8 implementation.

SPRING ANALOGY: These are the equivalent of @RequestBody / @ResponseBody
DTOs annotated with Bean Validation (@NotNull, @Size, etc.).

TODO(Phase 8): implement all schemas.
"""

from __future__ import annotations

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    version: str
