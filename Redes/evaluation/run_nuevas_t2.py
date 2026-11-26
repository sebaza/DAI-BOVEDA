"""T2 ablation of the new variables of 18-11-2026 (P117-P127) under the selection rule D114 (docs/09_benchmark_t2.md section 14).

``python -m evaluation.run_nuevas_t2`` trains CatBoost (3 seeds) and the logistic regression on the kept feature set ``c`` plus the new
variables (the student's average in the courses of the same department and the performance of the previous regular semester) and one
CatBoost per block (diagnostic). The kept model (``cb_c``) is NOT retrained: its saved predictions are read (and checked against the
rows of the snapshot), so the comparison is against the exact model that is published.

Decision (D114): chosen on VALID with AP; a candidate replaces ``cb_c`` only if the paired valid difference (cluster bootstrap by
student-period, the one of the T2 benchmark) has an interval that excludes 0 in its favour; ties keep the simpler model; test and
posterior only confirm. Writes AGGREGATES to ``artefactos/resultados_t2_nuevas.json`` and predictions to ``artefactos/preds/t2_nuevas_*.npz``
(gitignored). The files of the kept model are not touched.

``--conjunto c_nuevas+ramos_basicos`` (24-11-2026): the candidates are CatBoost and the logistic regression on the kept set ``c_nuevas``
plus the basic-science family of the course (one-hot) and the student's earlier record in that family (side table
``snapshot_ramos_basicos_t2`` of migration 037); they are compared with the SAVED predictions of the kept ``cb_c_nuevas`` under the same
D114 rule. Outputs ``resultados_t2_ramos_basicos.json`` and ``preds/t2_ramos_basicos_*.npz``. ``--muestra N`` trains on 1/N of the
TRAIN persons (smoke runs; valid / test / posterior stay whole) and ``--salida NAME`` names both outputs (``preds/NAME_*.npz``).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from typing import Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from models import logistica, seguimiento as S, t2_data as TD
from pipelines.snapshots import features_t2 as F2
from . import metrics_t2 as M2
from .run_t2 import CB_PARAMS, SEMILLAS, SPLITS_EVAL, cb_ajustar, cb_predecir, ram_pico_mb

KEPT = "cb_c"
PRIMARIOS = ("lr_c_nuevas", "cb_c_nuevas")
SIMPLICIDAD = {"lr": 0, "cb": 1}
BLOQUES_T2 = {"depto": ["prom_depto", "n_depto", "dif_prom_depto"], "semprev": ["prom_sem_prev", "tasa_sem_prev"]}
KEPT_RAMOS = "cb_c_nuevas"
PRIMARIOS_RAMOS = ("lr_c_nuevas_ramos_basicos", "cb_c_nuevas_ramos_basicos")
# course-type groups (24-11-2026, migration 038): the kept set + the group signals, alone and together with the basic-science ones
CONJUNTOS_TIPO = {"c_nuevas+tipo_ramo": {"nombre": "c_nuevas_tipo_ramo", "salida": "resultados_t2_tipo_ramo", "ramos": False},
                  "c_nuevas+ramos_basicos+tipo_ramo": {"nombre": "c_nuevas_ramos_basicos_tipo_ramo",
                                                       "salida": "resultados_t2_ramos_basicos_tipo_ramo", "ramos": True}}


def primarios_tipo(nombre: str) -> tuple:
    return (f"lr_{nombre}", f"cb_{nombre}")


def pares_tipo(nombre: str) -> List:
    lr, cb = primarios_tipo(nombre)
    return [(lr, KEPT_RAMOS), (cb, KEPT_RAMOS), (lr, "lr_c_nuevas"), (cb, lr), (KEPT_RAMOS, "baseline")]


PARES_RAMOS = [(c, KEPT_RAMOS) for c in PRIMARIOS_RAMOS] + [("lr_c_nuevas_ramos_basicos", "lr_c_nuevas"),
                                                            ("cb_c_nuevas_ramos_basicos", "lr_c_nuevas_ramos_basicos"),
                                                            (KEPT_RAMOS, "baseline")]


def prefijo_preds(salida: str) -> str:
    """``t2_nuevas`` for the earlier run (its files keep their names), else the output name without ``resultados_``."""
    if salida == "resultados_t2_nuevas":
        return "t2_nuevas"
    return salida[len("resultados_"):] if salida.startswith("resultados_") else salida


def submuestra_train(parts: Dict[str, pd.DataFrame], muestra: Optional[int]) -> Dict[str, pd.DataFrame]:
    if not muestra:
        return parts
    tr = parts["train"]
    pers = tr["persona_key"].drop_duplicates().sample(frac=1 / muestra, random_state=0)
    return {**parts, "train": tr.loc[tr["persona_key"].isin(set(pers))].reset_index(drop=True)}


def unir_ramos(df: pd.DataFrame, ramos: pd.DataFrame) -> pd.DataFrame:
    """Left merge of the T2 basic-science signals by attempt; rows and order kept."""
    from pipelines.snapshots import features_ramos_basicos as RB

    out = df.merge(ramos[["intento_id", *RB.COLS_T2]], on="intento_id", how="left", validate="one_to_one")
    if len(out) != len(df):
        raise ValueError("the merge of the basic-science signals changed the number of rows")
    for c in RB.COLS_T2:
        out[c] = out[c].astype("float32")
    return out


def decision_d114(ev_valid: Dict, kept: str, candidatos: Sequence[str]) -> Dict:
    """D114 on valid (``metrics_t2.bootstrap`` output: paired differences are ``__delta__a__b``)."""
    filas = []
    for c in candidatos:
        d = ev_valid[f"__delta__{c}__{kept}"]["ap"]
        filas.append({"modelo": c, "ap_valid": ev_valid[c]["ap"]["punto"], "delta_ap": d["punto"], "lo": d["lo"], "hi": d["hi"],
                      "ic_excluye_cero_a_favor": bool(d["lo"] > 0)})
    elegibles = [f for f in filas if f["ic_excluye_cero_a_favor"]]
    if not elegibles:
        return {"kept": kept, "decision": "se_conserva", "modelo": kept, "candidatos": filas}
    mejor = sorted(elegibles, key=lambda f: (-round(f["ap_valid"], 6), SIMPLICIDAD[f["modelo"][:2]]))[0]
    return {"kept": kept, "decision": "reemplaza", "modelo": mejor["modelo"], "candidatos": filas}


def fusionar_resultados(prev: Dict, nuevo: Dict, modelos: Sequence[str], extras: Dict[str, Dict], kept: str = KEPT,
                        registro: str = "adopcion_d114_nuevas", motivo: Optional[str] = None, tol: float = 1e-9) -> Dict:
    """Copy of ``resultados_t2.json`` (``prev``) with ``modelos`` added from ``resultados_t2_nuevas.json`` (``nuevo``): their metrics with
    intervals, the paired differences of the pairs of ``nuevo`` that involve them, calibration, subgroups, AP by period, info and times.

    The bootstrap of both runs uses the same seed, number of replicates and groups, and its draws do not depend on the set of models,
    so the kept model must reproduce its own entries exactly; if not, nothing is merged (``RuntimeError``).
    ``kept`` is the reference model of ``nuevo`` (``cb_c`` for the D118 run, ``cb_c_nuevas`` for the course-type run); a pair whose
    other end is not in ``prev`` or in ``modelos`` is left out. ``tol`` is the largest difference of the kept model's interval between the two runs
    (the course-type run reads the kept model from float32 files: ~1e-7). The adoption is recorded under ``registro`` (``motivo`` says why).
    """
    import copy

    out = copy.deepcopy(prev)
    ev, evn = out["evaluacion"], nuevo["evaluacion"]
    for sp in SPLITS_EVAL:
        a, b = ev[sp][kept]["ap"], evn[sp][kept]["ap"]
        if any(abs(a[k] - b[k]) > tol for k in ("punto", "lo", "hi")):
            raise RuntimeError(f"the kept model does not reproduce its {sp} interval; the two runs are not comparable")
    pares = [tuple(p) for p in evn["pares"] if (p[0] in modelos or p[1] in modelos)
             and all(x in modelos or x in ev["valid"] for x in p)]
    for sp in SPLITS_EVAL:
        for m in modelos:
            ev[sp][m] = evn[sp][m]
        for a_, b_ in pares:
            clave = f"__delta__{a_}__{b_}"
            if clave in evn[sp]:
                ev[sp][clave] = evn[sp][clave]
    ev["pares"] = [list(p) for p in dict.fromkeys([tuple(p) for p in ev.get("pares", [])] + pares)]
    for bloque, por_modelo in extras.items():
        ev.setdefault(bloque, {}).update(por_modelo)
    for m in modelos:
        out["info"][m] = nuevo["info"][m]
        if m in (nuevo.get("tiempos_s") or {}):
            out["tiempos_s"][m] = nuevo["tiempos_s"][m]
    out[registro] = {"modelos": list(modelos), "decision": evn["d114"], "snapshot_hash": nuevo["snapshot_hash"],
                     **({"motivo": motivo} if motivo else {})}
    return out


def _adoptar(log, origen: str, prefijo: str, modelos: Sequence[str], kept: str, registro: str, motivo: Optional[str],
             copias: str, tol: float = 1e-9) -> None:
    """Merges ``modelos`` of the results file ``origen`` (and their arrays of ``preds/<prefijo>_*.npz``) into ``resultados_t2.json`` and
    ``preds/t2_*.npz``; the originals go to ``artefactos/<copias>/``, the arrays of the other models are copied unchanged."""
    import shutil
    from pipelines.common.db import dev_connection
    from . import run_t2 as R

    ev = json.loads((S.ARTEFACTOS / f"{origen}.json").read_text(encoding="utf-8"))
    prev_json = S.ARTEFACTOS / "resultados_t2.json"
    prev = json.loads(prev_json.read_text(encoding="utf-8"))
    with dev_connection() as conn:
        parts = TD.particion(TD.cargar(conn))
    nuevas = {sp: np.load(S.ARTEFACTOS / "preds" / f"{prefijo}_{sp}.npz") for sp in SPLITS_EVAL}
    previas = {sp: np.load(S.ARTEFACTOS / "preds" / f"t2_{sp}.npz") for sp in SPLITS_EVAL}
    for sp in SPLITS_EVAL:
        for z in (nuevas[sp], previas[sp]):
            if not np.array_equal(z["intento_id"], parts[sp]["intento_id"].to_numpy()):
                raise RuntimeError(f"the predictions of {sp} do not match the snapshot rows")
    yte = parts["test"]["y"].to_numpy()
    per = parts["test"]["periodo"].astype(str).to_numpy()
    from sklearn.metrics import average_precision_score
    extras = {"calibracion_test": {}, "subgrupos_test": {}, "ap_por_periodo_test": {}}
    for m in modelos:
        p = nuevas["test"][m].astype("float64")
        extras["calibracion_test"][m] = M2.tabla_confiabilidad(yte, p)
        extras["subgrupos_test"][m] = R.subgrupos(parts["test"], yte, p)
        extras["ap_por_periodo_test"][m] = {pp: float(average_precision_score(yte[per == pp], p[per == pp])) for pp in sorted(set(per))}
    fusion = fusionar_resultados(prev, ev, modelos, extras, kept=kept, registro=registro, motivo=motivo, tol=tol)
    for f_ in [prev_json] + [S.ARTEFACTOS / "preds" / f"t2_{sp}.npz" for sp in SPLITS_EVAL]:
        (S.ARTEFACTOS / copias).mkdir(exist_ok=True)
        copia = S.ARTEFACTOS / copias / (f_.stem + f".{copias}" + f_.suffix)
        if not copia.exists():
            shutil.copy2(f_, copia)
    for sp in SPLITS_EVAL:
        todo = {n: previas[sp][n] for n in previas[sp].files}
        for m in modelos:
            todo[m] = nuevas[sp][m]
        np.savez_compressed(S.ARTEFACTOS / "preds" / f"t2_{sp}.npz", **todo)
    prev_json.write_text(json.dumps(fusion, indent=1, default=float), encoding="utf-8")
    log(f"adoptados {tuple(modelos)}: resultados_t2.json y preds/t2_*.npz actualizados (originales: artefactos/{copias}/)")


def adoptar(log) -> None:
    """Writes the adopted models of the D118 run where the benchmark readers look (originals kept in ``artefactos/antes_nuevas/``)."""
    ev = json.loads((S.ARTEFACTOS / "resultados_t2_nuevas.json").read_text(encoding="utf-8"))
    if ev["evaluacion"]["d114"]["decision"] != "reemplaza":
        raise RuntimeError("D114 did not replace the kept model: nothing to adopt")
    _adoptar(log, "resultados_t2_nuevas", "t2_nuevas", PRIMARIOS, KEPT, "adopcion_d114_nuevas", None, "antes_nuevas")


NOMBRE_TIPO = "cb_c_nuevas_ramos_basicos_tipo_ramo"
MOTIVO_TIPO = ("Enmienda de selección de T2 (24-11-2026): el AP de validación sin los períodos P58 decide; con él, el modelo con ramos básicos "
               "y tipo de ramo supera a cb_c_nuevas y ninguna partición de confirmación muestra una pérdida significativa.")


def cumple_enmienda_tipo(ev: Dict) -> bool:
    """T2 amendment: the paired validation difference without P58 excludes 0 in favour of the course-type model, and neither the test
    nor the posterior split shows a significant loss (interval entirely below 0)."""
    clave = f"__delta__{NOMBRE_TIPO}__{KEPT_RAMOS}"
    d = ((ev.get("valid_sin_p58") or {}).get(clave) or {}).get("ap") or {}
    if not (d.get("lo") is not None and d["lo"] > 0):
        return False
    for sp in ("test", "posterior"):
        c = ((ev.get(sp) or {}).get(clave) or {}).get("ap")
        if c is None or (c.get("hi") is not None and c["hi"] < 0):
            return False
    return True


def adoptar_tipo_ramo(log) -> None:
    """Adopts the winner of the course-type run (``cb_c_nuevas`` + basic-science families + course-type groups) under the T2 amendment
    (see ``cumple_enmienda_tipo``); originals in ``artefactos/antes_tipo_ramo/``."""
    ev = json.loads((S.ARTEFACTOS / "resultados_t2_ramos_basicos_tipo_ramo.json").read_text(encoding="utf-8"))["evaluacion"]
    if not cumple_enmienda_tipo(ev):
        raise RuntimeError("the T2 amendment is not met (validation without P58, confirmation splits): nothing to adopt")
    _adoptar(log, "resultados_t2_ramos_basicos_tipo_ramo", "t2_ramos_basicos_tipo_ramo", (NOMBRE_TIPO,), KEPT_RAMOS,
             "adopcion_t2_ramos_basicos_tipo_ramo", MOTIVO_TIPO, "antes_tipo_ramo", tol=1e-6)


def cargar_previas(parts: Dict[str, pd.DataFrame], modelos: Sequence[str]) -> Dict[str, Dict[str, np.ndarray]]:
    """Saved predictions of the kept models, checked row by row against the current snapshot."""
    out: Dict[str, Dict[str, np.ndarray]] = {s: {} for s in SPLITS_EVAL}
    for sp in SPLITS_EVAL:
        z = np.load(S.ARTEFACTOS / "preds" / f"t2_{sp}.npz")
        if not np.array_equal(z["intento_id"], parts[sp]["intento_id"].to_numpy()):
            raise RuntimeError(f"saved predictions of {sp} do not match the snapshot rows")
        for m in modelos:
            out[sp][m] = z[m]
    return out


def unir_tipo(df: pd.DataFrame, tipo: pd.DataFrame) -> pd.DataFrame:
    """Left merge of the T2 course-type signals by attempt; rows and order kept."""
    from pipelines.snapshots import features_tipo_ramo as TRM

    out = df.merge(tipo[["intento_id", *TRM.COLS_T2]], on="intento_id", how="left", validate="one_to_one")
    if len(out) != len(df):
        raise ValueError("the merge of the course-type signals changed the number of rows")
    for c in TRM.COLS_T2:
        out[c] = out[c].astype("float32")
    return out


def entrenar(parts: Dict[str, pd.DataFrame], semillas, log, conjuntos: Optional[Dict[str, List[str]]] = None,
             con_lr: str = "c_nuevas", extras: Optional[Dict[str, List[str]]] = None) -> Dict:
    from pipelines.snapshots import features_ramos_basicos as RB

    tr, va = parts["train"], parts["valid"]
    ytr, yva = tr["y"].to_numpy(), va["y"].to_numpy()
    preds: Dict[str, Dict[str, np.ndarray]] = {s: {} for s in SPLITS_EVAL}
    info: Dict[str, Dict] = {}
    tiempos: Dict[str, float] = {}
    cat = TD.CONJUNTOS["c"][1]
    if conjuntos is None:
        conjuntos = {"c_nuevas": TD.CONJUNTOS["c_nuevas"][0],
                     **{f"c_{b}": TD.CONJUNTOS["c"][0] + cols for b, cols in BLOQUES_T2.items()}}
    for nombre, num in conjuntos.items():
        prep = TD.PreprocesadorT2(num, cat).fit(tr)
        t0 = time.perf_counter()
        if nombre == con_lr:                                  # logistic regression of the primary candidate
            Xtr, Xva = prep.transform(tr), prep.transform(va)
            m, inf = logistica.ajustar(Xtr, ytr, Xva, yva, grid_c=(0.0003, 0.001, 0.003, 0.01, 0.03, 0.3), pesos=(None,))
            for sp in SPLITS_EVAL:
                preds[sp][f"lr_{nombre}"] = m.predict_proba(prep.transform(parts[sp]))[:, 1]
            tiempos[f"lr_{nombre}"] = time.perf_counter() - t0
            info[f"lr_{nombre}"] = {"C": inf["C"], "ap_valid": inf["ap_valid"], "n_variables": int(Xva.shape[1])}
            del Xtr, Xva
            log(f"lr_{nombre}: C={inf['C']} AP valid={inf['ap_valid']:.4f} ({time.perf_counter() - t0:.0f} s)")
        t0 = time.perf_counter()
        Ctr, Cva = prep.transform_catboost(tr), prep.transform_catboost(va)
        cms = [cb_ajustar(Ctr, ytr, Cva, yva, cat, s) for s in semillas]
        for sp in SPLITS_EVAL:
            preds[sp][f"cb_{nombre}"] = np.mean([cb_predecir(c, prep.transform_catboost(parts[sp]), cat) for c in cms], axis=0)
        tiempos[f"cb_{nombre}"] = time.perf_counter() - t0
        info[f"cb_{nombre}"] = {"mejores_iteraciones": [int(c.get_best_iteration()) for c in cms], "n_variables": len(num) + len(cat),
                                "params": {k: str(v) for k, v in CB_PARAMS.items()}}
        imp = pd.Series(np.mean([c.get_feature_importance() for c in cms], axis=0), index=num + cat)
        info[f"cb_{nombre}"]["importancia_top15"] = {k: float(v) for k, v in imp.sort_values(ascending=False).head(15).items()}
        info[f"cb_{nombre}"]["importancia_nuevas"] = {k: float(imp[k]) for k in F2.FEATURE_COLS_NUEVAS_T2 if k in imp.index}
        info[f"cb_{nombre}"]["importancia_ramos_basicos"] = {k: float(imp[k]) for k in RB.COLS_T2 if k in imp.index}
        for clave, cols in (extras or {}).items():
            info[f"cb_{nombre}"][clave] = {k: float(imp[k]) for k in cols if k in imp.index}
        log(f"cb_{nombre}: iteraciones={info[f'cb_{nombre}']['mejores_iteraciones']} ({time.perf_counter() - t0:.0f} s)")
        del Ctr, Cva, cms
    return {"preds": preds, "info": info, "tiempos": tiempos}


def evaluar(parts: Dict[str, pd.DataFrame], preds: Dict[str, Dict[str, np.ndarray]], n_boot: int, log, kept: str = KEPT,
            primarios: Sequence[str] = PRIMARIOS, pares: Optional[List] = None, previos: Sequence[str] = ("lr_c", "baseline")) -> Dict:
    nuevos = list(dict.fromkeys(m for m in preds["valid"] if m not in (kept, *previos)))
    if pares is None:
        pares = [(c, kept) for c in nuevos] + [("lr_c_nuevas", "lr_c"), ("cb_c_nuevas", "lr_c_nuevas"), (kept, "baseline")]
    out: Dict = {"kept": kept, "pares": [list(p) for p in dict.fromkeys(pares)]}
    for sp in SPLITS_EVAL:
        d = parts[sp]
        y = d["y"].to_numpy()
        g = M2.reconstruir_grupos(d["persona_key"], d["periodo"])
        nb = n_boot if sp != "posterior" else min(n_boot, 300)
        t0 = time.perf_counter()
        out[sp] = M2.bootstrap(y, preds[sp], g, n_boot=nb, seed=7, pares=list(dict.fromkeys(pares)))
        out[sp]["__n_boot"] = nb
        log(f"bootstrap {sp}: {nb} remuestreos, {time.perf_counter() - t0:.0f} s")
    out["d114"] = decision_d114(out["valid"], kept, primarios)
    out["d114_bloques_diagnostico"] = decision_d114(out["valid"], kept, [n for n in nuevos if n not in primarios])
    yte = parts["test"]["y"].to_numpy()
    out["calibracion_test"] = {n: M2.tabla_confiabilidad(yte, p) for n, p in preds["test"].items()
                               if n in (kept, "cb_c_nuevas", *primarios)}
    return out


def valid_sin_p58(parts: Dict[str, pd.DataFrame], preds: Dict[str, Dict[str, np.ndarray]], n_boot: int, pares: List,
                  columnas: Sequence[str] = ("fam_n_p58_prev",)) -> Optional[Dict]:
    """The paired valid comparison on the rows whose record (the P58 counts of ``columnas``) does not cross 201920 / 202010 (P58 check)."""
    d = parts["valid"]
    m = np.all([d[c].fillna(0).to_numpy() == 0 for c in columnas], axis=0)
    if m.sum() < 100:
        return None
    g = M2.reconstruir_grupos(d["persona_key"][m].reset_index(drop=True), d["periodo"][m].reset_index(drop=True))
    r = M2.bootstrap(d["y"].to_numpy()[m], {n: p[m] for n, p in preds["valid"].items()}, g, n_boot=n_boot, seed=11, pares=pares)
    return {"n": int(m.sum()), **{f"__delta__{a}__{b}": r[f"__delta__{a}__{b}"] for a, b in pares if f"__delta__{a}__{b}" in r}}


def parsear(argv: Optional[List[str]] = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="T2 ablation of the new variables under D114.")
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--salida", default=None, help="default resultados_t2_nuevas / resultados_t2_ramos_basicos / resultados_t2_tipo_ramo / resultados_t2_ramos_basicos_tipo_ramo")
    ap.add_argument("--conjunto", choices=("c_nuevas", "c_nuevas+ramos_basicos", *CONJUNTOS_TIPO), default="c_nuevas")
    ap.add_argument("--muestra", type=int, default=None, help="train on a random 1/N of the TRAIN persons (smoke test)")
    ap.add_argument("--adoptar-tipo-ramo", action="store_true", dest="adoptar_tipo_ramo",
                    help="no training: merge the course-type winner into resultados_t2.json and preds/t2_*.npz (T2 amendment)")
    ap.add_argument("--adoptar", action="store_true",
                    help="no training: merge the candidates into resultados_t2.json and preds/t2_*.npz (only if D114 replaced the kept model)")
    args = ap.parse_args(argv)
    if args.adoptar_tipo_ramo and (args.adoptar or args.muestra):
        ap.error("--adoptar-tipo-ramo is a merge on its own")
    if args.salida is None:
        args.salida = ("resultados_t2_nuevas" if args.conjunto == "c_nuevas" else
                       CONJUNTOS_TIPO[args.conjunto]["salida"] if args.conjunto in CONJUNTOS_TIPO else "resultados_t2_ramos_basicos")
    if args.adoptar and (args.conjunto != "c_nuevas" or args.muestra):
        ap.error("--adoptar only applies to the earlier c_nuevas run")
    return args


def main(argv: Optional[List[str]] = None) -> int:
    args = parsear(argv)
    log = lambda m: print(m, flush=True)   # noqa: E731
    if args.adoptar or args.adoptar_tipo_ramo:
        try:
            (adoptar if args.adoptar else adoptar_tipo_ramo)(log)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 1
        return 0
    try:
        from pipelines.common.db import dev_connection

        t_ini = time.perf_counter()
        ramos = args.conjunto == "c_nuevas+ramos_basicos"
        tipo = args.conjunto in CONJUNTOS_TIPO
        with dev_connection() as conn:
            df = TD.cargar(conn)
            if ramos:
                from models import vars_nuevas_data as VD

                df = unir_ramos(df, VD._leer(conn, "SELECT * FROM neural_mart.snapshot_ramos_basicos_t2 ORDER BY 1"))
            elif tipo:
                from models import vars_nuevas_data as VD

                if CONJUNTOS_TIPO[args.conjunto]["ramos"]:
                    df = unir_ramos(df, VD._leer(conn, "SELECT * FROM neural_mart.snapshot_ramos_basicos_t2 ORDER BY 1"))
                df = unir_tipo(df, VD._leer(conn, "SELECT * FROM neural_mart.snapshot_tipo_ramo_t2 ORDER BY 1"))
            with conn.cursor() as cur:
                cur.execute("SELECT valor FROM neural_mart.snapshot_t2_resumen WHERE clave = 'hash_datos'")
                snapshot_hash = cur.fetchone()[0]
        log(f"snapshot cargado: {len(df):,} filas, RAM pico {ram_pico_mb()} MB")
        parts = submuestra_train(TD.particion(df), args.muestra)
        if tipo:
            from pipelines.snapshots import features_tipo_ramo as TRM

            cfg = CONJUNTOS_TIPO[args.conjunto]
            num = TD.CONJUNTOS[args.conjunto][0]
            TD.verificar_sin_fuga(num, TD.CONJUNTOS[args.conjunto][1])
            res = entrenar(parts, SEMILLAS[: args.seeds], log, conjuntos={cfg["nombre"]: num}, con_lr=cfg["nombre"],
                           extras={"importancia_tipo_ramo": TRM.COLS_T2})
            previas = cargar_previas(parts, (KEPT_RAMOS, "lr_c_nuevas", "baseline"))
        elif ramos:
            num = TD.CONJUNTOS["c_nuevas+ramos_basicos"][0]
            TD.verificar_sin_fuga(num, TD.CONJUNTOS["c_nuevas+ramos_basicos"][1])
            res = entrenar(parts, SEMILLAS[: args.seeds], log, conjuntos={"c_nuevas_ramos_basicos": num}, con_lr="c_nuevas_ramos_basicos")
            previas = cargar_previas(parts, (KEPT_RAMOS, "lr_c_nuevas", "baseline"))
        else:
            res = entrenar(parts, SEMILLAS[: args.seeds], log)
            previas = cargar_previas(parts, (KEPT, "lr_c", "baseline"))
        preds = {sp: {**previas[sp], **res["preds"][sp]} for sp in SPLITS_EVAL}
        if tipo:
            cfg = CONJUNTOS_TIPO[args.conjunto]
            pares = pares_tipo(cfg["nombre"])
            ev = evaluar(parts, preds, args.boot, log, kept=KEPT_RAMOS, primarios=primarios_tipo(cfg["nombre"]), pares=pares,
                         previos=("lr_c_nuevas", "baseline"))
            ev["valid_sin_p58"] = valid_sin_p58(parts, preds, args.boot, pares,
                                                ("tipo_n_p58_prev", *(("fam_n_p58_prev",) if cfg["ramos"] else ())))
            ev["cobertura_train"] = {c: float(parts["train"][c].notna().mean()) for c in num[len(TD.CONJUNTOS["c_nuevas"][0]):]}
        elif ramos:
            ev = evaluar(parts, preds, args.boot, log, kept=KEPT_RAMOS, primarios=PRIMARIOS_RAMOS, pares=PARES_RAMOS,
                         previos=("lr_c_nuevas", "baseline"))
            ev["valid_sin_p58"] = valid_sin_p58(parts, preds, args.boot, PARES_RAMOS)
            ev["cobertura_train"] = {c: float(parts["train"][c].notna().mean()) for c in num[len(TD.CONJUNTOS["c_nuevas"][0]):]}
        else:
            ev = evaluar(parts, preds, args.boot, log)
        log(f"D114: {ev['d114']['decision']} -> {ev['d114']['modelo']}")
        S.ARTEFACTOS.mkdir(exist_ok=True)
        (S.ARTEFACTOS / "preds").mkdir(exist_ok=True)
        prefijo = prefijo_preds(args.salida)
        for sp in SPLITS_EVAL:
            np.savez_compressed(S.ARTEFACTOS / "preds" / f"{prefijo}_{sp}.npz", intento_id=parts[sp]["intento_id"].to_numpy(),
                                **{n: p.astype("float32") for n, p in res["preds"][sp].items()})
        n = {sp: {"n": int(len(parts[sp])), "eventos": int(parts[sp]["y"].sum())} for sp in ("train", *SPLITS_EVAL)}
        out = {"snapshot_hash": snapshot_hash, "version_codigo": S.version_codigo(), "conjunto": args.conjunto, "muestra": args.muestra,
               "n": n, "evaluacion": ev, "info": res["info"],
               "tiempos_s": res["tiempos"],
               "ram_pico_mb": ram_pico_mb(), "segundos_totales": time.perf_counter() - t_ini}
        (S.ARTEFACTOS / f"{args.salida}.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        print(f"escrito artefactos/{args.salida}.json ({out['segundos_totales']:.0f} s)")
    except Exception as exc:
        import traceback
        traceback.print_exc()
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
