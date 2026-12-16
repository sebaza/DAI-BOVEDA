"""Mart ``neural_mart.quantum_tasas`` (migration 042): rows, INSERT-only write, no person keys, stable hash."""
import contextlib
import json
from pathlib import Path

import pytest

from pipelines.marts import quantum_tasas as MQ
from pipelines.migrate import validate_sql

SQL = Path(__file__).resolve().parents[2] / "sql" / "core" / "042_quantum_tasas.sql"


def documento(version="q202612021200", programas=None):
    programas = programas if programas is not None else [
        {"cod_programa": "8616", "nombre": "ICI · Antofagasta", "facultad": "Ingeniería", "tasas": {"j_max": 2}},
        {"cod_programa": "8101", "nombre": "Derecho", "facultad": "Derecho", "tasas": {"j_max": 1}}]
    return {"meta": {"version_datos": version, "corte": "202610", "huella": MQ.huella(programas), "supuestos": ["Un supuesto."]},
            "programas": programas, "backtest": {"origenes": [{"origen": "202010", "programas": {}}]}}


class FakeConn:
    def __init__(self, existentes=()):
        self.sql, self.rows, self.params, self.existentes = [], [], [], set(existentes)
        self.en_transaccion = 0

    @contextlib.contextmanager
    def transaction(self):
        self.en_transaccion += 1
        yield

    def cursor(self):
        conn = self

        class Cur:
            ultimo = None

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, sql, params=None):
                conn.sql.append(sql)
                conn.params.append(params)
                self.ultimo = params

            def fetchone(self):
                return (1,) if self.ultimo and self.ultimo[0] in conn.existentes else None

            def executemany(self, sql, rows):
                conn.sql.append(sql)
                conn.rows.extend(rows)

        return Cur()


def test_migration_042_passes_the_guard_and_holds_no_person_column():
    texto = SQL.read_text(encoding="utf-8")
    validate_sql(texto, "042_quantum_tasas.sql")
    assert "neural_mart.quantum_tasas" in texto and "IF NOT EXISTS" in texto and "PRIMARY KEY (version_datos, cod_programa)" in texto
    low = texto.lower()
    assert "persona_key" not in low and "episodio_id" not in low and "delete" not in low and "drop" not in low


def test_rows_include_meta_and_backtest_keys():
    filas = MQ.filas(documento())
    assert [f[1] for f in filas] == ["meta", "backtest", "8101", "8616"]
    assert {f[0] for f in filas} == {"q202612021200"}
    assert json.loads(filas[0][3])["corte"] == "202610"
    assert json.loads(filas[1][3])["origenes"][0]["origen"] == "202010"
    assert filas[2][2] == "Derecho" and json.loads(filas[3][3])["cod_programa"] == "8616"


def test_write_inserts_everything_in_one_transaction():
    c = FakeConn()
    assert MQ.escribir(c, documento()) == {"quantum_tasas": 4}
    assert c.en_transaccion == 1 and len(c.rows) == 4
    assert c.sql[-1].lstrip().startswith("INSERT INTO neural_mart.quantum_tasas")


def test_write_never_deletes_previous_versions():
    c = FakeConn(existentes=["q202612011200"])
    MQ.escribir(c, documento("q202612021200"))
    assert not any(w in s.upper() for s in c.sql for w in ("DELETE", "UPDATE", "TRUNCATE", "DROP"))
    assert {r[0] for r in c.rows} == {"q202612021200"}


def test_write_refuses_existing_version():
    c = FakeConn(existentes=["q202612021200"])
    with pytest.raises(ValueError, match="q202612021200"):
        MQ.escribir(c, documento("q202612021200"))
    assert c.rows == []


def test_write_rejects_schema_outside_allowlist():
    c = FakeConn()
    with pytest.raises(ValueError):
        MQ.escribir(c, documento(), mart_schema="public")
    assert c.sql == [] and c.en_transaccion == 0


def test_document_has_no_person_level_keys():
    assert MQ.claves_de_persona(documento()) == []
    sucio = documento(programas=[{"cod_programa": "1", "facultad": "F", "nombre": "N", "serie": [{"persona_key": "x"}],
                                  "extra": {"anidado": [{"episodio_id": 3}]}, "rut": 1}])
    assert sorted(MQ.claves_de_persona(sucio)) == ["episodio_id", "persona_key", "rut"]
    with pytest.raises(ValueError, match="persona_key"):
        MQ.escribir(FakeConn(), sucio)


