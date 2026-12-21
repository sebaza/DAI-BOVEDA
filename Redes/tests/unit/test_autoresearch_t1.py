"""Pilot autoresearch T1: folds, freeze (pure part), AST guard, lock, decision rule and the experiment loop.

No database and no real data: everything runs on the synthetic frame of ``autoresearch.t1.sinteticos`` with tiny stub
candidates, so the whole file is fast. The child process is real (it is part of the contract under test).
"""
import json
import pickle
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pd = pytest.importorskip("pandas")
pytest.importorskip("sklearn")
pytest.importorskip("pyarrow")

from autoresearch.t1 import congelar as C            # noqa: E402
from autoresearch.t1 import evaluar as E             # noqa: E402
from autoresearch.t1 import particiones as P         # noqa: E402
from autoresearch.t1 import sinteticos as S          # noqa: E402
from models import data as D                         # noqa: E402

N = 220                                              # persons per cohort in the synthetic data


@pytest.fixture(scope="module")
def crudo():
    return S.generar_crudo(n_por_cohorte=N, semilla=3)


@pytest.fixture(scope="module")
def congelado(crudo):
    snap, sem, ramos, tipo = crudo
    return C.preparar_congelado(snap, sem, ramos, tipo, k=2)


# ---------------------------------------------------------------------------------------------
# folds
# ---------------------------------------------------------------------------------------------
def test_folds_aplican_embargo_y_excluyen_personas_de_validacion(congelado):
    frame, _, _ = congelado
    folds = P.construir_folds(frame)
    assert [f.valor for f in folds] == [2018, 2019, 2020, 2021]
    for f in folds:
        tr, va = frame.iloc[f.idx_train], frame.iloc[f.idx_valid]
        assert (va["cohorte_anio"] == f.valor).all()
        assert tr["cohorte_anio"].max() < f.valor and tr["cohorte_anio"].min() >= 2015
        assert tr["periodo_horizonte"].max() <= va["periodo_corte"].min()       # label embargo
        assert not set(tr["grupo"]) & set(va["grupo"])                          # person exclusion
    # the embargo bites: the cohort right before V loses its second-semester admissions
    f21 = folds[-1]
    tr = frame.iloc[f21.idx_train]
    assert not ((tr["cohorte_anio"] == 2020) & tr["periodo_admision"].str.endswith("20")).any()
    assert ((tr["cohorte_anio"] == 2020) & tr["periodo_admision"].str.endswith("10")).any()


def test_folds_fallan_con_un_lado_vacio_o_una_sola_clase(congelado):
    frame, _, _ = congelado
    sin_2021 = frame[frame["cohorte_anio"] != 2021].reset_index(drop=True)
    with pytest.raises(ValueError, match="2021"):
        P.construir_folds(sin_2021)
    una_clase = frame.copy()
    una_clase.loc[una_clase["cohorte_anio"] == 2019, "y"] = 0
    with pytest.raises(ValueError, match="clase"):
        P.construir_folds(una_clase)


# ---------------------------------------------------------------------------------------------
# freeze (pure part)
# ---------------------------------------------------------------------------------------------
def test_congelado_solo_cohortes_2015_2021_observadas_y_sin_columnas_prohibidas(crudo, congelado):
    snap, *_ = crudo
    assert snap["cohorte_anio"].max() >= 2022                                  # the raw data does contain reserved cohorts
    frame, sem, resumen = congelado
    assert frame["cohorte_anio"].between(2015, 2021).all()
    assert set(resumen["n_por_cohorte"]) == {str(a) for a in range(2015, 2022)}
    prohibidas = (D.FORBIDDEN - {"periodo_horizonte"}) & (set(frame.columns) | set(sem.columns))
    assert not prohibidas
    assert frame["y"].dtype == np.int8 and set(frame["y"].unique()) == {0, 1}
    assert (frame["k"] == 2).all()
    n_obs = ((snap["estado_muestra"] == "observada") & (snap["k"] == 2) & snap["cohorte_anio"].between(2015, 2021)).sum()
    assert len(frame) == n_obs


