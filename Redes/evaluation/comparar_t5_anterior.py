"""What the previous T5 model did well, scored against the NEW target (D125 academic elimination) -- brief N, part 2.

``python -m evaluation.comparar_t5_anterior --etapa anterior`` scores, on VALID and TEST of every cut, the predictions of the
pre-D125 kept GRUs (``antes_d125__T5__*`` in ``artefactos/preds/t45_k{k}_{valid,test}.npz``), the D125 kept ``lr_agg`` and the GRU
retrained on the new label, against ``y5`` (academic elimination): AP, ROC-AUC, precision / recall at the top 5 %, 10 % and 20 %, and
the same by subgroup (faculty, admission route, entry cohort, regulation in force, affected by P58 or not). Then it permutes input
blocks of the SAVED old network (``artefactos/modelos/t5_k{k}_{gru}.pt``) to say which inputs carry its ranking.
``--etapa final --modelos etiqueta=clave ...`` prints the report table (base rate, AP, AP / base rate, ROC-AUC, Brier, ECE, precision at
top 10 %, per split, with 95 % intervals) for any set of saved predictions.

Writes AGGREGATES only (``artefactos/comparacion_t5_modelo_anterior.json``); nothing per person.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from evaluation import facultades as FA
from evaluation import metrics as M
from evaluation import metrics_t45 as M45
from models import seguimiento as S
from models import t3_data as TD3
from models import t45_data as TD
from pipelines.snapshots import rules as R
from pipelines.snapshots import rules_variables as RV

FRACCIONES = (0.05, 0.10, 0.20)
N_BOOT = 1000
EVENTOS_MIN = 5                      # smaller subgroups only report counts
N_MIN = 30
VIEJO = {2: "gru_adm", 4: "gru_agg"}      # the kept models before D125
OBJETIVO = "y5"
CANALES_SECUENCIA = {                # blocks of the per-semester vector of the T3 sequence (``t3_data.SEQ_COLS_T3``)
    "matricula_e_interrupcion": ["matriculado", "interrupcion"],
    "creditos": ["creditos_aprobados", "creditos_acumulados"],
    "convalidaciones_y_verano": ["convalidaciones", "cursos_verano_invierno"],
}


# ------------------------------------------------------------------------------------------------ pure helpers
def precision_recall_en_cortes(y: np.ndarray, p: np.ndarray, fracciones: Sequence[float] = FRACCIONES) -> Dict[str, float]:
    """Precision and recall of the ``fraccion`` of rows with the highest score (ties broken by position, as ``metrics.top_k_indices``)."""
    y, p = np.asarray(y), np.asarray(p, dtype="float64")
    out: Dict[str, float] = {}
    for f in fracciones:
        rec, prec = M.recall_precision_top(y, p, f)
        etiqueta = f"{int(round(f * 100)):02d}"
        out[f"precision_{etiqueta}"], out[f"recall_{etiqueta}"] = float(prec), float(rec)
    return out


def metricas_completas(y: np.ndarray, p: np.ndarray) -> Dict[str, float]:
    """AP, AP over the base rate, ROC-AUC, Brier, ECE and precision / recall at the top cuts."""
    y = np.asarray(y)
    m = M.metricas(y, np.asarray(p, dtype="float64"))
    tasa = float(y.mean()) if len(y) else float("nan")
    return {"n": int(len(y)), "eventos": int(y.sum()), "tasa_base": tasa, "ap": m["ap"],
            "ap_sobre_tasa": (m["ap"] / tasa) if tasa and tasa == tasa else float("nan"), "roc_auc": m["roc_auc"],
            "brier": m["brier"], "ece": m["ece"], **precision_recall_en_cortes(y, p)}


def regla_vigente_al_horizonte(periodo_admision: Sequence[str], k: int) -> np.ndarray:
    """``antiguo`` / ``nuevo``: the regulation in force in the LAST period of the horizon (``k`` + 2); the label is decided there."""
    corte = [R.corte_periodo(a, k) for a in periodo_admision]
    return np.array([RV.reglamento_vigente(R.horizonte_periodo(c, 2)) or "sin_dato" for c in corte], dtype=object)


def definir_subgrupos(d: pd.DataFrame, k: int, programas: pd.DataFrame) -> Dict[str, pd.Series]:
    """Grouping columns of the subgroup tables."""
    return {
        "facultad": FA.facultad_de(d["cod_programa"], programas).fillna("sin_dato"),
        "via_de_ingreso": d["via_clase"].fillna("sin_dato").astype(str),
        "cohorte_de_ingreso": d["cohorte_anio"].astype(int).astype(str),
        "reglamento_vigente": pd.Series(regla_vigente_al_horizonte(d["periodo_admision"].tolist(), k), index=d.index),
        "afectada_por_p58": pd.Series(np.where(d["n_sem_sin_reprobacion"].to_numpy() > 0, "con semestre sin reprobaciones registradas",
                                               "sin ese efecto"), index=d.index),
    }


def tabla_subgrupos(d: pd.DataFrame, y: np.ndarray, preds: Mapping[str, np.ndarray], grupos: Mapping[str, pd.Series],
                    n_boot: int = N_BOOT, referencia: str = "") -> Dict[str, List[Dict]]:
    """Per subgroup: n, events, base rate and, per model, AP / ROC-AUC / precision at the top 10 %; with the paired AP difference
    of every model against ``referencia`` (95 % interval, person bootstrap inside the subgroup) when the subgroup has enough events."""
    out: Dict[str, List[Dict]] = {}
    for nombre, g in grupos.items():
        filas = []
        for valor in sorted(g.unique()):
            idx = np.flatnonzero((g == valor).to_numpy())
            if len(idx) < N_MIN:
                continue
            yg = y[idx]
            fila: Dict = {"grupo": str(valor), "n": int(len(idx)), "eventos": int(yg.sum()), "tasa_base": float(yg.mean()), "modelos": {}}
            if yg.sum() >= EVENTOS_MIN and yg.sum() < len(yg):
                pg = {m: np.asarray(p)[idx] for m, p in preds.items()}
                pares = [(m, referencia) for m in pg if referencia and m != referencia]
                ev = M45.bootstrap_agrupado(yg, pg, M45.remuestreos(d["persona_key"].to_numpy()[idx], n_boot, seed=17), pares)
                for m in pg:
                    fila["modelos"][m] = {"ap": ev[m]["ap"]["punto"], "roc_auc": ev[m]["roc_auc"]["punto"],
                                          "precision_10": ev[m]["precision_10"]["punto"],
                                          **({"delta_ap_vs_ref": ev[f"{m}__vs__{referencia}"]["ap"]} if referencia and m != referencia else {})}
            filas.append(fila)
        out[nombre] = filas
    return out


# ------------------------------------------------------------------------------------------------ permutation importance of the old network
def bloques_estaticos(num: Sequence[str], cat: Sequence[str]) -> Dict[str, List[str]]:
    """Static input blocks of a T5 network, in the vocabulary of the product (only the columns the network has)."""
    cols = [*num, *cat]
    bloques = {
        "puntajes_de_admision": [c for c in cols if c.startswith("mm_") or c == TD3.PRUEBA_COL],
        "ingreso_y_colegio": [c for c in cols if c in ("preferencia", "con_postulacion", "via_clase", "cod_admision", "tipo_colegio",
                                                       "depend_colegio", "region_colegio")],
        "programa": [c for c in cols if c in ("cod_programa", "sede", "duracion_nominal", "creditos_malla_total", "malla_conocida",
                                                "trayectoria_plan_comun", "especialidad_conocida_al_corte")],
        "academico_agregado": [c for c in cols if c in TD3.ACAD_ROBUSTAS],
    }
    return {k: v for k, v in bloques.items() if v}


def importancia_por_bloques(modelo, filas: pd.DataFrame, sem: pd.DataFrame, k: int, y_nuevo: np.ndarray, y_viejo: np.ndarray,
                            repeticiones: int = 5, semilla: int = 0) -> Dict[str, Dict[str, float]]:
    """Mean drop of AP / ROC-AUC when one input block of the old network is shuffled across rows (the rest intact), against the new
    and the old label. Blocks that are correlated share their signal, so a small drop does not mean "useless"."""
    base_seq = TD.construir_secuencias_t45(filas, sem, k)
    p0 = modelo.predecir(filas, sem)
    ref = {"ap_nuevo": M.metricas(y_nuevo, p0)["ap"], "auc_nuevo": M.metricas(y_nuevo, p0)["roc_auc"],
           "ap_viejo": M.metricas(y_viejo, p0)["ap"], "auc_viejo": M.metricas(y_viejo, p0)["roc_auc"]}
    prep = modelo.componentes["prep"]
    est = bloques_estaticos(prep.num_cols, prep.cat_cols)
    canales = {nombre: [TD3.SEQ_COLS_T3.index(c) for c in cs] for nombre, cs in CANALES_SECUENCIA.items()}
    rng = np.random.default_rng(semilla)
    out: Dict[str, Dict[str, float]] = {"_referencia": ref}
    trabajos = [(f"secuencia:{n}", "seq", c) for n, c in canales.items()] + [("secuencia:todos_los_canales", "seq", list(range(base_seq.shape[2])))] \
        + [(f"estatico:{n}", "est", c) for n, c in est.items()]
    for nombre, tipo, cols in trabajos:
        caidas = {"ap_nuevo": [], "auc_nuevo": [], "ap_viejo": [], "auc_viejo": []}
        for _ in range(repeticiones):
            perm = rng.permutation(len(filas))
            if tipo == "seq":
                seq = base_seq.copy()
                seq[:, :, cols] = base_seq[perm][:, :, cols]
                p = modelo._predecir_gru_t5(filas, None, secuencias=seq)
            else:
                f2 = filas.copy()
                f2[cols] = filas[cols].iloc[perm].to_numpy()
                p = modelo.predecir(f2, sem)
            mn, mv = M.metricas(y_nuevo, p), M.metricas(y_viejo, p)
            for clave, v in (("ap_nuevo", mn["ap"]), ("auc_nuevo", mn["roc_auc"]), ("ap_viejo", mv["ap"]), ("auc_viejo", mv["roc_auc"])):
                caidas[clave].append(ref[clave] - v)
        out[nombre] = {f"caida_{k_}": float(np.mean(v)) for k_, v in caidas.items()}
    return out


# ------------------------------------------------------------------------------------------------ io
def clave_pred(z, etiqueta: str) -> Optional[np.ndarray]:
    return z[etiqueta] if etiqueta in z.files else None


def cargar_preds(k: int, split: str, claves: Mapping[str, str], ids: np.ndarray) -> Dict[str, np.ndarray]:
    """Saved predictions of ``claves`` (label -> npz key) reordered to the rows ``ids`` (by id, never by position)."""
    z = np.load(S.ARTEFACTOS / "preds" / f"t45_k{k}_{split}.npz")
    pos = pd.Index(z["episodio_id"]).get_indexer(ids)
    if (pos < 0).any():
        raise RuntimeError("some rows have no saved prediction")
    return {nombre: z[clave][pos].astype("float64") for nombre, clave in claves.items() if clave in z.files}


def tabla_final(parts: Mapping[str, pd.DataFrame], k: int, claves: Mapping[str, str], n_boot: int, col: str = "y5") -> Dict:
    """Report table: base rate, AP, AP / base rate, ROC-AUC, Brier, ECE and precision at top 10 % of every model, per split, with 95 % intervals."""
    out: Dict = {}
    for split in ("valid", "test"):
        d = parts[split]
        y = d[col].to_numpy()
        preds = cargar_preds(k, split, claves, d["episodio_id"].to_numpy())
        ev = M45.bootstrap_agrupado(y, preds, M45.remuestreos(d["persona_key"].to_numpy(), n_boot, seed=7))
        tasa = float(y.mean())
        out[split] = {"n": int(len(y)), "eventos": int(y.sum()), "tasa_base": tasa,
                      "modelos": {m: {**{kk: ev[m][kk] for kk in ("ap", "roc_auc", "brier", "ece", "precision_10")},
                                      "ap_sobre_tasa": ev[m]["ap"]["punto"] / tasa} for m in preds}}
    return out


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Previous T5 model against the academic-elimination target.")
    ap.add_argument("--etapa", choices=("anterior", "final"), default="anterior")
    ap.add_argument("--boot", type=int, default=N_BOOT)
    ap.add_argument("--k", type=int, nargs="*", default=[2, 4])
    ap.add_argument("--modelos", nargs="*", default=None, help="final: label=npz_key pairs (e.g. antes=antes_d125__T5__gru_adm)")
    ap.add_argument("--salida", default="comparacion_t5_modelo_anterior")
    a = ap.parse_args(argv)
    try:
        from models import t45_data as TD45
        from evaluation import modelos_conservados as MC
        from pipelines.common.db import dev_connection

        with dev_connection() as conn:
            snap, sem = TD45.cargar(conn)
            programas = FA.cargar_programas(conn)
        out: Dict = {"n_boot": a.boot, "etapa": a.etapa, "k": {}}
        for k in a.k:
            parts = TD45.particion(snap, k)
            if a.etapa == "final":
                claves = dict(x.split("=", 1) for x in (a.modelos or []))
                out["k"][str(k)] = tabla_final(parts, k, claves, a.boot)
                print(json.dumps({k: out["k"][str(k)]}, default=float)[:200], flush=True)
                continue
            viejo = VIEJO[k]
            claves = {"gru_anterior": f"antes_d125__T5__{viejo}", "lr_agg_d125": "T5__lr_agg", "gru_reentrenado": f"T5__{viejo}"}
            r: Dict = {"viejo": viejo, "global": {}, "subgrupos": {}}
            for split in ("valid", "test"):
                d = parts[split]
                y = d[OBJETIVO].to_numpy()
                preds = cargar_preds(k, split, claves, d["episodio_id"].to_numpy())
                idx = M45.remuestreos(d["persona_key"].to_numpy(), a.boot, seed=7)
                ev = M45.bootstrap_agrupado(y, preds, idx, [("gru_anterior", "lr_agg_d125"), ("gru_reentrenado", "lr_agg_d125")])
                r["global"][split] = {"puntual": {m: metricas_completas(y, p) for m, p in preds.items()}, "intervalos": ev}
                r["subgrupos"][split] = tabla_subgrupos(d, y, preds, definir_subgrupos(d, k, programas), a.boot, referencia="lr_agg_d125")
                print(f"k={k} {split}: " + ", ".join(f"{m} AP {v['ap']:.3f} AUC {v['roc_auc']:.3f} P@10 {v['precision_10']:.3f}"
                                                      for m, v in r["global"][split]["puntual"].items()), flush=True)
            modelo = MC.cargar(S.ARTEFACTOS / "modelos" / f"t5_k{k}_{viejo}.pt")
            r["importancia_red_anterior"] = {}
            for split in ("valid", "test"):
                d = parts[split]
                guardada = cargar_preds(k, split, {"x": f"antes_d125__T5__{viejo}"}, d["episodio_id"].to_numpy())["x"]
                rep = float(np.max(np.abs(modelo.predecir(d, sem) - guardada)))
                y_viejo = ((d["resultado"] == "eliminacion")).astype(int).to_numpy()
                r["importancia_red_anterior"][split] = {"reproduccion_max_abs": rep,
                                                        **importancia_por_bloques(modelo, d, sem, k, d[OBJETIVO].to_numpy(), y_viejo)}
                print(f"k={k} {split}: red anterior reproducida (max|dp|={rep:.2e}); importancia calculada", flush=True)
            out["k"][str(k)] = r
        destino = S.ARTEFACTOS / f"{a.salida}.json"
        destino.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        print(f"escrito {destino.name}")
    except Exception as exc:
        import traceback
        traceback.print_exc()
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
