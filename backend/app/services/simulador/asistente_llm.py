"""The only piece of DAI Quantum that calls an LLM API (D144, scenario from text). Official Anthropic SDK, structured output (JSON schema).

It sends the instructions and the catalogue as a cached system block and the view, the texts and the current proposal as the user message, and returns
the model's raw dict plus the usage. It validates nothing about the scenario (``quantum/sugerencias.py`` does). Nothing the user wrote, nothing the
provider said and no key is ever put in an error message or a log line: failures raise ``AsistenteNoDisponible`` with a fixed Spanish message, and the log
keeps only the class name and the HTTP status. Usage is registered with ``registrar_uso_llm``, never the text.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, Tuple

from app.config import get_settings
from app.services.costos import costo_estimado_usd, registrar_uso_llm

logger = logging.getLogger("boveda.quantum.asistente")

MODELO_POR_DEFECTO = "claude-opus-5-5"
FEATURE_COSTO = "quantum_asistente"
BETA_FALLBACK = "server-side-fallback-2026-07-01"
# Models that accept ``fallbacks="default"``; any other model is called without it (the API would answer 400).
MODELOS_CON_FALLBACK = ("claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-1", "claude-fable-5-2")
MAX_TOKENS = 16000
TIMEOUT_SEGUNDOS = 90.0
REINTENTOS = 1
EFFORT = "medium"

MSG_SIN_CLAVE = "El asistente de texto no está disponible: falta configurar el servicio de IA en el servidor."
MSG_CONFIGURACION = "El servicio de IA no aceptó la configuración del servidor. Avise a DAI para revisarla."
MSG_LIMITE = "El servicio de IA está recibiendo muchas solicitudes. Intente de nuevo en unos minutos; su escenario no cambió."
MSG_TIMEOUT = "El servicio de IA tardó demasiado en responder. Intente de nuevo; su escenario no cambió."
MSG_CONEXION = "No se pudo conectar con el servicio de IA. Intente de nuevo; su escenario no cambió."
MSG_ILEGIBLE = "La respuesta de la IA no se pudo leer. Intente de nuevo, con un texto más breve; su escenario no cambió."
MSG_RECHAZO = "La IA no pudo trabajar con este texto. Descríbalo como un escenario de la universidad y vuelva a intentar."


class AsistenteNoDisponible(RuntimeError):
    """The assistant cannot answer now. ``str(exc)`` is a fixed, user-safe Spanish message; ``rechazo`` marks a refusal of the model (HTTP 422, the
    text has to change) as opposed to an unavailable service (503)."""

    def __init__(self, mensaje: str, *, rechazo: bool = False):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.rechazo = rechazo


def disponible() -> bool:
    """Whether an API key is configured (it is never shown)."""
    return bool((get_settings().anthropic_api_key or "").strip())


def modelo() -> str:
    return (getattr(get_settings(), "quantum_asistente_modelo", "") or "").strip() or MODELO_POR_DEFECTO


def _texto(respuesta: Any) -> str:
    return "\n".join(b.text for b in respuesta.content if getattr(b, "type", None) == "text" and getattr(b, "text", "")).strip()


def sugerir(bloque_estable: str, bloque_variable: str, esquema: Dict[str, Any] | None = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """``(raw answer, usage)``: ``usage`` has ``modelo``, ``input_tokens``, ``output_tokens`` and ``costo_usd``. ``AsistenteNoDisponible`` for anything
    that is not a usable JSON object (no key, provider error, timeout, refusal, cut-off or unreadable answer)."""
    import anthropic  # late import: the rest of the backend does not depend on the SDK

    if esquema is None:
        from app.services.simulador.quantum.sugerencias import ESQUEMA
        esquema = ESQUEMA
    clave = (get_settings().anthropic_api_key or "").strip()
    if not clave:
        raise AsistenteNoDisponible(MSG_SIN_CLAVE)
    nombre = modelo()
    extra: Dict[str, Any] = {"betas": [BETA_FALLBACK], "fallbacks": "default"} if nombre in MODELOS_CON_FALLBACK else {}
    try:
        cliente = anthropic.Anthropic(api_key=clave, timeout=TIMEOUT_SEGUNDOS, max_retries=REINTENTOS)
        respuesta = cliente.beta.messages.create(
            model=nombre, max_tokens=MAX_TOKENS,
            system=[{"type": "text", "text": bloque_estable, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": bloque_variable}],
            output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": esquema}}, **extra)
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
        logger.error("Quantum asistente: la API rechazó la configuración (%s, %s)", type(exc).__name__, getattr(exc, "status_code", None))
        raise AsistenteNoDisponible(MSG_CONFIGURACION) from None
    except anthropic.RateLimitError as exc:
        logger.warning("Quantum asistente: límite de uso (%s)", type(exc).__name__)
        raise AsistenteNoDisponible(MSG_LIMITE) from None
    except anthropic.APITimeoutError as exc:  # before APIConnectionError: it is a subclass
        logger.warning("Quantum asistente: tiempo agotado (%s)", type(exc).__name__)
        raise AsistenteNoDisponible(MSG_TIMEOUT) from None
    except anthropic.APIConnectionError as exc:
        logger.warning("Quantum asistente: sin conexión (%s)", type(exc).__name__)
        raise AsistenteNoDisponible(MSG_CONEXION) from None
    except anthropic.APIStatusError as exc:
        logger.error("Quantum asistente: la API respondió con error (%s, %s)", type(exc).__name__, getattr(exc, "status_code", None))
        raise AsistenteNoDisponible(MSG_CONEXION) from None

    # A refusal arrives as HTTP 200 with ``stop_reason="refusal"``; a cut-off answer is not valid JSON: look at both before reading the content.
    if respuesta.stop_reason == "refusal":
        logger.info("Quantum asistente: el modelo declinó")
        raise AsistenteNoDisponible(MSG_RECHAZO, rechazo=True)
    if respuesta.stop_reason == "max_tokens":
        logger.warning("Quantum asistente: respuesta cortada por largo")
        raise AsistenteNoDisponible(MSG_ILEGIBLE)
    try:
        cruda = json.loads(_texto(respuesta))
    except ValueError:
        logger.warning("Quantum asistente: respuesta que no es JSON")
        raise AsistenteNoDisponible(MSG_ILEGIBLE) from None
    if not isinstance(cruda, dict):
        raise AsistenteNoDisponible(MSG_ILEGIBLE)

    u = respuesta.usage
    entrada, salida = int(getattr(u, "input_tokens", 0) or 0), int(getattr(u, "output_tokens", 0) or 0)
    lectura, escritura = int(getattr(u, "cache_read_input_tokens", 0) or 0), int(getattr(u, "cache_creation_input_tokens", 0) or 0)
    registrar_uso_llm(nombre, FEATURE_COSTO, {"input_tokens": entrada, "output_tokens": salida, "cache_read_input_tokens": lectura,
                                              "cache_creation_input_tokens": escritura})
    return cruda, {"modelo": nombre, "input_tokens": entrada, "output_tokens": salida,
                   "costo_usd": costo_estimado_usd(nombre, entrada, salida, cache_lectura_tokens=lectura, cache_escritura_tokens=escritura)}