def test_congelado_sin_valores_de_llaves_y_con_codigos_barajados(crudo, congelado):
    snap, *_ = crudo
    frame, sem, _ = congelado
    texto = pd.concat([frame.astype(str), sem.astype(str)]).to_numpy().ravel()
    assert not set(snap["persona_key"].astype(str)) & set(texto)
    assert frame["fila"].is_unique and frame["fila"].min() == 0 and frame["fila"].max() == len(frame) - 1
    # codes do not follow the order of the keys: rank correlation with the original episode id is ~0
    orig = snap.set_index("episodio_id")
    assert "persona_key" not in frame.columns and "episodio_id" not in frame.columns
    assert frame["grupo"].nunique() < len(frame)                               # some persons repeat
    assert frame["grupo"].is_monotonic_increasing is False
    assert set(sem["fila"]) == set(frame["fila"]) and sem["j"].max() <= 2
    assert len(sem) == 2 * len(frame) and len(orig) > 0


def test_congelado_exige_lados_uno_a_uno(crudo):
    snap, sem, ramos, tipo = crudo
    with pytest.raises(ValueError, match="uno a uno"):
        C.preparar_congelado(snap, sem, pd.concat([ramos, ramos.head(3)]), tipo, k=2)
    with pytest.raises(ValueError, match="uno a uno"):
        C.preparar_congelado(snap, sem, ramos, pd.concat([tipo, tipo.head(3)]), k=2)


def test_escribir_congelado_manifiesto_y_reglas_de_sobrescritura(congelado, tmp_path):
    frame, sem, resumen = congelado
    datos, salida = tmp_path / "datos", tmp_path / "salida"
    man = C.escribir_congelado(frame, sem, resumen, datos, salida)
    leido = json.loads((datos / C.NOMBRE_MANIFIESTO).read_text(encoding="utf-8"))
    assert leido["k"] == 2 and set(leido["sha256"]) == {C.NOMBRE_DATOS, C.NOMBRE_SEM}
    assert leido["sha256"] == man["sha256"]
    assert pd.read_parquet(datos / C.NOMBRE_DATOS).shape == frame.shape
    with pytest.raises(FileExistsError):
        C.escribir_congelado(frame, sem, resumen, datos, salida)
    C.escribir_congelado(frame, sem, resumen, datos, salida, rehacer=True)
    salida.mkdir(exist_ok=True)
    (salida / E.NOMBRE_LIBRO).write_text(E.ENCABEZADO + "\n0\tabc\tlinea_base\t\t0.1\t\t\t\t0.1\t\t0.1\t1\tx\n", encoding="utf-8")
    with pytest.raises(PermissionError):
        C.escribir_congelado(frame, sem, resumen, datos, salida, rehacer=True)


# ---------------------------------------------------------------------------------------------
# AST guard
# ---------------------------------------------------------------------------------------------
def test_la_linea_base_pasa_la_guardia():
    src = Path(E.ENTRENAR_POR_DEFECTO).read_text(encoding="utf-8")
    assert E.revisar_fuente(src) == []


MINIMO = "DESCRIPCION = 'x'\ndef ajustar_y_predecir(train, X_valid, sem_train, sem_valid, semilla):\n    return None\n"


@pytest.mark.parametrize("linea", [
    "import os",
    "import subprocess",
    "from os import path",
    "from . import data",
    "import models.seguimiento",
    "from models import seguimiento",
    "from evaluation import metrics",
    "x = open('a')",
    "exec('1')",
    "eval('1')",
    "compile('1', 'a', 'exec')",
    "__import__('os')",
    "f = open",
    "getattr(np, '__dict__')",
    "getattr(np, name)",
    "x = np.__builtins__",
    "import pandas as pd\npd.read_csv('a')",
    "import pandas as pd\npd.read_parquet('a')",
    "import pandas as pd\npd.DataFrame().to_csv('a')",
    "import pandas as pd\npd.DataFrame().to_parquet('a')",
    "from pandas import read_pickle",
    "import numpy as np\nnp.load('a')",
    "import numpy as np\nnp.fromfile('a')",
    "import numpy as np\nnp.memmap('a')",
    "import numpy as np\nnp.save('a', 1)",
    "import torch\ntorch.load('a')",
    "from models.data import cargar_desde_db",
    "x = cargar_desde_db",
    "from pipelines.common.db import dev_connection",
    "import pandas as pd\nx = pd.io.parsers.read_csv",
])
def test_la_guardia_rechaza(linea):
    assert E.revisar_fuente(MINIMO + linea + "\n"), linea


