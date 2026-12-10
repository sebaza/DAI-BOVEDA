"""Fingerprints of a Quantum run (DB-free: shared by the service and by the browser core, which runs in Pyodide without SQLAlchemy)."""
from __future__ import annotations

import hashlib
import json

from pydantic import BaseModel

from app.services.simulador.quantum.motor import VERSION_MOTOR
from app.services.simulador.quantum.palancas import Escenario


class TramoD131(BaseModel):
    """One D131 vacancy step a saved scenario used: the change of vacancies and the expected vacancies left unfilled for that program."""

    delta: float
    vacantes_sin_llenar: float


# D131 steps used by a scenario, by program code (only the steps its ``vacantes`` levers use; ``{}`` when it has none).
InstantaneaD131 = dict[str, list[TramoD131]]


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
