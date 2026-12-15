"""Orchestration of the DAI Quantum API: load one data version from the database into the ``Insumos`` of the DB-free core (``nucleo``), run it
there, audit (fail closed) and manage the saved scenarios. The engine, the caches, the allow-listed response and the exports live in ``nucleo``
(the same module the browser runs in Pyodide).

Nothing here touches SQL directly: the mart goes through ``datos`` and the D131 vacancy steps through ``repository.simulador_vacantes``.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple
from uuid import UUID

import numpy as np

from app.schemas import AuthUser
from app.services.simulador import asistente_llm
from app.services.simulador import repository as lectura
from app.services.simulador.quantum import datos, escenarios, nucleo, serializacion, sugerencias, validacion
from app.services.simulador.quantum import finanzas as modulo_finanzas
from app.services.simulador.quantum.datos import CacheVersiones
from app.services.simulador.quantum.escenarios import EscenarioGuardado, NoEncontrado
from app.services.simulador.quantum.identidad import huella, huella_barrido
from app.services.simulador.quantum.motor import VERSION_MOTOR
from app.services.simulador.quantum.nucleo import (  # noqa: F401 - re-exported: the router and the tests reach them through the service
    HORIZONTES, SERIES, SUPUESTOS, EjecucionCancelada, Insumos, _como_vacantes, _finanzas, _instantanea, _nunca, limpiar_caches)
from app.services.simulador.quantum.nucleo import _RESULTADOS, _TASAS  # noqa: F401
from app.services.simulador.quantum.palancas import ErrorPalanca, Escenario, validar
from app.services.simulador.quantum.schemas import BaseQuantum, ResultadoBarrido, ResultadoEjecucion, SolicitudBarrido, Validacion

SUFIJO_COPIA = " (copia)"
MAX_NOMBRE = 120


# ------------------------------------------------------------------------------------------------------ loading
def _vacantes(conn) -> Dict[str, List[dict]]:
    """D131 steps by program code (``{}`` when the mart of the simulator was not exported)."""
    doc = lectura.simulador_vacantes(conn)
    return {str(p["cod_programa"]): list(p.get("tramos") or []) for p in (doc or {}).get("programas", [])}


def _mezcla(guardada: Optional[Mapping[str, List[dict]]], vivas: Mapping[str, List[dict]]) -> Dict[str, List[dict]]:
    """Live D131 steps overridden by the stored ones (same program and change of vacancies): an edit keeps the inputs of the steps it kept."""
    salida = {c: list(t) for c, t in vivas.items()}
    for cod, tramos in (guardada or {}).items():
        deltas = {float(t["delta"]) for t in tramos}
        salida[cod] = [t for t in salida.get(cod, []) if float(t.get("delta", np.nan)) not in deltas] + list(tramos)
    return salida


def _cargar(conn, version: Optional[str]) -> Tuple[str, str, datos.Paquete]:
    """``(version used, current version, package)``; ``VersionNoEncontrada`` when either does not exist."""
    vigente = datos.version_vigente(conn)
    usada = version or vigente
    return usada, vigente, datos.cargar(conn, usada)


def _cargar(conn, version: Optional[str]) -> Tuple[str, str, datos.Paquete]:
    """``(version used, current version, package)``; ``VersionNoEncontrada`` when either does not exist."""
    vigente = datos.version_vigente(conn)
    usada = version or vigente
    return usada, vigente, datos.cargar(conn, usada)


def _insumos(conn, version: Optional[str], *, con_backtest: bool = True, vacantes: Optional[Mapping[str, List[dict]]] = None) -> Tuple[Insumos, str]:
    """``(inputs of the version used, current version)``; ``VersionNoEncontrada`` when either does not exist. ``con_backtest=False`` leaves
    ``bt`` empty for the callers that never read it (``base``), so they do not wait for the backtest of a version; ``vacantes`` (a saved D131
    snapshot) replaces the live mart, which is then not read."""
    usada, vigente, paquete = _cargar(conn, version)
    fin = datos.cargar_finanzas(conn, paquete.motor)
    costos = datos.cargar_costos(conn, paquete.motor)
    bt = validacion.cargar_backtest(usada, paquete) if con_backtest else None
    return Insumos(version_datos=usada, paquete=paquete, vacantes=dict(vacantes) if vacantes is not None else _vacantes(conn), fin=fin, bt=bt, costos=costos), vigente


# ------------------------------------------------------------------------------------------------------ run
def ejecutar(esc: Escenario, version: Optional[str], usuario: AuthUser, conn, escenario_id: Optional[UUID] = None, *,
             vacantes_d131: Optional[Mapping[str, List[dict]]] = None, d131_vigente: bool = False,
             cancelada: Callable[[], bool] = _nunca) -> ResultadoEjecucion:
    """Runs ``esc`` on ``version`` (``None``: the current one) with the D131 steps ``vacantes_d131`` (a saved snapshot; ``None``: the live
    mart; ``d131_vigente`` flags a saved scenario without snapshot that uses it). ``ErrorPalanca`` / ``VersionNoEncontrada`` before any work is
    done; ``AuditoriaFallida`` when the run could not be audited (nothing is returned then); ``EjecucionCancelada`` when ``cancelada()`` says
    the client is gone (a cancelled run is not audited).

    The computation is ``nucleo.ejecutar`` (cached by its fingerprint); every delivery, cached or not, is audited here."""
    insumos, vigente = _insumos(conn, version, vacantes=vacantes_d131)
    resultado = nucleo.ejecutar(insumos, esc, d131_vigente=d131_vigente, cancelada=cancelada)
    resultado = resultado.model_copy(update={"version_vigente": insumos.version_datos == vigente})
    firma = huella(esc, insumos.version_datos, resultado.huella_d131, insumos.fin.version if insumos.fin is not None else None,
                   insumos.costos.version if insumos.costos is not None else None)
    escenarios.get_repository().auditar(usuario.email, firma, insumos.version_datos, escenario_id)  # fail closed: raises before anything is returned
    return resultado


def barrido(solicitud: SolicitudBarrido, usuario: AuthUser, conn, *, cancelada: Callable[[], bool] = _nunca) -> ResultadoBarrido:
    """Sweep of one lever over the groups of the view scope on the current data version (``nucleo.barrido``). ``ErrorPalanca`` before any work is
    done; ``AuditoriaFallida`` when the delivery could not be audited (nothing is returned then); ``EjecucionCancelada`` when ``cancelada()`` says
    the client is gone (not audited). One audit row per delivery, with the fingerprint of the request."""
    insumos, vigente = _insumos(conn, None, con_backtest=False)
    resultado = nucleo.barrido(insumos, solicitud, cancelada=cancelada)
    resultado = resultado.model_copy(update={"version_vigente": insumos.version_datos == vigente})
    firma = huella_barrido(solicitud, insumos.version_datos, insumos.fin.version if insumos.fin is not None else None,
                           insumos.costos.version if insumos.costos is not None else None)
    escenarios.get_repository().auditar(usuario.email, firma, insumos.version_datos, None)  # fail closed: raises before anything is returned
    return resultado


# ------------------------------------------------------------------------------------------------------ saved scenarios
def _guardado(id: UUID, usuario: AuthUser) -> EscenarioGuardado:
    g = escenarios.get_repository().obtener(id, usuario.email, usuario.is_admin)
    if g is None:
        raise NoEncontrado("El escenario no existe.")
    return g


def guardar(esc: Escenario, usuario: AuthUser, conn) -> EscenarioGuardado:
    """Saves ``esc`` on the current data version after validating it, with a snapshot of the D131 steps its vacancy levers use."""
    version, _, paquete = _cargar(conn, None)
    vivas = _vacantes(conn)
    validar(esc, paquete.motor, vivas, paquete.ingresos_base, historia=paquete.historia)
    modulo_finanzas.validar_finanzas(esc, paquete.motor, datos.cargar_finanzas(conn, paquete.motor), datos.cargar_costos(conn, paquete.motor))
    return escenarios.get_repository().crear(esc, usuario.email, version, VERSION_MOTOR, vacantes_d131=_instantanea(esc, vivas, paquete.motor))


def actualizar(id: UUID, esc: Escenario, usuario: AuthUser, conn) -> EscenarioGuardado:
    """Edits a scenario; it keeps its stored data and engine versions, so it is validated against that data version. The D131 snapshot keeps the
    stored steps still in use and takes new ones from the live mart."""
    g = _guardado(id, usuario)
    paquete = datos.cargar(conn, g.version_datos)
    motor = paquete.motor
    vacantes = _mezcla(_como_vacantes(g.vacantes_d131), _vacantes(conn))
    validar(esc, motor, vacantes, paquete.ingresos_base, historia=paquete.historia)
    modulo_finanzas.validar_finanzas(esc, motor, datos.cargar_finanzas(conn, motor), datos.cargar_costos(conn, motor))
    return escenarios.get_repository().actualizar(id, esc, usuario.email, usuario.is_admin, vacantes_d131=_instantanea(esc, vacantes, motor))


def duplicar(id: UUID, usuario: AuthUser, conn) -> EscenarioGuardado:
    """Copy owned by the caller, on the CURRENT data and engine versions, linked to its origin; it keeps the D131 snapshot of the origin (a copy
    of a scenario saved without one takes it from the live mart when it can)."""
    g = _guardado(id, usuario)
    vigente = datos.version_vigente(conn)
    nombre = g.escenario.nombre[: MAX_NOMBRE - len(SUFIJO_COPIA)] + SUFIJO_COPIA
    instantanea = _como_vacantes(g.vacantes_d131)
    if instantanea is None:
        try:
            instantanea = _instantanea(g.escenario, _vacantes(conn), datos.cargar(conn, vigente).motor)
        except ErrorPalanca:
            instantanea = None  # a program of the origin no longer exists: the copy stays without snapshot
    return escenarios.get_repository().crear(g.escenario.model_copy(update={"nombre": nombre}), usuario.email, vigente, VERSION_MOTOR, origen_id=id,
                                             vacantes_d131=instantanea)


def ejecutar_guardado(id: UUID, usuario: AuthUser, conn, cancelada: Callable[[], bool] = _nunca) -> Tuple[EscenarioGuardado, ResultadoEjecucion]:
    """Runs a saved scenario on its OWN stored data version (``version_vigente`` of the result tells whether that is still the current one) and
    its own D131 snapshot (the live mart, with an aviso, for a scenario saved without one)."""
    g = _guardado(id, usuario)
    instantanea = _como_vacantes(g.vacantes_d131)
    return g, ejecutar(g.escenario, g.version_datos, usuario, conn, escenario_id=id, vacantes_d131=instantanea, d131_vigente=instantanea is None,
                       cancelada=cancelada)


# ------------------------------------------------------------------------------------------------------ exports
def exportar_json(g: EscenarioGuardado, r: ResultadoEjecucion) -> str:
    """Reproducible document of a saved scenario and its result (see ``nucleo.exportar_json``)."""
    return nucleo.exportar_json(g.escenario, r, g.vacantes_d131)


def exportar_csv(g: EscenarioGuardado, r: ResultadoEjecucion, hoy=None) -> str:
    return nucleo.exportar_csv(g.escenario, r, hoy)


# ------------------------------------------------------------------------------------------------------ base and validation
def base(conn, tipo: str, valor: str) -> BaseQuantum:
    """Catalogue, levers, history and official figures of the data version in force, for the scope ``tipo`` / ``valor`` (comma-separated)."""
    insumos, _ = _insumos(conn, None, con_backtest=False)
    return nucleo.base(insumos, tipo, valor)


def validacion_vigente(conn) -> Validacion:
    """Backtest of the current data version, UCN scope only (cached per version by ``validacion.cargar_backtest``)."""
    insumos, _ = _insumos(conn, None)
    return nucleo.validacion(insumos)


# ------------------------------------------------------------------------------------------------------ package for the browser engine
_PAQUETES = CacheVersiones(2)  # (version, finance version, engine, cost version or None) -> (owners, body, etag); the body is ~2-4 MB of JSON


def paquete_json(conn, *, con_costos: bool = False) -> Tuple[bytes, str]:
    """``(body, etag)``: the strict-JSON package (``serializacion``) of the inputs of the current data version, which the browser feeds to the
    same core (``nucleo``). ``con_costos`` adds the cost document when there is one. Cached by version; the etag is a hash of the body."""
    insumos, _ = _insumos(conn, None)
    costos = insumos.costos if con_costos else None
    clave = (insumos.version_datos, insumos.fin.version if insumos.fin is not None else None, VERSION_MOTOR, costos.version if costos is not None else None)
    guardado = nucleo._en_cache(_PAQUETES, clave, insumos.paquete, insumos.bt, insumos.fin, costos)
    if guardado is None:
        cuerpo = json.dumps(serializacion.insumos_a_json(insumos, con_costos=con_costos), allow_nan=False, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        guardado = (cuerpo, '"' + hashlib.sha256(cuerpo).hexdigest()[:32] + '"')
        _PAQUETES.poner(clave, ((insumos.paquete, insumos.bt, insumos.fin, costos), guardado))
    return guardado


# ------------------------------------------------------------------------------------------------------ text assistant (D144)
def asistente_disponible() -> bool:
    """Whether the text assistant has a key configured (the key itself is never shown)."""
    return asistente_llm.disponible()


def contexto_asistente(conn, *, con_costos: bool = False) -> Dict[str, Any]:
    """The document the text assistant publishes for GitHub Pages (``sugerencias.documento_contexto``) for the current data version, with the
    cost levers only when ``con_costos`` (as the package it goes with); no AI key needed, nothing audited. ``VersionNoEncontrada`` when there is no current version."""
    insumos, _ = _insumos(conn, None, con_backtest=False)
    return sugerencias.documento_contexto(insumos, datos.historia_finanzas(conn), con_costos=con_costos)


def sugerir_desde_texto(solicitud: sugerencias.SolicitudAsistente, conn) -> sugerencias.Propuesta:
    """Proposal of levers for the text of ``solicitud`` on the current data version. Everything that can fail without the model (no key, a view scope
    that does not exist) fails BEFORE the call is paid; the model's answer is validated here (``sugerencias.resolver_propuesta``), never trusted.
    Nothing is stored and nothing is audited: no scenario is delivered. ``AsistenteNoDisponible`` / ``ErrorPalanca`` / ``VersionNoEncontrada``."""
    if not asistente_llm.disponible():
        raise asistente_llm.AsistenteNoDisponible(asistente_llm.MSG_SIN_CLAVE)
    insumos, _ = _insumos(conn, None, con_backtest=False)
    historia_fin = datos.historia_finanzas(conn)
    estable, variable = sugerencias.bloques(insumos, solicitud, historia_fin)  # validates the view scope
    cruda, uso = asistente_llm.sugerir(estable, variable)
    return sugerencias.resolver_propuesta(insumos, solicitud, cruda, historia_fin).model_copy(update={"modelo": uso["modelo"][:80]})