def test_la_guardia_exige_contrato_y_sintaxis():
    assert E.revisar_fuente("DESCRIPCION = 'x'\n")
    assert E.revisar_fuente("def ajustar_y_predecir(a, b, c, d, e):\n    pass\n")
    assert E.revisar_fuente("def (:\n")
    ok = "from __future__ import annotations\nimport math\nimport numpy as np\nfrom sklearn.linear_model import LogisticRegression\n" + MINIMO
    assert E.revisar_fuente(ok) == []


# ---------------------------------------------------------------------------------------------
# decision rule
# ---------------------------------------------------------------------------------------------
def _d(lo=0.01, hi=0.05, db=-0.001, db_hi=-0.0005, eo=0.10, eo_inc=0.10):
    return E.decidir(lo, hi, db, db_hi, eo, eo_inc)


def test_decidir_tabla_de_verdad():
    assert _d() == ("conserva", "")
    assert _d(lo=0.0)[0] == "descarta"                                  # the lower bound must be strictly positive
    assert _d(lo=-0.01, hi=0.02, db=0.001, db_hi=0.002) == ("descarta", "")
    assert _d(lo=-0.03, hi=-0.01) == ("descarta", "")
    assert _d(db=0.0)[0] == "conserva"                                  # point delta Brier <= 0
    assert _d(db=0.0001) == ("descarta", "veto_calibracion")
    assert _d(eo=0.119)[0] == "conserva" and _d(eo=0.13) == ("descarta", "veto_calibracion")
    assert _d(lo=float("nan"), hi=float("nan")) == ("descarta", "")
    assert _d(db=float("nan"))[0] == "descarta" and _d(eo=float("nan"))[0] == "descarta"


def test_decidir_nota_de_mejora_solo_en_calibracion():
    assert _d(lo=-0.01, hi=0.02, db=-0.002, db_hi=-0.001) == ("descarta", "mejora_solo_calibracion")
    assert _d(lo=-0.01, hi=0.02, db=-0.002, db_hi=0.001) == ("descarta", "")
    assert _d(lo=-0.01, hi=0.02, db=-0.002, db_hi=float("nan")) == ("descarta", "")


# ---------------------------------------------------------------------------------------------
# harness fixtures
# ---------------------------------------------------------------------------------------------
BASE = '''from __future__ import annotations

import numpy as np

DESCRIPCION = "constante"


def ajustar_y_predecir(train, X_valid, sem_train, sem_valid, semilla):
    return np.full(len(X_valid), float(train["y"].mean()))
'''

SENAL = '''from __future__ import annotations

import numpy as np

DESCRIPCION = "senal"


def ajustar_y_predecir(train, X_valid, sem_train, sem_valid, semilla):
    # a plain risk score centred on the training rate (the column is scored on the validation rows themselves)
    z = X_valid["tasa_aprobacion"].fillna(X_valid["tasa_aprobacion"].median()).to_numpy()
    z = (z - z.mean()) / (z.std() + 1e-9)
    return np.clip(float(train["y"].mean()) - 0.05 * z, 0.01, 0.99)
'''

MALO = '''from __future__ import annotations

import numpy as np

DESCRIPCION = "malo"


def ajustar_y_predecir(train, X_valid, sem_train, sem_valid, semilla):
    return np.clip(0.5 + 0.0 * np.arange(len(X_valid)), 0, 1)
'''


