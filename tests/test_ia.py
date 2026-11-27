"""Pruebas del microservicio asistente IA (fallback por reglas y LLM simulado)."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient


@pytest.fixture
def servicio_nombre() -> str:
    return "asistente_ia"


class IAFalsa:
    """Doble de prueba del cliente LLM: devuelve siempre el JSON indicado."""

    disponible = True

    def __init__(self, respuesta: dict[str, Any]) -> None:
        self.respuesta = respuesta
        self.llamadas = 0

    async def chat_json(self, system: str, user: str) -> dict[str, Any]:
        self.llamadas += 1
        return self.respuesta


async def test_analizar_por_reglas(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    respuesta = await client.post(
        "/ia/analizar",
        json={"titulo": "Ordenar el escritorio", "descripcion": ""},
        headers=auth_headers,
    )

    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert datos["fuente"] == "reglas"
    assert datos["prioridad_sugerida"] == "baja"
    assert datos["es_compleja"] is False


async def test_analizar_vence_pronto_no_llama_al_llm(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    fecha = (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat()

    respuesta = await client.post(
        "/ia/analizar",
        json={"titulo": "Entregar práctica", "descripcion": "", "fecha_limite": fecha},
        headers=auth_headers,
    )

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["prioridad_sugerida"] == "alta"
    assert datos["fuente"] == "reglas"
    assert "48h" in datos["razon"]


async def test_analizar_con_llm_simulado(
    client: AsyncClient,
    auth_headers: dict[str, str],
    servicio: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ia_falsa = IAFalsa(
        {"prioridad_sugerida": "alta", "razon": "el modelo lo considera urgente", "es_compleja": True}
    )
    monkeypatch.setattr(servicio.routes, "ia_client", ia_falsa)

    respuesta = await client.post(
        "/ia/analizar",
        json={"titulo": "Planear el semestre", "descripcion": "Organizar materias y horarios"},
        headers=auth_headers,
    )

    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert datos["fuente"] == "ia"
    assert datos["prioridad_sugerida"] == "alta"
    assert datos["razon"] == "el modelo lo considera urgente"
    assert datos["es_compleja"] is True
    assert ia_falsa.llamadas == 1


async def test_analizar_respuesta_llm_invalida_cae_a_reglas(
    client: AsyncClient,
    auth_headers: dict[str, str],
    servicio: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(servicio.routes, "ia_client", IAFalsa({"prioridad_sugerida": "urgentísima"}))

    respuesta = await client.post(
        "/ia/analizar",
        json={"titulo": "Comprar cuadernos"},
        headers=auth_headers,
    )

    assert respuesta.status_code == 200
    assert respuesta.json()["fuente"] == "reglas"


async def test_subtareas_con_llm_simulado(
    client: AsyncClient,
    auth_headers: dict[str, str],
    servicio: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        servicio.routes,
        "ia_client",
        IAFalsa({"subtareas": ["Definir alcance", "Investigar fuentes", "Redactar", "Revisar"]}),
    )

    respuesta = await client.post(
        "/ia/subtareas",
        json={"titulo": "Proyecto final de programación", "descripcion": ""},
        headers=auth_headers,
    )

    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert datos["fuente"] == "ia"
    assert datos["subtareas"][0] == "Definir alcance"
    assert len(datos["subtareas"]) == 4


async def test_subtareas_por_reglas_usa_plantilla(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    respuesta = await client.post(
        "/ia/subtareas",
        json={"titulo": "Comprar leche", "descripcion": ""},
        headers=auth_headers,
    )

    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert datos["fuente"] == "reglas"
    assert datos["subtareas"] == ["Definir objetivo", "Reunir información", "Ejecutar", "Revisar"]


async def test_reorganizar_ordena_por_reglas_locales(
    client: AsyncClient,
    auth_headers: dict[str, str],
    servicio: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tareas = [
        {
            "id": str(uuid4()),
            "titulo": "Tarea de baja",
            "prioridad": "baja",
            "fecha_limite": None,
            "created_at": "2026-01-01T10:00:00+00:00",
        },
        {
            "id": str(uuid4()),
            "titulo": "Tarea de alta",
            "prioridad": "alta",
            "fecha_limite": None,
            "created_at": "2026-01-01T09:00:00+00:00",
        },
    ]

    async def _leer_tareas_falsas(token: str) -> list[dict[str, Any]]:
        assert token
        return tareas

    monkeypatch.setattr(servicio.routes, "_leer_tareas", _leer_tareas_falsas)

    respuesta = await client.post("/ia/reorganizar", headers=auth_headers)

    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert datos["fuente"] == "reglas"
    assert [item["prioridad"] for item in datos["plan"]] == ["alta", "baja"]
    assert [item["orden"] for item in datos["plan"]] == [1, 2]
    assert datos["plan"][0]["razon"] == "orden por reglas locales"


async def test_reorganizar_sin_tareas(
    client: AsyncClient,
    auth_headers: dict[str, str],
    servicio: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _sin_tareas(token: str) -> list[dict[str, Any]]:
        return []

    monkeypatch.setattr(servicio.routes, "_leer_tareas", _sin_tareas)

    respuesta = await client.post("/ia/reorganizar", headers=auth_headers)

    assert respuesta.status_code == 200
    assert respuesta.json() == {"plan": [], "fuente": "reglas"}


async def test_ia_sin_token(client: AsyncClient) -> None:
    respuesta = await client.post("/ia/analizar", json={"titulo": "Algo"})

    assert respuesta.status_code == 401