def test_hash_is_stable_for_same_content():
    a = [{"cod_programa": "1", "x": 1.5, "y": [1, 2]}, {"cod_programa": "2", "z": {"b": 1, "a": 2}}]
    b = [{"y": [1, 2], "cod_programa": "1", "x": 1.5}, {"z": {"a": 2, "b": 1}, "cod_programa": "2"}]
    assert MQ.huella(a) == MQ.huella(b) and len(MQ.huella(a)) == 64
    assert MQ.huella(a) != MQ.huella(a[:1])


def test_numpy_values_serialize():
    import numpy as np

    d = documento(programas=[{"cod_programa": "1", "facultad": "F", "n": np.int64(3), "p": np.float64(0.5), "a": np.array([1, 2])}])
    assert json.loads(MQ.filas(d)[2][3]) == {"cod_programa": "1", "facultad": "F", "n": 3, "p": 0.5, "a": [1, 2]}


def test_existe_reports_a_written_version():
    c = FakeConn(existentes=["q202612021200"])
    assert MQ.existe(c, documento("q202612021200")) is True
    assert MQ.existe(c, documento("q202612031200")) is False


def test_version_datos_is_q_plus_utc_minute():
    from datetime import datetime, timezone

    from evaluation.quantum_documento import version_datos

    assert version_datos(datetime(2026, 12, 2, 9, 5, tzinfo=timezone.utc)) == "q202612020905"


def test_official_enrollment_only_for_programs_with_their_own_figure():
    from evaluation.quantum_documento import oficial_de, oficial_ucn

    sies = {"indicadores": {"matricula_pregrado": {
        "Toda la UCN": {"2016": {"denominador": 10407, "nivel": "ucn"}},
        "8453": {"2015": {"denominador": 17, "nivel": "programa"}, "2017": {"denominador": 23, "nivel": "programa"},
                 "2016": {"denominador": 19, "nivel": "programa"}},
        "Ingeniería": {"2016": {"denominador": 500, "nivel": "facultad"}}}}}
    assert oficial_de(sies, "8453") == [{"anio": 2016, "matricula_oficial": 19}, {"anio": 2017, "matricula_oficial": 23}]
    assert oficial_de(sies, "Ingeniería") == [] and oficial_de(sies, "9999") == [] and oficial_de(None, "8453") == []
    assert oficial_ucn(sies) == {2016: 10407}


# ---------------------------------------------------------------------------------------------- document assembly
def _entradas():
    import pandas as pd

    from pipelines.marts.rules import base_ordinal

    corte = base_ordinal("202610")
    filas, traslados = [], []
    for anio in range(2015, 2026):
        for i in range(6):
            adm = f"{anio}10"
            hasta = corte - base_ordinal(adm) + 1
            causa, tiempo = (2, min(3, hasta)) if i % 3 == 0 else (1, 10) if i % 3 == 1 and hasta >= 10 else (0, hasta)
            filas.append({"persona_key": f"p{anio}{i}", "episodio_id": anio * 10 + i, "episodio_especialidad_id": None, "cod_programa": "100",
                          "programa": "ICI", "sede": 1, "cohorte_anio": anio, "periodo_admision": adm, "tiempo": tiempo, "causa": causa,
                          "seguimiento_max": hasta, "duracion_nominal_sem": 10, "tiempo_titulacion": None, "ultimo_e": False,
                          "ultimo_causal": None, "cambio_programa": False, "reingreso": False, "matriculado_siguiente": True,
                          "matriculado_actual": causa == 0 and i != 2, "facultad": "Ingeniería"})
    t3 = pd.DataFrame(filas)
    t3.loc[t3["episodio_id"] == 20180, "cambio_programa"] = True
    traslados = pd.DataFrame([{"origen_episodio_id": 20180, "destino_episodio_id": 99, "cod_programa_origen": "100", "cod_programa_destino": "200",
                               "primer_periodo_destino": "201810", "cuenta_abandono": True}])
    titulos = pd.DataFrame({"persona_key": ["p20161"], "codigo_carrera": ["100"], "episodio_id": [20161.0], "fecha_titulacion": ["2021-03-01"]})
    matricula = pd.DataFrame({"anio": [2020], "sem": ["10"], "cod_programa": ["100"], "persona_key": ["p20190"]})
    dic = pd.DataFrame({"nombre_programa": ["ICI"], "facultad_nombre": ["Ingeniería"], "sede": ["2"]}, index=["100"])
    return {"t3": t3, "traslados": traslados, "titulos": titulos, "matricula": matricula, "programas": dic}