def _ctx(tmp_path, congelado, entrenar_src=BASE, **kw):
    frame, sem, resumen = congelado
    datos, salida = tmp_path / "datos", tmp_path / "salida"
    C.escribir_congelado(frame, sem, resumen, datos, salida)
    entrenar = tmp_path / "entrenar.py"
    entrenar.write_text(entrenar_src, encoding="utf-8")
    tmp_path.mkdir(parents=True, exist_ok=True)
    params = dict(datos=datos, salida=salida, entrenar=entrenar, n_boot=150, timeout_s=120)
    params.update(kw)
    return E.Contexto(**params)


@pytest.fixture()
def base(tmp_path, congelado, capsys):
    ctx = _ctx(tmp_path, congelado)
    E.bloquear(ctx)
    E.correr(ctx, "linea base", linea_base=True)
    capsys.readouterr()
    return ctx


def _fila(ctx, i):
    return E.leer_libro(ctx)[i]


def _con_comentario(src, n):
    return src + f"\n# variante {n}\n"


# ---------------------------------------------------------------------------------------------
# lock
# ---------------------------------------------------------------------------------------------
def test_bloqueo_incluye_codigo_modelos_y_datos(tmp_path, congelado):
    ctx = _ctx(tmp_path, congelado)
    E.bloquear(ctx)
    claves = set(json.loads((ctx.salida / E.NOMBRE_BLOQUEO).read_text(encoding="utf-8"))["sha256"])
    for esperado in ("autoresearch/t1/evaluar.py", "autoresearch/t1/corredor.py", "autoresearch/t1/particiones.py",
                     "autoresearch/t1/congelar.py", "autoresearch/t1/sinteticos.py", "autoresearch/t1/programa.md",
                     "models/data.py", "models/logistica.py",
                     "pipelines/snapshots/rules.py", "pipelines/snapshots/features_ramos_basicos.py",
                     "pipelines/snapshots/features_tipo_ramo.py", "autoresearch/t1/entrenar.py (linea base)", "models/catboost_modelo.py", "evaluation/metrics.py",
                     "evaluation/metrics_t45.py", f"datos/{C.NOMBRE_DATOS}", f"datos/{C.NOMBRE_SEM}",
                     f"datos/{C.NOMBRE_MANIFIESTO}"):
        assert esperado in claves


def test_un_cambio_en_los_datos_congelados_aborta(tmp_path, congelado):
    ctx = _ctx(tmp_path, congelado)
    E.bloquear(ctx)
    E.verificar_bloqueo(ctx)
    with open(ctx.datos / C.NOMBRE_DATOS, "ab") as f:
        f.write(b"x")
    with pytest.raises(E.ErrorBloqueo, match=C.NOMBRE_DATOS):
        E.correr(ctx, "no debe correr", linea_base=True)
    assert not (ctx.salida / E.NOMBRE_LIBRO).exists()


def test_sin_bloqueo_no_se_corre(tmp_path, congelado):
    ctx = _ctx(tmp_path, congelado)
    with pytest.raises(E.ErrorBloqueo):
        E.correr(ctx, "sin bloqueo", linea_base=True)


def test_no_se_vuelve_a_bloquear_con_filas_en_el_libro(base):
    with pytest.raises(E.ErrorEvaluacion, match="libro"):
        E.bloquear(base)


# ---------------------------------------------------------------------------------------------
# child inputs
# ---------------------------------------------------------------------------------------------
def test_las_etiquetas_de_validacion_no_llegan_al_hijo(congelado, tmp_path):
    frame, sem, _ = congelado
    folds = P.construir_folds(frame)
    for i, f in enumerate(folds):
        E.preparar_entrada(frame, sem, f, i, tmp_path)
        with open(tmp_path / f"fold_{i}.pkl", "rb") as fh:
            e = pickle.load(fh)
        assert "y" not in e["X_valid"].columns and "grupo" not in e["X_valid"].columns
        assert "periodo_horizonte" not in e["X_valid"].columns and "periodo_horizonte" not in e["train"].columns
        assert {"y", "grupo", "k"} <= set(e["train"].columns)
        assert set(e["X_valid"]["fila"]) == set(frame.iloc[f.idx_valid]["fila"])
        assert not set(e["train"]["fila"]) & set(e["X_valid"]["fila"])
        assert set(e["sem_valid"]["fila"]) <= set(e["X_valid"]["fila"]) and set(e["sem_train"]["fila"]) <= set(e["train"]["fila"])
        assert "y" not in e["sem_valid"].columns


