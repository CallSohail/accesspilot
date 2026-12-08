"""Process-lifetime singletons (settings, store, assistant) with lifespan wiring.

Lives in its own module so routers can use FastAPI dependencies without
importing the application module (which would create an import cycle).
``app.app`` imports and uses the singletons from here, so there is exactly
one source of truth and no cycles.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

import httpx

from .assistant import Assistant
from .config import Settings, load_settings
from .jobstore import JobStore


class AppState:
    """Holds process-lifetime singletons (settings, store, assistant, http)."""

    def __init__(self) -> None:
        self.settings = load_settings()
        self.store = JobStore()
        # Shared HTTP client for the assistant; avoids creating a new
        # connection (and TLS handshake) on every question.
        self.http = httpx.Client(timeout=self.settings.ai_timeout_seconds)
        self.assistant = Assistant(self.settings, client=self.http)

    def close(self) -> None:
        self.http.close()


@asynccontextmanager
async def app_lifespan(app):
    state: AppState = app.state
    try:
        yield
    finally:
        state.close()