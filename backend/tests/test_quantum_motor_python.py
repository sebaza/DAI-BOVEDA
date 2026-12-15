"""Smoke test of the Python the browser worker runs (frontend/src/workers/quantumMotorPython.ts), executed here with CPython on the same core:
the text assistant requests (D144 on GitHub Pages) must give what the local API gives. The code is read from the TypeScript file itself, so a
change there is what is tested."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from app.services.simulador.quantum import nucleo, serializacion, sugerencias
from tests.test_quantum_sugerencias import UCN, cruda, hacer_insumos, solicitud, sug

BACKEND = Path(__file__).resolve().parents[1]
FUENTE = BACKEND.parent / "frontend" / "src" / "workers" / "quantumMotorPython.ts"
HISTORIA = {"anios": [{"anio": 2023, "arancel_var_pct": 4.0, "cobertura_pct": 40.0, "cobertura_var_pp": 1.5}]}

GUION = """
import json, sys
peticion = json.loads(sys.stdin.read())
ambito = {}
exec(peticion["codigo"], ambito)
salida = [json.loads(ambito["iniciar"](peticion["ruta"]))]
for tipo, carga in peticion["peticiones"]:
    salida.append(json.loads(ambito["despachar"](tipo, json.dumps(carga))))
print(json.dumps(salida, ensure_ascii=False))
"""


def _codigo_python() -> str:
    texto = FUENTE.read_text(encoding="utf-8")
    m = re.search(r"String\.raw`(.*?)`;\s*$", texto, re.S)
    assert m, "no se encontró PYTHON_MOTOR"
    return m.group(1)


def _correr(tmp_path, peticiones):
    ruta = tmp_path / "paquete.json"
    ruta.write_text(json.dumps(serializacion.insumos_a_json(hacer_insumos()), allow_nan=False), encoding="utf-8")
    r = subprocess.run([sys.executable, "-c", GUION], cwd=BACKEND, capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                       input=json.dumps({"codigo": _codigo_python(), "ruta": str(ruta), "peticiones": peticiones}))
    assert r.returncode == 0, r.stderr[-2000:]
    inicio, *resto = json.loads(r.stdout)
    assert inicio["ok"] is True
    return inicio["datos"], resto


@pytest.fixture(autouse=True)
def _caches():
    nucleo.limpiar_caches()
    yield
    nucleo.limpiar_caches()


def _carga(sol, **extra):
    return {"solicitud": sol.model_dump(mode="json"), "historia_finanzas": HISTORIA, **extra}


def test_assistant_message_is_the_local_one_with_sorted_keys_and_the_version(tmp_path):
    sol = solicitud("Una crisis, ñandú", vista={"tipo": "sede", "valores": ["Coquimbo"]}, horizonte=3, previos=["antes"])
    _, (r,) = _correr(tmp_path, [["asistente_mensaje", _carga(sol)]])
    assert r["ok"] is True and r["datos"]["version_datos"] == "v1"
    local = sugerencias.mensaje_usuario(hacer_insumos(), sol, HISTORIA)
    assert sugerencias._json(r["datos"]["mensaje"]) == sugerencias._json(local)
    assert json.dumps(r["datos"]["mensaje"], separators=(",", ":"), ensure_ascii=False) == sugerencias._json(local)  # the order the server will rebuild the text in
    assert set(r["datos"]["mensaje"]) == {"vista", "textos_anteriores", "texto_del_directivo"}


def test_assistant_proposal_is_the_local_one_with_the_model_name_cut_at_80(tmp_path):
    sol = solicitud("Sube el arancel")
    respuesta = cruda(sug("arancel", 5.0, "porcentaje", frase="sube el arancel"), sug("planta_academica", 5.0, "porcentaje"), nombre="Más arancel")
    _, (r,) = _correr(tmp_path, [["asistente_propuesta", _carga(sol, respuesta=respuesta, modelo="claude-" + "x" * 100)]])
    esperado = sugerencias.resolver_propuesta(hacer_insumos(), sol, respuesta, HISTORIA).model_copy(update={"modelo": ("claude-" + "x" * 100)[:80]}).model_dump(mode="json")
    assert r["ok"] is True and r["datos"] == esperado and len(r["datos"]["modelo"]) == 80
    assert [s["tipo"] for s in r["datos"]["sugerencias"]] == ["arancel"]  # the cost lever is not offered in the browser
    assert r["datos"]["sin_variable"][0]["motivo"].startswith("La variable «planta_academica» no está disponible")


def test_assistant_proposal_tolerates_a_garbage_answer_and_a_missing_model(tmp_path):
    _, (r,) = _correr(tmp_path, [["asistente_propuesta", _carga(solicitud(), respuesta="no es un objeto")]])
    assert r["ok"] is True and r["datos"]["sugerencias"] == [] and r["datos"]["modelo"] is None


@pytest.mark.parametrize("sol,campo,fragmento", [
    ({"texto": "   ", "alcance_vista": UCN, "horizonte_anios": 5}, "texto", "entre 1 y 1000"),
    ({"texto": "x" * 1001, "alcance_vista": UCN, "horizonte_anios": 5}, "texto", "entre 1 y 1000"),
    ({"texto": "hola", "alcance_vista": UCN, "horizonte_anios": 5, "textos_previos": ["a"] * 10}, "textos_previos", "textos anteriores"),
    ({"texto": "hola", "alcance_vista": UCN, "horizonte_anios": 7}, "horizonte_anios", "horizonte"),
    ({"texto": "hola", "alcance_vista": {"tipo": "ucn", "valores": []}, "horizonte_anios": 5, "propuesta": {"nombre": 3}}, "propuesta", "propuesta"),
])
@pytest.mark.parametrize("tipo", ["asistente_mensaje", "asistente_propuesta"])
def test_an_invalid_request_says_what_is_wrong_and_not_that_the_scenario_is_invalid(tmp_path, tipo, sol, campo, fragmento):
    _, (r,) = _correr(tmp_path, [[tipo, {"solicitud": sol, "historia_finanzas": None, "respuesta": {}, "modelo": "m"}]])
    assert r["ok"] is False and r["error"]["codigo"] == "palanca" and r["error"]["campo"] == campo
    assert fragmento in r["error"]["mensaje"] and "escenario no es válido" not in r["error"]["mensaje"]


def test_a_missing_request_or_an_unknown_view_scope_is_reported_without_a_crash(tmp_path):
    _, (a, b) = _correr(tmp_path, [["asistente_mensaje", {}],
                                   ["asistente_mensaje", _carga(solicitud(vista={"tipo": "sede", "valores": ["Nunca"]}))]])
    assert a["ok"] is False and a["error"]["codigo"] == "palanca" and a["error"]["campo"] == "solicitud"
    assert b["ok"] is False and b["error"]["codigo"] == "palanca" and b["error"]["campo"] == "alcance_vista"
