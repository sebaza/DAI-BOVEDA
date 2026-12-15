"""Router del módulo DAI Simulador: simulación de decisiones institucionales (solo lectura, solo agregados).

Endpoints (prefijo /simulador). ACCESO (Bóveda DAI): todo el router exige acceso al módulo ``simulador`` (rol ``lector`` basta: no hay endpoints de
escritura). Como solo sirve cifras agregadas en tramos de 5 personas, NO exige la aceptación de confidencialidad de DAI Neural.

  GET  /vacantes     parte 1: qué cambia si una carrera abre o cierra vacantes de admisión (tramos de 5, por año, con su rango)

DAI Quantum (proyección de matrícula por escenarios, prefijo /simulador/quantum): ``base``, ``ejecutar``, ``barrido``, ``escenarios`` (listar, crear, leer, editar,
duplicar, archivar, ejecutar, exportar), ``validacion`` y ``asistente`` (D144: ``GET`` dice si hay clave configurada, ``GET /asistente/contexto`` entrega el documento que se publica para Pages; ``POST`` convierte un texto en
sugerencias de variables ya validadas, sin guardar nada y sin auditoría). Mismo acceso; solo agregados. Cada ejecución se audita y, si la auditoría falla, no se entrega.

Los datos salen del mart ``simulador_vacantes`` que construye Redes (``python -m evaluation.simulador_vacantes``); el backend no corre modelos.
"""
from __future__ import annotations

import logging
from typing import Awaitable, Callable, Literal
from uuid import UUID

import anyio
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.routing import APIRoute
from sqlalchemy.engine import Connection
from sqlalchemy.exc import DBAPIError, ProgrammingError

from app.schemas import AuthUser
from app.services.auth import require_module
from app.services.neural.config import NeuralNoConfigurado
from app.services.neural.db import get_neural_conn
from app.services.simulador import asistente_llm
from app.services.simulador import repository as repo
from app.services.simulador import schemas
from app.services.simulador.quantum import escenarios as esc_repo
from app.services.simulador.quantum import schemas as qs
from app.services.simulador.quantum import servicio
from app.services.simulador.quantum import sugerencias
from app.services.simulador.quantum.datos import VersionNoEncontrada
from app.services.simulador.quantum.escenarios import (
    AuditoriaFallida, EscenarioGuardado, NoAutorizado, NoEncontrado, RepositorioNoDisponible)
from app.services.simulador.quantum.palancas import ErrorPalanca, Escenario

MODULO = "simulador"
logger = logging.getLogger("boveda")


class _RutaSimulador(APIRoute):
    """Traduce fallas de configuración o de la base a 503 con mensajes fijos (sin valores ni SQL)."""

    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            try:
                return await original(request)
            except servicio.EjecucionCancelada as exc:
                raise HTTPException(499, "La ejecución se canceló: el cliente cerró la conexión.") from exc
            except ErrorPalanca as exc:
                raise HTTPException(422, {"campo": exc.campo, "mensaje": exc.mensaje}) from exc
            except asistente_llm.AsistenteNoDisponible as exc:
                if exc.rechazo:
                    raise HTTPException(422, {"campo": "texto", "mensaje": exc.mensaje}) from exc
                raise HTTPException(503, exc.mensaje) from exc
            except NoAutorizado as exc:
                raise HTTPException(403, str(exc)) from exc
            except NoEncontrado as exc:
                raise HTTPException(404, str(exc)) from exc
            except VersionNoEncontrada as exc:
                raise HTTPException(404, "La versión de datos de Quantum no existe.") from exc
            except AuditoriaFallida as exc:
                raise HTTPException(503, "No se pudo registrar la auditoría: la ejecución no se entrega.") from exc
            except RepositorioNoDisponible as exc:
                raise HTTPException(503, "La base de escenarios no está disponible.") from exc
            except NeuralNoConfigurado as exc:
                raise HTTPException(503, "DAI Simulador no está configurado en el servidor.") from exc
            except ProgrammingError as exc:
                logger.error("Simulador: consulta sin tablas disponibles (%s)", type(exc.orig).__name__)
                raise HTTPException(503, "Los datos de DAI Simulador aún no están construidos (marts).") from exc
            except DBAPIError as exc:
                logger.error("Simulador: base no disponible (%s)", type(exc.orig).__name__)
                raise HTTPException(503, "La base de DAI Simulador no está disponible.") from exc

        return handler


