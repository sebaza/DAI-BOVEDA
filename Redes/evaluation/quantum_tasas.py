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

from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

import numpy as np
import pandas as pd

from evaluation.vista_historica import clasificar, con_eliminado_academico
from pipelines.marts.rules import base_ordinal

CORTE = "202610"                                  # last closed regular period read
VENTANA = ("202120", "202610")                    # rate window: the last 10 closed regular periods (5 years)
CAUSA_HASTA = "202410"                            # the exit cause (state E) is incomplete after this period
M_CONTRACCION = 30                                # prior weight (pseudo-people) of the faculty rates
VIDA_MEDIA_EGRESO_SEM = 4                         # half-life, in regular semesters (2 years), of the recency weights of the egreso hazard
MIN_RIESGO = 30                                   # people at risk for a slot to have its own rates
EVENTOS = ("egreso", "cambio_programa", "eliminacion", "dejo_ucn", "sigue")
ORIGENES = ("202010", "202110", "202210")         # backtest origins
AUSENCIA_PERIODOS = 2                            # regular periods of absence before T3 declares an absence exit (``fin`` is its first absent period)
PRIMER_PERIODO = "201510"                         # first period with usable history: a backtest rate window never starts earlier
VENTANA_SEM = 10                                  # regular periods (5 years) of a backtest rate window
FUERA_ALCANCE = "fuera_alcance"                   # destination program outside the T3 population
_SIN_EVENTO = 10 ** 9                             # ordinal "after everything": a censored episode has no event

_CLASE_A_EVENTO = {"egresado": "egreso", "eliminado": "eliminacion", "cambio_programa": "cambio_programa", "dejo_ucn": "dejo_ucn"}
_I_EGRESO, _I_ELIM, _I_DEJO = EVENTOS.index("egreso"), EVENTOS.index("eliminacion"), EVENTOS.index("dejo_ucn")
_HORIZONTE_ABIERTO = 10 ** 6                      # ``clasificar`` without a horizon cut: every exit is classified


def periodo_incompleto(hasta: str) -> Optional[str]:
    """Period whose egreso recording is incomplete for a window ending at ``hasta``: ``hasta`` itself when it is the real data cut (``CORTE``),
    else ``None``. A backtest origin lies before the cut and ``censurar_en`` works on final data, so its last period is complete."""
    return hasta if hasta >= CORTE else None


def periodo_de_slot(periodo_admision: str, j: int) -> str:
    """Regular period of slot ``j`` (slot 1 = the admission period; a non-regular admission maps to the semester it falls in)."""
    return _periodo(base_ordinal(periodo_admision) + j - 1)


def _periodo(ordinal: int) -> str:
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


def _pesos(expo: pd.DataFrame, por: str, ultimo_periodo: Optional[str], vida_media_sem: float) -> Dict[Any, np.ndarray]:
    """``{key: (J, 3)}`` of the weighted exposure per slot for the egreso hazard: columns ``sum w``, ``sum w^2``, ``sum w * [egreso]``.

    Rows of ``ultimo_periodo`` and later are dropped (numerator and denominator; its egreso recording is incomplete). Each remaining row weighs
    ``0.5 ** (edad / vida_media_sem)``, ``edad`` being the number of regular semesters between its period and the last period retained.
    Without ``ultimo_periodo`` nothing is dropped and the weights are relative to the last period present."""
    d = expo if ultimo_periodo is None else expo[expo["periodo"] < ultimo_periodo]
    if d.empty:
        return {}
    ordinal = d["periodo"].map({p: base_ordinal(p) for p in d["periodo"].unique()}).to_numpy(dtype=float)
    w = 0.5 ** ((ordinal.max() - ordinal) / vida_media_sem)
    tabla = pd.DataFrame({por: d[por].to_numpy(), "j": d["j"].to_numpy(), "w": w, "w2": w * w, "we": w * (d["evento"] == "egreso").to_numpy()})
    salida = {}
    for clave, g in tabla.groupby([por, "j"])[["w", "w2", "we"]].sum().groupby(level=0):
        slots = g.index.get_level_values("j").to_numpy()
        c = np.zeros((int(slots.max()), 3))
        c[slots - 1] = g.to_numpy()
        salida[clave] = c
    return salida


def _efectivos(c: np.ndarray, w: np.ndarray) -> np.ndarray:
    """Count vector the Dirichlet and the shrinkage consume: total = Kish effective size ``(sum w)^2 / sum w^2`` of the weighted exposure;
    egreso = ``n_eff * p_e`` with ``p_e = sum w * [egreso] / sum w``; every other outcome = ``n_eff * (1 - p_e)`` times its share among the
    non-egreso outcomes of the unweighted counts ``c`` (``(rows, 5)``); ``w`` is ``(rows, 3)`` as in ``_pesos`` (a missing row is zero weight)."""
    if w.shape[0] < c.shape[0]:
        w = np.vstack([w, np.zeros((c.shape[0] - w.shape[0], 3))])
    w = w[:c.shape[0]]
    w1, w2, we = w[:, 0], w[:, 1], w[:, 2]
    n_eff = np.divide(w1 * w1, w2, out=np.zeros_like(w1), where=w2 > 0)
    p_e = np.divide(we, w1, out=np.zeros_like(w1), where=w1 > 0)
    otros = c.copy()
    otros[:, _I_EGRESO] = 0.0
    resto = otros.sum(1, keepdims=True)
    parte = np.divide(otros, resto, out=np.zeros_like(otros), where=resto > 0)
    salida = parte * (n_eff * (1 - p_e))[:, None]
    salida[:, _I_EGRESO] = n_eff * p_e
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


