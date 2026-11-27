"""TaskEasy - microservicio de usuarios (puerto 8001): registro, login y datos basicos."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .db import init_db
from .routes import router

SERVICE_NAME: str = "usuarios"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Crea las tablas del servicio al arrancar la aplicacion."""
    init_db()
    yield


app: FastAPI = FastAPI(
    title=f"TaskEasy - {SERVICE_NAME}",
    description="Microservicio de gestion de usuarios: registro, login y datos basicos.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/health", tags=["infra"], summary="Estado del servicio")
async def health() -> dict[str, str]:
    """Devuelve el estado basico del microservicio."""
    return {"status": "ok", "service": SERVICE_NAME}