_usuario = require_module(MODULO)  # one function object: FastAPI resolves it once per request, for the router and for the routes that need the user
router = APIRouter(prefix="/simulador", route_class=_RutaSimulador, dependencies=[Depends(_usuario)])


@router.get("/vacantes", response_model=schemas.SimuladorVacantes)
def vacantes(conn: Connection = Depends(get_neural_conn)):
    """Pasos de 5 vacantes por carrera (de −30 a +30), con lo que cambia cada año en estudiantes que siguen, egresados y salidas, y su rango."""
    doc = repo.simulador_vacantes(conn)
    if doc is None:
        return {"disponible": False, "programas": [],
                "notas": ["El simulador de vacantes aún no se ha exportado (tools/exportar_resumen_modelos.py)."]}
    return {"disponible": True, **doc["meta"], "programas": doc["programas"]}


# --------------------------------------------------------------------------- #
# DAI Quantum
# --------------------------------------------------------------------------- #
Q = "/quantum"


def _cliente_se_fue(request: Request) -> bool:
    """Whether the client already closed the connection (asked from the worker thread of a sync route). Any doubt means it is still there."""
    try:
        return bool(anyio.from_thread.run(request.is_disconnected))
    except Exception:  # noqa: BLE001 - not in a worker thread, no event loop, transport without disconnect: keep the run
        return False


@router.get(f"{Q}/base", response_model=qs.BaseQuantum)
def quantum_base(tipo: Literal["ucn", "sede", "facultad", "carreras"] = "ucn", valor: str = Query("", max_length=2000),
                 conn: Connection = Depends(get_neural_conn)):
    """Catálogo, palancas, serie histórica (desde 2022) y cifra oficial del alcance pedido, con la versión de datos vigente."""
    return servicio.base(conn, tipo, valor)


@router.post(f"{Q}/ejecutar", response_model=qs.ResultadoEjecucion)
def quantum_ejecutar(esc: Escenario, request: Request, usuario: AuthUser = Depends(_usuario), conn: Connection = Depends(get_neural_conn)):
    """Ejecuta un escenario sin guardarlo, sobre la versión de datos vigente. Si el cliente ya cerró la conexión (p. ej. la vista canceló la
    petición al mover otra palanca) no se calcula ni se audita (499)."""
    return servicio.ejecutar(esc, None, usuario, conn, cancelada=lambda: _cliente_se_fue(request))


@router.post(f"{Q}/barrido", response_model=qs.ResultadoBarrido)
def quantum_barrido(solicitud: qs.SolicitudBarrido, request: Request, usuario: AuthUser = Depends(_usuario),
                    conn: Connection = Depends(get_neural_conn)):
    """Compara dónde rinde un cambio: aplica la variable a cada facultad o carrera del alcance de la vista, sola sobre la base y con los mismos
    números aleatorios, y devuelve la diferencia de cada grupo (matrícula del último año, egresos acumulados, ingreso por arancel), también por
    cada 100 ingresos base. Los grupos donde la variable no aplica vuelven con su motivo y sin cifras. No se guarda; se audita como una ejecución."""
    return servicio.barrido(solicitud, usuario, conn, cancelada=lambda: _cliente_se_fue(request))


@router.get(f"{Q}/escenarios", response_model=list[EscenarioGuardado])
def quantum_listar(usuario: AuthUser = Depends(_usuario)):
    return esc_repo.get_repository().listar(usuario.email, usuario.is_admin)


@router.post(f"{Q}/escenarios", response_model=EscenarioGuardado, status_code=201)
def quantum_crear(esc: Escenario, usuario: AuthUser = Depends(_usuario), conn: Connection = Depends(get_neural_conn)):
    return servicio.guardar(esc, usuario, conn)


@router.get(f"{Q}/escenarios/{{id}}", response_model=EscenarioGuardado)
def quantum_leer(id: UUID, usuario: AuthUser = Depends(_usuario)):
    g = esc_repo.get_repository().obtener(id, usuario.email, usuario.is_admin)
    if g is None:
        raise NoEncontrado("El escenario no existe.")
    return g


@router.put(f"{Q}/escenarios/{{id}}", response_model=EscenarioGuardado)
def quantum_editar(id: UUID, esc: Escenario, usuario: AuthUser = Depends(_usuario), conn: Connection = Depends(get_neural_conn)):
    """Solo el autor o un administrador. Conserva las versiones de datos y de motor con que se guardó."""
    return servicio.actualizar(id, esc, usuario, conn)