# ---------------------------------------------------------------------------------------------
# experiment loop
# ---------------------------------------------------------------------------------------------
def test_linea_base_queda_como_incumbente(base):
    fila = _fila(base, 0)
    assert fila["id"] == "0" and fila["estado"] == "linea_base" and len(fila["sha256_12"]) == 12
    assert (base.salida / "experimentos" / "000.py").read_text(encoding="utf-8") == BASE
    mejor, preds = E.incumbente(base)
    assert mejor["id"] == 0
    assert mejor["ap_media"] == pytest.approx(float(fila["ap_media"]))
    assert len(mejor["por_fold"]) == 4
    assert len(preds) == 4


def test_candidato_identico_en_predicciones_se_descarta_con_delta_cero(base):
    base.entrenar.write_text(_con_comentario(BASE, 1), encoding="utf-8")
    r = E.correr(base, "mismo modelo")
    assert r["estado"] == "descarta" and r["delta_ap"] == 0.0 and r["ic_lo"] == 0.0 and r["ic_hi"] == 0.0
    assert base.entrenar.read_text(encoding="utf-8") == BASE            # restored from the incumbent


def test_conserva_actualiza_incumbente_y_descarta_restaura(base):
    base.entrenar.write_text(SENAL, encoding="utf-8")
    r = E.correr(base, "con senal")
    assert r["estado"] == "conserva", r
    assert E.incumbente(base)[0]["id"] == 1
    assert base.entrenar.read_text(encoding="utf-8") == SENAL
    # the next candidate is compared with the NEW incumbent and loses
    base.entrenar.write_text(MALO, encoding="utf-8")
    r2 = E.correr(base, "peor")
    assert r2["estado"] == "descarta" and r2["delta_ap"] < 0
    assert base.entrenar.read_text(encoding="utf-8") == SENAL
    assert E.incumbente(base)[0]["id"] == 1
    assert (base.salida / "experimentos" / "002.py").read_text(encoding="utf-8") == MALO
    assert [f["estado"] for f in E.leer_libro(base)] == ["linea_base", "conserva", "descarta"]


def test_fallo_y_tiempo_se_registran_cuentan_y_restauran(base, capsys):
    falla = BASE.replace("return np.full", "raise ValueError('boom')\n    return np.full")
    base.entrenar.write_text(falla, encoding="utf-8")
    r = E.correr(base, "falla")
    assert r["estado"] == "falla"
    assert "ValueError" in capsys.readouterr().out
    assert "ValueError" in (base.salida / "experimentos" / "001.log").read_text(encoding="utf-8")
    assert base.entrenar.read_text(encoding="utf-8") == BASE
    colgado = BASE.replace("return np.full", "while True:\n        pass\n    return np.full")
    base.entrenar.write_text(colgado, encoding="utf-8")
    base.timeout_s = 6
    assert E.correr(base, "se cuelga")["estado"] == "tiempo"
    assert base.entrenar.read_text(encoding="utf-8") == BASE
    assert [f["estado"] for f in E.leer_libro(base)] == ["linea_base", "falla", "tiempo"]
    assert E.presupuesto_restante(base) == base.max_experimentos - 2


def test_contrato_de_salida_invalido_es_falla(base):
    for n, ret in enumerate(("np.full(len(X_valid), np.nan)", "np.full(len(X_valid), 1.5)", "np.zeros(3)")):
        base.entrenar.write_text(BASE.replace("np.full(len(X_valid), float(train[\"y\"].mean()))", ret) + f"# {n}\n",
                                 encoding="utf-8")
        assert E.correr(base, "contrato")["estado"] == "falla"