def _prior(c: np.ndarray, s_elim: float, j_max: int, w: Optional[np.ndarray] = None) -> np.ndarray:
    """``(j_max, 5)`` outcome proportions per slot of a pooled profile (last row pools the tail), exits split ``s_elim`` / ``1 - s_elim``.
    With the weighted exposure ``w`` the egreso proportion is the weighted one and the others keep their unweighted relative shares."""
    filas = _con_cola(c, j_max)
    if w is not None:
        filas = _efectivos(filas, _con_cola(w, j_max))
    n = filas.sum(1, keepdims=True)
    p = np.divide(filas, n, out=np.full_like(filas, 1.0 / filas.shape[1]), where=n > 0)
    salida = p[:, _I_ELIM] + p[:, _I_DEJO]
    p[:, _I_ELIM], p[:, _I_DEJO] = salida * s_elim, salida * (1 - s_elim)
    return p


def tasas(expo: pd.DataFrame, expo_causa: pd.DataFrame, m: int = M_CONTRACCION, min_riesgo: int = MIN_RIESGO,
          ultimo_periodo: Optional[str] = None, vida_media_sem: float = VIDA_MEDIA_EGRESO_SEM) -> Dict[str, Dict[str, Any]]:
    """Dirichlet posterior parameters per program: ``{cod_programa: {"j_max", "alfa" (j_max x 5, ``EVENTOS`` order), "n_riesgo", "fuente"}}``.

    ``alfa[j] = counts[j] + m * p_facultad(j)``. The total exit (``eliminacion + dejo_ucn``) counts come from ``expo``; their split is the
    program's elimination share in ``expo_causa`` shrunk toward its faculty's share with the same ``m`` (the faculty prior uses the faculty
    share). The last slot (``j_max``) pools every later slot of the program. ``n_riesgo`` is the raw number at risk of each slot. A program
    with fewer than ``min_riesgo`` at risk in slot 1 has ``fuente == "facultad"``: its ``alfa`` is exactly its faculty's posterior (faculty
    ``j_max``, counts, prior and cause split; own counts are not blended in). ``n_riesgo``'s last entry is the raw at-risk count of that
    slot, not the tail row's pooled exposure. A faculty without enough people at risk borrows the university-wide profile.

    Egreso hazard: the rows of ``ultimo_periodo`` (the last period of the window, whose egreso recording is incomplete) are left out of it and
    the others are weighted by recency, ``0.5 ** (edad / vida_media_sem)`` (see ``_pesos``). The counts that feed ``alfa`` and the faculty
    target are then ``_efectivos`` (Kish effective size, weighted egreso share, other outcomes with their unweighted relative shares). The
    ``min_riesgo`` rule, ``j_max``, the tail and the faculty fallback decision, and ``n_riesgo``, stay on the unweighted counts of every row.
    Without ``ultimo_periodo`` no row is left out; with equal weights ``_efectivos`` returns the raw counts."""
    if expo.empty:
        return {}
    por_prog, por_fac = _conteos(expo, "cod_programa"), _conteos(expo, "facultad")
    todos = _conteos(expo.assign(_todos="UCN"), "_todos")["UCN"]
    w_prog, w_fac = _pesos(expo, "cod_programa", ultimo_periodo, vida_media_sem), _pesos(expo, "facultad", ultimo_periodo, vida_media_sem)
    w_todos = _pesos(expo.assign(_todos="UCN"), "_todos", ultimo_periodo, vida_media_sem).get("UCN", np.zeros((0, 3)))
    fac_de = expo.drop_duplicates("cod_programa").set_index("cod_programa")["facultad"].to_dict()
    part_prog, part_fac, s_global = _participacion(expo_causa)

    resultado: Dict[str, Dict[str, Any]] = {}
    for prog, c in por_prog.items():
        fac = fac_de[prog]
        fac_propia = _j_max(por_fac[fac], min_riesgo) > 0
        base = por_fac[fac] if fac_propia else todos
        w_base = w_fac.get(fac, np.zeros((0, 3))) if fac_propia else w_todos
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
        w_cuentas = _con_cola(w_prog.get(prog, np.zeros((0, 3))) if jm_propio > 0 else w_base, jm)
        cuentas = _efectivos(cuentas, w_cuentas)
        prior = _prior(base, s_fac, jm_fac, w_base)[np.minimum(np.arange(jm), jm_fac - 1)]
        riesgo = np.zeros(jm, dtype=int)
        propios = c.sum(1).astype(int)[:jm]
        riesgo[:len(propios)] = propios
        resultado[str(prog)] = {"j_max": int(jm), "alfa": (cuentas + m * prior).tolist(), "n_riesgo": riesgo.tolist(),
                                "fuente": "propia" if jm_propio > 0 else "facultad"}
    return resultado


