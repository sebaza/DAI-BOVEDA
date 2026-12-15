"""Fingerprints of a Quantum run (DB-free: shared by the service and by the browser core, which runs in Pyodide without SQLAlchemy)."""
from __future__ import annotations

import hashlib
import json

from typing import Any

from pydantic import BaseModel, model_serializer

from app.services.simulador.quantum.motor import VERSION_MOTOR
from app.services.simulador.quantum.palancas import Escenario
from app.services.simulador.quantum.schemas import SolicitudBarrido


class AnioD131(BaseModel):
    """Expected people of a D131 step at the end of a calendar year (signed, as the mart gives them): still enrolled, graduated and gone."""

    anio: int
    siguen: float
    egresados: float
    salidas: float


class TramoD131(BaseModel):
    """One D131 vacancy step a saved scenario used: the change of vacancies and the expected vacancies left unfilled for that program, plus (D138)
    the curve of the people of the step (``n`` effective people and their yearly outcomes) when the step had one. A scenario saved before D138 has
    neither and keeps its two keys when dumped."""

    delta: float
    vacantes_sin_llenar: float
    n: float | None = None
    anios: list[AnioD131] | None = None
    # The curve is the cumulative one of the 5-vacancy slices up to ``delta`` (``mezcla.acumulado``), so a replay never adds the slices again.
    acumulado: bool | None = None

    @model_serializer(mode="wrap")
    def _sin_curva_vacia(self, siguiente: Any) -> dict:
        doc = siguiente(self)
        return {k: v for k, v in doc.items() if v is not None or k not in ("n", "anios", "acumulado")}


# D131 steps used by a scenario, by program code (only the steps its ``vacantes`` levers use; ``{}`` when it has none).
InstantaneaD131 = dict[str, list[TramoD131]]


def huella(esc: Escenario, version_datos: str, d131: str = "", version_finanzas: str | None = None, version_costos: str | None = None) -> str:
    """sha256 of the canonical JSON of scenario + data version + engine version + content hash of the D131 steps used (``d131``) + the finance
    version used (``version_finanzas``) and the cost version used (``version_costos``); each is left out of the document when there is none, so runs
    without that data keep their fingerprint."""
    escenario = esc.model_dump(mode="json")
    escenario.pop("origen_texto", None)  # D144: how the scenario was written is not part of what it computes
    doc = {"escenario": escenario, "version_datos": version_datos, "version_motor": VERSION_MOTOR, "d131": d131}
    if version_finanzas:
        doc["version_finanzas"] = version_finanzas
    if version_costos:
        doc["version_costos"] = version_costos
    canon = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def huella_d131(instantanea: dict | None) -> str:
    """sha256 of the canonical JSON of the D131 steps a run used (``{}`` when it used none)."""
    canon = json.dumps({str(c): [TramoD131.model_validate(t).model_dump() for t in tramos] for c, tramos in (instantanea or {}).items()},
                       sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def huella_barrido(solicitud: SolicitudBarrido, version_datos: str, version_finanzas: str | None = None, version_costos: str | None = None) -> str:
    """sha256 of the canonical JSON of a sweep request + data version + engine version (+ finance and cost versions, each left out when there is
    none): what the audit of a sweep records. The scope sent in the lever template does not count (the sweep ignores it)."""
    doc = {"barrido": solicitud.model_dump(mode="json", exclude={"palanca": {"alcance"}}), "version_datos": version_datos,
           "version_motor": VERSION_MOTOR}
    if version_finanzas:
        doc["version_finanzas"] = version_finanzas
    if version_costos:
        doc["version_costos"] = version_costos
    canon = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()