def test_document_assembly_has_the_briefed_shape():
    from evaluation import quantum_tasas as QT
    from evaluation.quantum_documento import construir_con

    doc = construir_con(_entradas(), None)
    assert {"version_datos", "corte", "ventana", "causa_hasta", "m", "min_riesgo", "huella", "definiciones", "supuestos"} <= set(doc["meta"])
    assert doc["meta"]["huella"] == MQ.huella(doc["programas"]) and MQ.claves_de_persona(doc) == []
    (p,) = doc["programas"]
    assert p["nombre"] == "ICI · Coquimbo" and p["facultad"] == "Ingeniería" and p["oficial"] == []
    assert {"cod_programa", "nombre", "facultad", "sede", "duracion_nominal_sem", "tasas", "stock_inicial", "interrupcion_pct", "ingresos_base",
            "destinos", "titulacion", "serie", "oficial"} <= set(p)
    assert [o["origen"] for o in doc["backtest"]["origenes"]] == list(QT.ORIGENES)
    for o in doc["backtest"]["origenes"]:
        assert {"origen", "ventana_corta", "programas", "ingresos_reales", "observado"} <= set(o)
        assert {"tasas", "stock_inicial", "destinos", "titulacion", "facultad", "duracion_nominal_sem"} <= set(o["programas"]["100"])
    json.loads(MQ.a_json(doc))


def test_observed_exits_are_the_sum_of_the_exit_classes():
    from evaluation.quantum_documento import construir_con
    from evaluation import quantum_tasas as QT

    e = _entradas()
    doc = construir_con(e, None)
    brutos = QT.entradas_backtest(e["t3"], e["traslados"], e["titulos"], e["matricula"], "202010")["observado"]["100"]
    vistos = {r["anio"]: r for r in doc["backtest"]["origenes"][0]["observado"]["100"]}
    assert vistos and all(vistos[r["anio"]]["salidas"] == r["cambio_programa"] + r["eliminacion"] + r["dejo_ucn"] for r in brutos)
    assert any(r["salidas"] > 0 for r in vistos.values())


def test_a_person_key_in_the_assembled_document_is_refused(monkeypatch):
    from evaluation import quantum_documento as D

    monkeypatch.setattr(D, "DEFINICIONES", [{"persona_key": "x"}])
    with pytest.raises(ValueError, match="persona_key"):
        D.construir_con(_entradas(), None)


def test_transfer_after_the_cut_is_not_a_program_change():
    import pandas as pd

    from evaluation.quantum_documento import acotar_cambio_programa

    t3 = pd.DataFrame({"episodio_id": [1, 2, 3, 4], "episodio_especialidad_id": [None, None, 30.0, 40.0], "cambio_programa": [True] * 4})
    traslados = pd.DataFrame({"origen_episodio_id": [1, 2, 30, 40], "cuenta_abandono": [True, True, True, True],
                              "primer_periodo_destino": ["202510", "202620", "202610", "202620"]})
    # 2 and 40 transferred after CORTE (202620): their flag must go; 1 and 3 (via its specialty episode 30) stay
    assert acotar_cambio_programa(t3, traslados)["cambio_programa"].tolist() == [True, False, True, False]
    assert acotar_cambio_programa(t3, traslados.iloc[0:0])["cambio_programa"].tolist() == [False] * 4


def test_derived_t3_query_carries_the_person_key_and_the_cut_bound():
    from evaluation import quantum_documento as D
    from evaluation import vista_historica as VH

    assert "SELECT s.persona_key, s.episodio_id, s.episodio_especialidad_id, s.salida_tipo," in D.Q_T3 and "s.periodo_admision <= %s" in D.Q_T3 and D.Q_T3.count("%s") == VH.Q_T3.count("%s") + 1