# ------------------------------------------------------------------------------------------- stock, entrants, series
def _perfil(t3: pd.DataFrame) -> pd.DataFrame:
    """One row per episode: ``cod_programa``, ``base`` (ordinal of the admission semester), ``fin`` (ordinal of the semester of its event,
    ``_SIN_EVENTO`` when censored), ``clase`` (``clasificar`` class for episodes with an event, else ``""``) plus the id / person / enrollment columns present."""
    d = con_eliminado_academico(t3).reset_index(drop=True)
    base = d["periodo_admision"].map(base_ordinal).astype(int)
    con_evento = d["causa"].isin([1, 2])
    fin = (base + d["tiempo"].astype(int) - 1).where(con_evento, _SIN_EVENTO)
    out = pd.DataFrame({"cod_programa": d["cod_programa"].astype(str), "base": base, "fin": fin.astype(int),
                        "clase": clasificar(d, horizonte=_HORIZONTE_ABIERTO).where(con_evento, "")})
    for col in ("episodio_id", "persona_key", "matriculado_actual"):
        if col in d:
            out[col] = d[col]
    return out


def _abiertos(perfil: pd.DataFrame, corte: str) -> pd.DataFrame:
    """Episodes admitted by ``corte`` with no event at or before it, with their slot ``j`` at ``corte``."""
    o = base_ordinal(corte)
    ab = perfil[(perfil["base"] <= o) & (perfil["fin"] > o)]
    return ab.assign(j=o - ab["base"] + 1)


def stock_inicial(t3: pd.DataFrame, corte: str = CORTE) -> Dict[str, List[Dict[str, int]]]:
    """Per program ``[{"j", "n"}]``: episodes admitted by ``corte`` with no event (egress / exit / transfer) at or before it, by slot ``j`` of
    ``corte``. Interruptions (open episodes not enrolled at the cut) are part of the stock."""
    if t3.empty:
        return {}
    g = _abiertos(_perfil(t3), corte).groupby(["cod_programa", "j"]).size()
    salida: Dict[str, List[Dict[str, int]]] = {}
    for (prog, j), n in g.items():
        salida.setdefault(prog, []).append({"j": int(j), "n": int(n)})
    return salida


def interrupcion(t3: pd.DataFrame, corte: str = CORTE) -> Dict[str, float]:
    """Per program, the share of the stock at ``corte`` not enrolled (``matriculado_actual`` false); needs ``matriculado_actual`` of that cut."""
    if t3.empty:
        return {}
    ab = _abiertos(_perfil(t3), corte)
    no = (~ab["matriculado_actual"].astype(bool)).groupby(ab["cod_programa"]).mean()
    return {str(k): float(v) for k, v in no.items()}


def _ingresos_por_anio(t3: pd.DataFrame, traslados: pd.DataFrame) -> pd.Series:
    """Regular entrants per (program, entry year): admissions of period ``x10`` plus those of ``(x-1)20`` enter in year ``x`` (cohorts enter
    only at ``AAAA10``); non-regular admission suffixes are not entrants. The destination of a ``cuenta_abandono`` transfer is excluded."""
    if t3.empty:
        return pd.Series(dtype="int64")
    destino = set(traslados.loc[traslados["cuenta_abandono"].astype(bool), "destino_episodio_id"]) if len(traslados) else set()
    adm = t3["periodo_admision"].astype(str)
    regulares = t3[~t3["episodio_id"].isin(destino) & adm.str[4:].isin(["10", "20"])]
    adm = adm[regulares.index]
    anio = adm.str[:4].astype(int) + (adm.str[4:] == "20").astype(int)
    return regulares.groupby([regulares["cod_programa"].astype(str), anio]).size()


def ingresos(t3: pd.DataFrame, traslados: pd.DataFrame, anio: int) -> Dict[str, int]:
    """Regular entrants of ``anio`` per program: admissions of ``anio``10 plus admissions of ``anio - 1``20 (they enter at ``anio``10, ``j = 1``),
    excluding the destination episodes of ``cuenta_abandono`` transfers."""
    n = _ingresos_por_anio(t3, traslados)
    return {str(p): int(v) for (p, a), v in n.items() if a == anio}


def _perdidas(traslados: pd.DataFrame, desde: str, hasta: str) -> pd.DataFrame:
    """The ``cuenta_abandono`` transfers whose first destination period lies in ``[desde, hasta]``."""
    ok = traslados["cuenta_abandono"].astype(bool) & (traslados["primer_periodo_destino"] >= desde) & (traslados["primer_periodo_destino"] <= hasta)
    return traslados[ok]


def destinos(traslados: pd.DataFrame, desde: str, hasta: str, poblacion: Optional[Iterable[str]] = None) -> Dict[str, Dict[str, float]]:
    """Per origin program, share of its ``cuenta_abandono`` transfers by destination program (first destination period in ``[desde, hasta]``).
    With ``poblacion`` (programs of the T3 population) only those origins are kept and a destination outside it goes under ``FUERA_ALCANCE``.
    The shares of every origin add up to 1."""
    if traslados.empty:
        return {}
    t = _perdidas(traslados, desde, hasta)
    origen, dest = t["cod_programa_origen"].astype(str), t["cod_programa_destino"].astype(str)
    if poblacion is not None:
        pob = {str(p) for p in poblacion}
        origen_ok = origen.isin(pob)
        origen, dest = origen[origen_ok], dest[origen_ok]
        dest = dest.where(dest.isin(pob), FUERA_ALCANCE)
    n = dest.groupby([origen, dest]).size()
    return {str(o): {str(d): float(v) / float(g.sum()) for d, v in g.droplevel(0).items()} for o, g in n.groupby(level=0)}


