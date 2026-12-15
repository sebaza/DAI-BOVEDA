"""Versioned loading of DAI Quantum: reads one immutable version of ``quantum_tasas`` (mart of Redes, migration 042) into the engine inputs.

Read-only SQL with the table name unqualified on purpose (the connection URL sets ``search_path``), like ``repository.py``. The document shape is the
one written by ``Redes/evaluation/quantum_documento.py``: rows ``meta``, ``backtest``, optionally ``historia`` (D139) and one per program.
"""
from __future__ import annotations

import json
import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Sequence, TypeVar

import numpy as np

from app.services.simulador.quantum import costos as modulo_costos
from app.services.simulador.quantum import finanzas as modulo_finanzas
from app.services.simulador.quantum.costos import Costos
from app.services.simulador.quantum.finanzas import Finanzas
from app.services.simulador.quantum.motor import DatosMotor

META = "meta"
BACKTEST = "backtest"
HISTORIA = "historia"
HISTORICO_DESDE = 2022  # the source is left-truncated: UCN gap vs SIES is -58.7 % in 2016 ... -5.6 % in 2022; earlier years are not served
MAX_VERSIONES = 4

T = TypeVar("T")


class VersionNoEncontrada(LookupError):
    """The requested ``version_datos`` has no ``meta`` row (or the table holds no version at all)."""


class CacheVersiones:
    """Small thread-safe LRU keyed by hashable keys (never by a connection)."""

    def __init__(self, maxsize: int = MAX_VERSIONES):
        self.maxsize = maxsize
        self._datos: "OrderedDict[Any, Any]" = OrderedDict()
        self._lock = threading.Lock()

    def obtener(self, clave: Any, fabricar: Callable[[], T]) -> T:
        with self._lock:
            if clave in self._datos:
                self._datos.move_to_end(clave)
                return self._datos[clave]
        valor = fabricar()  # outside the lock: a slow load must not block other keys; a duplicate load is harmless (immutable result)
        with self._lock:
            self._datos[clave] = valor
            self._datos.move_to_end(clave)
            while len(self._datos) > self.maxsize:
                self._datos.popitem(last=False)
        return valor

    def buscar(self, clave: Any) -> Any:
        """The cached value (marked as recently used) or ``None``."""
        with self._lock:
            if clave not in self._datos:
                return None
            self._datos.move_to_end(clave)
            return self._datos[clave]

    def poner(self, clave: Any, valor: Any) -> None:
        with self._lock:
            self._datos[clave] = valor
            self._datos.move_to_end(clave)
            while len(self._datos) > self.maxsize:
                self._datos.popitem(last=False)

    def limpiar(self) -> None:
        with self._lock:
            self._datos.clear()


@dataclass(frozen=True, eq=False)
class Paquete:
    """One loaded data version. ``motor`` and ``ingresos_base`` (one entry per program of ``motor.programas``) are the engine inputs;
    ``serie`` / ``oficial`` hold the history served by the API (years >= ``historico_desde``); ``serie_completa`` keeps every stored year and is
    used only by the backtest baselines; ``historia`` is the aggregate of the yearly history (``None`` without it); ``interrupcion[cod]`` is the share of the stock on interruption."""

    meta: dict
    motor: DatosMotor
    catalogo: List[dict]
    ingresos_base: np.ndarray
    serie: Dict[str, List[dict]]
    oficial: Dict[str, List[dict]]
    interrupcion: Dict[str, float]
    backtest: dict
    historico_desde: int = HISTORICO_DESDE
    serie_completa: Dict[str, List[dict]] = field(default_factory=dict)
    # Yearly history of the lever measures (D139, the ``historia`` row of the version); ``None`` for a version or package that does not carry it.
    historia: dict | None = None