def test_derived_t3_query_guard_checks_the_full_select_prefix():
    from evaluation import quantum_documento as D
    from evaluation import vista_historica as VH

    prefijo = "SELECT s.persona_key, s.episodio_id, s.episodio_especialidad_id, s.salida_tipo,"
    assert prefijo in D.Q_T3 and D.Q_T3 != VH.Q_T3
    # a base whose text lacks the leading SELECT (the replace is a no-op) is refused even though it mentions the column elsewhere
    sin_select = VH.Q_T3.replace("SELECT s.episodio_id,", "SELECT s.cod_programa,", 1)
    assert "s.episodio_especialidad_id" in sin_select
    with pytest.raises(RuntimeError):
        D.derivar_q_t3(sin_select)
    with pytest.raises(RuntimeError):
        D.derivar_q_t3(VH.Q_T3 + "\n-- trailing")


# --------------------------------------------------------------------------- D139: the yearly history row
HISTORIA = {"version": 1, "anio_desde": 2015, "min_n": 30, "ventana": ["202120", "202610"],
            "programas": {"8616": {"facultad": "Ingeniería", "cohortes": [{"anio": 2021, "n": 40, "retencion": 0.8, "egreso_oportuno": None}],
                                   "salida": [{"anio": 2021, "n_riesgo": 100, "tasa": 0.05}], "agrupada": {"n": 200, "retencion": 0.82}}},
            "facultades": {}}


def test_rows_put_the_history_after_the_backtest_when_the_document_has_it():
    doc = documento()
    doc["historia"] = HISTORIA
    filas = MQ.filas(doc)
    assert [f[1] for f in filas] == ["meta", "backtest", "historia", "8101", "8616"]
    assert filas[2][2] == MQ.UCN and json.loads(filas[2][3]) == HISTORIA


def test_write_inserts_the_history_row_with_the_version_and_refuses_person_keys_in_it():
    doc = documento()
    doc["historia"] = HISTORIA
    c = FakeConn()
    assert MQ.escribir(c, doc) == {"quantum_tasas": 5}
    sucio = documento()
    sucio["historia"] = {**HISTORIA, "persona_key": "x"}
    with pytest.raises(ValueError, match="persona_key"):
        MQ.escribir(FakeConn(), sucio)


def test_replacing_the_history_of_an_existing_version_touches_only_that_row():
    c = FakeConn(existentes=["q202612021200"])
    assert MQ.reemplazar_historia(c, "q202612021200", HISTORIA) == {"quantum_tasas_historia": 1}
    assert c.en_transaccion == 1 and len(c.rows) == 1
    version, clave, facultad, contenido = c.rows[0]
    assert (version, clave, facultad) == ("q202612021200", "historia", MQ.UCN) and json.loads(contenido) == HISTORIA
    sql = c.sql[-1].upper()
    assert "INSERT INTO NEURAL_MART.QUANTUM_TASAS" in sql and "ON CONFLICT (VERSION_DATOS, COD_PROGRAMA) DO UPDATE" in sql
    assert not any(w in " ".join(c.sql).upper() for w in ("DELETE", "TRUNCATE", "DROP"))


def test_replacing_the_history_needs_an_existing_version_clean_of_person_keys():
    c = FakeConn()
    with pytest.raises(ValueError, match="q202612021200"):
        MQ.reemplazar_historia(c, "q202612021200", HISTORIA)
    assert c.rows == []
    with pytest.raises(ValueError, match="rut"):
        MQ.reemplazar_historia(FakeConn(existentes=["q202612021200"]), "q202612021200", {**HISTORIA, "rut": 1})
    with pytest.raises(ValueError):
        MQ.reemplazar_historia(FakeConn(existentes=["q202612021200"]), "q202612021200", HISTORIA, mart_schema="public")


def test_document_carries_the_yearly_history_of_the_same_exposure_rows():
    from evaluation.quantum_documento import construir_con

    doc = construir_con(_entradas(), None)
    h = doc["historia"]
    assert MQ.claves_de_persona(doc) == [] and h["ventana"] == ["202120", "202610"] and h["min_n"] == 30
    assert set(h["programas"]) == {"100"} and set(h["facultades"]) == {"Ingeniería"}
    assert [f["anio"] for f in h["programas"]["100"]["cohortes"]][0] == 2015 and all(f["n"] == 6 for f in h["programas"]["100"]["cohortes"])
    assert all(f["retencion"] is None for f in h["programas"]["100"]["cohortes"])      # six people a cohort: below the minimum
    assert [f[1] for f in MQ.filas(doc)][:3] == ["meta", "backtest", "historia"]
    assert doc["meta"]["huella"] == MQ.huella(doc["programas"])                         # the rates' fingerprint does not move


