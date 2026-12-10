"""
karaoke/api/app.py
------------------
FastAPI application factory for Karaoke Forge.

Responsibilities (Phase 8 will fill the full implementation):
  - Create and configure the FastAPI app instance.
  - Register routers, middleware, exception handlers.
  - Load settings on startup.

This is a STUB in Phase 0 so `karaoke --help` and the CI import check work.

TODO(Phase 8): add routers, CORS, exception handlers, startup events.
"""

from __future__ import annotations

from fastapi import FastAPI

from karaoke import __version__


def create_app() -> FastAPI:
    """
    Application factory.

    Returns a configured FastAPI instance.  Called by uvicorn via:
        uvicorn karaoke.api.app:create_app --factory
    """
    app = FastAPI(
        title="Karaoke Forge",
        version=__version__,
        description="Karaoke lyrics video generator with word-level highlighting.",
    )

    # TODO(Phase 8): register routes_jobs router.
    # TODO(Phase 8): add CORS middleware for the React frontend.
    # TODO(Phase 8): add global exception handler mapping KaraogeError → HTTP response.

    @app.get("/health")
    async def health() -> dict[str, str]:
        """
        Health-check endpoint.

        Returns {"status": "ok"} when the API process is alive.
        Used by Docker HEALTHCHECK and load balancers.
        """
        return {"status": "ok", "version": __version__}

    return app


# Module-level instance for `uvicorn karaoke.api.app:app`
app = create_app()