# ------------------------------------------------------------------------------------------------------ engine inputs
def armar_motor(programas: Sequence[Mapping[str, Any]], corte: str) -> DatosMotor:
    """``DatosMotor`` from program entries ``{cod_programa, facultad, sede, duracion_nominal_sem, tasas, stock_inicial, destinos, titulacion}``
    (the shape of the document programs and of the backtest origin programs). Every entry needs ``tasas``; callers drop the others.

    * ``J`` = largest ``j_max``; rows past a program's own ``j_max`` repeat its tail row.
    * ``stock_inicial`` counts people who COMPLETED slot ``j``: they are at risk in slot ``j + 1`` (zero-based index ``j``); slots past ``J`` go to the tail.
    * ``destinos``: columns in program order; ``fuera_alcance`` and codes not loaded go to the last column; rows are normalized, an empty row
      goes entirely to the last column.
    * ``rezago`` is padded to the longest lag distribution (at least 1); ``prop_titulo`` is ``proporcion_enlazada`` (0 when missing).
    """
    entradas = list(programas)
    p = len(entradas)
    if p == 0:
        raise ValueError("at least one program with rates is needed")
    codigos = tuple(str(e["cod_programa"]) for e in entradas)
    columna = {c: i for i, c in enumerate(codigos)}
    j_max = [max(1, int(e["tasas"]["j_max"])) for e in entradas]
    j = max(j_max)
    alfa = np.zeros((p, j, 5))
    for i, e in enumerate(entradas):
        filas = np.asarray(e["tasas"]["alfa"], dtype=float).reshape(-1, 5)[: j_max[i]]
        alfa[i, : len(filas)] = filas
        alfa[i, len(filas):] = filas[-1]
    stock = np.zeros((p, j))
    for i, e in enumerate(entradas):
        for fila in e.get("stock_inicial") or []:
            stock[i, min(max(int(fila["j"]), 0), j - 1)] += float(fila["n"])
    destinos = np.zeros((p, p + 1))
    for i, e in enumerate(entradas):
        for dest, cuota in (e.get("destinos") or {}).items():
            destinos[i, columna.get(str(dest), p)] += float(cuota)
    total = destinos.sum(1, keepdims=True)
    fuera = np.zeros(p + 1)
    fuera[-1] = 1.0
    destinos = np.where(total > 0, destinos / np.where(total > 0, total, 1.0), fuera)
    lag = [list((e.get("titulacion") or {}).get("rezago_sem") or []) for e in entradas]
    rezago = np.zeros((p, max(1, max(len(x) for x in lag))))
    for i, x in enumerate(lag):
        rezago[i, : len(x)] = x
    prop = np.array([float((e.get("titulacion") or {}).get("proporcion_enlazada") or 0.0) for e in entradas])
    n_riesgo = np.zeros((p, j))
    for i, e in enumerate(entradas):
        riesgo = np.asarray(e["tasas"].get("n_riesgo") or [], dtype=float).reshape(-1)[: j_max[i]]
        n_riesgo[i, : len(riesgo)] = riesgo
    return DatosMotor(
        programas=codigos, facultad=tuple(str(e.get("facultad") or "") for e in entradas),
        sede=tuple(str(e.get("sede") or "") for e in entradas),
        duracion_nominal=np.array([float(e.get("duracion_nominal_sem") or 0.0) for e in entradas]),
        alfa=alfa, stock=stock, destinos=destinos, rezago=rezago, prop_titulo=np.clip(prop, 0.0, 1.0), corte=str(corte),
        n_riesgo=n_riesgo, j_max=np.array(j_max, dtype=np.int64), fuente=tuple(str(e["tasas"].get("fuente") or "propia") for e in entradas))


# ------------------------------------------------------------------------------------------------------ SQL
def text(sql: str):
    """``sqlalchemy.text`` imported on first use: the readers below are the only part of this module that needs a database, and the browser
    (Pyodide, no SQLAlchemy) imports the rest."""
    from sqlalchemy import text as _text

    return _text(sql)


def _json(valor: Any) -> Any:
    return json.loads(valor) if isinstance(valor, (str, bytes)) else valor


def version_vigente(conn) -> str:
    """``version_datos`` of the ``meta`` row with the latest ``creado``; ``VersionNoEncontrada`` when the table has none."""
    filas = conn.execute(text("SELECT version_datos FROM quantum_tasas WHERE cod_programa = :meta ORDER BY creado DESC, version_datos DESC LIMIT 1"),
                         {"meta": META}).mappings().all()
    if not filas:
        raise VersionNoEncontrada("no hay versiones de datos de Quantum")
    return str(filas[0]["version_datos"])


def _anios_desde(filas: Sequence[dict], desde: int) -> List[dict]:
    return [r for r in filas if int(r["anio"]) >= desde]


