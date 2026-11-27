"""Rutas HTTP del microservicio asistente IA (sin prefijo /api/ia: lo quita nginx).

Ninguna respuesta falla: si el LLM no esta disponible o devuelve algo invalido,
se responde con el fallback de reglas locales y `fuente="reglas"`.
"""

import hashlib
import json
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from fastapi import APIRouter
from pydantic import ValidationError

from .config import get_settings
from .ia_client import ia_client
from .schemas import (
    SUBTAREA_MAX,
    AnalizarIA,
    AnalizarRequest,
    AnalizarResponse,
    PlanIA,
    PlanItem,
    ReorganizarResponse,
    SubtareasIA,
    SubtareasRequest,
    SubtareasResponse,
    normalizar_utc,
    validar_ia,
)
from .security import BearerToken, CurrentUserId

logger = logging.getLogger(__name__)

settings = get_settings()
router: APIRouter = APIRouter(tags=["ia"])

SYSTEM_JSON = "Eres un asistente que responde SOLO JSON"
PALABRAS_CLAVE: tuple[str, ...] = ("examen", "entrega", "proyecto", "final", "urgente")
PALABRAS_COMPLEJAS: tuple[str, ...] = ("investigar", "proyecto", "ensayo")
ORDEN_PRIORIDAD: dict[str, int] = {"alta": 0, "media": 1, "baja": 2}
PLANTILLA_SUBTAREAS: tuple[str, ...] = (
    "Definir objetivo",
    "Reunir información",
    "Ejecutar",
    "Revisar",
)
CONECTORES_RE = re.compile(
    r"\s*(?:,|;|\bluego\b|\bdespues\b|\bdespués\b|\by\b)\s*",
    re.IGNORECASE,
)


# --------------------------------------------------------------------------
# Cache en memoria con TTL (suficiente para demo)
# --------------------------------------------------------------------------
_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def _cache_key(user_id: Any, endpoint: str, payload: Any) -> str:
    """sha256 de (user_id, endpoint, input) para usar como clave de cache."""
    crudo = f"{user_id}|{endpoint}|{json.dumps(payload, sort_keys=True, default=str)}"
    return hashlib.sha256(crudo.encode("utf-8")).hexdigest()


def _cache_get(clave: str) -> dict[str, Any] | None:
    """Devuelve el valor cacheado si no expiro."""
    entrada = _CACHE.get(clave)
    if entrada is None:
        return None
    marca, valor = entrada
    if time.monotonic() - marca > settings.cache_ttl_seconds:
        _CACHE.pop(clave, None)
        return None
    return valor


def _cache_set(clave: str, valor: dict[str, Any]) -> None:
    """Guarda el valor con marca de tiempo."""
    _CACHE[clave] = (time.monotonic(), valor)


# --------------------------------------------------------------------------
# Reglas locales (fallback)
# --------------------------------------------------------------------------
def _es_compleja(titulo: str, descripcion: str) -> bool:
    titulo_min = titulo.lower()
    return len(descripcion) > 200 or any(p in titulo_min for p in PALABRAS_COMPLEJAS)


def _analizar_por_reglas(
    titulo: str,
    descripcion: str,
    fecha_limite: datetime | None,
) -> AnalizarResponse:
    """Reglas locales: 48h -> alta, palabra clave -> alta, 7 dias -> media, resto baja."""
    ahora = datetime.now(timezone.utc)
    limite = normalizar_utc(fecha_limite)
    compleja = _es_compleja(titulo, descripcion)

    if limite is not None and limite < ahora + timedelta(hours=48):
        return AnalizarResponse(
            prioridad_sugerida="alta",
            razon="vence en menos de 48h",
            es_compleja=compleja,
            fuente="reglas",
        )

    texto = f"{titulo} {descripcion}".lower()
    if any(palabra in texto for palabra in PALABRAS_CLAVE):
        return AnalizarResponse(
            prioridad_sugerida="alta",
            razon="palabra clave detectada",
            es_compleja=compleja,
            fuente="reglas",
        )

    if limite is not None and limite < ahora + timedelta(days=7):
        return AnalizarResponse(
            prioridad_sugerida="media",
            razon="vence esta semana",
            es_compleja=compleja,
            fuente="reglas",
        )

    return AnalizarResponse(
        prioridad_sugerida="baja",
        razon="sin urgencia detectada",
        es_compleja=compleja,
        fuente="reglas",
    )


