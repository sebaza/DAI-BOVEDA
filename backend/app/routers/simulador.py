"""Router del módulo DAI Simulador: simulación de decisiones institucionales (solo lectura, solo agregados).

Endpoints (prefijo /simulador). ACCESO (Bóveda DAI): todo el router exige acceso al módulo ``simulador`` (rol ``lector`` basta: no hay endpoints de
escritura). Como solo sirve cifras agregadas en tramos de 5 personas, NO exige la aceptación de confidencialidad de DAI Neural.

  GET  /vacantes     parte 1: qué cambia si una carrera abre o cierra vacantes de admisión (tramos de 5, por año, con su rango)

Los datos salen del mart ``simulador_vacantes`` que construye Redes (``python -m evaluation.simulador_vacantes``); el backend no corre modelos.
"""
from __future__ import annotations

import logging
from typing import Awaitable, Callable

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.routing import APIRoute
from sqlalchemy.engine import Connection
from sqlalchemy.exc import DBAPIError, ProgrammingError

from app.services.auth import require_module
from app.services.neural.config import NeuralNoConfigurado
from app.services.neural.db import get_neural_conn
from app.services.simulador import repository as repo
from app.services.simulador import schemas

MODULO = "simulador"
logger = logging.getLogger("boveda")


class _RutaSimulador(APIRoute):
    """Traduce fallas de configuración o de la base a 503 con mensajes fijos (sin valores ni SQL)."""

    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            try:
                return await original(request)
            except NeuralNoConfigurado as exc:
                raise HTTPException(503, "DAI Simulador no está configurado en el servidor.") from exc
            except ProgrammingError as exc:
                logger.error("Simulador: consulta sin tablas disponibles (%s)", type(exc.orig).__name__)
                raise HTTPException(503, "Los datos de DAI Simulador aún no están construidos (marts).") from exc
            except DBAPIError as exc:
                logger.error("Simulador: base no disponible (%s)", type(exc.orig).__name__)
                raise HTTPException(503, "La base de DAI Simulador no está disponible.") from exc

        return handler


router = APIRouter(prefix="/simulador", route_class=_RutaSimulador, dependencies=[Depends(require_module(MODULO))])


@router.get("/vacantes", response_model=schemas.SimuladorVacantes)
def vacantes(conn: Connection = Depends(get_neural_conn)):
    """Pasos de 5 vacantes por carrera (de −30 a +30), con lo que cambia cada año en estudiantes que siguen, egresados y salidas, y su rango."""
    doc = repo.simulador_vacantes(conn)
    if doc is None:
        return {"disponible": False, "programas": [],
                "notas": ["El simulador de vacantes aún no se ha exportado (tools/exportar_resumen_modelos.py)."]}
    return {"disponible": True, **doc["meta"], "programas": doc["programas"]}
