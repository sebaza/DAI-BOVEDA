"""Rebuild and persistence of the kept models (evaluation/modelos_conservados.py): the reproduction gate and the round trip."""
import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression

from evaluation import modelos_conservados as MC


class Falso:
    """Stub model: returns what it is told for the rows it is given."""
    tarea, k, nombre = "t1", 1, "cb_acad"

    def __init__(self, devuelve):
        self.devuelve = devuelve

    def predecir(self, filas, sem=None):
        return self.devuelve


@pytest.fixture
def guardadas(tmp_path, monkeypatch):
    """Saved predictions of one key, in a different row order than the rows the model scores."""
    ids = np.array([11, 12, 13, 14])
    p = np.array([0.1, 0.4, 0.7, 0.9])
    monkeypatch.setattr(MC, "_filas_de_verificacion", lambda modelo, conn: (pd.DataFrame({"episodio_id": ids[::-1]}), None))
    monkeypatch.setattr(MC, "_predicciones_guardadas", lambda modelo, artefactos: (ids, p))
    return tmp_path, p[::-1]


def test_verificar_raises_when_predictions_differ(guardadas):
    tmp, p = guardadas
    with pytest.raises(MC.ReproduccionFallida):
        MC.verificar(Falso(p + 0.01), None, tmp)


def test_verificar_passes_on_identical_predictions(guardadas):
    tmp, p = guardadas                       # rows are reversed on purpose: the alignment is by id, not by position
    assert MC.verificar(Falso(p), None, tmp) == 0.0


def test_verificar_rejects_rows_that_are_not_the_saved_ones(guardadas, monkeypatch):
    tmp, p = guardadas
    monkeypatch.setattr(MC, "_filas_de_verificacion", lambda modelo, conn: (pd.DataFrame({"episodio_id": [11, 12, 13, 99]}), None))
    with pytest.raises(MC.ReproduccionFallida):
        MC.verificar(Falso(p), None, tmp)


def test_claves_match_the_kept_models_of_the_plan():
    assert MC.CLAVES == (("t1", 1, "cb_acad"), ("t1", 1, "cb_ben_pit"), ("t1", 2, "lr_acad"), ("t2", 0, "cb_c_nuevas_ramos_basicos_tipo_ramo"),
                         ("t3", 0, "dt_lr_adm"), ("t3", 2, "nn_gru"), ("t3", 4, "nn_gru"), ("t5", 2, "lr_umb"), ("t5", 4, "lr_umb"))


def test_unknown_key_is_refused():
    with pytest.raises(ValueError):
        MC.ajustar(None, "t1", 9, "no_existe")


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_persisted_model_round_trips(tmp_path, monkeypatch):
    """Tiny logistic fit: saved once, then ``cargar_o_ajustar`` reloads it without refitting and the predictions are identical."""
    rng = np.random.default_rng(0)
    x = rng.normal(size=(200, 3))
    y = (x[:, 0] + rng.normal(size=200) > 0).astype(int)
    prep = MC.D.Preprocesador(["a", "b", "c"], []).fit(pd.DataFrame(x, columns=list("abc")))
    lr = LogisticRegression().fit(prep.transform(pd.DataFrame(x, columns=list("abc"))), y)
    modelo = MC.ModeloConservado("t1", 2, "lr_acad", "t1_lr", {"prep": prep, "lr": lr})
    MC.guardar(modelo, tmp_path)
    assert (tmp_path / "modelos" / "t1_k2_lr_acad.joblib").exists()

    def no_ajustar(*a, **k):
        raise AssertionError("must not refit")

    visto = []
    monkeypatch.setattr(MC, "ajustar", no_ajustar)
    monkeypatch.setattr(MC, "verificar", lambda m, conn, artefactos, tol=1e-4: visto.append(m) or 0.0)
    cargado = MC.cargar_o_ajustar(None, "t1", 2, "lr_acad", tmp_path)
    assert visto == [cargado], "verificar must always run before returning"
    filas = pd.DataFrame(x, columns=list("abc"))
    assert np.array_equal(cargado.predecir(filas, None), modelo.predecir(filas, None))


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_missing_file_fits_saves_and_verifies(tmp_path, monkeypatch):
    prep = MC.D.Preprocesador(["a"], []).fit(pd.DataFrame({"a": [0.0, 1.0, 2.0, 3.0]}))
    lr = LogisticRegression().fit(prep.transform(pd.DataFrame({"a": [0.0, 1.0, 2.0, 3.0]})), [0, 0, 1, 1])
    hechos = []
    monkeypatch.setattr(MC, "ajustar", lambda conn, t, k, n: hechos.append("ajustar") or MC.ModeloConservado(t, k, n, "t1_lr", {"prep": prep, "lr": lr}))
    monkeypatch.setattr(MC, "verificar", lambda m, conn, artefactos, tol=1e-4: hechos.append("verificar") or 0.0)
    MC.cargar_o_ajustar(None, "t1", 2, "lr_acad", tmp_path)
    assert hechos == ["ajustar", "verificar"] and (tmp_path / "modelos" / "t1_k2_lr_acad.joblib").exists()


