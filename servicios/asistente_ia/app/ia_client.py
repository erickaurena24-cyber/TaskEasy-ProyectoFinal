"""Cliente del LLM externo (API compatible con OpenAI /chat/completions).

Nunca lanza excepciones hacia arriba: ante cualquier fallo devuelve None para
que el llamador aplique el fallback por reglas locales.
"""

import json
import logging
import re
from typing import Any

import httpx

from .config import get_settings

logger = logging.getLogger(__name__)

settings = get_settings()

INSTRUCCION_JSON = "Devuelve SOLO JSON válido, sin markdown"


def parse_json_loose(text: str) -> dict[str, Any] | None:
    """Extrae un objeto JSON de la respuesta del LLM, quitando ```json ... ``` si aparece."""
    if not text or not text.strip():
        return None

    limpio = text.strip()
    if limpio.startswith("```"):
        limpio = re.sub(r"^```[A-Za-z]*\s*", "", limpio)
        limpio = re.sub(r"\s*```$", "", limpio).strip()

    datos: Any
    try:
        datos = json.loads(limpio)
    except (ValueError, TypeError):
        inicio = limpio.find("{")
        fin = limpio.rfind("}")
        if inicio == -1 or fin <= inicio:
            return None
        try:
            datos = json.loads(limpio[inicio : fin + 1])
        except (ValueError, TypeError):
            return None

    return datos if isinstance(datos, dict) else None


class IAClient:
    """Cliente minimo y tolerante a fallos para el endpoint chat/completions."""

    def __init__(self) -> None:
        self._settings = settings

    @property
    def disponible(self) -> bool:
        """True si hay API key configurada."""
        return bool(self._settings.ia_api_key.strip())

    async def chat_json(self, system: str, user: str) -> dict[str, Any] | None:
        """Pide una respuesta JSON al LLM; reintenta una vez y devuelve None si falla."""
        if not self.disponible:
            return None

        contenido = await self._post(system, user)
        if contenido is None:
            return None

        datos = parse_json_loose(contenido)
        if datos is not None:
            return datos

        # Reintento unico con instruccion reforzada.
        logger.info("Respuesta no parseable; reintentando con instruccion reforzada")
        contenido = await self._post(system, f"{user}\n\n{INSTRUCCION_JSON}")
        if contenido is None:
            return None
        return parse_json_loose(contenido)

    async def _post(self, system: str, user: str) -> str | None:
        """Ejecuta la llamada HTTP y devuelve el contenido de texto, o None si falla."""
        url = f"{self._settings.ia_base_url.rstrip('/')}/chat/completions"
        payload: dict[str, Any] = {
            "model": self._settings.ia_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
        }
        headers = {
            "Authorization": f"Bearer {self._settings.ia_api_key}",
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=self._settings.ia_timeout_seconds) as client:
                respuesta = await client.post(url, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            logger.warning("Fallo al llamar al LLM: %s", exc)
            return None

        if respuesta.status_code != 200:
            logger.warning("El LLM respondio con status %s", respuesta.status_code)
            return None

        try:
            cuerpo = respuesta.json()
            contenido = cuerpo["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            logger.warning("Respuesta del LLM con formato inesperado: %s", exc)
            return None

        return str(contenido) if contenido is not None else None


ia_client: IAClient = IAClient()