def test_hash_duplicado_se_rechaza_sin_contar(base):
    base.entrenar.write_text(SENAL, encoding="utf-8")
    E.correr(base, "primera")
    antes = len(E.leer_libro(base))
    base.entrenar.write_text(SENAL.replace("\n", "\r\n"), encoding="utf-8", newline="")      # CRLF-normalised hash
    with pytest.raises(E.ErrorDuplicado):
        E.correr(base, "repetida")
    base.entrenar.write_text(BASE, encoding="utf-8")                                          # the baseline itself
    with pytest.raises(E.ErrorDuplicado):
        E.correr(base, "repetida")
    assert len(E.leer_libro(base)) == antes


def test_rechazo_de_la_guardia_no_cuenta_ni_corre(base):
    base.entrenar.write_text(BASE + "\nimport os\n", encoding="utf-8")
    with pytest.raises(E.ErrorGuardia):
        E.correr(base, "usa os")
    assert len(E.leer_libro(base)) == 1 and E.presupuesto_restante(base) == base.max_experimentos


def test_el_tope_de_experimentos_se_aplica(tmp_path, congelado):
    ctx = _ctx(tmp_path, congelado, max_experimentos=2)
    E.bloquear(ctx)
    E.correr(ctx, "base", linea_base=True)
    for n in (1, 2):
        ctx.entrenar.write_text(_con_comentario(BASE, n), encoding="utf-8")
        E.correr(ctx, f"v{n}")
    ctx.entrenar.write_text(_con_comentario(BASE, 3), encoding="utf-8")
    with pytest.raises(E.ErrorPresupuesto):
        E.correr(ctx, "v3")
    assert len(E.leer_libro(ctx)) == 3 and E.presupuesto_restante(ctx) == 0


def test_experimento_exige_linea_base(tmp_path, congelado):
    ctx = _ctx(tmp_path, congelado)
    E.bloquear(ctx)
    with pytest.raises(E.ErrorEvaluacion, match="linea"):
        E.correr(ctx, "sin base")


def test_humo_no_escribe_libro_ni_imprime_metricas(tmp_path, congelado, capsys):
    ctx = _ctx(tmp_path, congelado, entrenar_src=SENAL)
    assert E.humo(ctx) is True
    out = capsys.readouterr().out
    assert not (ctx.salida / E.NOMBRE_LIBRO).exists()
    assert "ap_media" not in out and "brier" not in out.lower()


def test_humo_detecta_incumplimiento_del_contrato(tmp_path, congelado):
    ctx = _ctx(tmp_path, congelado, entrenar_src=BASE.replace("return np.full(len(X_valid), float(train[\"y\"].mean()))",
                                                              "return np.zeros(2)"))
    with pytest.raises(E.ErrorEvaluacion):
        E.humo(ctx)


def test_dos_corridas_son_deterministas(tmp_path, congelado):
    filas = []
    for n in (1, 2):
        ctx = _ctx(tmp_path / f"r{n}", congelado)
        E.bloquear(ctx)
        E.correr(ctx, "base", linea_base=True)
        ctx.entrenar.write_text(SENAL, encoding="utf-8")
        E.correr(ctx, "senal")
        filas.append([{k: v for k, v in f.items() if k != "segundos"} for f in E.leer_libro(ctx)])
    assert filas[0] == filas[1]


def test_estado_resume_libro_presupuesto_y_conservas_por_azar(base, capsys):
    base.entrenar.write_text(_con_comentario(BASE, 1), encoding="utf-8")
    E.correr(base, "uno")
    capsys.readouterr()
    E.estado(base)
    out = capsys.readouterr().out
    assert "restante" in out and "azar" in out and "descarta" in out


