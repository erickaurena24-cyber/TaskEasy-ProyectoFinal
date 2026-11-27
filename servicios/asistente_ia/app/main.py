"""TaskEasy - microservicio asistente IA (puerto 8004): recomendaciones y division de tareas."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .db import init_db
from .routes import router

SERVICE_NAME: str = "asistente_ia"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Ejecuta create_all al arrancar (hoy no hay tablas, es por consistencia)."""
    init_db()
    yield


app: FastAPI = FastAPI(
    title=f"TaskEasy - {SERVICE_NAME}",
    description="Microservicio de IA: sugiere prioridades, divide tareas y propone un plan ordenado.",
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