def _subtareas_por_reglas(titulo: str, descripcion: str) -> SubtareasResponse:
    """Divide por conectores; si no hay, usa una plantilla generica."""
    texto = f"{titulo}. {descripcion}".strip()
    partes = [parte.strip(" .;-") for parte in CONECTORES_RE.split(texto)]
    pasos = [parte[:SUBTAREA_MAX] for parte in partes if len(parte) > 3][:6]
    if len(pasos) < 2:
        pasos = list(PLANTILLA_SUBTAREAS)
    return SubtareasResponse(subtareas=pasos, fuente="reglas")


def _parse_fecha(valor: Any) -> datetime | None:
    """Convierte un valor ISO-8601 (o datetime) a UTC aware."""
    if isinstance(valor, datetime):
        return normalizar_utc(valor)
    if isinstance(valor, str):
        try:
            return normalizar_utc(datetime.fromisoformat(valor.replace("Z", "+00:00")))
        except ValueError:
            return None
    return None


def _reorganizar_por_reglas(tareas: list[dict[str, Any]]) -> ReorganizarResponse:
    """Ordena localmente por (fecha_limite asc, prioridad, created_at)."""

    def clave(tarea: dict[str, Any]) -> tuple[int, datetime, int, str]:
        limite = _parse_fecha(tarea.get("fecha_limite"))
        prioridad = ORDEN_PRIORIDAD.get(str(tarea.get("prioridad", "media")).lower(), 1)
        return (
            0 if limite is not None else 1,
            limite or datetime.max.replace(tzinfo=timezone.utc),
            prioridad,
            str(tarea.get("created_at", "")),
        )

    plan: list[PlanItem] = []
    for indice, tarea in enumerate(sorted(tareas, key=clave), start=1):
        try:
            plan.append(
                PlanItem(
                    tarea_id=tarea["id"],
                    titulo=str(tarea.get("titulo", "")),
                    prioridad=str(tarea.get("prioridad", "media")).lower(),
                    orden=indice,
                    razon="orden por reglas locales",
                )
            )
        except (KeyError, ValidationError):
            continue
    return ReorganizarResponse(plan=plan, fuente="reglas")


def _plan_desde_ia(plan_ia: PlanIA, tareas: list[dict[str, Any]]) -> list[PlanItem]:
    """Cruza el plan del LLM con las tareas reales del usuario."""
    conocidas = {str(tarea.get("id")): tarea for tarea in tareas}
    items: list[PlanItem] = []
    for posicion, item in enumerate(sorted(plan_ia.plan, key=lambda i: i.orden), start=1):
        original = conocidas.get(str(item.tarea_id))
        if original is None:
            continue
        items.append(
            PlanItem(
                tarea_id=item.tarea_id,
                titulo=item.titulo or str(original.get("titulo", "")),
                prioridad=item.prioridad,
                orden=posicion,
                razon=item.razon or "orden sugerido por IA",
            )
        )
    return items


# --------------------------------------------------------------------------
# Prompts
# --------------------------------------------------------------------------
def _prompt_analizar(payload: AnalizarRequest) -> str:
    fecha = payload.fecha_limite.isoformat() if payload.fecha_limite else "(sin fecha limite)"
    return (
        "Analiza la tarea y responde SOLO un objeto JSON con las claves "
        '"prioridad_sugerida" (alta|media|baja), "razon" (breve, en español) y '
        '"es_compleja" (true|false).\n'
        f"Titulo: {payload.titulo}\n"
        f"Descripcion: {payload.descripcion or '(sin descripcion)'}\n"
        f"Fecha limite: {fecha}"
    )


def _prompt_subtareas(payload: SubtareasRequest) -> str:
    return (
        "Divide la tarea en 3 a 6 subtareas accionables y responde SOLO un objeto JSON "
        'con la clave "subtareas" (lista de strings, en español).\n'
        f"Titulo: {payload.titulo}\n"
        f"Descripcion: {payload.descripcion or '(sin descripcion)'}"
    )


def _prompt_reorganizar(tareas: list[dict[str, Any]]) -> str:
    resumen = [
        {
            "id": str(tarea.get("id")),
            "titulo": tarea.get("titulo"),
            "prioridad": tarea.get("prioridad"),
            "fecha_limite": tarea.get("fecha_limite"),
        }
        for tarea in tareas
    ]
    return (
        "Ordena las siguientes tareas por urgencia y responde SOLO un objeto JSON con la "
        'clave "plan": lista de objetos con "tarea_id", "titulo", "prioridad" '
        "(alta|media|baja), \"orden\" (entero empezando en 1) y \"razon\" (breve, en español). "
        "Usa unicamente los ids recibidos.\n"
        f"Tareas: {json.dumps(resumen, ensure_ascii=False)}"
    )


