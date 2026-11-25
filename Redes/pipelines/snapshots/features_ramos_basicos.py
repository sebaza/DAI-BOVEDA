"""Point-in-time performance in the basic-science families (design docs/superpowers/specs/2026-11-24-neural-ramos-basicos-design.md).

Families: the department of a course is the department code that the grade history (``neural_stg.ban_historia_notas``) reports
most often for it (``departamento_por_curso``; the rule of ``t2.Q_DEPTOS``); ``mat`` = DAMA (Mathematics), ``fis`` = DAFI (Physics),
``qui`` = DAQU (Chemistry). DAIQ (chemical engineering) and HAEF (physical education) are left out on purpose.

``senales_corte`` (T1, T3, T4, T5, T6; one row per cut ``(episodio_id, k)``), per family ``f``:
* ``f_n_eval``: evaluated attempts of the family in the slots ``<= k``; ``f_n_rep``: those not approved;
* ``f_tasa_rep`` = ``f_n_rep / f_n_eval`` (NaN when ``f_n_eval`` = 0); ``f_prom``: mean evaluated, non-inherited grade (NaN without one);
* ``f_sin_intentos``: 1 when ``f_n_eval`` = 0 (the model sees why the rate is missing);
* ``rb_n_p58``: family attempts in the periods without recorded failures (P58, 201920 / 202010). Those attempts are NOT evaluated
  attempts here (``features_t3.intentos_para_features`` convention), so every count above is a lower bound for the cuts that cross them.
Slots come from ``features.slot_vectorizado``: a winter / summer period counts at the next cut. ``k < 1`` has no courses: NaN.

``senales_t2`` (T2; one row per evaluated attempt in period ``p``): one-hot of the family of the attempt's course and the student's
(episode's) record in THAT family in periods strictly before ``p`` (``fam_*_prev``; NaN when the course is outside the families).

Leakage guards (``tests/unit/test_ramos_basicos.py``): changing or deleting any attempt after the cut (T2: of period ``p`` or later)
never changes a signal. Nothing here touches a database.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from . import features as F
from . import rules_t3 as R3

FAMILIAS: Dict[str, str] = {"DAMA": "mat", "DAFI": "fis", "DAQU": "qui"}
NOMBRES = ("mat", "fis", "qui")
# Coquimbo teaches the basic sciences in DCCB (mixed) and some first-year mathematics in SSED: family by the normalised course title
DEPTOS_POR_TITULO = ("DCCB", "SSED")
TITULOS_FAMILIA = (("mat", re.compile(r"CALCULO|ALGEBRA|MATEMATICA|ECUACIONES DIFERENCIALES")),
                   ("fis", re.compile(r"FISICA|MECANICA|ELECTROMAGNETISMO")),
                   ("qui", re.compile(r"QUIMICA")))
SUFIJOS = ("n_eval", "n_rep", "tasa_rep", "prom", "sin_intentos")
COLS_CORTE: List[str] = [f"{f}_{s}" for f in NOMBRES for s in SUFIJOS] + ["rb_n_p58"]
COLS_T2: List[str] = [*(f"fam_{f}" for f in NOMBRES), *(f"fam_{s}_prev" for s in SUFIJOS), "fam_n_p58_prev"]


# ---------------------------------------------------------------------------------------------
# families
# ---------------------------------------------------------------------------------------------
def departamento_por_curso(conteos: pd.DataFrame) -> pd.DataFrame:
    """``conteos``: ``codigo_asignatura``, ``cod_depto``, ``n`` (rows of the grade history). The most frequent department of each
    course; a tie goes to the alphabetically first code (as ``t2.Q_DEPTOS`` orders)."""
    c = conteos.dropna(subset=["cod_depto"]).groupby(["codigo_asignatura", "cod_depto"], as_index=False)["n"].sum()
    c = c.sort_values(["codigo_asignatura", "n", "cod_depto"], ascending=[True, False, True], kind="stable")
    return c.drop_duplicates("codigo_asignatura")[["codigo_asignatura", "cod_depto"]].reset_index(drop=True)


def normalizar_titulo(titulo) -> str:
    """Upper case, no accents, single spaces, trimmed (the grade history has accent, case and padding noise); ``""`` for a missing title."""
    if titulo is None or (isinstance(titulo, float) and np.isnan(titulo)):
        return ""
    t = unicodedata.normalize("NFKD", str(titulo))
    return " ".join("".join(c for c in t if not unicodedata.combining(c)).upper().split())


def familia_por_titulo(titulo) -> Optional[str]:
    """Family of a Coquimbo course from its normalised title (``TITULOS_FAMILIA``, mathematics first); ``None`` when none matches."""
    t = normalizar_titulo(titulo)
    return next((f for f, rx in TITULOS_FAMILIA if rx.search(t)), None)


def titulo_por_curso(conteos: pd.DataFrame) -> pd.Series:
    """``codigo_asignatura -> most frequent normalised title`` from ``conteos`` (``codigo_asignatura``, ``titulo``, ``n``); ties go to the
    alphabetically first title."""
    c = conteos.assign(titulo=conteos["titulo"].map(normalizar_titulo))
    c = c.loc[c["titulo"] != ""].groupby(["codigo_asignatura", "titulo"], as_index=False)["n"].sum()
    c = c.sort_values(["codigo_asignatura", "n", "titulo"], ascending=[True, False, True], kind="stable").drop_duplicates("codigo_asignatura")
    return pd.Series(c["titulo"].to_numpy(), index=c["codigo_asignatura"].to_numpy())


def familia_por_curso(deptos: pd.DataFrame, titulos: Optional[pd.DataFrame] = None) -> pd.Series:
    """``codigo_asignatura -> mat | fis | qui`` for the courses of the three families only. DAMA / DAFI / DAQU map as a whole department;
    the Coquimbo departments ``DEPTOS_POR_TITULO`` (DCCB, SSED) map by the course's most frequent title (``titulos``: ``codigo_asignatura``,
    ``titulo``, ``n``; without it those courses have no family). Any other department is left out."""
    d = deptos.drop_duplicates("codigo_asignatura")
    fam = d["cod_depto"].map(FAMILIAS)
    out = pd.Series(fam.to_numpy(), index=d["codigo_asignatura"].to_numpy())
    if titulos is not None and len(titulos):
        por_titulo = d.loc[d["cod_depto"].isin(DEPTOS_POR_TITULO), "codigo_asignatura"]
        tit = titulo_por_curso(titulos)
        ff = tit.reindex(por_titulo.to_numpy()).map(familia_por_titulo)
        out.loc[por_titulo.to_numpy()] = ff.to_numpy()
    return out.dropna()


def marcar(intentos: pd.DataFrame, familia: pd.Series) -> pd.DataFrame:
    """Family attempts with ``fam``, ``p58``, ``ev`` (evaluated outside P58), ``rep``, ``nn`` / ``sn`` (grades for the average)."""
    a = intentos.assign(fam=intentos["codigo_asignatura"].map(familia))
    a = a.loc[a["fam"].notna()].copy()
    a["periodo"] = a["periodo"].astype(str)
    a["p58"] = a["periodo"].isin(R3.PERIODOS_SIN_REPROBACION)
    a["ev"] = a["es_intento_evaluado"].astype("boolean").fillna(False).astype(bool) & ~a["p58"]
    aprob = a["aprobado_curricular"].astype("boolean").fillna(False).astype(bool)
    a["rep"] = a["ev"] & ~aprob
    nota = pd.to_numeric(a["nota_numerica"], errors="coerce")
    a["nn"] = a["ev"] & nota.notna() & ~a["nota_es_heredada"].astype("boolean").fillna(False).astype(bool)
    a["sn"] = nota.where(a["nn"], 0.0).astype("float64")
    for c in ("ev", "rep", "nn", "p58"):
        a[c] = a[c].astype("int64")
    return a


def _derivadas(n_eval, n_rep, nn, sn) -> Dict[str, np.ndarray]:
    n_eval, n_rep = np.asarray(n_eval, "float64"), np.asarray(n_rep, "float64")
    nn, sn = np.asarray(nn, "float64"), np.asarray(sn, "float64")
    with np.errstate(invalid="ignore", divide="ignore"):
        return {"n_eval": n_eval, "n_rep": n_rep, "tasa_rep": np.where(n_eval > 0, n_rep / n_eval, np.nan),
                "prom": np.where(nn > 0, sn / nn, np.nan), "sin_intentos": (n_eval == 0).astype("float64")}


# ---------------------------------------------------------------------------------------------
# per cut (T1, T3-T6)
# ---------------------------------------------------------------------------------------------
def senales_corte(cortes: pd.DataFrame, intentos: pd.DataFrame, familia: pd.Series) -> pd.DataFrame:
    """One row per ``(episodio_id, k)`` of ``cortes`` (``episodio_id``, ``k``, ``periodo_admision``), in its order, with ``COLS_CORTE``.
    ``intentos``: ``episodio_id``, ``periodo``, ``codigo_asignatura``, ``es_intento_evaluado``, ``aprobado_curricular``,
    ``nota_numerica``, ``nota_es_heredada``."""
    c = cortes[["episodio_id", "k", "periodo_admision"]].reset_index(drop=True).copy()
    c["episodio_id"] = c["episodio_id"].astype("int64")
    c["k"] = c["k"].astype("int64")
    uni = c.drop_duplicates("episodio_id")
    base = pd.Series(F.base_ordinales(uni["periodo_admision"]).to_numpy(), index=uni["episodio_id"].to_numpy())
    a = marcar(intentos.loc[intentos["episodio_id"].isin(base.index)], familia)
    a["episodio_id"] = a["episodio_id"].astype("int64")
    a["j"] = F.slot_vectorizado(a["periodo"], a["episodio_id"].map(base))
    a = a.loc[a["j"].notna(), ["episodio_id", "j", "fam", "ev", "rep", "nn", "sn", "p58"]]
    m = c[["episodio_id", "k"]].drop_duplicates().merge(a, on="episodio_id")
    m = m.loc[m["j"] <= m["k"]]
    g = m.groupby(["episodio_id", "k", "fam"])[["ev", "rep", "nn", "sn", "p58"]].sum()
    idx = pd.MultiIndex.from_frame(c[["episodio_id", "k"]])
    out = c[["episodio_id", "k"]].copy()
    for f in NOMBRES:
        gf = g.xs(f, level="fam") if f in g.index.get_level_values("fam") else g.iloc[0:0].droplevel("fam")
        gf = gf.reindex(idx).fillna(0.0)
        for s, v in _derivadas(gf["ev"], gf["rep"], gf["nn"], gf["sn"]).items():
            out[f"{f}_{s}"] = v
    out["rb_n_p58"] = m.groupby(["episodio_id", "k"])["p58"].sum().reindex(idx).fillna(0.0).to_numpy("float64")
    out.loc[out["k"] < 1, COLS_CORTE] = np.nan
    return out[["episodio_id", "k", *COLS_CORTE]]


# ---------------------------------------------------------------------------------------------
# per T2 attempt
# ---------------------------------------------------------------------------------------------
def senales_t2(filas: pd.DataFrame, intentos: pd.DataFrame, familia: pd.Series) -> pd.DataFrame:
    """``filas``: ``intento_id``, ``episodio_id``, ``periodo``, ``codigo_asignatura`` (the T2 units); same order out, with ``COLS_T2``.
    The record reads only the episode's family attempts of periods STRICTLY before the row's period."""
    t = filas[["intento_id", "episodio_id", "periodo", "codigo_asignatura"]].reset_index(drop=True).copy()
    t["fam"] = t["codigo_asignatura"].map(familia)
    t["per"] = pd.to_numeric(t["periodo"].astype(str), errors="coerce")
    out = t[["intento_id"]].copy()
    for f in NOMBRES:
        out[f"fam_{f}"] = (t["fam"] == f).astype("float64").to_numpy()
    a = marcar(intentos.loc[intentos["episodio_id"].isin(set(t["episodio_id"].dropna()))], familia)
    a["per"] = pd.to_numeric(a["periodo"], errors="coerce")
    a = a.loc[a["per"].notna()]
    # running sums per (episode, family, period); the lookup takes the last period strictly before the row's
    g = a.groupby(["episodio_id", "fam", "per"], sort=True)[["ev", "rep", "nn", "sn", "p58"]].sum().reset_index()
    g[["ev", "rep", "nn", "sn", "p58"]] = g.groupby(["episodio_id", "fam"])[["ev", "rep", "nn", "sn", "p58"]].cumsum()
    con = t.loc[t["fam"].notna() & t["per"].notna()].copy()
    con["_pos"] = con.index
    con = con.sort_values("per", kind="stable")
    h = pd.merge_asof(con[["_pos", "episodio_id", "fam", "per"]], g.sort_values("per", kind="stable"), on="per",
                      by=["episodio_id", "fam"], allow_exact_matches=False, direction="backward")
    h = h.set_index("_pos").reindex(t.index)
    tiene = t["fam"].notna().to_numpy() & t["per"].notna().to_numpy()
    d = _derivadas(h["ev"].fillna(0.0), h["rep"].fillna(0.0), h["nn"].fillna(0.0), h["sn"].fillna(0.0))
    for s, v in d.items():
        out[f"fam_{s}_prev"] = np.where(tiene, v, np.nan)
    out["fam_n_p58_prev"] = np.where(tiene, h["p58"].fillna(0.0).to_numpy("float64"), np.nan)
    return out[["intento_id", *COLS_T2]]