@router.post(f"{Q}/escenarios/{{id}}/duplicar", response_model=EscenarioGuardado, status_code=201)
def quantum_duplicar(id: UUID, usuario: AuthUser = Depends(_usuario), conn: Connection = Depends(get_neural_conn)):
    return servicio.duplicar(id, usuario, conn)


@router.post(f"{Q}/escenarios/{{id}}/archivar", status_code=204)
def quantum_archivar(id: UUID, usuario: AuthUser = Depends(_usuario)):
    esc_repo.get_repository().archivar(id, usuario.email, usuario.is_admin)
    return Response(status_code=204)


@router.get(f"{Q}/escenarios/{{id}}/ejecutar", response_model=qs.ResultadoEjecucion)
def quantum_ejecutar_guardado(id: UUID, request: Request, usuario: AuthUser = Depends(_usuario), conn: Connection = Depends(get_neural_conn)):
    """Ejecuta un escenario guardado con su propia versión de datos (``version_vigente`` dice si sigue siendo la vigente)."""
    return servicio.ejecutar_guardado(id, usuario, conn, cancelada=lambda: _cliente_se_fue(request))[1]


@router.get(f"{Q}/escenarios/{{id}}/exportar")
def quantum_exportar(id: UUID, formato: Literal["csv", "json"] = "json", usuario: AuthUser = Depends(_usuario),
                     conn: Connection = Depends(get_neural_conn)):
    """CSV de resultados (una fila por indicador y año, con encabezado de versiones y semilla) o JSON reproducible."""
    g, r = servicio.ejecutar_guardado(id, usuario, conn)
    if formato == "csv":
        return Response(servicio.exportar_csv(g, r), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="quantum_{g.id}.csv"'})
    return Response(servicio.exportar_json(g, r), media_type="application/json")


@router.get(f"{Q}/validacion", response_model=qs.Validacion)
def quantum_validacion(conn: Connection = Depends(get_neural_conn)):
    """Backtest de la versión de datos vigente (con caché); ``aviso_validacion`` destaca que el motor no gana a la persistencia o que la cobertura no alcanza."""
    return servicio.validacion_vigente(conn)


@router.get(f"{Q}/paquete")
def quantum_paquete(request: Request, con_costos: bool = False, conn: Connection = Depends(get_neural_conn)):
    """Insumos de la versión de datos vigente en JSON (``serializacion``): el mismo motor corre en el navegador con este paquete. El ``ETag``
    permite revalidar sin descargar de nuevo (304). ``con_costos`` suma el costo directo por carrera (D145): lo pide el publicador."""
    cuerpo, etag = servicio.paquete_json(conn, con_costos=con_costos)
    cabeceras = {"Cache-Control": "private, no-cache", "ETag": etag}
    if etag in [v.strip() for v in request.headers.get("if-none-match", "").split(",")]:
        return Response(status_code=304, headers=cabeceras)
    return Response(cuerpo, media_type="application/json", headers=cabeceras)


@router.get(f"{Q}/asistente")
def quantum_asistente_disponible():
    """``{"disponible": bool}``: hay una clave del servicio de IA configurada (nunca se muestra). Sin clave el cuadro de texto no aparece."""
    return {"disponible": servicio.asistente_disponible()}


@router.get(f"{Q}/asistente/contexto")
def quantum_asistente_contexto(con_costos: bool = False, conn: Connection = Depends(get_neural_conn)):
    """Documento del asistente de texto para GitHub Pages (D144): instrucciones, esquema y encabezado de la versión de datos vigente; las
    variables de costo van solo con ``con_costos``, igual que en el paquete. No necesita la clave de IA ni deja auditoría. Se publica junto con el paquete (misma ``version_datos``)."""
    return servicio.contexto_asistente(conn, con_costos=con_costos)


@router.post(f"{Q}/asistente", response_model=sugerencias.Propuesta)
def quantum_asistente(solicitud: sugerencias.SolicitudAsistente, conn: Connection = Depends(get_neural_conn)):
    """Convierte un escenario escrito en palabras en sugerencias de variables (dicho / supuesto / sin variable), con la aritmética hecha por el
    servidor y cada una validada. No guarda nada: el escenario solo cambia cuando el usuario lo genera. Sin clave, 503; si la IA rechaza el texto, 422."""
    return servicio.sugerir_desde_texto(solicitud, conn)