# --------------------------------------------------------------------------
# Lectura de tareas via HTTP (reenviando el Bearer del usuario)
# --------------------------------------------------------------------------
async def _leer_tareas(token: str) -> list[dict[str, Any]]:
    """GET {TAREAS_URL}/tasks con el token del usuario; [] si falla."""
    url = f"{settings.tareas_url.rstrip('/')}/tasks"
    headers = {"Authorization": f"Bearer {token}"}
    try:
        async with httpx.AsyncClient(timeout=settings.ia_timeout_seconds) as client:
            respuesta = await client.get(url, headers=headers)
    except httpx.HTTPError as exc:
        logger.warning("No se pudieron leer las tareas del usuario: %s", exc)
        return []

    if respuesta.status_code != 200:
        logger.warning("El servicio de tareas respondio %s", respuesta.status_code)
        return []

    try:
        datos = respuesta.json()
    except ValueError:
        return []

    if not isinstance(datos, list):
        return []
    return [item for item in datos if isinstance(item, dict)]


# --------------------------------------------------------------------------
# Endpoints
# --------------------------------------------------------------------------
@router.post("/ia/analizar", response_model=AnalizarResponse, summary="Sugerir prioridad")
async def analizar(payload: AnalizarRequest, user_id: CurrentUserId) -> AnalizarResponse:
    """Analiza la tarea: 48h se resuelve local, el resto intenta IA y cae a reglas."""
    limite = normalizar_utc(payload.fecha_limite)
    if limite is not None and limite < datetime.now(timezone.utc) + timedelta(hours=48):
        return AnalizarResponse(
            prioridad_sugerida="alta",
            razon="vence en menos de 48h",
            es_compleja=_es_compleja(payload.titulo, payload.descripcion),
            fuente="reglas",
        )

    clave = _cache_key(user_id, "analizar", payload.model_dump(mode="json"))
    cacheado = _cache_get(clave)
    if cacheado is not None:
        return AnalizarResponse.model_validate(cacheado)

    datos = await ia_client.chat_json(system=SYSTEM_JSON, user=_prompt_analizar(payload))
    analisis = validar_ia(AnalizarIA, datos)
    if analisis is not None:
        respuesta = AnalizarResponse(
            prioridad_sugerida=analisis.prioridad_sugerida,
            razon=analisis.razon,
            es_compleja=analisis.es_compleja,
            fuente="ia",
        )
        _cache_set(clave, respuesta.model_dump(mode="json"))
        return respuesta

    return _analizar_por_reglas(payload.titulo, payload.descripcion, limite)


@router.post("/ia/subtareas", response_model=SubtareasResponse, summary="Dividir en subtareas")
async def subtareas(payload: SubtareasRequest, user_id: CurrentUserId) -> SubtareasResponse:
    """Propone 3-6 subtareas con IA; si falla, divide por conectores localmente."""
    clave = _cache_key(user_id, "subtareas", payload.model_dump(mode="json"))
    cacheado = _cache_get(clave)
    if cacheado is not None:
        return SubtareasResponse.model_validate(cacheado)

    datos = await ia_client.chat_json(system=SYSTEM_JSON, user=_prompt_subtareas(payload))
    propuesta = validar_ia(SubtareasIA, datos)
    if propuesta is not None:
        respuesta = SubtareasResponse(subtareas=propuesta.subtareas, fuente="ia")
        _cache_set(clave, respuesta.model_dump(mode="json"))
        return respuesta

    return _subtareas_por_reglas(payload.titulo, payload.descripcion)


@router.post("/ia/reorganizar", response_model=ReorganizarResponse, summary="Proponer un plan")
async def reorganizar(user_id: CurrentUserId, token: BearerToken) -> ReorganizarResponse:
    """Lee las tareas del usuario (GET /tasks) y propone un plan; no persiste nada."""
    tareas = await _leer_tareas(token)
    if not tareas:
        return ReorganizarResponse(plan=[], fuente="reglas")

    clave = _cache_key(
        user_id,
        "reorganizar",
        {"ids": sorted(str(tarea.get("id")) for tarea in tareas)},
    )
    cacheado = _cache_get(clave)
    if cacheado is not None:
        return ReorganizarResponse.model_validate(cacheado)

    datos = await ia_client.chat_json(system=SYSTEM_JSON, user=_prompt_reorganizar(tareas))
    plan_ia = validar_ia(PlanIA, datos)
    if plan_ia is not None:
        plan = _plan_desde_ia(plan_ia, tareas)
        if plan:
            respuesta = ReorganizarResponse(plan=plan, fuente="ia")
            _cache_set(clave, respuesta.model_dump(mode="json"))
            return respuesta

    return _reorganizar_por_reglas(tareas)