def test_history_only_command_replaces_the_row_of_an_existing_version_and_nothing_else():
    from evaluation import quantum_documento as D

    c = FakeConn(existentes=["q202612031430"])
    assert D.reemplazar_historia(c, "q202612031430", _entradas()) == {"quantum_tasas_historia": 1}
    assert [r[1] for r in c.rows] == ["historia"] and c.rows[0][0] == "q202612031430"
    with pytest.raises(ValueError, match="q209901010000"):
        D.reemplazar_historia(FakeConn(), "q209901010000", _entradas())


def test_history_flag_is_part_of_the_command_line():
    from evaluation import quantum_documento as D

    args = D.leer_argumentos(["--solo-historia", "q202612031430"])
    assert args.solo_historia == "q202612031430" and D.leer_argumentos([]).solo_historia is None


# --------------------------------------------------------------------------- D149: the official UCN total in the meta row
def _oficial_falso():
    from evaluation import vista_historica as VH

    return {"indicadores": {"matricula_pregrado": {VH.UCN: {"2014": {"denominador": 9000}, "2025": {"denominador": 12000}, "2026": {"denominador": 12139},
                                                           "2027": {"denominador": 13000}}}}}


def test_the_document_carries_the_official_ucn_total_bounded_to_the_years_of_the_document():
    from evaluation.quantum_documento import construir_con

    doc = construir_con(_entradas(), _oficial_falso())
    assert doc["meta"]["oficial_ucn"] == [{"anio": 2025, "matricula_oficial": 12000}, {"anio": 2026, "matricula_oficial": 12139}]
    assert "oficial_ucn" not in construir_con(_entradas(), None)["meta"]
    assert doc["meta"]["huella"] == MQ.huella(doc["programas"])


def test_official_only_command_updates_the_meta_row_of_an_existing_version_and_nothing_else():
    from evaluation import quantum_documento as D

    c = FakeConn(existentes=["q202612031430"])
    assert D.reemplazar_oficial(c, "q202612031430", _oficial_falso()) == {"quantum_tasas_oficial_ucn": 2}
    assert c.en_transaccion == 1 and c.rows == []
    sql = c.sql[-1].upper()
    assert "UPDATE NEURAL_MART.QUANTUM_TASAS" in sql and "CONTENIDO || " in sql and "COD_PROGRAMA = %S" in sql
    version, clave, parche = c.params[-1][1], c.params[-1][2], json.loads(c.params[-1][0])
    assert (version, clave) == ("q202612031430", "meta") and list(parche) == ["oficial_ucn"] and len(parche["oficial_ucn"]) == 2
    assert not any(w in " ".join(c.sql).upper() for w in ("DELETE", "TRUNCATE", "DROP", "INSERT"))


def test_official_only_command_refuses_unknown_versions_missing_official_file_and_other_schemas():
    from evaluation import quantum_documento as D

    with pytest.raises(ValueError, match="q209901010000"):
        D.reemplazar_oficial(FakeConn(), "q209901010000", _oficial_falso())
    with pytest.raises(ValueError, match="oficial_sies"):
        D.reemplazar_oficial(FakeConn(existentes=["q1"]), "q1", None)
    with pytest.raises(ValueError, match="oficial_sies"):
        D.reemplazar_oficial(FakeConn(existentes=["q1"]), "q1", {"indicadores": {}})
    with pytest.raises(ValueError):
        MQ.reemplazar_oficial_ucn(FakeConn(existentes=["q1"]), "q1", [{"anio": 2025, "matricula_oficial": 1}], mart_schema="public")
    with pytest.raises(ValueError, match="rut"):
        MQ.reemplazar_oficial_ucn(FakeConn(existentes=["q1"]), "q1", [{"anio": 2025, "matricula_oficial": 1, "rut": 1}])


def test_official_only_flag_is_part_of_the_command_line():
    from evaluation import quantum_documento as D

    assert D.leer_argumentos(["--solo-oficial", "q202612031430"]).solo_oficial == "q202612031430" and D.leer_argumentos([]).solo_oficial is None
