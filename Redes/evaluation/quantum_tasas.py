"""Quantum Core, task 1: exposure and empirical competing-risk transition rates per program and semester since entry.

Source: the T3 episodes of ``vista_historica.Q_T3`` (``tiempo`` = slot of the event or of the censoring, slot 1 = the admission
semester, i.e. regular semesters since admission, see ``pipelines.snapshots.rules_t3``; ``causa`` 0 censored, 1 egress, 2 definitive exit).
Verified against ``rules.slot_de_periodo``: slot ``j`` is the regular period ``ordinal(admission) + j - 1``, so ``periodo_de_slot`` is its inverse.

* ``exposicion`` expands every episode into one row per slot at which it was at risk, with the event observed there.
* ``tasas`` turns the rows into Dirichlet posterior parameters per program and slot over the five outcomes of ``EVENTOS``:
  ``alfa = counts + m * p_facultad(j)``. The split of the total exit into ``eliminacion`` / ``dejo_ucn`` comes from a separate, earlier
  window (``CAUSA_HASTA``): the last semesters have an incomplete ``E`` state, so their cause would be biased.

The caller must supply the ``facultad`` column of the input frame (``Q_T3`` has none; the program dictionary gives it).
"""
from __future__ import annotations

from typing import Any, Dict, Tuple

import numpy as np
import pandas as pd

from evaluation.vista_historica import clasificar, con_eliminado_academico
from pipelines.marts.rules import base_ordinal

CORTE = "202610"                                  # last closed regular period read
VENTANA = ("202120", "202610")                    # rate window: the last 10 closed regular periods (5 years)
CAUSA_HASTA = "202410"                            # the exit cause (state E) is incomplete after this period
M_CONTRACCION = 30                                # prior weight (pseudo-people) of the faculty rates
MIN_RIESGO = 30                                   # people at risk for a slot to have its own rates
EVENTOS = ("egreso", "cambio_programa", "eliminacion", "dejo_ucn", "sigue")

_CLASE_A_EVENTO = {"egresado": "egreso", "eliminado": "eliminacion", "cambio_programa": "cambio_programa", "dejo_ucn": "dejo_ucn"}
_I_ELIM, _I_DEJO = EVENTOS.index("eliminacion"), EVENTOS.index("dejo_ucn")
_HORIZONTE_ABIERTO = 10 ** 6                      # ``clasificar`` without a horizon cut: every exit is classified


def periodo_de_slot(periodo_admision: str, j: int) -> str:
    """Regular period of slot ``j`` (slot 1 = the admission period; a non-regular admission maps to the semester it falls in)."""
    ordinal = base_ordinal(periodo_admision) + j - 1
    return f"{ordinal // 2}{'10' if ordinal % 2 == 0 else '20'}"


