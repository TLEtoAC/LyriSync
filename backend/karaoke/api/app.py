"""FastAPI application exposing the local Karaoke Forge job service."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from karaoke import __version__
from karaoke.api.routes_jobs import router
from karaoke.api.schemas import HealthResponse
from karaoke.config import get_settings
from karaoke.errors import JobNotFoundError, KaraogeError, KaraokeUserError
from karaoke.stages.lyrics import MAX_LYRIC_BYTES


class UploadLimit:
    """Bound the multipart body before the form parser can spool it to disk."""

    def __init__(self, app: ASGIApp, *, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST" or scope["path"] != "/jobs":
            await self.app(scope, receive, send)
            return
        consumed = 0

        async def limited_receive() -> Message:
            nonlocal consumed
            message = await receive()
            if message["type"] == "http.request":
                consumed += len(message.get("body", b""))
                if consumed > self.max_bytes:
                    raise HTTPException(
                        413, "The multipart upload exceeds the configured size limit."
                    )
            return message

        await self.app(scope, limited_receive, send)


def create_app() -> FastAPI:
    app = FastAPI(
        title="Karaoke Forge",
        version=__version__,
        description="Generate karaoke MP4s with word-level highlighting.",
    )
    settings = get_settings()
    app.add_middleware(
        UploadLimit, max_bytes=settings.max_upload_size_mb * 1024 * 1024 + MAX_LYRIC_BYTES + 131072
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.api_cors_origins,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Content-Type"],
    )
    app.include_router(router)

    @app.exception_handler(KaraogeError)
    async def handle_error(_request: Request, exc: KaraogeError) -> JSONResponse:
        status = (
            404
            if isinstance(exc, JobNotFoundError)
            else 422
            if isinstance(exc, KaraokeUserError)
            else 500
        )
        return JSONResponse(exc.to_dict(), status_code=status)

    @app.get("/health")
    async def health() -> HealthResponse:
        return HealthResponse(status="ok", version=__version__)

    return app


app = create_app()
