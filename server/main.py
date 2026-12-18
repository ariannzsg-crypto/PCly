"""PCly Core server entry point."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.account import router as account_router
from .api.bot_routes import router as bot_router
from .api.files import router as files_router
from .api.routes import router as core_router
from .authentication.routes import router as auth_router
from .config import Settings, get_settings
from .database import create_engine_and_session, init_models
from .device_management.connect import router as connect_router
from .device_management.routes import router as devices_router
from .realtime.hub import Hub
from .realtime.routes import router as realtime_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine, factory = create_engine_and_session(settings.database_url)
        app.state.engine = engine
        app.state.session_factory = factory
        app.state.settings = settings
        app.state.hub = Hub()
        Path(settings.storage_dir).mkdir(parents=True, exist_ok=True)
        await init_models(engine)
        try:
            yield
        finally:
            await engine.dispose()

    app = FastAPI(title="PCly Core", version="1.0.0", lifespan=lifespan)
    app.state.settings = settings
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(core_router)
    app.include_router(auth_router)
    app.include_router(account_router)
    app.include_router(connect_router)
    app.include_router(devices_router)
    app.include_router(files_router)
    app.include_router(bot_router)
    app.include_router(realtime_router)
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("server.main:app", host="127.0.0.1", port=8000, reload=False)