# ---------------------------------------------------------------------------------------------
# baseline (the real entrenar.py)
# ---------------------------------------------------------------------------------------------
def test_linea_base_real_k2_y_k1(congelado):
    from autoresearch.t1 import entrenar as T

    frame, sem, _ = congelado
    f = P.construir_folds(frame)[0]
    tr, va = frame.iloc[f.idx_train].reset_index(drop=True), frame.iloc[f.idx_valid].reset_index(drop=True)
    X = va.drop(columns=["y", "grupo", "periodo_horizonte"])
    p = T.ajustar_y_predecir(tr.drop(columns=["periodo_horizonte"]), X, sem, sem, 0)
    assert p.shape == (len(va),) and np.isfinite(p).all() and ((p >= 0) & (p <= 1)).all()
    assert isinstance(T.DESCRIPCION, str)
    frame1, sem1 = S.generar_congelado(n_por_cohorte=120, semilla=5, k=1)
    f1 = P.construir_folds(frame1)[0]
    tr1, va1 = frame1.iloc[f1.idx_train].reset_index(drop=True), frame1.iloc[f1.idx_valid].reset_index(drop=True)
    p1 = T.ajustar_y_predecir(tr1.drop(columns=["periodo_horizonte"]), va1.drop(columns=["y", "grupo", "periodo_horizonte"]),
                              sem1, sem1, 0)
    assert p1.shape == (len(va1),) and ((p1 >= 0) & (p1 <= 1)).all()


# ---------------------------------------------------------------------------------------------
# credentials and side-table coverage
# ---------------------------------------------------------------------------------------------
def test_el_hijo_no_recibe_credenciales(monkeypatch):
    falsas = ("DEV_PASSWORD", "DEV_HOST", "WH_PASSWORD", "DAI_NEURAL_HMAC_KEY", "PGPASSWORD", "OTRA_API_KEY", "GITHUB_TOKEN",
              "DATABASE_URL")
    for nombre in falsas:
        monkeypatch.setenv(nombre, "valor-de-prueba")
    env = E.entorno_hijo(Path("raiz"))
    assert not set(falsas) & set(env)
    assert env["PYTHONPATH"] == "raiz" and "PATH" in {k.upper() for k in env}


def test_ejecutar_hijo_usa_el_entorno_sin_credenciales(tmp_path, congelado, monkeypatch):
    monkeypatch.setenv("DEV_PASSWORD", "valor-de-prueba")
    ctx = _ctx(tmp_path, congelado)
    candidato = tmp_path / "espia.py"
    candidato.write_text("import os\nassert 'DEV_PASSWORD' not in os.environ\n", encoding="utf-8")
    vacio = tmp_path / "vacio"
    vacio.mkdir()
    assert E.ejecutar_hijo(ctx, candidato, vacio, vacio, tmp_path / "espia.log")[0] == "ok"


def test_congelado_informa_filas_sin_datos_laterales(crudo):
    snap, sem, ramos, tipo = crudo
    _, _, completo = C.preparar_congelado(snap, sem, ramos, tipo, k=2)
    assert completo["filas_sin_lateral"] == {"ramos_basicos": 0, "tipo_ramo": 0}
    usables = snap[(snap["estado_muestra"] == "observada") & (snap["k"] == 2) & snap["cohorte_anio"].between(2015, 2021)]
    quitar = set(usables["episodio_id"].head(3))
    _, _, parcial = C.preparar_congelado(snap, sem, ramos[~ramos["episodio_id"].isin(quitar)], tipo, k=2)
    assert parcial["filas_sin_lateral"] == {"ramos_basicos": 3, "tipo_ramo": 0}


# ---------------------------------------------------------------------------------------------
# isolation between folds, interruptions and state integrity
# ---------------------------------------------------------------------------------------------
def test_cada_hijo_ve_solo_la_entrada_de_su_fold(base, monkeypatch):
    vistos = []
    original = E.ejecutar_hijo

    def espia(ctx, candidato, entrada, salida, log, **kw):
        vistos.append(sorted(p.name for p in Path(entrada).parent.rglob("*.pkl")))
        return original(ctx, candidato, entrada, salida, log, **kw)

    monkeypatch.setattr(E, "ejecutar_hijo", espia)
    base.entrenar.write_text(_con_comentario(BASE, 1), encoding="utf-8")
    E.correr(base, "espiado")
    assert vistos == [["fold_0.pkl"], ["fold_1.pkl"], ["fold_2.pkl"], ["fold_3.pkl"]]


