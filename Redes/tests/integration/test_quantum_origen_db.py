"""The as-known-at-origin backtest leaves the projection of DAI Quantum as it was: real data, read-only session, nothing is written.
Skipped without DEV_* or without the reference version."""
import json
import os
import sys
from pathlib import Path

import numpy as np
import pytest

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not all(os.environ.get(k) for k in ("DEV_HOST", "DEV_PORT", "DEV_DB", "DEV_USER", "DEV_PASSWORD")),
                       reason="DEV_* environment variables not set"),
]
REFERENCIA, MATRICULA_2036 = "q202612171722", 12909.6            # docs/pages-paridad.md: UCN base at 10 years, engine 1.10.0


@pytest.fixture(scope="module")
def documentos():
    from evaluation import quantum_documento as QD
    from evaluation import quantum_matricula as QM
    from pipelines.common.db import dev_connection
    from pipelines.marts import quantum_tasas as MQ

    with dev_connection() as conn:
        conn.read_only = True
        if conn.execute("SELECT count(*) FROM neural_mart.quantum_tasas WHERE version_datos = %s", (REFERENCIA,)).fetchone()[0] == 0:
            pytest.skip(f"{REFERENCIA} is not in this database")
        referencia, entradas = QM.leer_version(conn, REFERENCIA), QD.cargar_entradas(conn)
    nuevo = QD.construir_con(entradas, None)
    viejo = QD.construir_con({k: v for k, v in entradas.items() if k != "hechos"}, None)
    return referencia, viejo, nuevo, MQ


def _matricula_2036(doc):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "backend"))
    from app.services.simulador.quantum import datos as DA
    from app.services.simulador.quantum import motor as MO

    filas = [{"cod_programa": "meta", "contenido": doc["meta"]}, {"cod_programa": "backtest", "contenido": doc["backtest"]}]
    pq = DA._paquete(filas + [{"cod_programa": p["cod_programa"], "contenido": p} for p in doc["programas"]], "prueba")
    p, j = pq.motor.stock.shape
    ingresos = np.tile(pq.ingresos_base, (11, 1))
    ingresos[0] = 0
    return MO.proyectar(pq.motor, MO.Ajustes(ingresos=ingresos, mult=np.ones((21, p, j, 5))), 21, 0, 1).matricula_activa[0, 10].sum()


def test_the_base_projection_is_identical(documentos):
    referencia, viejo, nuevo, MQ = documentos
    assert nuevo["programas"] == viejo["programas"] and nuevo["meta"]["huella"] == viejo["meta"]["huella"]
    assert round(_matricula_2036(referencia), 1) == MATRICULA_2036
    # the official figures come from another file, so they are left out of the comparison with the stored version
    motor = lambda doc: [{k: v for k, v in p.items() if k != "oficial"} for p in json.loads(MQ.a_json(doc["programas"]))]      # noqa: E731
    if motor(nuevo) != motor(referencia):
        pytest.skip("the database moved after the reference version: only the comparison of both rules applies")
    assert round(_matricula_2036(nuevo), 1) == MATRICULA_2036


def test_the_document_still_holds_no_person(documentos):
    _, _, nuevo, MQ = documentos
    assert MQ.claves_de_persona(nuevo) == [] and all(o["conocido_en_origen"] for o in nuevo["backtest"]["origenes"])
