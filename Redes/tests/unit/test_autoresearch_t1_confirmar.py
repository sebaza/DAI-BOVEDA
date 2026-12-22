"""Single confirmation of the T1 pilot (cohort 2025, k=2): registration, plan check, freeze, single evaluation and rehearsal.

No database and no real data: synthetic cohorts shifted to 2017-2025, a hand-written pilot ledger and tiny stub candidates. The
child process is real. Everything lives under ``tmp_path``; the real ``artefactos`` and the plan folder are never touched.
"""
import json
import pickle
import shutil
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pd = pytest.importorskip("pandas")
pytest.importorskip("sklearn")
pytest.importorskip("pyarrow")

from autoresearch.t1 import confirmar as CF          # noqa: E402
from autoresearch.t1 import congelar as C            # noqa: E402
from autoresearch.t1 import evaluar as E             # noqa: E402
from autoresearch.t1 import sinteticos as S          # noqa: E402

N = 300                                             # persons per cohort in the synthetic data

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
    z = X_valid["tasa_aprobacion"].fillna(X_valid["tasa_aprobacion"].median()).to_numpy()
    z = (z - z.mean()) / (z.std() + 1e-9)
    return np.clip(float(train["y"].mean()) - 0.05 * z, 0.01, 0.99)
'''

FALLA = SENAL.replace("    z = X_valid", "    raise ValueError('SECRETO_FILA_123')\n    z = X_valid", 1)


@pytest.fixture(scope="module")
def crudo():
    return CF.crudo_desplazado(n_por_cohorte=N, semilla=5)


@pytest.fixture(scope="module")
def piloto_congelado():
    snap, sem, ramos, tipo = S.generar_crudo(n_por_cohorte=N, semilla=3)
    return C.preparar_congelado(snap, sem, ramos, tipo, k=2)


RUTAS = CF.Rutas


def _rutas(tmp_path, **kw):
    p = dict(raiz=E.RAIZ, salida=tmp_path / "salida", plan_dir=tmp_path / "plan", max_experimentos=3, n_boot=100, timeout_s=120)
    p.update(kw)
    return RUTAS(**p)


def _piloto(tmp_path, piloto_congelado, base_src=BASE, cand_src=SENAL, usados=3, estado_cand="descarta"):
    """A finished pilot in ``tmp_path``: real lock, frozen synthetic data, hand-written ledger and archived sources."""
    r = _rutas(tmp_path)
    frame, sem, resumen = piloto_congelado
    ctx = r.ctx(piloto=True)
    C.escribir_congelado(frame, sem, resumen, ctx.datos, ctx.salida)
    E.bloquear(ctx)
    exp = r.salida / "experimentos"
    exp.mkdir(parents=True)
    filas = []
    for i in range(usados + 1):
        fuente = {0: base_src}.get(i, cand_src if i == usados else BASE + f"\n# variante {i}\n")
        (exp / f"{i:03d}.py").write_bytes(fuente.encode())
        (exp / f"{i:03d}.json").write_text(json.dumps({"id": i, "ap_media": 0.5 + i / 100, "brier_media": 0.07, "eo_media": 0.1}))
        estado = "linea_base" if i == 0 else (estado_cand if i == usados else "descarta")
        filas.append({"id": str(i), "sha256_12": E.hash_bytes(fuente.encode())[:12], "estado": estado, "descripcion": f"e{i}"})
    E._escribir_libro(ctx, filas)
    return r


def _copiar_codigo(destino: Path) -> Path:
    for rel in CF.DEPENDENCIAS:
        (destino / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(E.RAIZ / rel, destino / rel)
    return destino


def _listo(tmp_path, piloto_congelado, crudo, base_src=BASE, cand_src=SENAL, congelar=True):
    r = _piloto(tmp_path, piloto_congelado, base_src, cand_src)
    CF.registrar(r, 3)
    if congelar:
        CF.congelar(r, lambda: crudo)
    return r


# ---------------------------------------------------------------------------------------------
# registration
# ---------------------------------------------------------------------------------------------
def test_registrar_camino_feliz(tmp_path, piloto_congelado):
    r = _piloto(tmp_path, piloto_congelado)
    plan = CF.registrar(r, 3)
    assert json.loads((r.plan_dir / CF.NOMBRE_PLAN).read_text(encoding="utf-8")) == plan
    assert (r.plan_dir / "candidato.py").read_text(encoding="utf-8") == SENAL
    assert (r.plan_dir / "linea_base.py").read_text(encoding="utf-8") == BASE
    assert plan["candidato"]["id"] == 3 and plan["linea_base"]["id"] == 0
    assert len(plan["candidato"]["sha256"]) == 64 and plan["candidato"]["sha256"] == E.hash_bytes(SENAL.encode())
    assert plan["n_boot"] == 2000 and plan["semillas"]["bootstrap"] == 20270101 and plan["metrica"] == "ap"
    assert plan["poblacion"]["cohorte"] == 2025 and plan["poblacion"]["periodo_horizonte"] == "202620"
    assert set(plan["dependencias"]) == set(CF.DEPENDENCIAS) and all(len(h) == 64 for h in plan["dependencias"].values())
    assert set(plan["versiones"]) == {"python", "numpy", "pandas", "scikit-learn", "catboost", "scipy"}
    assert plan["validacion"]["candidato"]["ap_media"] == pytest.approx(0.53)
    assert plan["regla_decision"]["margen_eo"] == E.MARGEN_EO and plan["fecha_registro"]
    assert CF.verificar_plan(r)["candidato"]["id"] == 3
    assert not list(r.plan_dir.glob("*.tmp"))


def test_las_dependencias_existen_y_cubren_lo_que_importan_los_modulos():
    for rel in CF.DEPENDENCIAS:
        assert (E.RAIZ / rel).exists(), rel
    for extra in ("pipelines/marts/rules.py", "pipelines/normalize/states.py", "pipelines/snapshots/rules_t3.py"):
        assert extra in CF.DEPENDENCIAS


def test_registrar_rechaza_plan_existente(tmp_path, piloto_congelado):
    r = _piloto(tmp_path, piloto_congelado)
    CF.registrar(r, 3)
    with pytest.raises(CF.ErrorPlan, match="ya hay un plan"):
        CF.registrar(r, 3)


def test_registrar_rechaza_presupuesto_pendiente_candidato_desconocido_y_codigo_alterado(tmp_path, piloto_congelado):
    r = _piloto(tmp_path / "a", piloto_congelado)
    r.max_experimentos = 5
    with pytest.raises(CF.ErrorPlan, match="presupuesto"):
        CF.registrar(r, 3)
    r = _piloto(tmp_path / "b", piloto_congelado)
    for malo in (0, 9):
        with pytest.raises(CF.ErrorPlan, match="no existe"):
            CF.registrar(r, malo)
    (r.salida / "experimentos" / "003.py").write_text(SENAL + "# alterado\n", encoding="utf-8")
    with pytest.raises(CF.ErrorPlan, match="no coincide"):
        CF.registrar(r, 3)
    assert not (r.plan_dir / CF.NOMBRE_PLAN).exists()
    r = _piloto(tmp_path / "c", piloto_congelado, estado_cand="falla")
    with pytest.raises(CF.ErrorPlan, match="no existe"):
        CF.registrar(r, 3)


def test_registrar_exige_el_bloqueo_del_piloto(tmp_path, piloto_congelado):
    r = _piloto(tmp_path, piloto_congelado)
    with open(r.salida / "datos" / C.NOMBRE_DATOS, "ab") as f:
        f.write(b"x")
    with pytest.raises(E.ErrorBloqueo):
        CF.registrar(r, 3)


# ---------------------------------------------------------------------------------------------
# plan verification
# ---------------------------------------------------------------------------------------------
def test_verificar_plan_detecta_cambios_y_tolera_crlf(tmp_path, piloto_congelado):
    codigo = _copiar_codigo(tmp_path / "codigo")
    r = _piloto(tmp_path, piloto_congelado)
    r.raiz_codigo = codigo
    CF.registrar(r, 3)
    CF.verificar_plan(r)
    dep = codigo / "models" / "data.py"
    original = dep.read_bytes()
    lf = original.replace(b"\r\n", b"\n")
    for contenido in (lf, lf.replace(b"\n", b"\r\n")):                                         # Linux and Windows checkouts
        dep.write_bytes(contenido)
        CF.verificar_plan(r)
    dep.write_bytes(original + b"# cambio\n")
    with pytest.raises(CF.ErrorPlan, match="commit") as e:
        CF.verificar_plan(r)
    assert "models/data.py" in str(e.value) and "no vuelva a registrar" in str(e.value)
    dep.write_bytes(original)
    CF.verificar_plan(r)
    (r.plan_dir / "candidato.py").write_text(SENAL + "# otro\n", encoding="utf-8")
    with pytest.raises(CF.ErrorPlan, match="candidato"):
        CF.verificar_plan(r)
    (r.plan_dir / "candidato.py").write_text(SENAL, encoding="utf-8")
    (r.plan_dir / "linea_base.py").unlink()
    with pytest.raises(CF.ErrorPlan, match="linea_base"):
        CF.verificar_plan(r)


def test_sin_plan_no_se_congela_ni_se_ejecuta(tmp_path, crudo):
    r = _rutas(tmp_path)
    for f in (lambda: CF.congelar(r, lambda: crudo), lambda: CF.ejecutar(r)):
        with pytest.raises(CF.ErrorPlan, match="no hay plan"):
            f()


# ---------------------------------------------------------------------------------------------
# freeze (pure part)
# ---------------------------------------------------------------------------------------------
def _prep(crudo, snap=None):
    s, *resto = crudo
    return CF.preparar_confirmacion(s if snap is None else snap, *resto)


def test_poblacion_embargo_exclusion_de_personas_y_columnas(crudo):
    snap = crudo[0]
    frame, t, resumen = _prep(crudo)
    prueba = frame[frame["cohorte_anio"] == 2025]
    assert not prueba.empty and prueba["periodo_admision"].str.endswith("10").all()           # 2025-II is out
    esperado = ((snap["k"] == 2) & (snap["cohorte_anio"] == 2025) & (snap["periodo_horizonte"] == "202620")).sum()
    s25 = snap[(snap["cohorte_anio"] == 2025) & (snap["k"] == 2)]
    assert len(prueba) == esperado and s25["periodo_admision"].str.endswith("20").any()
    ent = frame[frame["cohorte_anio"] != 2025]
    corte = prueba["periodo_corte"].min()
    assert ent["cohorte_anio"].max() == 2024 and ent["periodo_horizonte"].max() <= corte
    assert not set(ent["grupo"]) & set(prueba["grupo"])
    persona_prueba = set(s25.loc[s25["periodo_horizonte"] == "202620", "persona_key"])
    elegibles = snap[(snap["k"] == 2) & snap["cohorte_anio"].between(2015, 2024) & (snap["estado_muestra"] == "observada")
                     & (snap["periodo_horizonte"] <= corte)]
    assert len(ent) == (~elegibles["persona_key"].isin(persona_prueba)).sum()
    assert resumen["filas_entrenamiento_excluidas_por_persona"] == elegibles["persona_key"].isin(persona_prueba).sum() > 0
    assert (frame["k"] == 2).all() and len(t) == 2 * len(frame) and t["j"].max() == 2
    assert not (C.D.FORBIDDEN - {"periodo_horizonte"}) & (set(frame.columns) | set(t.columns))
    assert "persona_key" not in frame.columns and "episodio_id" not in frame.columns and "es_prueba" not in frame.columns
    assert list(frame.columns) == resumen["columnas"] and frame["fila"].is_unique


def test_la_segunda_mitad_de_2025_censurada_no_bloquea(crudo):
    snap = crudo[0].copy()
    m = (snap["cohorte_anio"] == 2025) & snap["periodo_admision"].str.endswith("20")
    snap.loc[m, "estado_muestra"] = "censurada"
    snap.loc[m, "continua"] = pd.NA
    frame, _, _ = _prep(crudo, snap)
    assert (frame["cohorte_anio"] == 2025).any()


@pytest.mark.parametrize("cambio", ["censurada", "sin_cobertura", "nula"])
def test_rechaza_etiquetas_pendientes_de_la_prueba(crudo, cambio):
    snap = crudo[0].copy()
    i = snap.index[(snap["cohorte_anio"] == 2025) & (snap["k"] == 2) & (snap["periodo_horizonte"] == "202620")][0]
    if cambio == "nula":
        snap["continua"] = snap["continua"].astype("boolean")
        snap.loc[i, "continua"] = pd.NA
    else:
        snap.loc[i, "estado_muestra"] = cambio
    with pytest.raises(CF.ErrorTodavia, match="todavía no") as e:
        _prep(crudo, snap)
    assert "2027-I" in str(e.value)


def test_rechaza_sin_prueba_y_sin_entrenamiento(crudo):
    snap = crudo[0]
    with pytest.raises(CF.ErrorConfirmacion, match="población de prueba"):
        _prep(crudo, snap[snap["cohorte_anio"] != 2025])
    with pytest.raises(CF.ErrorConfirmacion, match="entrenamiento"):
        _prep(crudo, snap[snap["cohorte_anio"] == 2025])


def test_manifiesto_y_consola_no_revelan_eventos_de_prueba(tmp_path, piloto_congelado, crudo, capsys):
    r = _listo(tmp_path, piloto_congelado, crudo)
    out = capsys.readouterr().out
    man = json.loads((r.datos / CF.NOMBRE_MANIFIESTO).read_text(encoding="utf-8"))
    frame = pd.read_parquet(r.datos / CF.NOMBRE_DATOS)
    assert "2025" in man["n_por_cohorte"] and "2025" not in man["eventos_por_cohorte_entrenamiento"]
    assert man["n_prueba"] == (frame["cohorte_anio"] == 2025).sum() and man["plan_sha256"] == CF._sha_plan(r)
    linea = next(ln for ln in out.splitlines() if "cohorte 2025" in ln)
    assert "eventos" not in linea and f"n={man['n_prueba']}" in linea
    # closed list of keys: a new one (for example an event count of the test cohort) has to be reviewed here
    assert set(man) == {"k", "cohorte_prueba", "horizonte_prueba", "n", "n_prueba", "n_entrenamiento", "n_por_cohorte",
                        "eventos_por_cohorte_entrenamiento", "filas_entrenamiento_excluidas_por_persona", "filas_sin_lateral",
                        "columnas", "columnas_semestre", "plan_sha256", "sha256"}
    assert "eventos" in next(ln for ln in out.splitlines() if "cohorte 2024" in ln)
    assert f"prueba={man['n_prueba']}" in out


def test_congelar_rechaza_repetir_y_resultado_existente(tmp_path, piloto_congelado, crudo):
    r = _listo(tmp_path, piloto_congelado, crudo)
    with pytest.raises(CF.ErrorConfirmacion, match="ya están congelados"):
        CF.congelar(r, lambda: crudo)
    (r.plan_dir / CF.NOMBRE_RESULTADO).write_text("{}", encoding="utf-8")
    with pytest.raises(CF.ErrorUnicaVez, match="única"):
        CF.congelar(r, lambda: crudo)


def test_congelar_no_lee_la_base_si_ya_esta_congelado(tmp_path, piloto_congelado, crudo):
    r = _listo(tmp_path, piloto_congelado, crudo)

    def boom():
        raise AssertionError("no debe leer la base")

    with pytest.raises(CF.ErrorConfirmacion):
        CF.congelar(r, boom)


# ---------------------------------------------------------------------------------------------
# single evaluation
# ---------------------------------------------------------------------------------------------
def test_ejecutar_confirmado_escribe_antes_de_imprimir_y_es_unico(tmp_path, piloto_congelado, crudo, monkeypatch, capsys):
    r = _listo(tmp_path, piloto_congelado, crudo, base_src=BASE, cand_src=SENAL)
    capsys.readouterr()
    vistos = []
    original = CF._imprimir_resultado
    resultado = r.plan_dir / CF.NOMBRE_RESULTADO
    monkeypatch.setattr(CF, "_imprimir_resultado", lambda res: (vistos.append(resultado.exists()), original(res)))
    res = CF.ejecutar(r)
    assert vistos == [True]
    assert res["veredicto"] == "confirmado", res
    guardado = json.loads((r.plan_dir / CF.NOMBRE_RESULTADO).read_text(encoding="utf-8"))
    assert guardado["plan_sha256"] == CF._sha_plan(r) and guardado["datos_sha256"]
    assert guardado["n"] > 0 and 0 < guardado["eventos"] < guardado["n"]
    assert guardado["delta_ap"] > 0 and guardado["ic95_delta_ap"][0] > 0 and guardado["delta_brier"] <= 0
    assert set(guardado["descriptivo_no_decisivo"]["candidato"]) >= {
        "roc_auc", "razon_predicho_observado", "top10_eventos_capturados", "top20_fraccion_de_eventos"}
    assert guardado["diferencias_versiones"] == []
    assert (r.trabajo / CF.NOMBRE_PREDICCIONES).exists()
    assert "confirmación: confirmado" in capsys.readouterr().out
    with pytest.raises(CF.ErrorUnicaVez, match="única"):
        CF.ejecutar(r)


def test_la_unicidad_se_vuelve_a_comprobar_con_el_candado(tmp_path, piloto_congelado, crudo, monkeypatch):
    """Another process finished between the first check and the lock: its result is never overwritten."""
    r = _listo(tmp_path, piloto_congelado, crudo)
    original = CF.verificar_datos

    def otro_termina(*a):
        (r.plan_dir / CF.NOMBRE_RESULTADO).write_text("{}", encoding="utf-8")
        return original(*a)

    monkeypatch.setattr(CF, "verificar_datos", otro_termina)
    with pytest.raises(CF.ErrorUnicaVez, match="única"):
        CF.ejecutar(r)
    assert (r.plan_dir / CF.NOMBRE_RESULTADO).read_text(encoding="utf-8") == "{}"


def test_ejecutar_no_confirmado(tmp_path, piloto_congelado, crudo):
    r = _listo(tmp_path, piloto_congelado, crudo, base_src=SENAL, cand_src=BASE)
    res = CF.ejecutar(r)
    assert res["veredicto"] == "no_confirmado" and res["delta_ap"] <= 0


def test_ejecutar_rechaza_datos_alterados(tmp_path, piloto_congelado, crudo):
    r = _listo(tmp_path, piloto_congelado, crudo)
    with open(r.datos / CF.NOMBRE_DATOS, "ab") as f:
        f.write(b"x")
    with pytest.raises(CF.ErrorConfirmacion, match="manifiesto"):
        CF.ejecutar(r)
    assert not (r.plan_dir / CF.NOMBRE_RESULTADO).exists()


def test_ejecutar_rechaza_datos_congelados_con_otro_plan(tmp_path, piloto_congelado, crudo):
    r = _listo(tmp_path, piloto_congelado, crudo)
    ruta = r.datos / CF.NOMBRE_MANIFIESTO
    man = json.loads(ruta.read_text(encoding="utf-8"))
    ruta.write_text(json.dumps({**man, "plan_sha256": "0" * 64}), encoding="utf-8")
    with pytest.raises(CF.ErrorConfirmacion, match="plan"):
        CF.ejecutar(r)


def test_una_dependencia_nueva_o_quitada_invalida_el_plan(tmp_path, piloto_congelado, monkeypatch):
    r = _piloto(tmp_path, piloto_congelado)
    CF.registrar(r, 3)
    todas = CF.DEPENDENCIAS
    for lista in ((*todas, "models/nuevo.py"), todas[:-1]):
        monkeypatch.setattr(CF, "DEPENDENCIAS", lista)
        with pytest.raises(CF.ErrorPlan, match="commit"):
            CF.verificar_plan(r)


def test_un_fallo_antes_del_resultado_no_deja_predicciones(tmp_path, piloto_congelado, crudo, monkeypatch):
    """The predictions file holds the test labels, so it may only exist once the result does."""
    r = _listo(tmp_path, piloto_congelado, crudo)
    monkeypatch.setattr(CF, "descriptivo", lambda *a: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        CF.ejecutar(r)
    assert not (r.trabajo / CF.NOMBRE_PREDICCIONES).exists() and not (r.plan_dir / CF.NOMBRE_RESULTADO).exists()


def test_ejecutar_sin_datos_congelados(tmp_path, piloto_congelado, crudo):
    r = _listo(tmp_path, piloto_congelado, crudo, congelar=False)
    with pytest.raises(CF.ErrorConfirmacion, match="no están congelados"):
        CF.ejecutar(r)


def test_fallo_del_hijo_no_deja_resultado_no_muestra_metricas_y_se_reintenta(tmp_path, piloto_congelado, crudo, capsys):
    r = _listo(tmp_path, piloto_congelado, crudo, cand_src=FALLA)
    capsys.readouterr()
    with pytest.raises(CF.ErrorHijo, match="reintentar") as e:
        CF.ejecutar(r)
    assert "SECRETO_FILA" not in str(e.value) and "ap=" not in str(e.value)
    assert not (r.plan_dir / CF.NOMBRE_RESULTADO).exists()
    lineas = (r.trabajo / CF.NOMBRE_INTENTOS).read_text(encoding="utf-8").splitlines()
    assert lineas[0] == "fecha\tmodelo\testado" and lineas[1].endswith("linea_base\tok")
    assert lineas[2].endswith("candidato\tfalla")
    assert "SECRETO_FILA" not in capsys.readouterr().out
    (r.plan_dir / "candidato.py").write_text(SENAL, encoding="utf-8")                  # not allowed: the plan notices
    with pytest.raises(CF.ErrorPlan):
        CF.ejecutar(r)


def test_tiempo_agotado_se_puede_reintentar(tmp_path, piloto_congelado, crudo):
    r = _listo(tmp_path, piloto_congelado, crudo)
    r.timeout_s = 0.2
    with pytest.raises(CF.ErrorHijo, match="no terminó"):
        CF.ejecutar(r)
    assert not (r.plan_dir / CF.NOMBRE_RESULTADO).exists()
    r.timeout_s = 120
    assert CF.ejecutar(r)["veredicto"] in ("confirmado", "no_confirmado")
    assert (r.trabajo / CF.NOMBRE_INTENTOS).read_text(encoding="utf-8").count("\n") == 1 + 1 + 2


def test_el_hijo_no_recibe_etiquetas_ni_grupos_ni_horizonte_de_la_prueba(tmp_path, piloto_congelado, crudo, monkeypatch):
    r = _listo(tmp_path, piloto_congelado, crudo)
    entradas = []
    original = E.preparar_entrada

    def espia(frame, sem, f, i, destino):
        original(frame, sem, f, i, destino)
        with open(Path(destino) / f"fold_{i}.pkl", "rb") as fh:
            entradas.append(pickle.load(fh))

    monkeypatch.setattr(E, "preparar_entrada", espia)
    CF.ejecutar(r)
    assert len(entradas) == 2                                                          # baseline and candidate
    for e in entradas:
        xv, tr = e["X_valid"], e["train"]
        assert set(xv["cohorte_anio"]) == {2025} and tr["cohorte_anio"].max() < 2025
        assert not {"y", "grupo", "periodo_horizonte", "es_prueba"} & set(xv.columns)
        assert "periodo_horizonte" not in tr.columns and "es_prueba" not in tr.columns
        assert not set(tr["fila"]) & set(xv["fila"]) and "y" not in e["sem_valid"].columns


def test_una_version_distinta_solo_avisa(tmp_path, piloto_congelado, crudo, monkeypatch, capsys):
    r = _listo(tmp_path, piloto_congelado, crudo)
    capsys.readouterr()
    real = CF.versiones()
    monkeypatch.setattr(CF, "versiones", lambda: {**real, "numpy": "0.0.1"})
    res = CF.ejecutar(r)
    assert res["veredicto"] in ("confirmado", "no_confirmado")
    assert any(d.startswith("numpy") for d in res["diferencias_versiones"])
    assert "AVISO" in capsys.readouterr().out


# ---------------------------------------------------------------------------------------------
# status, rehearsal and CLI
# ---------------------------------------------------------------------------------------------
def test_estado_en_cada_etapa(tmp_path, piloto_congelado, crudo, capsys):
    r = _piloto(tmp_path, piloto_congelado)
    CF.estado(r)
    assert "plan: no registrado" in capsys.readouterr().out
    CF.registrar(r, 3)
    CF.estado(r)
    out = capsys.readouterr().out
    assert "verificado" in out and "no congelados" in out and "pendiente" in out
    CF.congelar(r, lambda: crudo)
    capsys.readouterr()
    CF.estado(r)
    assert "datos: congelados" in capsys.readouterr().out
    CF.ejecutar(r)
    capsys.readouterr()
    CF.estado(r)
    out = capsys.readouterr().out
    assert "veredicto" in out and "eventos" not in out


def _listar(carpeta):
    return sorted(p.as_posix() for p in carpeta.rglob("*")) if carpeta.exists() else []


def test_ensayo_no_escribe_nada_y_solo_dice_ok(tmp_path, capsys):
    base, cand = tmp_path / "base.py", tmp_path / "cand.py"
    base.write_text(BASE, encoding="utf-8")
    cand.write_text(SENAL, encoding="utf-8")
    antes = _listar(E.RAIZ / "artefactos")
    plan_antes = CF.PLAN_DIR_POR_DEFECTO.exists()
    n = CF.ensayo(base, cand, n_por_cohorte=120)
    assert n >= 7 and capsys.readouterr().out == ""
    despues = _listar(E.RAIZ / "artefactos")
    assert antes == despues and CF.PLAN_DIR_POR_DEFECTO.exists() == plan_antes
    assert sorted(p.name for p in tmp_path.iterdir()) == ["base.py", "cand.py"]


def test_main_rechaza_con_codigo_1_y_mensaje(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(CF, "Rutas", lambda: _rutas(tmp_path))
    assert CF.main(["--ejecutar"]) == 1
    assert capsys.readouterr().out.startswith("RECHAZADO (ErrorPlan)")
    assert CF.main(["--estado"]) == 0
    with pytest.raises(SystemExit):
        CF.main(["--registrar"])
    with pytest.raises(SystemExit):
        CF.main([])