def _paquete(filas: Sequence[Mapping[str, Any]], version: str) -> Paquete:
    meta = next((_json(f["contenido"]) for f in filas if f["cod_programa"] == META), None)
    if not isinstance(meta, dict):
        raise VersionNoEncontrada(f"la versión {version!r} no existe")
    bt = next((_json(f["contenido"]) for f in filas if f["cod_programa"] == BACKTEST), None)
    historia = next((_json(f["contenido"]) for f in filas if f["cod_programa"] == HISTORIA), None)
    docs = sorted((_json(f["contenido"]) for f in filas if f["cod_programa"] not in (META, BACKTEST, HISTORIA)), key=lambda d: str(d["cod_programa"]))
    docs = [d for d in docs if isinstance(d, dict)]
    modelables = [d for d in docs if d.get("tasas")]
    motor = armar_motor(modelables, str(meta.get("corte", "202610")))
    catalogo = [{"cod_programa": str(d["cod_programa"]), "nombre": d.get("nombre"), "facultad": d.get("facultad"), "sede": d.get("sede"),
                 "duracion_nominal_sem": d.get("duracion_nominal_sem"), "fuente": d["tasas"].get("fuente")} for d in modelables]
    return Paquete(
        meta=meta, motor=motor, catalogo=catalogo,
        ingresos_base=np.array([float(d.get("ingresos_base") or 0) for d in modelables]),
        serie={str(d["cod_programa"]): _anios_desde(d.get("serie") or [], HISTORICO_DESDE) for d in docs},
        oficial={str(d["cod_programa"]): _anios_desde(d.get("oficial") or [], HISTORICO_DESDE) for d in docs},
        interrupcion={str(d["cod_programa"]): float(d["interrupcion_pct"]) for d in docs if d.get("interrupcion_pct") is not None},
        backtest=bt if isinstance(bt, dict) else {"origenes": []}, historico_desde=HISTORICO_DESDE,
        serie_completa={str(d["cod_programa"]): list(d.get("serie") or []) for d in docs},
        historia=historia if isinstance(historia, dict) else None)


_CACHE = CacheVersiones(MAX_VERSIONES)


def cargar(conn, version: str) -> Paquete:
    """The ``Paquete`` of ``version`` (cached per version, ``maxsize = 4``; the connection is not part of the key).
    ``VersionNoEncontrada`` for an unknown version."""
    def leer() -> Paquete:
        filas = conn.execute(text("SELECT cod_programa, facultad, contenido FROM quantum_tasas WHERE version_datos = :v ORDER BY cod_programa"),
                             {"v": version}).mappings().all()
        if not filas:
            raise VersionNoEncontrada(f"la versión {version!r} no existe")
        return _paquete(filas, version)

    return _CACHE.obtener(str(version), leer)


cargar.cache_clear = _CACHE.limpiar  # type: ignore[attr-defined]


# ------------------------------------------------------------------------------------------------------ revenue layer
_CACHE_FINANZAS = CacheVersiones(2)


def version_finanzas(conn) -> str | None:
    """``version_datos`` of the latest ``meta`` row of ``quantum_finanzas`` (migration 043), or ``None`` when the table does not exist (checked
    with ``to_regclass``, so the transaction is never left aborted) or holds no version."""
    if not conn.execute(text("SELECT to_regclass('quantum_finanzas') IS NOT NULL")).scalar():
        return None
    filas = conn.execute(text("SELECT version_datos FROM quantum_finanzas WHERE cod_programa = :meta ORDER BY creado DESC, version_datos DESC LIMIT 1"),
                         {"meta": META}).mappings().all()
    return str(filas[0]["version_datos"]) if filas else None


def cargar_finanzas(conn, motor: DatosMotor) -> Finanzas | None:
    """The latest finance version aligned to the programs of ``motor`` (cached per version and program list), or ``None`` without finance data."""
    version = version_finanzas(conn)
    if version is None:
        return None

    def leer() -> Finanzas | None:
        filas = conn.execute(text("SELECT cod_programa, facultad, contenido FROM quantum_finanzas WHERE version_datos = :v ORDER BY cod_programa"),
                             {"v": version}).mappings().all()
        meta = next((_json(f["contenido"]) for f in filas if f["cod_programa"] == META), None)
        if not isinstance(meta, dict):
            return None
        docs = [_json(f["contenido"]) for f in filas if f["cod_programa"] != META]
        return modulo_finanzas.alinear([d for d in docs if isinstance(d, dict)], meta, motor)

    return _CACHE_FINANZAS.obtener((version, tuple(motor.programas), tuple(motor.facultad)), leer)


cargar_finanzas.cache_clear = _CACHE_FINANZAS.limpiar  # type: ignore[attr-defined]


