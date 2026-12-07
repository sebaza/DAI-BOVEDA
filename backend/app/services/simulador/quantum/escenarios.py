"""Saved scenarios and execution audit of Quantum (port + adapters, mirrors ``services/accesos``).

Fail closed: without a usable database the repository denies everything, and ``auditar`` raises
``AuditoriaFallida`` on any error so the caller never delivers a run it could not audit. Errors are
logged by class name only: a driver message can echo connection details.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator, Protocol
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, make_url
from sqlalchemy.exc import SQLAlchemyError

from app.config import get_settings
from app.services.simulador.quantum.motor import VERSION_MOTOR
from app.services.simulador.quantum.palancas import Escenario

logger = logging.getLogger("boveda")


class EscenarioError(Exception):
    pass


class NoAutorizado(EscenarioError):
    """Edit/archive by someone who is neither the author nor an admin (403)."""


class NoEncontrado(EscenarioError):
    """Unknown, or archived and not visible to the caller (404)."""


class AuditoriaFallida(EscenarioError):
    """The execution could not be audited: it must not be delivered (503)."""


class RepositorioNoDisponible(EscenarioError):
    """No usable database (503)."""


class TramoD131(BaseModel):
    """One D131 vacancy step a saved scenario used: the change of vacancies and the expected vacancies left unfilled for that program."""

    delta: float
    vacantes_sin_llenar: float


# D131 steps used by a scenario, by program code (only the steps its ``vacantes`` levers use; ``{}`` when it has none).
InstantaneaD131 = dict[str, list[TramoD131]]


class EscenarioGuardado(BaseModel):
    """``vacantes_d131``: snapshot of the D131 steps resolved when the scenario was saved (the mart is rewritten without versions, so the run uses
    this copy); ``None`` for scenarios saved before snapshots existed (they run on the live mart with an aviso)."""

    id: UUID
    nombre: str
    descripcion: str | None = None
    autor_correo: str
    creado: datetime
    modificado: datetime
    archivado: bool
    escenario: Escenario
    version_datos: str
    version_motor: str
    origen_id: UUID | None = None
    vacantes_d131: InstantaneaD131 | None = None


class EscenarioRepository(Protocol):
    def listar(self, correo: str, es_admin: bool) -> list[EscenarioGuardado]: ...

    def obtener(self, id: UUID, correo: str, es_admin: bool) -> EscenarioGuardado | None: ...

    def crear(self, e: Escenario, correo: str, version_datos: str, version_motor: str,
              origen_id: UUID | None = None, *, descripcion: str | None = None,
              vacantes_d131: dict | None = None) -> EscenarioGuardado: ...

    def actualizar(self, id: UUID, e: Escenario, correo: str, es_admin: bool, *, vacantes_d131: dict | None = None) -> EscenarioGuardado: ...

    def archivar(self, id: UUID, correo: str, es_admin: bool) -> None: ...

    def auditar(self, correo: str, huella: str, version_datos: str, escenario_id: UUID | None) -> None: ...


def huella(esc: Escenario, version_datos: str, d131: str = "", version_finanzas: str | None = None) -> str:
    """sha256 of the canonical JSON of scenario + data version + engine version + content hash of the D131 steps used (``d131``) + the finance
    version used (``version_finanzas``; left out of the document when there is none, so runs without finance data keep their fingerprint)."""
    doc = {"escenario": esc.model_dump(mode="json"), "version_datos": version_datos, "version_motor": VERSION_MOTOR, "d131": d131}
    if version_finanzas:
        doc["version_finanzas"] = version_finanzas
    canon = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def huella_d131(instantanea: dict | None) -> str:
    """sha256 of the canonical JSON of the D131 steps a run used (``{}`` when it used none)."""
    canon = json.dumps({str(c): [TramoD131.model_validate(t).model_dump() for t in tramos] for c, tramos in (instantanea or {}).items()},
                       sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def _instantanea(vacantes_d131: dict | None) -> InstantaneaD131 | None:
    if vacantes_d131 is None:
        return None
    return {str(c): [TramoD131.model_validate(t) for t in tramos] for c, tramos in vacantes_d131.items()}


def _parametros(e: Escenario, vacantes_d131: dict | None) -> str:
    """``parametros`` jsonb: the scenario plus, when known, its D131 snapshot under ``vacantes_d131``."""
    doc = e.model_dump(mode="json")
    instantanea = _instantanea(vacantes_d131)
    if instantanea is not None:
        doc["vacantes_d131"] = {c: [t.model_dump() for t in tramos] for c, tramos in instantanea.items()}
    return json.dumps(doc)


def _norm(correo: str) -> str:
    return (correo or "").strip().lower()


def _ve(g_archivado: bool, g_autor: str, correo: str, es_admin: bool) -> bool:
    return not g_archivado or es_admin or g_autor == correo


# --------------------------------------------------------------------------- #
# In-memory adapter (tests)
# --------------------------------------------------------------------------- #
class EscenariosEnMemoria:
    def __init__(self) -> None:
        self._filas: dict[UUID, EscenarioGuardado] = {}
        self.auditoria: list[tuple[str, str, str, UUID | None]] = []
        self.fallar_auditoria = False

    def listar(self, correo: str, es_admin: bool) -> list[EscenarioGuardado]:
        c = _norm(correo)
        filas = [g for g in self._filas.values() if _ve(g.archivado, g.autor_correo, c, es_admin)]
        return sorted(filas, key=lambda g: g.modificado, reverse=True)

    def obtener(self, id: UUID, correo: str, es_admin: bool) -> EscenarioGuardado | None:
        g = self._filas.get(id)
        return g if g is not None and _ve(g.archivado, g.autor_correo, _norm(correo), es_admin) else None

    def crear(self, e: Escenario, correo: str, version_datos: str, version_motor: str,
              origen_id: UUID | None = None, *, descripcion: str | None = None,
              vacantes_d131: dict | None = None) -> EscenarioGuardado:
        ahora = datetime.now(timezone.utc)
        g = EscenarioGuardado(
            id=uuid.uuid4(), nombre=e.nombre, descripcion=descripcion, autor_correo=_norm(correo), creado=ahora,
            modificado=ahora, archivado=False, escenario=e, version_datos=version_datos,
            version_motor=version_motor, origen_id=origen_id, vacantes_d131=_instantanea(vacantes_d131),
        )
        self._filas[g.id] = g
        return g

    def _propio(self, id: UUID, correo: str, es_admin: bool) -> EscenarioGuardado:
        c = _norm(correo)
        g = self.obtener(id, c, es_admin)
        if g is None:
            raise NoEncontrado("El escenario no existe.")
        if not es_admin and g.autor_correo != c:
            raise NoAutorizado("Solo el autor o un administrador puede modificar el escenario.")
        return g

    def actualizar(self, id: UUID, e: Escenario, correo: str, es_admin: bool, *, vacantes_d131: dict | None = None) -> EscenarioGuardado:
        g = self._propio(id, correo, es_admin)
        nuevo = g.model_copy(update={"nombre": e.nombre, "escenario": e, "modificado": datetime.now(timezone.utc),
                                     "vacantes_d131": _instantanea(vacantes_d131)})
        self._filas[id] = nuevo
        return nuevo

    def archivar(self, id: UUID, correo: str, es_admin: bool) -> None:
        g = self._propio(id, correo, es_admin)
        self._filas[id] = g.model_copy(update={"archivado": True, "modificado": datetime.now(timezone.utc)})

    def auditar(self, correo: str, huella: str, version_datos: str, escenario_id: UUID | None) -> None:
        if self.fallar_auditoria:
            raise AuditoriaFallida("No se pudo registrar la auditoría de la ejecución.")
        self.auditoria.append((_norm(correo), huella, version_datos, escenario_id))


# --------------------------------------------------------------------------- #
# Deny-all adapter (no usable database)
# --------------------------------------------------------------------------- #
class EscenariosDenegado:
    def __init__(self, motivo: str) -> None:
        self._motivo = motivo

    def _no(self):
        raise RepositorioNoDisponible(self._motivo)

    def listar(self, correo, es_admin):
        self._no()

    def obtener(self, id, correo, es_admin):
        self._no()

    def crear(self, e, correo, version_datos, version_motor, origen_id=None, *, descripcion=None, vacantes_d131=None):
        self._no()

    def actualizar(self, id, e, correo, es_admin, *, vacantes_d131=None):
        self._no()

    def archivar(self, id, correo, es_admin):
        self._no()

    def auditar(self, correo, huella, version_datos, escenario_id):
        raise AuditoriaFallida(self._motivo)


# --------------------------------------------------------------------------- #
# PostgreSQL adapter (schema boveda, see backend/sql/010)
# --------------------------------------------------------------------------- #
_COLS = ("id, nombre, descripcion, autor_correo, creado, modificado, archivado, parametros, "
         "version_datos, version_motor, origen_id")


class EscenariosPostgres:
    def __init__(self, abrir, esquema: str = "boveda") -> None:
        if not re.fullmatch(r"[a-z_][a-z0-9_]*", esquema):
            raise ValueError("Invalid schema name.")
        self._abrir = abrir
        self._engine = None
        t, e = f"{esquema}.simulador_escenario", f"{esquema}.simulador_ejecucion"
        self._sql_listar = text(f"SELECT {_COLS} FROM {t} WHERE (NOT archivado OR :admin OR autor_correo = :correo) "
                                "ORDER BY modificado DESC, id")
        self._sql_obtener = text(f"SELECT {_COLS} FROM {t} WHERE id = :id AND (NOT archivado OR :admin OR autor_correo = :correo)")
        self._sql_bloquear = text(f"SELECT {_COLS} FROM {t} WHERE id = :id FOR UPDATE")
        self._sql_crear = text(
            f"INSERT INTO {t} (nombre, descripcion, autor_correo, parametros, version_datos, version_motor, semilla, "
            "realizaciones, origen_id) VALUES (:nombre, :descripcion, :correo, CAST(:parametros AS jsonb), :vd, :vm, "
            f":semilla, :realizaciones, :origen) RETURNING {_COLS}")
        self._sql_actualizar = text(
            f"UPDATE {t} SET nombre = :nombre, parametros = CAST(:parametros AS jsonb), semilla = :semilla, "
            f"realizaciones = :realizaciones, modificado = now() WHERE id = :id RETURNING {_COLS}")
        self._sql_archivar = text(f"UPDATE {t} SET archivado = true, modificado = now() WHERE id = :id")
        self._sql_auditar = text(f"INSERT INTO {e} (correo, huella, version_datos, escenario_id) "
                                 "VALUES (:correo, :huella, :vd, :escenario)")

    @classmethod
    def from_url(cls, url: str, esquema: str = "boveda") -> "EscenariosPostgres":
        kwargs: dict = {"future": True, "pool_pre_ping": True, "pool_recycle": 1800}
        if make_url(url).get_backend_name() == "postgresql":
            kwargs["connect_args"] = {"connect_timeout": 5}
        engine = create_engine(url, **kwargs)
        repo = cls(engine.begin, esquema)
        repo._engine = engine
        return repo

    def dispose(self) -> None:
        if self._engine is not None:
            self._engine.dispose()

    @contextmanager
    def _unidad(self) -> Iterator[Connection]:
        try:
            with self._abrir() as con:
                yield con
        except SQLAlchemyError as exc:
            logger.error("Escenarios: error de base de datos (%s).", type(exc).__name__)
            raise RepositorioNoDisponible("La base de escenarios no está disponible.") from exc

    @staticmethod
    def _fila(f) -> EscenarioGuardado:
        parametros = f[7] if isinstance(f[7], dict) else json.loads(f[7])
        return EscenarioGuardado(
            id=f[0], nombre=f[1], descripcion=f[2], autor_correo=f[3], creado=f[4], modificado=f[5],
            archivado=f[6], escenario=Escenario.model_validate(parametros), version_datos=f[8],
            version_motor=f[9], origen_id=f[10], vacantes_d131=_instantanea(parametros.get("vacantes_d131")),
        )

    def listar(self, correo: str, es_admin: bool) -> list[EscenarioGuardado]:
        with self._unidad() as con:
            filas = con.execute(self._sql_listar, {"correo": _norm(correo), "admin": es_admin}).all()
        return [self._fila(f) for f in filas]

    def obtener(self, id: UUID, correo: str, es_admin: bool) -> EscenarioGuardado | None:
        with self._unidad() as con:
            f = con.execute(self._sql_obtener, {"id": id, "correo": _norm(correo), "admin": es_admin}).first()
        return self._fila(f) if f else None

    def crear(self, e: Escenario, correo: str, version_datos: str, version_motor: str,
              origen_id: UUID | None = None, *, descripcion: str | None = None,
              vacantes_d131: dict | None = None) -> EscenarioGuardado:
        with self._unidad() as con:
            f = con.execute(self._sql_crear, {
                "nombre": e.nombre, "descripcion": descripcion, "correo": _norm(correo),
                "parametros": _parametros(e, vacantes_d131), "vd": version_datos, "vm": version_motor,
                "semilla": e.semilla, "realizaciones": e.realizaciones, "origen": origen_id,
            }).one()
        return self._fila(f)

    def _bloquear(self, con: Connection, id: UUID, correo: str, es_admin: bool):
        c = _norm(correo)
        f = con.execute(self._sql_bloquear, {"id": id}).first()
        if f is None or not _ve(f[6], f[3], c, es_admin):
            raise NoEncontrado("El escenario no existe.")
        if not es_admin and f[3] != c:
            raise NoAutorizado("Solo el autor o un administrador puede modificar el escenario.")
        return f

    def actualizar(self, id: UUID, e: Escenario, correo: str, es_admin: bool, *, vacantes_d131: dict | None = None) -> EscenarioGuardado:
        with self._unidad() as con:
            self._bloquear(con, id, correo, es_admin)
            f = con.execute(self._sql_actualizar, {
                "id": id, "nombre": e.nombre, "parametros": _parametros(e, vacantes_d131),
                "semilla": e.semilla, "realizaciones": e.realizaciones,
            }).one()
        return self._fila(f)

    def archivar(self, id: UUID, correo: str, es_admin: bool) -> None:
        with self._unidad() as con:
            self._bloquear(con, id, correo, es_admin)
            con.execute(self._sql_archivar, {"id": id})

    def auditar(self, correo: str, huella: str, version_datos: str, escenario_id: UUID | None) -> None:
        try:
            with self._abrir() as con:
                con.execute(self._sql_auditar, {"correo": _norm(correo), "huella": huella, "vd": version_datos,
                                                "escenario": escenario_id})
        except Exception as exc:  # noqa: BLE001 - the caller must not deliver an unaudited run
            logger.error("No se pudo registrar la auditoría de la ejecución (%s).", type(exc).__name__)
            raise AuditoriaFallida("No se pudo registrar la auditoría de la ejecución.") from exc


# --------------------------------------------------------------------------- #
# Composition root (same shape as services/accesos)
# --------------------------------------------------------------------------- #
_override: EscenarioRepository | None = None
_default: tuple[str, EscenarioRepository] | None = None


def configure(repo: EscenarioRepository) -> None:
    global _override
    _override = repo


def reset() -> None:
    global _override, _default
    _override = None
    if _default is not None:
        dispose = getattr(_default[1], "dispose", None)
        if callable(dispose):
            dispose()
    _default = None


def _build_default(url: str) -> EscenarioRepository:
    if not url:
        logger.warning("BOVEDA_DATABASE_URL no está configurada: no se pueden guardar escenarios.")
        return EscenariosDenegado("BOVEDA_DATABASE_URL no está configurada.")
    try:
        return EscenariosPostgres.from_url(url)
    except Exception as exc:  # noqa: BLE001 - bad URL / missing driver: fail closed
        logger.error("No se pudo crear la conexión de escenarios (%s).", type(exc).__name__)
        return EscenariosDenegado("La conexión a la base de escenarios no está disponible.")


def get_repository() -> EscenarioRepository:
    global _default
    if _override is not None:
        return _override
    url = get_settings().boveda_database_url
    if _default is None or _default[0] != url:
        reset()
        _default = (url, _build_default(url))
    return _default[1]
