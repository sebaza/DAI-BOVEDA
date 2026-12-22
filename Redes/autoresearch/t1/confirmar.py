"""Single, pre-registered confirmation of the T1 pilot on the virgin cohort 2025 (k = 2).

    python -m autoresearch.t1.confirmar --registrar --candidato N | --congelar | --ejecutar | --ensayo | --estado

Order: ``--registrar`` (needs the exhausted pilot budget; writes ``PLAN.json`` with every decision and hash BEFORE any 2025 label
exists), ``--congelar`` (only once the 2027-I states are loaded and the snapshot is rebuilt, so the labels with horizon 202620 are
observed), ``--ejecutar`` (once: baseline and candidate through the same isolated child as the pilot, labels never reach it).
``--ensayo`` rehearses the whole sequence on synthetic data; ``--estado`` says where things stand.

Nothing here shows or stores outcomes of the test cohort before the single evaluation: the manifest and the console report ``n``
only, ``RESULTADO.json`` is written (atomically) before anything is printed, and ``PLAN.json``/``RESULTADO.json`` hold aggregates
and hashes, never rows.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import importlib.metadata as md
import io
import json
import os
import platform
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from evaluation import metrics as M

from . import congelar as C
from . import evaluar as E
from . import particiones as P
from . import sinteticos as S

RAIZ = E.RAIZ                                                           # Redes/
PLAN_DIR_POR_DEFECTO = Path(__file__).with_name("confirmacion")
COHORTE, K, HORIZONTE = 2025, 2, "202620"
COHORTE_ENTRENAMIENTO_DESDE = P.COHORTE_ENTRENAMIENTO_DESDE            # 2015
N_BOOT = 2000
SEMILLA_BOOT = 20270101
NOMBRE_PLAN, NOMBRE_RESULTADO = "PLAN.json", "RESULTADO.json"
NOMBRE_DATOS, NOMBRE_SEM, NOMBRE_MANIFIESTO = "confirmacion.parquet", "confirmacion_semestres.parquet", "manifiesto.json"
NOMBRE_INTENTOS, NOMBRE_PREDICCIONES = "intentos.tsv", "predicciones.npz"
BIBLIOTECAS = ("numpy", "pandas", "scikit-learn", "catboost", "scipy")
DEPENDENCIAS = (
    "autoresearch/t1/confirmar.py", "autoresearch/t1/evaluar.py", "autoresearch/t1/corredor.py", "autoresearch/t1/particiones.py",
    "autoresearch/t1/congelar.py", "autoresearch/t1/sinteticos.py",
    "models/data.py", "models/logistica.py", "models/catboost_modelo.py", "models/vars_nuevas_data.py",
    "evaluation/metrics.py", "evaluation/metrics_t45.py",
    "pipelines/snapshots/rules.py", "pipelines/snapshots/features.py", "pipelines/snapshots/features_t1_nuevas.py",
    "pipelines/snapshots/features_ramos_basicos.py", "pipelines/snapshots/features_tipo_ramo.py",
    "pipelines/snapshots/malla_avance.py", "pipelines/snapshots/t1.py",
    # first-party modules imported (directly or not) by the files above that shape features, labels or periods
    "pipelines/marts/rules.py", "pipelines/normalize/states.py", "pipelines/normalize/models.py",
    "pipelines/snapshots/features_beneficios.py", "pipelines/snapshots/rules_beneficios.py",
    "pipelines/snapshots/features_variables.py", "pipelines/snapshots/rules_variables.py",
    "pipelines/snapshots/rules_t2.py", "pipelines/snapshots/rules_t3.py",
)
REGLA_TEXTO = ("Confirmed iff the lower bound of the 95 % person-grouped paired bootstrap CI of delta AP (candidate - baseline) "
               "is > 0, the point delta of the Brier score is <= 0 and |ln(E/O)| of the candidate does not exceed the "
               "baseline's by more than the margin (the same three conditions that kept an experiment in the pilot).")


class ErrorPlan(E.ErrorEvaluacion):
    pass


class ErrorConfirmacion(E.ErrorEvaluacion):
    pass


class ErrorTodavia(ErrorConfirmacion):
    pass


class ErrorUnicaVez(E.ErrorEvaluacion):
    pass


class ErrorHijo(E.ErrorEvaluacion):
    pass


class ErrorEnsayo(E.ErrorEvaluacion):
    pass


@dataclass
class Rutas:
    """Every directory and limit is a field so the tests can point it at ``tmp_path``.

    ``raiz`` is where the child runs (and the pilot lock is checked); ``raiz_codigo`` is where the dependencies are hashed."""

    raiz: Path = RAIZ
    salida: Path = C.SALIDA_POR_DEFECTO
    plan_dir: Path = PLAN_DIR_POR_DEFECTO
    datos: Optional[Path] = None
    raiz_codigo: Optional[Path] = None
    timeout_s: float = E.TIMEOUT_S
    n_boot: int = N_BOOT
    max_experimentos: int = E.MAX_EXPERIMENTOS

    def __post_init__(self):
        self.raiz, self.salida, self.plan_dir = Path(self.raiz), Path(self.salida), Path(self.plan_dir)
        self.datos = Path(self.datos) if self.datos else self.salida / "confirmacion" / "datos"
        self.raiz_codigo = Path(self.raiz_codigo) if self.raiz_codigo else self.raiz

    @property
    def trabajo(self) -> Path:
        return self.salida / "confirmacion"

    def ctx(self, piloto: bool = False) -> E.Contexto:
        datos = self.salida / "datos" if piloto else self.datos
        return E.Contexto(datos=datos, salida=self.salida, raiz=self.raiz, n_boot=self.n_boot, timeout_s=self.timeout_s,
                          max_experimentos=self.max_experimentos)


# ---------------------------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------------------------
def _hash(path: Path) -> str:
    return E.hash_bytes(Path(path).read_bytes())


def _escribir_json(ruta: Path, obj: Dict) -> None:
    tmp = ruta.with_name(ruta.name + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, sort_keys=True), encoding="utf-8", newline="\n")
    os.replace(tmp, ruta)


def versiones() -> Dict[str, str]:
    out = {"python": platform.python_version()}
    for lib in BIBLIOTECAS:
        try:
            out[lib] = md.version(lib)
        except md.PackageNotFoundError:
            out[lib] = "no instalado"
    return out


def _dependencias(r: Rutas) -> Dict[str, Path]:
    return {rel: r.raiz_codigo / rel for rel in DEPENDENCIAS}


# ---------------------------------------------------------------------------------------------
# plan: register and verify
# ---------------------------------------------------------------------------------------------
def _publicar_plan(r: Rutas, cand: Dict, base: Dict, validacion: Dict) -> Dict:
    """Copies both sources to ``plan_dir`` and writes ``PLAN.json`` atomically LAST."""
    dep = _dependencias(r)
    faltan = [rel for rel, p in dep.items() if not p.exists()]
    if faltan:
        raise ErrorPlan(f"faltan dependencias de código para el plan: {faltan}")
    r.plan_dir.mkdir(parents=True, exist_ok=True)
    (r.plan_dir / "candidato.py").write_bytes(cand["fuente"])
    (r.plan_dir / "linea_base.py").write_bytes(base["fuente"])
    plan = {
        "version_plan": 1, "fecha_registro": dt.date.today().isoformat(),
        "candidato": {"id": cand["id"], "sha256": E.hash_bytes(cand["fuente"]), "archivo": "candidato.py"},
        "linea_base": {"id": base["id"], "sha256": E.hash_bytes(base["fuente"]), "archivo": "linea_base.py"},
        "poblacion": {"cohorte": COHORTE, "k": K, "periodo_horizonte": HORIZONTE,
                      "nota": "second-semester admissions close a year later and are excluded"},
        "entrenamiento": (f"observed k={K} rows of cohorts {COHORTE_ENTRENAMIENTO_DESDE}..{COHORTE - 1} whose "
                          "periodo_horizonte <= the minimum periodo_corte of the test rows, minus every person in the test set"),
        "metrica": "ap", "regla_decision": {"texto": REGLA_TEXTO, "margen_eo": E.MARGEN_EO, "ic": 0.95},
        "n_boot": N_BOOT, "semillas": {"bootstrap": SEMILLA_BOOT, "modelo": E.SEMILLA_MODELO, "codigos": C.SEMILLA_CODIGOS},
        "dependencias": {rel: _hash(p) for rel, p in dep.items()}, "versiones": versiones(), "validacion": validacion,
    }
    _escribir_json(r.plan_dir / NOMBRE_PLAN, plan)
    return plan


def registrar(r: Rutas, n: int) -> Dict:
    if (r.plan_dir / NOMBRE_PLAN).exists():
        raise ErrorPlan("ya hay un plan registrado: el registro es único y no se reescribe")
    ctx = r.ctx(piloto=True)
    E.verificar_bloqueo(ctx)
    sobran = E.presupuesto_restante(ctx)
    if sobran:
        raise ErrorPlan(f"el presupuesto del piloto no está agotado (restan {sobran}): la confirmación se registra al terminar")
    filas = {f["id"]: f for f in E.leer_libro(ctx)}
    if n < 1 or filas.get(str(n), {}).get("estado") not in ("conserva", "descarta"):
        raise ErrorPlan(f"el experimento {n} no existe en el libro con estado conserva/descarta")
    if filas.get("0", {}).get("estado") != "linea_base":
        raise ErrorPlan("el libro no tiene la línea base (experimento 0)")
    out = {}
    for clave, i in (("candidato", n), ("linea_base", 0)):
        base = r.salida / "experimentos" / f"{i:03d}"
        if not base.with_suffix(".json").exists() or not base.with_suffix(".py").exists():
            raise ErrorPlan(f"faltan los archivos archivados del experimento {i}")
        fuente = base.with_suffix(".py").read_bytes()
        if E.hash_bytes(fuente)[:12] != filas[str(i)]["sha256_12"]:
            raise ErrorPlan(f"el código archivado del experimento {i} no coincide con el hash del libro")
        violaciones = E.revisar_fuente(fuente.decode("utf-8"))
        if violaciones:
            raise E.ErrorGuardia("; ".join(violaciones))
        met = json.loads(base.with_suffix(".json").read_text(encoding="utf-8"))
        out[clave] = {"id": i, "fuente": fuente, "validacion": {k: met[k] for k in ("ap_media", "brier_media", "eo_media")}}
    return _publicar_plan(r, out["candidato"], out["linea_base"],
                          {c: out[c]["validacion"] for c in ("candidato", "linea_base")})


def verificar_plan(r: Rutas) -> Dict:
    """Plan intact: every dependency, the candidate and the baseline hash as registered. Returns the plan."""
    ruta = r.plan_dir / NOMBRE_PLAN
    if not ruta.exists():
        raise ErrorPlan("no hay plan registrado: ejecute --registrar primero")
    plan = json.loads(ruta.read_text(encoding="utf-8"))
    distintos = sorted(set(plan["dependencias"]) ^ set(DEPENDENCIAS))
    for rel, esperado in plan["dependencias"].items():
        p = r.raiz_codigo / rel
        if not p.exists() or _hash(p) != esperado:
            distintos.append(rel)
    for clave in ("candidato", "linea_base"):
        p = r.plan_dir / plan[clave]["archivo"]
        if not p.exists() or _hash(p) != plan[clave]["sha256"]:
            distintos.append(f"{clave} ({plan[clave]['archivo']})")
    if distintos:
        raise ErrorPlan(f"el código no coincide con el plan registrado: {sorted(set(distintos))}. Ejecute desde el commit en "
                        "el que se registró el plan; no vuelva a registrar.")
    return plan


def _sha_plan(r: Rutas) -> str:
    return _hash(r.plan_dir / NOMBRE_PLAN)


# ---------------------------------------------------------------------------------------------
# freeze (pure part + tiny I/O)
# ---------------------------------------------------------------------------------------------
def preparar_confirmacion(snap: pd.DataFrame, sem: pd.DataFrame, ramos: pd.DataFrame, tipo: pd.DataFrame,
                          semilla: int = C.SEMILLA_CODIGOS) -> Tuple[pd.DataFrame, pd.DataFrame, Dict]:
    """Pure part of the confirmation freeze: ``(frame, semestres, resumen)``. The test rows are those of cohort 2025, k=2 and
    horizon 202620; they are checked for completeness BEFORE any filter on ``estado_muestra``: a censored row is never silent."""
    k2 = snap["k"] == K
    prueba = k2 & (snap["cohorte_anio"] == COHORTE) & (snap["periodo_horizonte"] == HORIZONTE)
    p = snap.loc[prueba]
    if p.empty:
        raise ErrorConfirmacion(f"no hay filas de la población de prueba (cohorte {COHORTE}, k={K}, horizonte {HORIZONTE})")
    pendientes = int(((p["estado_muestra"] != "observada") | p["continua"].isna()).sum())
    if pendientes:
        raise ErrorTodavia(f"todavía no: {pendientes} de {len(p)} filas de la población de prueba no tienen etiqueta observada. "
                           "Las etiquetas con horizonte 202620 existen solo cuando los estados de 2027-I están cargados y el "
                           "snapshot se reconstruyó; hágalo y vuelva a ejecutar --congelar.")
    corte = p["periodo_corte"].min()
    ent_base = (k2 & snap["cohorte_anio"].between(COHORTE_ENTRENAMIENTO_DESDE, COHORTE - 1)
                & (snap["estado_muestra"] == "observada") & snap["continua"].notna() & (snap["periodo_horizonte"] <= corte))
    ent = ent_base & ~snap["persona_key"].isin(p["persona_key"])
    if not ent.any():
        raise ErrorConfirmacion("no hay filas de entrenamiento observadas antes del primer corte de la prueba")
    s = snap.loc[prueba | ent].copy()
    if s["episodio_id"].duplicated().any():
        raise ErrorConfirmacion("episodio_id repetido dentro de un mismo k")
    sin_lateral = {nombre: int((~s["episodio_id"].isin(lado.loc[lado["k"] == K, "episodio_id"])).sum())
                   for nombre, lado in (("ramos_basicos", ramos), ("tipo_ramo", tipo))}
    s = C._unir_uno_a_uno(s, ramos, list(C.D.RAMOS_NUM), "snapshot_ramos_basicos_t1")
    s = C._unir_uno_a_uno(s, tipo, list(C.D.TIPO_NUM), "snapshot_tipo_ramo_t1")
    s["y"] = (~s["continua"].astype(bool)).astype("int8")

    rng = np.random.default_rng(semilla)
    llaves = pd.unique(s["persona_key"])
    s["grupo"] = s["persona_key"].map(dict(zip(llaves, rng.permutation(len(llaves))))).astype("int64")
    s["fila"] = rng.permutation(len(s)).astype("int64")
    ids_fila = dict(zip(s["episodio_id"], s["fila"]))
    faltan = [c for c in [*C.IDENTIFICADORES[2:], *C.columnas_candidatas()] if c not in s.columns]
    if faltan:
        raise ErrorConfirmacion(f"faltan columnas en el snapshot: {faltan}")
    frame = s[[*C.IDENTIFICADORES, *C.columnas_candidatas()]].sort_values("fila").reset_index(drop=True)

    t = sem.loc[sem["episodio_id"].isin(ids_fila) & (sem["j"] <= K)].copy()
    t["fila"] = t["episodio_id"].map(ids_fila).astype("int64")
    t = t.drop(columns=["episodio_id"]).sort_values(["fila", "j"]).reset_index(drop=True)
    if len(t) != K * len(frame) or t.duplicated(["fila", "j"]).any():
        raise ErrorConfirmacion("la tabla de semestres no tiene exactamente k filas por episodio")
    prohibidas = (C.D.FORBIDDEN - {"periodo_horizonte"}) & (set(frame.columns) | set(t.columns))
    if prohibidas:
        raise ErrorConfirmacion(f"columnas prohibidas en el congelado: {sorted(prohibidas)}")

    es_prueba = frame["cohorte_anio"] == COHORTE
    n_por = frame.groupby("cohorte_anio").size()
    ev = frame.loc[~es_prueba].groupby("cohorte_anio")["y"].sum()                # training only: test outcomes stay unseen
    resumen = {"k": K, "cohorte_prueba": COHORTE, "horizonte_prueba": HORIZONTE, "n": int(len(frame)),
               "n_prueba": int(es_prueba.sum()), "n_entrenamiento": int((~es_prueba).sum()),
               "n_por_cohorte": {str(a): int(v) for a, v in n_por.items()},
               "eventos_por_cohorte_entrenamiento": {str(a): int(v) for a, v in ev.items()},
               "filas_entrenamiento_excluidas_por_persona": int(ent_base.sum() - ent.sum()),
               "filas_sin_lateral": sin_lateral, "columnas": list(frame.columns), "columnas_semestre": list(t.columns)}
    return frame, t, resumen


def leer_db() -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """The only database access: same read-only session and tables as ``congelar.congelar``."""
    from models import vars_nuevas_data as VD
    from models.data import cargar_desde_db
    from pipelines.common.db import dev_connection

    conn = dev_connection()
    try:
        conn.read_only = True
        snap, sem = cargar_desde_db(conn)
        ramos = VD._leer(conn, "SELECT * FROM neural_mart.snapshot_ramos_basicos_t1 ORDER BY 1, 2")
        tipo = VD._leer(conn, "SELECT * FROM neural_mart.snapshot_tipo_ramo_t1 ORDER BY 1, 2")
    finally:
        conn.close()
    return snap, sem, ramos, tipo


def _exigir_unica(r: Rutas) -> None:
    if (r.plan_dir / NOMBRE_RESULTADO).exists():
        raise ErrorUnicaVez("la confirmación ya se hizo; es única")


def congelar(r: Rutas, lector: Callable = leer_db) -> Dict:
    verificar_plan(r)
    _exigir_unica(r)
    if (r.datos / NOMBRE_MANIFIESTO).exists():
        raise ErrorConfirmacion("los datos de la confirmación ya están congelados")
    frame, t, resumen = preparar_confirmacion(*lector())
    r.datos.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(r.datos / NOMBRE_DATOS, index=False, engine="pyarrow")
    t.to_parquet(r.datos / NOMBRE_SEM, index=False, engine="pyarrow")
    man = {**resumen, "plan_sha256": _sha_plan(r),
           "sha256": {n: C._sha256(r.datos / n) for n in (NOMBRE_DATOS, NOMBRE_SEM)}}
    _escribir_json(r.datos / NOMBRE_MANIFIESTO, man)
    _imprimir_congelado(man)
    return man


def _imprimir_congelado(man: Dict) -> None:
    print(f"congelado k={man['k']} n={man['n']} (entrenamiento={man['n_entrenamiento']}, prueba={man['n_prueba']})")
    print(f"  filas sin datos en tablas laterales: {man['filas_sin_lateral']}")
    for a in sorted(man["n_por_cohorte"]):
        ev = man["eventos_por_cohorte_entrenamiento"].get(a)
        print(f"  cohorte {a}: n={man['n_por_cohorte'][a]}" + ("" if ev is None else f" eventos={ev}"))


def verificar_datos(r: Rutas, plan_sha: str) -> Dict:
    ruta = r.datos / NOMBRE_MANIFIESTO
    if not ruta.exists():
        raise ErrorConfirmacion("los datos no están congelados: ejecute --congelar primero")
    man = json.loads(ruta.read_text(encoding="utf-8"))
    malos = [n for n, h in man["sha256"].items() if not (r.datos / n).exists() or C._sha256(r.datos / n) != h]
    if malos or man.get("plan_sha256") != plan_sha:
        raise ErrorConfirmacion(f"los datos congelados no coinciden con su manifiesto o con el plan: {malos or ['plan']}")
    return man


# ---------------------------------------------------------------------------------------------
# the single evaluation
# ---------------------------------------------------------------------------------------------
def _registrar_intento(r: Rutas, modelo: str, estado: str) -> None:
    r.trabajo.mkdir(parents=True, exist_ok=True)
    ruta = r.trabajo / NOMBRE_INTENTOS
    nuevo = not ruta.exists()
    with open(ruta, "a", encoding="utf-8", newline="\n") as fh:
        if nuevo:
            fh.write("fecha\tmodelo\testado\n")
        fh.write(f"{dt.datetime.now().isoformat(timespec='seconds')}\t{modelo}\t{estado}\n")


def descriptivo(y: np.ndarray, p: np.ndarray) -> Dict:
    """Descriptive only, never part of the decision."""
    out = {"roc_auc": float(roc_auc_score(y, p)), "razon_predicho_observado": float(p.mean() / y.mean())}
    for f in (0.10, 0.20):
        hits = int(y[M.top_k_indices(p, f)].sum())
        out[f"top{int(f * 100)}_eventos_capturados"] = hits
        out[f"top{int(f * 100)}_fraccion_de_eventos"] = hits / int(y.sum())
    return out


def _diferencias_versiones(plan: Dict, ahora: Dict) -> List[str]:
    return [f"{k}: plan={plan['versiones'].get(k)} ahora={ahora.get(k)}" for k in sorted(set(plan["versiones"]) | set(ahora))
            if plan["versiones"].get(k) != ahora.get(k)]


def ejecutar(r: Rutas) -> Dict:
    _exigir_unica(r)
    plan = verificar_plan(r)
    man = verificar_datos(r, _sha_plan(r))
    ctx = r.ctx()
    with E.uso_exclusivo(ctx):
        _exigir_unica(r)                                                          # again: another run may have just finished
        frame, sem = pd.read_parquet(r.datos / NOMBRE_DATOS), pd.read_parquet(r.datos / NOMBRE_SEM)
        es_prueba = (frame["cohorte_anio"] == COHORTE).to_numpy()                 # derived, never a column of the child's inputs
        fold = P.Fold(COHORTE, np.flatnonzero(~es_prueba), np.flatnonzero(es_prueba))
        tr, va = frame.iloc[fold.idx_train], frame.iloc[fold.idx_valid]
        if (tr["periodo_horizonte"].max() > va["periodo_corte"].min() or set(tr["grupo"]) & set(va["grupo"])
                or tr["y"].nunique() < 2 or va["y"].nunique() < 2):
            raise ErrorConfirmacion("la partición no cumple el embargo, la exclusión de personas o las dos clases")
        r.trabajo.mkdir(parents=True, exist_ok=True)
        preds = {}
        for modelo, clave in (("linea_base", "linea_base"), ("candidato", "candidato")):
            try:
                est, nota, ps = E.predecir_folds(ctx, r.plan_dir / plan[clave]["archivo"], frame, sem, [fold],
                                                 r.trabajo / f"hijo_{modelo}.log")
            except OSError:                # Windows: a killed child may still hold its input while the temp dir is removed
                est, nota, ps = "falla", "el proceso hijo no liberó sus archivos (probable tiempo agotado)", []
            _registrar_intento(r, modelo, est)
            if est != "ok":
                raise ErrorHijo(f"el modelo '{modelo}' no terminó ({est}: {nota}); no se calculó ninguna métrica "
                                f"y no se escribió resultado. Puede reintentar --ejecutar (intentos en {NOMBRE_INTENTOS}).")
            preds[modelo] = ps[0]
        y, g = va["y"].to_numpy(), va["grupo"].to_numpy()
        pc, pb = preds["candidato"], preds["linea_base"]
        sc, sb = E.puntuar([y], [pc]), E.puntuar([y], [pb])
        bs = E.bootstrap_pareado([y], [g], [pc], [pb], r.n_boot, SEMILLA_BOOT)
        d_ap, d_br = sc["ap_media"] - sb["ap_media"], sc["brier_media"] - sb["brier_media"]
        dec, nota = E.decidir(bs["ic_lo"], bs["ic_hi"], d_br, bs["brier_ic_hi"], sc["eo_media"], sb["eo_media"])
        memoria = io.BytesIO()                                       # it holds the labels: on disk only after the result
        np.savez(memoria, y=y, grupo=g, candidato=pc, linea_base=pb)
        ahora = versiones()
        dif = _diferencias_versiones(plan, ahora)
        res = {
            "version_resultado": 1, "fecha": dt.date.today().isoformat(),
            "plan_sha256": _sha_plan(r), "datos_sha256": man["sha256"],
            "n": int(len(y)), "eventos": int(y.sum()),
            "candidato": {"id": plan["candidato"]["id"], "sha256": plan["candidato"]["sha256"], "ap": sc["ap_media"],
                          "brier": sc["brier_media"], "abs_ln_eo": sc["eo_media"]},
            "linea_base": {"id": plan["linea_base"]["id"], "sha256": plan["linea_base"]["sha256"], "ap": sb["ap_media"],
                           "brier": sb["brier_media"], "abs_ln_eo": sb["eo_media"]},
            "delta_ap": d_ap, "ic95_delta_ap": [bs["ic_lo"], bs["ic_hi"]], "delta_brier": d_br,
            "ic95_delta_brier": [bs["brier_ic_lo"], bs["brier_ic_hi"]], "remuestreos_validos": bs["n_validos"],
            "veredicto": "confirmado" if dec == "conserva" else "no_confirmado", "nota": nota,
            "descriptivo_no_decisivo": {"aviso": "descriptive only: not part of the decision rule",
                                        "candidato": descriptivo(y, pc), "linea_base": descriptivo(y, pb)},
            "versiones": {"plan": plan["versiones"], "ahora": ahora}, "diferencias_versiones": dif,
            "predicciones_sha256": hashlib.sha256(memoria.getvalue()).hexdigest(),
        }
        _escribir_json(r.plan_dir / NOMBRE_RESULTADO, res)                       # written BEFORE anything is printed
        (r.trabajo / NOMBRE_PREDICCIONES).write_bytes(memoria.getvalue())
    _imprimir_resultado(res)
    return res


def _imprimir_resultado(res: Dict) -> None:
    for d in res["diferencias_versiones"]:
        print(f"AVISO: versión distinta de la registrada en el plan ({d})")
    c, b = res["candidato"], res["linea_base"]
    print(f"confirmación: {res['veredicto']}" + (f" ({res['nota']})" if res["nota"] else ""))
    print(f"  n={res['n']} eventos={res['eventos']}")
    print(f"  candidato: ap={c['ap']:.4f} brier={c['brier']:.4f} |ln E/O|={c['abs_ln_eo']:.4f}")
    print(f"  linea base: ap={b['ap']:.4f} brier={b['brier']:.4f} |ln E/O|={b['abs_ln_eo']:.4f}")
    lo, hi = res["ic95_delta_ap"]
    print(f"  delta_ap={res['delta_ap']:+.4f} IC95=[{lo:+.4f}, {hi:+.4f}]  delta_brier={res['delta_brier']:+.5f}")
    print(f"  resultado en {NOMBRE_RESULTADO} (métricas descriptivas no decisivas incluidas)")


# ---------------------------------------------------------------------------------------------
# status
# ---------------------------------------------------------------------------------------------
def estado(r: Rutas) -> None:
    if not (r.plan_dir / NOMBRE_PLAN).exists():
        print("plan: no registrado")
    else:
        try:
            plan = verificar_plan(r)
            print(f"plan: registrado el {plan['fecha_registro']} (candidato {plan['candidato']['id']} contra línea base "
                  f"{plan['linea_base']['id']}) y verificado")
        except ErrorPlan as e:
            print(f"plan: registrado pero NO verificado ({e})")
    print("datos: " + ("congelados" if (r.datos / NOMBRE_MANIFIESTO).exists() else "no congelados"))
    if (r.plan_dir / NOMBRE_RESULTADO).exists():
        res = json.loads((r.plan_dir / NOMBRE_RESULTADO).read_text(encoding="utf-8"))
        print(f"resultado: escrito el {res['fecha']}, veredicto {res['veredicto']}")
    else:
        print("resultado: pendiente (hasta entonces no se muestra ningún evento de la cohorte de prueba)")


# ---------------------------------------------------------------------------------------------
# dress rehearsal on synthetic data
# ---------------------------------------------------------------------------------------------
def crudo_desplazado(n_por_cohorte: int = 200, semilla: int = 0, anios: int = 2):
    """Synthetic raw tables (``sinteticos`` stops at cohort 2023) with every year moved ``anios`` forward: cohorts 2017-2025."""
    snap, sem, ramos, tipo = S.generar_crudo(n_por_cohorte, semilla)
    for c in ("periodo_admision", "periodo_corte", "periodo_horizonte"):
        snap[c] = snap[c].map(lambda v: f"{int(v[:4]) + anios}{v[4:]}")
    snap["cohorte_anio"] = snap["cohorte_anio"] + anios
    return snap, sem, ramos, tipo


def _ok(cond: bool, mensaje: str, n: List[int]) -> None:
    if not cond:
        raise ErrorEnsayo(f"el ensayo falló: {mensaje}")
    n[0] += 1


def ensayo(base: Optional[Path] = None, candidato: Optional[Path] = None, n_por_cohorte: int = 200) -> int:
    """Whole sequence on synthetic data in a temporary directory; returns the number of checks passed. Nothing is kept."""
    if base is None or candidato is None:
        reg = PLAN_DIR_POR_DEFECTO
        existe = (reg / NOMBRE_PLAN).exists()
        base, candidato = (reg / "linea_base.py", reg / "candidato.py") if existe else (E.ENTRENAR_POR_DEFECTO,) * 2
    n = [0]
    crudo = crudo_desplazado(n_por_cohorte)
    with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
        r = Rutas(raiz=RAIZ, salida=Path(tmp) / "salida", plan_dir=Path(tmp) / "plan", n_boot=200, timeout_s=600)
        _publicar_plan(r, {"id": 0, "fuente": Path(candidato).read_bytes()}, {"id": 0, "fuente": Path(base).read_bytes()}, {})
        _ok(verificar_plan(r)["metrica"] == "ap", "el plan no se verifica", n)
        snap = crudo[0].copy()
        snap.loc[snap["cohorte_anio"] == COHORTE, "estado_muestra"] = "censurada"
        with contextlib.suppress(ErrorTodavia):
            preparar_confirmacion(snap, *crudo[1:])
            raise ErrorEnsayo("el ensayo falló: una etiqueta censurada no fue rechazada")
        n[0] += 1
        man = congelar(r, lambda: crudo)
        _ok(man["n_prueba"] > 0 and str(COHORTE) not in man["eventos_por_cohorte_entrenamiento"], "eventos de prueba", n)
        frame = pd.read_parquet(r.datos / NOMBRE_DATOS)
        _ok(set(frame.loc[frame["cohorte_anio"] == COHORTE, "periodo_admision"].str[4:]) == {"10"}, "admisiones de 2025-II", n)
        with contextlib.suppress(ErrorConfirmacion):
            congelar(r, lambda: crudo)
            raise ErrorEnsayo("el ensayo falló: se congeló dos veces")
        n[0] += 1
        res = ejecutar(r)
        _ok(res["veredicto"] in ("confirmado", "no_confirmado") and (r.plan_dir / NOMBRE_RESULTADO).exists(), "sin resultado", n)
        with contextlib.suppress(ErrorUnicaVez):
            ejecutar(r)
            raise ErrorEnsayo("el ensayo falló: se ejecutó dos veces")
        n[0] += 1
    return n[0]


# ---------------------------------------------------------------------------------------------
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Confirmación única del piloto T1 (cohorte 2025, k=2)")
    g = ap.add_mutually_exclusive_group(required=True)
    for nombre in ("registrar", "congelar", "ejecutar", "ensayo", "estado"):
        g.add_argument(f"--{nombre}", action="store_true")
    ap.add_argument("--candidato", type=int, help="id del experimento a confirmar (solo con --registrar)")
    args = ap.parse_args(argv)
    if args.registrar and args.candidato is None:
        ap.error("--registrar requiere --candidato N")
    r = Rutas()
    try:
        if args.registrar:
            plan = registrar(r, args.candidato)
            print(f"plan registrado: candidato {plan['candidato']['id']} contra línea base {plan['linea_base']['id']} "
                  f"({plan['fecha_registro']}); confirme el plan en git antes de congelar")
        elif args.congelar:
            congelar(r)
        elif args.ejecutar:
            ejecutar(r)
        elif args.ensayo:
            print(f"ensayo: ok ({ensayo()} verificaciones)")
        else:
            estado(r)
    except E.ErrorEvaluacion as e:
        print(f"RECHAZADO ({type(e).__name__}): {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