# ------------------------------------------------------------------------------------------------------ exposure
def exposicion(t3: pd.DataFrame, desde: str, hasta: str) -> pd.DataFrame:
    """One row per (episode, slot) whose regular period lies in ``[desde, hasta]`` and at which the episode was at risk.

    ``t3``: ``cod_programa``, ``facultad`` (the caller provides it), ``periodo_admision``, ``tiempo``, ``causa`` and, as in ``Q_T3``,
    ``cambio_programa`` / ``eliminado`` (or ``ultimo_e`` + ``ultimo_causal``). The event of slot ``j == tiempo`` is the ``clasificar``
    class (transfer first); earlier slots and a censored last slot are ``sigue``. Censored episodes have no row after ``tiempo``.
    Columns: ``cod_programa``, ``facultad``, ``j``, ``periodo``, ``evento``."""
    if t3.empty:
        return pd.DataFrame({"cod_programa": [], "facultad": [], "j": np.array([], dtype="int64"), "periodo": [], "evento": []})
    d = con_eliminado_academico(t3).reset_index(drop=True)
    clase = clasificar(d, horizonte=_HORIZONTE_ABIERTO).map(_CLASE_A_EVENTO)
    ultimo = np.where((d["causa"].to_numpy() == 0) | clase.isna().to_numpy(), "sigue", clase.fillna("sigue").to_numpy())
    tiempo = d["tiempo"].astype(int).to_numpy()
    base = d["periodo_admision"].map(base_ordinal).astype(int).to_numpy()
    idx = np.repeat(np.arange(len(d)), tiempo)
    j = np.concatenate([np.arange(1, t + 1) for t in tiempo])
    ordinal = base[idx] + j - 1
    periodo = (ordinal // 2).astype(str).astype(object) + np.where(ordinal % 2 == 0, "10", "20")
    evento = np.where(j == tiempo[idx], ultimo[idx], "sigue")
    out = pd.DataFrame({"cod_programa": d["cod_programa"].to_numpy()[idx], "facultad": d["facultad"].to_numpy()[idx], "j": j,
                        "periodo": periodo, "evento": evento})
    return out[(out["periodo"] >= desde) & (out["periodo"] <= hasta)].reset_index(drop=True)


# ---------------------------------------------------------------------------------------------------------- rates
def _conteos(expo: pd.DataFrame, por: str) -> Dict[Any, np.ndarray]:
    """``{key: (J, 5) counts}`` of events per slot, columns in ``EVENTOS`` order."""
    tabla = expo.groupby([por, "j", "evento"]).size().unstack("evento", fill_value=0).reindex(columns=list(EVENTOS), fill_value=0)
    salida = {}
    for clave, g in tabla.groupby(level=0):
        slots = g.index.get_level_values("j").to_numpy()
        c = np.zeros((int(slots.max()), len(EVENTOS)))
        c[slots - 1] = g.to_numpy()
        salida[clave] = c
    return salida


def _j_max(c: np.ndarray, min_riesgo: int) -> int:
    """Length of the leading run of slots with at least ``min_riesgo`` people at risk (0 when slot 1 already fails)."""
    ok = c.sum(1) >= min_riesgo
    return int(len(ok)) if ok.all() else int(ok.argmin())


def _con_cola(c: np.ndarray, j_max: int) -> np.ndarray:
    """Counts of the first ``j_max`` slots; the last row pools every slot from ``j_max`` on (zero rows pad a short history)."""
    if c.shape[0] < j_max:
        c = np.vstack([c, np.zeros((j_max - c.shape[0], c.shape[1]))])
    filas = c[:j_max].copy()
    filas[j_max - 1] = c[j_max - 1:].sum(0)
    return filas


def _participacion(expo_causa: pd.DataFrame) -> Tuple[Dict[Any, Tuple[float, float]], Dict[Any, Tuple[float, float]], float]:
    """Eliminations and exits, ``(e, n)``, of ``expo_causa`` per program and per faculty, and the overall share (0.5 when nobody exits)."""
    salidas = expo_causa[expo_causa["evento"].isin(["eliminacion", "dejo_ucn"])]
    elim = salidas["evento"] == "eliminacion"

    def por(col: str) -> Dict[Any, Tuple[float, float]]:
        g = pd.DataFrame({"k": salidas[col], "e": elim.astype(float)}).groupby("k")["e"].agg(["sum", "count"])
        return {k: (float(r["sum"]), float(r["count"])) for k, r in g.iterrows()}

    n = len(salidas)
    return por("cod_programa"), por("facultad"), (float(elim.sum()) / n if n else 0.5)


def _prior(c: np.ndarray, s_elim: float, j_max: int) -> np.ndarray:
    """``(j_max, 5)`` outcome proportions per slot of a pooled profile (last row pools the tail), exits split ``s_elim`` / ``1 - s_elim``."""
    filas = _con_cola(c, j_max)
    n = filas.sum(1, keepdims=True)
    p = np.divide(filas, n, out=np.full_like(filas, 1.0 / filas.shape[1]), where=n > 0)
    salida = p[:, _I_ELIM] + p[:, _I_DEJO]
    p[:, _I_ELIM], p[:, _I_DEJO] = salida * s_elim, salida * (1 - s_elim)
    return p


def tasas(expo: pd.DataFrame, expo_causa: pd.DataFrame, m: int = M_CONTRACCION, min_riesgo: int = MIN_RIESGO) -> Dict[str, Dict[str, Any]]:
    """Dirichlet posterior parameters per program: ``{cod_programa: {"j_max", "alfa" (j_max x 5, ``EVENTOS`` order), "n_riesgo", "fuente"}}``.

    ``alfa[j] = counts[j] + m * p_facultad(j)``. The total exit (``eliminacion + dejo_ucn``) counts come from ``expo``; their split is the
    program's elimination share in ``expo_causa`` shrunk toward its faculty's share with the same ``m`` (the faculty prior uses the faculty
    share). The last slot (``j_max``) pools every later slot of the program. ``n_riesgo`` is the raw number at risk of each slot. A program
    with fewer than ``min_riesgo`` at risk in slot 1 has ``fuente == "facultad"``: its ``alfa`` is exactly its faculty's posterior (faculty
    ``j_max``, counts, prior and cause split; own counts are not blended in). ``n_riesgo``'s last entry is the raw at-risk count of that
    slot, not the tail row's pooled exposure. A faculty without enough people at risk borrows the university-wide profile."""
    if expo.empty:
        return {}
    por_prog, por_fac = _conteos(expo, "cod_programa"), _conteos(expo, "facultad")
    todos = _conteos(expo.assign(_todos="UCN"), "_todos")["UCN"]
    fac_de = expo.drop_duplicates("cod_programa").set_index("cod_programa")["facultad"].to_dict()
    part_prog, part_fac, s_global = _participacion(expo_causa)

    resultado: Dict[str, Dict[str, Any]] = {}
    for prog, c in por_prog.items():
        fac = fac_de[prog]
        base = por_fac[fac] if _j_max(por_fac[fac], min_riesgo) > 0 else todos
        jm_fac = max(1, _j_max(base, min_riesgo))
        jm_propio = _j_max(c, min_riesgo)
        jm = jm_propio if jm_propio > 0 else jm_fac
        e_f, n_f = part_fac.get(fac, (0.0, 0.0))
        s_fac = e_f / n_f if n_f else s_global
        e_p, n_p = part_prog.get(prog, (0.0, 0.0))
        # own program: its counts and its own split; faculty fallback: exactly the faculty's posterior (no own counts blended in)
        s_prog = (e_p + m * s_fac) / (n_p + m) if jm_propio > 0 else s_fac
        cuentas = _con_cola(c if jm_propio > 0 else base, jm)
        salida = cuentas[:, _I_ELIM] + cuentas[:, _I_DEJO]
        cuentas[:, _I_ELIM], cuentas[:, _I_DEJO] = salida * s_prog, salida * (1 - s_prog)
        prior = _prior(base, s_fac, jm_fac)[np.minimum(np.arange(jm), jm_fac - 1)]
        riesgo = np.zeros(jm, dtype=int)
        propios = c.sum(1).astype(int)[:jm]
        riesgo[:len(propios)] = propios
        resultado[str(prog)] = {"j_max": int(jm), "alfa": (cuentas + m * prior).tolist(), "n_riesgo": riesgo.tolist(),
                                "fuente": "propia" if jm_propio > 0 else "facultad"}
    return resultado