def _historia_finanzas(meta: Mapping[str, Any], docs: Sequence[Mapping[str, Any]]) -> Dict[str, Any] | None:
    """Yearly, percent-only history of the finance document (D144, for the text assistant): the change of the nominal arancel per student between
    consecutive years (``meta.totales``: arancel over students) and the UCN coverage of gratuidad (students with gratuidad over students, from the
    program entries) with its change in percentage points. No peso amount leaves this function. ``None`` when the document has fewer than one year."""
    por_anio: Dict[int, Dict[str, float]] = {}
    for clave, total in (meta.get("totales") or {}).items():
        try:
            anio, n, arancel = int(clave), float(total.get("n") or 0.0), float(total.get("arancel") or 0.0)
        except (TypeError, ValueError, AttributeError):
            continue
        if n > 0 and arancel > 0:
            por_anio.setdefault(anio, {})["arancel_alumno"] = arancel / n
    cobertura: Dict[int, List[float]] = {}
    for d in docs:
        for a in d.get("anios") or []:
            try:
                n, prop = float(a.get("n") or 0.0), float(a.get("prop_gratuidad"))
            except (TypeError, ValueError):
                continue
            if n > 0:
                acc = cobertura.setdefault(int(a["anio"]), [0.0, 0.0])
                acc[0] += n * prop
                acc[1] += n
    for anio, (con, n) in cobertura.items():
        por_anio.setdefault(anio, {})["cobertura"] = 100.0 * con / n
    if not por_anio:
        return None
    filas: List[Dict[str, Any]] = []
    previo: Dict[str, float] = {}
    for anio in sorted(por_anio):
        actual = por_anio[anio]
        arancel = actual.get("arancel_alumno")
        cob = actual.get("cobertura")
        filas.append({"anio": anio,
                      "arancel_var_pct": round(100.0 * (arancel / previo["arancel_alumno"] - 1.0), 2) if arancel is not None and previo.get("arancel_alumno") else None,
                      "cobertura_pct": None if cob is None else round(cob, 2),
                      "cobertura_var_pp": round(cob - previo["cobertura"], 2) if cob is not None and previo.get("cobertura") is not None else None})
        previo = {**previo, **actual}
    return {"anios": filas}


_CACHE_HISTORIA_FINANZAS = CacheVersiones(2)


def historia_finanzas(conn) -> Dict[str, Any] | None:
    """Percent-only yearly history of the latest finance version (see ``_historia_finanzas``), or ``None`` without the table or a version (cached
    per version)."""
    version = version_finanzas(conn)
    if version is None:
        return None

    def leer() -> Dict[str, Any] | None:
        filas = conn.execute(text("SELECT cod_programa, facultad, contenido FROM quantum_finanzas WHERE version_datos = :v ORDER BY cod_programa"),
                             {"v": version}).mappings().all()
        meta = next((_json(f["contenido"]) for f in filas if f["cod_programa"] == META), None)
        if not isinstance(meta, dict):
            return None
        docs = [_json(f["contenido"]) for f in filas if f["cod_programa"] != META]
        return _historia_finanzas(meta, [d for d in docs if isinstance(d, dict)])

    return _CACHE_HISTORIA_FINANZAS.obtener(version, leer)


historia_finanzas.cache_clear = _CACHE_HISTORIA_FINANZAS.limpiar  # type: ignore[attr-defined]


# ------------------------------------------------------------------------------------------------------ cost layer
_CACHE_COSTOS = CacheVersiones(2)


def version_costos(conn) -> str | None:
    """``version_datos`` of the latest ``meta`` row of ``quantum_costos``, or ``None`` when the table does not exist (checked with ``to_regclass``,
    so the transaction is never left aborted) or holds no version."""
    if not conn.execute(text("SELECT to_regclass('quantum_costos') IS NOT NULL")).scalar():
        return None
    filas = conn.execute(text("SELECT version_datos FROM quantum_costos WHERE cod_programa = :meta ORDER BY creado DESC, version_datos DESC LIMIT 1"),
                         {"meta": META}).mappings().all()
    return str(filas[0]["version_datos"]) if filas else None


def cargar_costos(conn, motor: DatosMotor) -> Costos | None:
    """The latest cost version aligned to the programs of ``motor`` (cached per version and program list), or ``None`` without cost data."""
    version = version_costos(conn)
    if version is None:
        return None

    def leer() -> Costos | None:
        filas = conn.execute(text("SELECT cod_programa, facultad, contenido FROM quantum_costos WHERE version_datos = :v ORDER BY cod_programa"),
                             {"v": version}).mappings().all()
        meta = next((_json(f["contenido"]) for f in filas if f["cod_programa"] == META), None)
        if not isinstance(meta, dict):
            return None
        docs = [_json(f["contenido"]) for f in filas if f["cod_programa"] != META]
        return modulo_costos.alinear([d for d in docs if isinstance(d, dict)], meta, motor)

    return _CACHE_COSTOS.obtener((version, tuple(motor.programas), tuple(motor.facultad)), leer)


cargar_costos.cache_clear = _CACHE_COSTOS.limpiar  # type: ignore[attr-defined]