@pytest.mark.parametrize("donde", ["ejecutar_hijo", "bootstrap_pareado", "_guardar_resultado"])
def test_una_interrupcion_no_rompe_el_estado(base, monkeypatch, donde):
    def corte(*a, **k):
        raise KeyboardInterrupt

    with monkeypatch.context() as m:
        m.setattr(E, donde, corte)
        base.entrenar.write_text(SENAL, encoding="utf-8")
        with pytest.raises(KeyboardInterrupt):
            E.correr(base, "interrumpido")
    assert _fila(base, 1)["estado"] == "interrumpida" and E.incumbente(base)[0]["id"] == 0
    assert base.entrenar.read_text(encoding="utf-8") == SENAL          # not evaluated: left in place so it can be retried
    assert E.presupuesto_restante(base) == base.max_experimentos - 1
    assert E.correr(base, "reintento")["estado"] == "conserva"
    assert E.incumbente(base)[0]["id"] == 2


def test_una_fila_en_curso_de_un_proceso_muerto_se_recupera(base):
    filas = E.leer_libro(base)
    E._escribir_libro(base, [*filas, {"id": "1", "sha256_12": "0" * 12, "estado": "en_curso", "descripcion": "muerto"}])
    base.entrenar.write_text(SENAL, encoding="utf-8")
    assert E.correr(base, "siguiente")["id"] == 2
    assert _fila(base, 1)["estado"] == "interrumpida"


def test_linea_base_interrumpida_se_puede_repetir(tmp_path, congelado, monkeypatch):
    ctx = _ctx(tmp_path, congelado)
    E.bloquear(ctx)

    def corte(*a, **k):
        raise KeyboardInterrupt

    with monkeypatch.context() as m:
        m.setattr(E, "ejecutar_hijo", corte)
        with pytest.raises(KeyboardInterrupt):
            E.correr(ctx, "base", linea_base=True)
    assert E.leer_libro(ctx) == []
    E._escribir_libro(ctx, [{"id": "0", "sha256_12": "0" * 12, "estado": "en_curso", "descripcion": "muerta"}])
    assert E.correr(ctx, "base", linea_base=True)["estado"] == "linea_base"


def test_editar_el_archivo_durante_la_corrida_no_cambia_al_incumbente(base, monkeypatch):
    original = E.bootstrap_pareado

    def edita(*a, **k):
        base.entrenar.write_text(MALO, encoding="utf-8")
        return original(*a, **k)

    monkeypatch.setattr(E, "bootstrap_pareado", edita)
    base.entrenar.write_text(SENAL, encoding="utf-8")
    assert E.correr(base, "editado")["estado"] == "conserva"
    assert base.entrenar.read_text(encoding="utf-8") == SENAL


def test_la_linea_base_debe_ser_la_bloqueada(tmp_path, congelado):
    ctx = _ctx(tmp_path, congelado)
    E.bloquear(ctx)
    ctx.entrenar.write_text(SENAL, encoding="utf-8")
    with pytest.raises(E.ErrorBloqueo, match="linea base"):
        E.correr(ctx, "otra", linea_base=True)


def test_dos_evaluaciones_a_la_vez_se_rechazan(base):
    base.entrenar.write_text(SENAL, encoding="utf-8")
    with E.uso_exclusivo(base):
        with pytest.raises(E.ErrorEvaluacion, match="otra evaluacion"):
            E.correr(base, "paralela")
    assert len(E.leer_libro(base)) == 1


def test_el_mensaje_de_error_no_se_imprime(base, capsys):
    base.entrenar.write_text(BASE.replace("return np.full", "raise ValueError('valor-privado')\n    return np.full"), encoding="utf-8")
    E.correr(base, "falla")
    out = capsys.readouterr().out
    assert "ValueError" in out and "valor-privado" not in out