def _semestre_fecha(fecha: pd.Series) -> pd.Series:
    """Semester ordinal of a title date: ``AAAA10`` for January-July, ``AAAA20`` for August-December."""
    f = pd.to_datetime(fecha, errors="coerce")
    return (f.dt.year * 2 + (f.dt.month > 7).astype(int)).astype("Int64")


def titulacion(t3: pd.DataFrame, titulos: pd.DataFrame, hasta: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
    """Per program ``{"proporcion_enlazada", "rezago_sem"}``: the share of egresses (``causa == 1``) matched to a title and the distribution of
    the lag, in semesters (index = lag), between the egress slot's period and the title's semester (clipped at 0). A title matches an egress by
    ``episodio_id`` when it has one, else by ``persona_key`` + program code (``codigo_carrera``); the earliest title counts. ``hasta``
    keeps only egresses and titles of semesters up to that period. ``rezago_sem`` is ``[]`` when nothing is linked."""
    if t3.empty:
        return {}
    p = _perfil(t3)
    limite = base_ordinal(hasta) if hasta else _SIN_EVENTO
    eg = p[(p["clase"] == "egresado") & (p["fin"] <= limite)]
    tit = titulos.assign(_ord=_semestre_fecha(titulos["fecha_titulacion"])).dropna(subset=["_ord"])
    tit = tit[tit["_ord"] <= limite]
    codigo = tit["codigo_carrera"].astype(str) if "codigo_carrera" in tit else tit["cod_programa"].astype(str)
    con_ep = tit["episodio_id"].notna() if "episodio_id" in tit else pd.Series(False, index=tit.index)
    por_ep = tit[con_ep].groupby("episodio_id")["_ord"].min().astype(float)
    por_pp = tit[~con_ep].groupby([tit.loc[~con_ep, "persona_key"], codigo[~con_ep]])["_ord"].min().astype(float)
    ord_ep = eg["episodio_id"].map(por_ep) if "episodio_id" in eg else pd.Series(np.nan, index=eg.index)
    if "persona_key" in eg and len(por_pp):
        ord_ep = ord_ep.fillna(pd.Series(list(zip(eg["persona_key"], eg["cod_programa"])), index=eg.index).map(por_pp.to_dict()))
    lag = (ord_ep.astype(float) - eg["fin"]).clip(lower=0)
    salida: Dict[str, Dict[str, Any]] = {}
    for prog in sorted(p["cod_programa"].unique()):
        propios = eg["cod_programa"] == prog
        ligados = lag[propios].dropna().astype(int)
        dist = (np.bincount(ligados) / len(ligados)).tolist() if len(ligados) else []
        salida[prog] = {"proporcion_enlazada": len(ligados) / int(propios.sum()) if propios.any() else 0.0, "rezago_sem": dist}
    return salida


_CLASE_A_SERIE = {"egresado": "egresos", "cambio_programa": "cambio_programa", "eliminado": "eliminacion", "dejo_ucn": "dejo_ucn"}
_COLUMNAS_SERIE = ("matricula_activa", "ingresos", "egresos", "cambio_programa", "eliminacion", "dejo_ucn", "matricula_banner")


def serie(t3: pd.DataFrame, matricula: pd.DataFrame, traslados: pd.DataFrame, desde_anio: int = 2016, hasta_anio: int = 2026) -> Dict[str, List[Dict[str, Any]]]:
    """Per program and year ``{"anio", "matricula_activa", "ingresos", "egresos", "cambio_programa", "eliminacion", "dejo_ucn", "matricula_banner"}``.

    ``matricula_activa`` is the stock at ``AAAA10`` (same definition as ``stock_inicial``); ``ingresos`` the regular entrants of the admission
    year; the exit counts sum both regular semesters of the year. ``matricula_banner`` (distinct persons with an enrollment state in ``AAAA10``
    in ``matricula``) is only a reference column."""
    if t3.empty:
        return {}
    p = _perfil(t3)
    anios = list(range(desde_anio, hasta_anio + 1))
    celdas = {(prog, a): dict.fromkeys(_COLUMNAS_SERIE, 0) for prog in sorted(p["cod_programa"].unique()) for a in anios}

    def poner(col: str, conteo: Iterable[Tuple[Tuple[str, int], int]]) -> None:
        for clave, n in conteo:
            if clave in celdas:
                celdas[clave][col] = int(n)

    for a in anios:
        poner("matricula_activa", (((prog, a), n) for prog, n in _abiertos(p, f"{a}10").groupby("cod_programa").size().items()))
    poner("ingresos", _ingresos_por_anio(t3, traslados).items())
    for clase, col in _CLASE_A_SERIE.items():
        sel = p[p["clase"] == clase]
        poner(col, sel.groupby(["cod_programa", sel["fin"] // 2]).size().items())
    if len(matricula):
        m = matricula[matricula["sem"] == "10"] if "sem" in matricula else matricula
        poner("matricula_banner", m.groupby([m["cod_programa"].astype(str), m["anio"].astype(int)])["persona_key"].nunique().items())
    salida: Dict[str, List[Dict[str, Any]]] = {}
    for (prog, a), fila in celdas.items():
        salida.setdefault(prog, []).append({"anio": a, **fila})
    return salida


# ------------------------------------------------------------------------------------------------------- backtest
def censurar_en(t3: pd.DataFrame, traslados: pd.DataFrame, origen: str) -> pd.DataFrame:
    """``t3`` as it was knowable at ``origen``: episodes admitted after it are dropped; an egress (``causa == 1``) counts only when its period is
    <= ``origen``; a definitive exit (``causa == 2``) counts when it was already on record at ``origen``. In T3 ``fin`` is the exit period itself:
    an ``explicita`` exit (an exit state in that period) is on record from ``fin`` on, so it is known when ``fin <= origen``; an ``ausencia`` exit
    (no enrollment for ``AUSENCIA_PERIODOS`` periods, ``fin`` = the first absent period) is only recognised once that first period is over, so it is
    known when ``fin <= origen - AUSENCIA_PERIODOS + 1`` (the person is absent at ``origen``, still possibly a late return). A missing / unknown
    ``salida_tipo`` (no column, NaN) takes the conservative absence rule. Every other episode is censored at ``origen`` (``causa = 0``, ``tiempo`` =
    the slot of ``origen``, whatever the slot of the unknowable event), so it stays open in the stock, as an interruption does in production. A known exit keeps ``cambio_programa`` only if its
    ``cuenta_abandono`` transfer (matched by ``origen_episodio_id``) has ``primer_periodo_destino <= origen``; otherwise it is classified by its
    own state (``eliminado`` academic E, else ``dejo_ucn``). Without a matching transfer row the flag is kept as it came."""
    o = base_ordinal(origen)
    base = t3["periodo_admision"].map(base_ordinal).astype(int)
    d = t3[base <= o].copy()
    base = base[d.index]
    tiempo = d["tiempo"].astype(int)
    fin = base + tiempo - 1
    explicita = (d["salida_tipo"] == "explicita") if "salida_tipo" in d else pd.Series(False, index=d.index)
    salida_conocida = fin <= o - AUSENCIA_PERIODOS + 1
    salida_conocida = salida_conocida.where(~explicita, fin <= o)
    conocido = ((d["causa"] == 1) & (fin <= o)) | ((d["causa"] == 2) & salida_conocida)
    d["causa"] = d["causa"].where(conocido, 0)
    d["tiempo"] = tiempo.where(conocido, o - base + 1)
    if len(traslados) and "cambio_programa" in d and "episodio_id" in d:
        fecha = traslados[traslados["cuenta_abandono"].astype(bool)].groupby("origen_episodio_id")["primer_periodo_destino"].min()
        posterior = d["cambio_programa"].astype(bool) & d["episodio_id"].map(fecha).gt(origen).fillna(False).astype(bool)
        d["cambio_programa"] = d["cambio_programa"].astype(bool) & ~posterior
    return d


def _ventana(origen: str) -> Tuple[str, bool]:
    """Start of the ``VENTANA_SEM`` regular periods ending at ``origen``, clipped at ``PRIMER_PERIODO``, and whether it was clipped."""
    inicio = _periodo(base_ordinal(origen) - VENTANA_SEM + 1)
    return max(inicio, PRIMER_PERIODO), inicio < PRIMER_PERIODO


def entradas_backtest(t3: pd.DataFrame, traslados: pd.DataFrame, titulos: pd.DataFrame, matricula: pd.DataFrame, origen: str,
                      auditar: bool = False, conocido: Optional[pd.DataFrame] = None) -> Dict[str, Any]:
    """Inputs of the backtest at ``origen`` (one of ``ORIGENES``): only information of periods up to ``origen`` enters the rates, the stock,
    the destinations and the graduation lags; what happened after it is returned apart as ``observado`` / ``ingresos_reales``.
    Rates, stock and graduation read ``censurar_en(t3, traslados, origen)``: an exit or transfer that was not yet knowable at ``origen`` (an absence
    exit needs its period to be over, an explicit one is known in its own period, a transfer needs ``primer_periodo_destino <= origen``) is not an event, exactly as in a
    real run at that date; ``destinos`` uses the same transfer-date filter.
    ``conocido`` (``quantum_origen.conocido_en``) replaces that frame: ``censurar_en`` reads the final episodes, where an exit undone by a later
    return never happened, so on its own it lets the origin know who came back. The nominal length of each program is then also the one of the
    episodes known at the origin (two programs were shortened later). Without it the older rule is used.

    The rate window is the ``VENTANA_SEM`` regular periods ending at ``origen`` (as ``VENTANA`` in production), clipped at
    ``PRIMER_PERIODO`` and flagged ``ventana_corta`` when clipped; the cause
    window ends at ``min(origen, CAUSA_HASTA)``. ``t3`` needs ``facultad``. ``auditar`` adds ``_auditoria_periodos`` (the periods consumed
    per source), meant for tests."""
    if origen not in ORIGENES:
        raise ValueError(f"origen must be one of {ORIGENES}, got {origen!r}")
    desde, corta = _ventana(origen)
    causa_hasta = min(origen, CAUSA_HASTA)
    duracion_de = t3 if conocido is None else conocido
    if conocido is None:
        conocido = censurar_en(t3, traslados, origen)
    expo, expo_causa = exposicion(conocido, desde, origen), exposicion(conocido, desde, causa_hasta)
    observado = serie(t3, matricula, traslados, int(origen[:4]) + 1, 2026)
    por_prog = t3.assign(cod_programa=t3["cod_programa"].astype(str)).groupby("cod_programa")
    salida: Dict[str, Any] = {
        "origen": origen, "ventana": [desde, origen], "ventana_corta": corta, "causa_hasta": causa_hasta,
        "tasas": tasas(expo, expo_causa, ultimo_periodo=periodo_incompleto(origen)), "stock": stock_inicial(conocido, origen),
        "destinos": destinos(traslados, desde, origen, conocido["cod_programa"].astype(str).unique()),
        "titulacion": titulacion(conocido, titulos, hasta=origen),
        "facultad": por_prog["facultad"].first().to_dict(),
        "ingresos_reales": {k: {r["anio"]: r["ingresos"] for r in v} for k, v in observado.items()}, "observado": observado}
    if "duracion_nominal_sem" in t3:
        duracion = duracion_de.assign(cod_programa=duracion_de["cod_programa"].astype(str)).groupby("cod_programa")["duracion_nominal_sem"].first()
        salida["duracion_nominal_sem"] = {k: int(v) for k, v in duracion.items()}
    if auditar:
        usados = [{"fuente": "exposicion", "periodo": x} for x in sorted(expo["periodo"].unique())]
        usados += [{"fuente": "exposicion_causa", "periodo": x} for x in sorted(expo_causa["periodo"].unique())]
        usados.append({"fuente": "stock", "periodo": origen})
        if len(traslados):
            usados += [{"fuente": "destinos", "periodo": x} for x in sorted(_perdidas(traslados, desde, origen)["primer_periodo_destino"].unique())]
        salida["_auditoria_periodos"] = usados
    return salida


# ------------------------------------------------------------------------------------------------------- yearly history (D139)
ANIO_DESDE_HISTORIA = 2015                        # first entry cohort of the yearly history (``PRIMER_PERIODO`` is its first period)
CLAVE_HISTORIA = "historia"                       # key of the extra row of ``neural_mart.quantum_tasas`` that holds it
_EV4 = len(EVENTOS) - 1                           # the four exit-or-egreso outcomes; ``sigue`` is the last column
_TOL_VIVO = 1e-9


def _conteos_por_slot(j: np.ndarray, evento: np.ndarray) -> np.ndarray:
    """``(J + 1, 5)`` counts of events by slot (row index = ``j``; row 0 stays empty), columns in ``EVENTOS`` order."""
    codigo = pd.Series(evento).map({e: i for i, e in enumerate(EVENTOS)}).to_numpy(dtype=int)
    c = np.zeros((int(j.max()) + 1 if len(j) else 1, len(EVENTOS)))
    np.add.at(c, (j, codigo), 1)
    return c


def _retencion(c: np.ndarray, min_n: int) -> Optional[float]:
    """``1 -`` cumulative exit (eliminacion + dejo_ucn, competing risks) over slots 1-2 of the raw hazards ``c`` (the curve of the retention lever)."""
    riesgo = c.sum(1)
    if c.shape[0] < 2 or riesgo[1] < min_n:
        return None
    vivo, salida = 1.0, 0.0
    for j in (1, 2):
        n = riesgo[j] if j < c.shape[0] else 0.0
        if n <= 0:
            return None if vivo > _TOL_VIVO else 1.0 - salida
        h = c[j, :_EV4] / n
        salida += vivo * (h[_I_ELIM] + h[_I_DEJO])
        vivo *= max(0.0, 1.0 - float(h.sum()))
    return 1.0 - salida


def _egreso_oportuno(c: np.ndarray, duracion: int, min_n: int) -> Optional[float]:
    """Cumulative egreso (competing risks) up to slot ``duracion + 2`` of the raw hazards ``c`` (the curve of the timely-graduation lever)."""
    riesgo = c.sum(1)
    if c.shape[0] < 2 or riesgo[1] < min_n or duracion < 1:
        return None
    vivo, egreso = 1.0, 0.0
    for j in range(1, duracion + 3):
        n = riesgo[j] if j < c.shape[0] else 0.0
        if n <= 0:
            return None if vivo > _TOL_VIVO else egreso
        h = c[j, :_EV4] / n
        egreso += vivo * h[_I_EGRESO]
        vivo *= max(0.0, 1.0 - float(h.sum()))
    return egreso


def _salida_por_slot(d: pd.DataFrame, dmax: int) -> Tuple[np.ndarray, np.ndarray]:
    """``(at risk, exits)`` by slot (index = ``j``) of the rows at slots 3 to ``dmax + 2``; exits are eliminacion + dejo_ucn."""
    d = d[(d["j"] >= 3) & (d["j"] <= dmax + 2)]
    j = d["j"].astype(int).to_numpy()
    sale = d["evento"].isin(["eliminacion", "dejo_ucn"]).to_numpy()
    return np.bincount(j, minlength=dmax + 3).astype(float), np.bincount(j[sale], minlength=dmax + 3).astype(float)


def _pesos_salida(ventana_filas: pd.DataFrame, dmax: int) -> Optional[np.ndarray]:
    """Share of the people at risk by slot (3 to ``dmax + 2``) in the pooled window: the weights of the direct standardization (``None`` when empty)."""
    riesgo, _ = _salida_por_slot(ventana_filas, dmax)
    total = riesgo.sum()
    return riesgo / total if total > 0 else None


def _salida_estandarizada(d: pd.DataFrame, dmax: int, pesos: Optional[np.ndarray], min_n: int) -> Tuple[int, Optional[float]]:
    """``(people at risk, standardized exit hazard)`` of the rows ``d`` at slots 3 to ``dmax + 2``: the sum over slots of the hazard at that slot
    times the window's share of people at risk there (direct standardization, so the mix of slots of a year does not matter). ``None`` below
    ``min_n`` at risk, without weights, or when a slot with weight has nobody at risk."""
    riesgo, salen = _salida_por_slot(d, dmax)
    n = int(riesgo.sum())
    if pesos is None or n < min_n or n == 0:
        return n, None
    con_peso = pesos > 0
    if (riesgo[con_peso] <= 0).any():
        return n, None
    return n, float((pesos[con_peso] * salen[con_peso] / riesgo[con_peso]).sum())


def _media_ponderada(valores: List[Tuple[float, Optional[float]]]) -> Optional[float]:
    validos = [(w, v) for w, v in valores if v is not None and w > 0]
    total = sum(w for w, _ in validos)
    return sum(w * v for w, v in validos) / total if total else None


def historia(expo: pd.DataFrame, duracion: Mapping[str, Any], ventana: Tuple[str, str] = VENTANA, hasta: str = CORTE,
             ultimo_periodo: Optional[str] = None, min_n: int = MIN_RIESGO, primer_periodo: str = PRIMER_PERIODO,
             anio_desde: int = ANIO_DESDE_HISTORIA) -> Dict[str, Any]:
    """Yearly history of the lever measures per program and faculty, from the same exposure rows and classes as ``tasas`` (``exposicion``
    over ``[primer_periodo, hasta]``), raw (no shrinkage). Aggregates only.

    * Per entry cohort ``anio`` (admissions of ``anio``10 and ``anio - 1``20; a cohort whose first slot lies before ``primer_periodo`` is left
      out): ``n`` (people at risk in slot 1), ``retencion`` (``_retencion``: ``1 -`` exit over slots 1-2; ``None`` when slot 2 of the cohort is
      not yet observed), ``egreso_oportuno`` (cumulative egreso up to slot ``duracion + 2``; only for cohorts observed up to that slot, and
      strictly before ``ultimo_periodo`` -- the incomplete last period of the egreso recording, D133 -- when given). A cohort with ``n < min_n``
      keeps its ``n`` but publishes no rate.
    * Per calendar year, ``salida``: ``n_riesgo`` and the exit hazard ``tasa`` over slots 3 to ``duracion + 2``, directly standardized by slot with
      the window's mix of people at risk (``_salida_estandarizada``). Only years with both semesters observed and with cohorts old enough to cover
      every slot (the first years of the mart are left-truncated: only early slots, with the highest exits) are kept; a faculty uses its largest duration.
    * ``agrupada``: the same measures pooled over ``ventana`` (the engine's own window), so a yearly value can be compared with it.
    A faculty pools the counts of its programs (retention, later exit); its timely graduation is the entrant-weighted mean of its programs'
    (each program has its own duration)."""
    d = expo[expo["periodo"] <= hasta]
    if d.empty:
        return {"version": 1, "anio_desde": anio_desde, "min_n": min_n, "ventana": list(ventana), "programas": {}, "facultades": {}}
    ordinal = d["periodo"].map({p: base_ordinal(p) for p in d["periodo"].unique()}).astype(int)
    primera = ordinal - d["j"].astype(int) + 1                                   # ordinal of the first slot of the episode
    d = d.assign(_ord=ordinal, _anio=(primera + 1) // 2, _calendario=d["periodo"].str[:4].astype(int))
    d = d[(primera >= base_ordinal(primer_periodo)) & (d["_anio"] >= anio_desde)]
    o_hasta = base_ordinal(hasta)
    o_limite_egreso = base_ordinal(ultimo_periodo) if ultimo_periodo else o_hasta + 1   # a slot must lie strictly before this ordinal
    en_ventana = d[(d["periodo"] >= ventana[0]) & (d["periodo"] <= ventana[1])]
    j_de = lambda x: x["j"].astype(int).to_numpy()                               # noqa: E731
    ev_de = lambda x: x["evento"].to_numpy()                                      # noqa: E731

    def egreso_de(x: pd.DataFrame, dur: int) -> Optional[float]:
        x = x[x["_ord"] < o_limite_egreso]
        return _egreso_oportuno(_conteos_por_slot(j_de(x), ev_de(x)), dur, min_n) if len(x) else None

    def medidas(x: pd.DataFrame, dur: Optional[int], dmax: Optional[int]) -> Dict[str, Any]:
        """Pooled measures of the rows ``x`` (used for the window): ``n``, ``retencion``, ``egreso_oportuno``, ``salida_posterior``, ``n_riesgo``."""
        if x.empty:
            return {"n": 0, "retencion": None, "egreso_oportuno": None, "salida_posterior": None, "n_riesgo": 0}
        c = _conteos_por_slot(j_de(x), ev_de(x))
        n_riesgo, tasa = (0, None) if not dmax else _salida_estandarizada(x, dmax, _pesos_salida(x, dmax), min_n)
        return {"n": int(c.sum(1)[1]) if c.shape[0] > 1 else 0, "retencion": _retencion(c, min_n),
                "egreso_oportuno": egreso_de(x, dur) if dur else None, "salida_posterior": tasa, "n_riesgo": int(n_riesgo)}

    def cohortes(x: pd.DataFrame, dur: Optional[int]) -> List[Dict[str, Any]]:
        salida = []
        for anio, g in x.groupby("_anio"):
            c = _conteos_por_slot(j_de(g), ev_de(g))
            n = int(c.sum(1)[1]) if c.shape[0] > 1 else 0
            retencion = egreso = None
            if n >= min_n:
                if 2 * int(anio) + 1 <= o_hasta:                                   # slot 2 of the AAAA10 admissions is observed
                    retencion = _retencion(c, min_n)
                if dur and 2 * int(anio) + dur + 1 < o_limite_egreso:               # slot duracion + 2 of the AAAA10 admissions is observed
                    egreso = egreso_de(g, dur)
            salida.append({"anio": int(anio), "n": n, "retencion": retencion, "egreso_oportuno": egreso})
        return salida

    def anuales(x: pd.DataFrame, ventana_filas: pd.DataFrame, dmax: Optional[int]) -> List[Dict[str, Any]]:
        """Later exit by calendar year, standardized by slot with the window's mix. A year counts only when both semesters are observed and the
        earliest cohort (``primer_periodo``) is old enough to put people at risk in EVERY slot 3..``dmax + 2`` already at its first semester: the
        first years of the mart hold only early slots (left truncation) and are not comparable with the window."""
        pesos = _pesos_salida(ventana_filas, dmax) if dmax else None
        if pesos is None:
            return []
        salida = []
        for anio, g in x[(x["j"] >= 3) & (x["j"] <= dmax + 2)].groupby("_calendario"):
            if base_ordinal(f"{int(anio)}20") > o_hasta or base_ordinal(primer_periodo) + dmax + 1 > 2 * int(anio):
                continue
            n_riesgo, tasa = _salida_estandarizada(g, dmax, pesos, min_n)
            salida.append({"anio": int(anio), "n_riesgo": n_riesgo, "tasa": tasa})
        return salida

    programas: Dict[str, Any] = {}
    duraciones: Dict[str, Tuple[str, int]] = {}
    peso_egreso: Dict[str, Dict[str, List[Tuple[float, Optional[float]]]]] = {}
    for prog, g in d.groupby("cod_programa"):
        dur = duracion.get(str(prog))
        dur = int(dur) if dur is not None and not pd.isna(dur) else None
        fac = str(g["facultad"].iloc[0])
        ventana_prog = en_ventana[en_ventana["cod_programa"] == prog]
        agrupada = medidas(ventana_prog, dur, dur)
        programas[str(prog)] = {"facultad": fac, "cohortes": cohortes(g, dur), "salida": anuales(g, ventana_prog, dur), "agrupada": agrupada}
        duraciones[str(prog)] = (fac, dur or 0)
        acum = peso_egreso.setdefault(fac, {"agrupada": []})
        acum["agrupada"].append((float(agrupada["n"]), agrupada["egreso_oportuno"]))
        for fila in programas[str(prog)]["cohortes"]:
            acum.setdefault(str(fila["anio"]), []).append((float(fila["n"]), fila["egreso_oportuno"]))

    facultades: Dict[str, Any] = {}
    for fac, g in d.groupby("facultad"):
        propio = peso_egreso[str(fac)]
        filas = cohortes(g, None)
        for fila in filas:
            fila["egreso_oportuno"] = _media_ponderada(propio.get(str(fila["anio"]), []))
        dmax = max([dur for f, dur in duraciones.values() if f == str(fac)] or [0])
        ventana_fac = en_ventana[en_ventana["facultad"] == fac]
        agrupada = medidas(ventana_fac, None, dmax)
        agrupada["egreso_oportuno"] = _media_ponderada(propio["agrupada"])
        facultades[str(fac)] = {"cohortes": filas, "salida": anuales(g, ventana_fac, dmax), "agrupada": agrupada}
    return {"version": 1, "anio_desde": anio_desde, "min_n": min_n, "ventana": list(ventana), "programas": programas, "facultades": facultades}