def test_verificar_fails_closed_on_nan_in_saved_or_computed_predictions(guardadas, monkeypatch):
    tmp, p = guardadas
    ids = np.array([11, 12, 13, 14])
    guardadas_nan = np.array([0.1, np.nan, 0.7, 0.9])
    monkeypatch.setattr(MC, "_predicciones_guardadas", lambda modelo, artefactos: (ids, guardadas_nan))
    with pytest.raises(MC.ReproduccionFallida):
        MC.verificar(Falso(p), None, tmp)
    monkeypatch.setattr(MC, "_predicciones_guardadas", lambda modelo, artefactos: (ids, p[::-1]))
    with pytest.raises(MC.ReproduccionFallida):
        MC.verificar(Falso(np.where(p > 0.5, np.nan, p)), None, tmp)


NOMBRE_T2 = "cb_c_nuevas_ramos_basicos_tipo_ramo"


def test_t2_kept_model_reads_its_own_prediction_file_and_feature_set(tmp_path):
    """D127: the kept T2 model is the course-type one; the previous one stays rebuildable from its own file."""
    from models import t2_data as TD2

    assert MC.TIPO_DE[("t2", NOMBRE_T2)] == "t2_cb"
    assert MC.archivo_predicciones("t2", 0, NOMBRE_T2, tmp_path) == tmp_path / "preds" / "t2_ramos_basicos_tipo_ramo_test.npz"
    assert MC.archivo_predicciones("t2", 0, "cb_c_nuevas", tmp_path) == tmp_path / "preds" / "t2_nuevas_test.npz"
    assert MC.ruta_modelo(tmp_path, "t2", 0, NOMBRE_T2) == tmp_path / "modelos" / f"t2_k0_{NOMBRE_T2}.joblib"
    assert MC.CONJUNTO_T2[NOMBRE_T2] == "c_nuevas+ramos_basicos+tipo_ramo" and MC.CONJUNTO_T2["cb_c_nuevas"] == "c_nuevas"
    assert set(MC.CONJUNTO_T2.values()) <= set(TD2.CONJUNTOS)


def test_t2_rows_carry_the_basic_science_and_course_type_signals(monkeypatch):
    """``_t2`` joins both side tables (by attempt, rows and order kept) so the kept model finds every one of its input columns."""
    from pipelines.snapshots import features_ramos_basicos as RB
    from pipelines.snapshots import features_tipo_ramo as TRM

    base = pd.DataFrame({"intento_id": [3, 1, 2], "split": ["train", "valid", "test"], "y": [0, 1, 0]})
    lado = lambda cols: pd.DataFrame({"intento_id": [1, 2, 3], **{c: [0.1, 0.2, 0.3] for c in cols}})     # noqa: E731
    leidas = []

    def leer(conn, sql, *a):
        leidas.append(sql)
        return lado(RB.COLS_T2) if "ramos_basicos" in sql else lado(TRM.COLS_T2)

    monkeypatch.setattr(MC, "_leer_lateral", leer)
    out = MC.unir_senales_t2(base, None)
    assert out["intento_id"].tolist() == [3, 1, 2] and len(leidas) == 2
    assert set(RB.COLS_T2 + TRM.COLS_T2) <= set(out.columns)


# ------------------------------------------------------------------------------------------------ T3: both causes
def test_t3_predecir_is_the_graduation_curve_of_predecir_causas(monkeypatch):
    from models import t3_discreto as DT

    cifs = {"F1": np.array([[0.1, 0.2]]), "F2": np.array([[0.05, 0.1]]), "S": np.array([[0.85, 0.7]])}
    monkeypatch.setattr(DT, "logistica_cifs", lambda lr, prep, filas, k: cifs)
    m = MC.ModeloConservado("t3", 0, "dt_lr_adm", "t3_lr", {"lr": None, "prep": None})
    filas = pd.DataFrame({"episodio_id": [1]})
    assert np.array_equal(m.predecir(filas), cifs["F1"])
    out = m.predecir_causas(filas)
    assert set(out) == {"F1", "F2", "S"} and np.array_equal(out["F2"], cifs["F2"])


def test_only_a_t3_model_gives_causes():
    m = MC.ModeloConservado("t1", 2, "lr_acad", "t1_lr", {})
    with pytest.raises(ValueError):
        m.predecir_causas(pd.DataFrame({"episodio_id": [1]}))
