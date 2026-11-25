"""Course-type groups relative to the student's program (design docs/superpowers/specs/2026-11-24-neural-ramos-basicos-design.md,
section «Course-type groups»): every course is ``profesional`` (own discipline), ``basicas`` (basic sciences), ``general`` (general
formation) or ``otras`` (other disciplines) FOR THE PROGRAM it is taken in, or ``excluido`` (convalidations, no department).

Rule (``grupo_departamento``). The teaching department of a course is the department code that the grade history reports most often for
it (``features_ramos_basicos.departamento_por_curso``). Per (program, course):
* ``excluido``: department ACNV (convalidations), ``0000`` (not assigned) or none;
* basic-science departments ``DEPTOS_BASICOS`` (DAMA, DAFI, DAQU, DCCB) and the SSED courses whose title is a mathematics / physics /
  chemistry family (``features_ramos_basicos.familia_por_curso``): ``basicas``; ``profesional`` when the program belongs to the
  «CIENCIAS BASICAS» knowledge area (there those courses are the discipline itself);
* general-formation units ``DEPTOS_GENERALES`` (the other SSED courses included): ``general``, unless the unit accounts for at least
  ``UMBRAL_GENERAL`` (15 %) of the program's course enrolments: then ``profesional`` (e.g. Theology in Philosophy and Religion);
* UNFP (elective professional formation): ``profesional``;
* any other department: ``profesional`` from ``UMBRAL_OTRAS`` (5 %) of the program's enrolments, ``otras`` below it.
The share is the enrolments of the program's students in the department over all the enrolments of the program's students, over the
WHOLE history: static course metadata (the same rationale as the department map itself), not a per-student fact.

Signals (``senales_corte``, ``senales_t2``) mirror ``features_ramos_basicos`` with the groups as families: per group ``g`` in
``prof``, ``bas``, ``gen``, ``otr`` the attempts, failures, rate, mean grade and no-attempt indicator up to the cut (D26 point-in-time;
summer / winter periods count at the next cut; P58 periods excluded from the counts and flagged in ``tr_n_p58``); T2: one-hot of the group
of the target course and the student's record in that group in strictly earlier periods. Nothing here touches a database.
"""
from __future__ import annotations

import re
from typing import Dict, List, Mapping, Optional

import numpy as np
import pandas as pd

from . import features as F
from . import features_ramos_basicos as RB

GRUPOS = ("profesional", "basicas", "general", "otras")
EXCLUIDO = "excluido"
PREFIJOS: Dict[str, str] = {"profesional": "prof", "basicas": "bas", "general": "gen", "otras": "otr"}
NOMBRES = tuple(PREFIJOS[g] for g in GRUPOS)
DEPTOS_EXCLUIDOS = frozenset({"ACNV", "0000"})
DEPTOS_BASICOS = {"DAMA", "DAFI", "DAQU", "DCCB"}
DEPTOS_GENERALES = {"DATE", "DCTE", "UNFV", "UNFG", "UNFI", "UNFE", "UNFB", "UNFC", "DDOC", "EAIN", "SSED"}
DEPTO_ELECTIVO_PROFESIONAL = "UNFP"
DEPTO_POR_TITULO = "SSED"
UMBRAL_GENERAL = 0.15
UMBRAL_OTRAS = 0.05
AREA_CIENCIAS_BASICAS = "CIENCIAS BASICAS"
SUFIJOS = RB.SUFIJOS
COLS_CORTE: List[str] = [f"{p}_{s}" for p in NOMBRES for s in SUFIJOS] + ["tr_n_p58"]
COLS_T2: List[str] = [*(f"tipo_{p}" for p in NOMBRES), *(f"tipo_{s}_prev" for s in SUFIJOS), "tipo_n_p58_prev"]


# ---------------------------------------------------------------------------------------------
# the grouping rule
# ---------------------------------------------------------------------------------------------
def area_es_ciencias_basicas(area) -> bool:
    """True for the knowledge area «CIENCIAS BASICAS» (any case, with or without accents, extra blanks ignored)."""
    return RB.normalizar_titulo(area) == AREA_CIENCIAS_BASICAS


def _sin_depto(cod_depto) -> bool:
    return cod_depto is None or (isinstance(cod_depto, float) and np.isnan(cod_depto)) or cod_depto is pd.NA or cod_depto in DEPTOS_EXCLUIDOS


def grupo_departamento(cod_depto, share: float = 0.0, area_basicas: bool = False, familia_basica: bool = False) -> str:
    """Group of a course taught by ``cod_depto`` in a program where that department has ``share`` of the enrolments (a missing share is
    0); ``area_basicas`` marks a program of the basic-science area; ``familia_basica`` marks an SSED course whose title is a basic-science
    family (it only matters for SSED)."""
    if _sin_depto(cod_depto):
        return EXCLUIDO
    if cod_depto in DEPTOS_BASICOS or (cod_depto == DEPTO_POR_TITULO and familia_basica):
        return "profesional" if area_basicas else "basicas"
    share = 0.0 if share is None or (isinstance(share, float) and np.isnan(share)) else float(share)
    if cod_depto in DEPTOS_GENERALES:
        return "profesional" if share >= UMBRAL_GENERAL else "general"
    if cod_depto == DEPTO_ELECTIVO_PROFESIONAL:
        return "profesional"
    return "profesional" if share >= UMBRAL_OTRAS else "otras"


def participacion(matriculas: pd.DataFrame) -> pd.DataFrame:
    """``matriculas``: ``cod_programa``, ``cod_depto`` (null allowed), ``n`` (course enrolments of the program's students per department
    of the course). Output: ``cod_programa``, ``cod_depto``, ``share`` = ``n`` over ALL the program's enrolments (a null or excluded
    department counts in the denominator); rows of a null department are not listed."""
    total = matriculas.groupby("cod_programa")["n"].sum()
    m = matriculas.loc[matriculas["cod_depto"].notna()].groupby(["cod_programa", "cod_depto"], as_index=False)["n"].sum()
    m["share"] = m["n"].to_numpy() / m["cod_programa"].map(total).to_numpy()
    return m[["cod_programa", "cod_depto", "share"]].reset_index(drop=True)


def grupos_por_programa_curso(deptos: pd.DataFrame, part: pd.DataFrame, areas: Mapping[str, Optional[str]], familia: pd.Series,
                              cursos_por_programa: Optional[pd.DataFrame] = None) -> pd.DataFrame:
    """``cod_programa``, ``codigo_asignatura``, ``grupo`` (one of ``GRUPOS`` or ``excluido``) per (program, course).
    ``deptos``: ``codigo_asignatura``, ``cod_depto`` (one department per course); ``part``: ``participacion``; ``areas``: program ->
    knowledge area text; ``familia``: course -> mat / fis / qui (only the SSED courses use it); ``cursos_por_programa``: the
    (``cod_programa``, ``codigo_asignatura``) pairs to classify (default: every course in every program of ``part``)."""
    if cursos_por_programa is None:
        progs = pd.DataFrame({"cod_programa": sorted(part["cod_programa"].astype(str).unique())})
        pares = progs.merge(deptos[["codigo_asignatura"]].drop_duplicates(), how="cross")
    else:
        pares = cursos_por_programa[["cod_programa", "codigo_asignatura"]].drop_duplicates().reset_index(drop=True)
    pares["cod_programa"] = pares["cod_programa"].astype(str)
    d = deptos.drop_duplicates("codigo_asignatura")[["codigo_asignatura", "cod_depto"]]
    p = part.assign(cod_programa=part["cod_programa"].astype(str))
    x = pares.merge(d, on="codigo_asignatura", how="left").merge(p, on=["cod_programa", "cod_depto"], how="left")
    cb = {str(k): area_es_ciencias_basicas(v) for k, v in areas.items()}
    basica = x["codigo_asignatura"].isin(familia.index)
    x["grupo"] = [grupo_departamento(dep, sh, cb.get(prog, False), bool(fb))
                  for dep, sh, prog, fb in zip(x["cod_depto"], x["share"], x["cod_programa"], basica)]
    return x[["cod_programa", "codigo_asignatura", "grupo"]].reset_index(drop=True)


# ---------------------------------------------------------------------------------------------
# department names shown to users
# ---------------------------------------------------------------------------------------------
_MOJIBAKE = re.compile("[ÃÂ]")
_EXPANSION = {"depto.": "Departamento", "dir.": "Dirección", "gral.": "General", "gral": "General", "fac.": "Facultad",
              "cs.": "Ciencias", "cs": "Ciencias", "ing.": "Ingeniería", "ing": "Ingeniería", "afta.": "Antofagasta",
              "cqbo.": "Coquimbo", "sist.": "Sistemas", "com.": "Computación", "met.": "Metalúrgica", "quim.": "Química",
              "electr.": "Electricidad", "prev.": "Prevención", "est.": "Estudios", "hum.": "Humanidades", "lin.": "Lingüísticos",
              "inst.": "Instituto", "dist.": "Distancia", "construc.": "Construcción", "geologicas": "Geológicas",
              "educacion": "Educación"}
_MINUSCULAS = {"de", "del", "la", "las", "los", "el", "y", "e", "en", "a"}
# names whose abbreviations cannot be expanded word by word
_EXPLICITOS = {
    "depto. aud., cont. y c. de g.": "Departamento de Auditoría, Contabilidad y Control de Gestión",
    "depto. ens. cs. básicas": "Departamento de Enseñanza de Ciencias Básicas",
    "depto. de g. de la construc.": "Departamento de Gestión de la Construcción",
    "depto. de c. farmacéuticas": "Departamento de Ciencias Farmacéuticas",
    "escuela de prev. de r. y ma": "Escuela de Prevención de Riesgos y Medio Ambiente",
    "centro de educacion a dist.": "Centro de Educación a Distancia",
    "inst. inv. arqueo. y museo": "Instituto de Investigaciones Arqueológicas y Museo",
    "inst. pol. públicas afta.": "Instituto de Políticas Públicas Antofagasta",
    "inst. pol. públicas cqbo.": "Instituto de Políticas Públicas Coquimbo",
    "depto. de est. humanístico(h)": "Departamento de Estudios Humanísticos (H)",
    "depto. ing. quim. y met. (h)": "Departamento de Ingeniería Química y Metalurgia (H)",
    "centro de hum. y est. lin. (h)": "Centro de Humanidades y Estudios Lingüísticos (H)",
    "depto. de ing. en electr. (h)": "Departamento de Ingeniería en Electricidad (H)",
    "depto. cs. contables (h)": "Departamento de Ciencias Contables (H)",
    "depto. cs. empresariales (h)": "Departamento de Ciencias Empresariales (H)",
    "depto. adm. y econ. (h)": "Departamento de Administración y Economía (H)",
    "depto. ed. física (h)": "Departamento de Educación Física (H)",
}


def reparar_texto(texto) -> str:
    """Undo UTF-8 text read as latin-1 («MatemÃ¡ticas» -> «Matemáticas»); any other text is returned as it is."""
    t = str(texto)
    if _MOJIBAKE.search(t):
        try:
            return t.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return t
    return t


def nombre_departamento(crudo, cod_depto: Optional[str] = None) -> str:
    """Plain-Spanish name of a department from the grade-history name (abbreviations expanded, small words in lower case); the code
    when the name is missing."""
    if crudo is None or (isinstance(crudo, float) and np.isnan(crudo)) or not str(crudo).strip():
        return cod_depto or ""
    t = " ".join(reparar_texto(crudo).split())
    if t.lower() in _EXPLICITOS:
        return _EXPLICITOS[t.lower()]
    t = re.sub(r"(\w)\(", r"\1 (", t)
    palabras: List[str] = []
    for i, w in enumerate(t.split(" ")):
        base = w.rstrip(",")
        coma = w[len(base):]
        nuevo = _EXPANSION.get(base.lower(), base)
        if i > 0 and nuevo.lower() in _MINUSCULAS:
            nuevo = nuevo.lower()
        palabras.append(nuevo + coma)
    return " ".join(palabras)


def nombres_departamentos(conteos: pd.DataFrame) -> Dict[str, str]:
    """``cod_depto -> name``: the most frequent name of each code (``conteos``: ``cod_depto``, ``nom_depto``, ``n``; ties go to the
    alphabetically first name), cleaned with ``nombre_departamento``."""
    c = conteos.dropna(subset=["cod_depto", "nom_depto"]).sort_values(["cod_depto", "n", "nom_depto"], ascending=[True, False, True],
                                                                       kind="stable")
    c = c.drop_duplicates("cod_depto")
    return {str(cod): nombre_departamento(nom, str(cod)) for cod, nom in zip(c["cod_depto"], c["nom_depto"])}


# ---------------------------------------------------------------------------------------------
# attempts -> group
# ---------------------------------------------------------------------------------------------
def _claves(cod_carrera: pd.Series, codigo_asignatura: pd.Series) -> pd.Series:
    return cod_carrera.astype(str) + "|" + codigo_asignatura.astype(str)


def grupo_de_intentos(intentos: pd.DataFrame, tabla: pd.DataFrame) -> pd.Series:
    """Group name of each attempt (``cod_carrera``, ``codigo_asignatura``) from the (program, course) ``tabla``; ``NaN`` when the pair
    is not in the table. Same index as ``intentos``."""
    t = tabla.drop_duplicates(["cod_programa", "codigo_asignatura"])
    mapa = pd.Series(t["grupo"].to_numpy(), index=_claves(t["cod_programa"], t["codigo_asignatura"]).to_numpy())
    return _claves(intentos["cod_carrera"], intentos["codigo_asignatura"]).map(mapa)


def _prefijos(tabla: pd.DataFrame) -> pd.Series:
    """``"program|course" -> prefix`` of the four groups (excluded pairs are left out)."""
    t = tabla.loc[tabla["grupo"].isin(GRUPOS)].drop_duplicates(["cod_programa", "codigo_asignatura"])
    return pd.Series(t["grupo"].map(PREFIJOS).to_numpy(), index=_claves(t["cod_programa"], t["codigo_asignatura"]).to_numpy())


def _marcar(intentos: pd.DataFrame, tabla: pd.DataFrame) -> pd.DataFrame:
    """``features_ramos_basicos.marcar`` with the group (prefix) of each attempt as its family."""
    k = intentos.assign(codigo_asignatura=_claves(intentos["cod_carrera"], intentos["codigo_asignatura"]))
    return RB.marcar(k, _prefijos(tabla))


# ---------------------------------------------------------------------------------------------
# per cut (T1, T3-T6)
# ---------------------------------------------------------------------------------------------
def senales_corte(cortes: pd.DataFrame, intentos: pd.DataFrame, tabla: pd.DataFrame) -> pd.DataFrame:
    """One row per ``(episodio_id, k)`` of ``cortes`` (``episodio_id``, ``k``, ``periodo_admision``), in its order, with ``COLS_CORTE``.
    ``intentos``: ``episodio_id``, ``periodo``, ``cod_carrera``, ``codigo_asignatura``, ``es_intento_evaluado``, ``aprobado_curricular``,
    ``nota_numerica``, ``nota_es_heredada``; ``tabla``: ``grupos_por_programa_curso``."""
    c = cortes[["episodio_id", "k", "periodo_admision"]].reset_index(drop=True).copy()
    c["episodio_id"] = c["episodio_id"].astype("int64")
    c["k"] = c["k"].astype("int64")
    uni = c.drop_duplicates("episodio_id")
    base = pd.Series(F.base_ordinales(uni["periodo_admision"]).to_numpy(), index=uni["episodio_id"].to_numpy())
    a = _marcar(intentos.loc[intentos["episodio_id"].isin(base.index)], tabla)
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
        for s, v in RB._derivadas(gf["ev"], gf["rep"], gf["nn"], gf["sn"]).items():
            out[f"{f}_{s}"] = v
    out["tr_n_p58"] = m.groupby(["episodio_id", "k"])["p58"].sum().reindex(idx).fillna(0.0).to_numpy("float64")
    out.loc[out["k"] < 1, COLS_CORTE] = np.nan
    return out[["episodio_id", "k", *COLS_CORTE]]


# ---------------------------------------------------------------------------------------------
# per T2 attempt
# ---------------------------------------------------------------------------------------------
def senales_t2(filas: pd.DataFrame, intentos: pd.DataFrame, tabla: pd.DataFrame) -> pd.DataFrame:
    """``filas``: ``intento_id``, ``episodio_id``, ``periodo``, ``cod_carrera``, ``codigo_asignatura`` (the T2 units); same order out,
    with ``COLS_T2``. The record reads only the episode's attempts of periods STRICTLY before the row's period, in the group of the
    target course."""
    t = filas[["intento_id", "episodio_id", "periodo", "cod_carrera", "codigo_asignatura"]].reset_index(drop=True).copy()
    t["fam"] = _claves(t["cod_carrera"], t["codigo_asignatura"]).map(_prefijos(tabla))
    t["per"] = pd.to_numeric(t["periodo"].astype(str), errors="coerce")
    out = t[["intento_id"]].copy()
    for f in NOMBRES:
        out[f"tipo_{f}"] = (t["fam"] == f).astype("float64").to_numpy()
    a = _marcar(intentos.loc[intentos["episodio_id"].isin(set(t["episodio_id"].dropna()))], tabla)
    a["per"] = pd.to_numeric(a["periodo"], errors="coerce")
    a = a.loc[a["per"].notna()]
    g = a.groupby(["episodio_id", "fam", "per"], sort=True)[["ev", "rep", "nn", "sn", "p58"]].sum().reset_index()
    g[["ev", "rep", "nn", "sn", "p58"]] = g.groupby(["episodio_id", "fam"])[["ev", "rep", "nn", "sn", "p58"]].cumsum()
    con = t.loc[t["fam"].notna() & t["per"].notna()].copy()
    con["_pos"] = con.index
    con = con.sort_values("per", kind="stable")
    h = pd.merge_asof(con[["_pos", "episodio_id", "fam", "per"]], g.sort_values("per", kind="stable"), on="per",
                      by=["episodio_id", "fam"], allow_exact_matches=False, direction="backward")
    h = h.set_index("_pos").reindex(t.index)
    tiene = t["fam"].notna().to_numpy() & t["per"].notna().to_numpy()
    d = RB._derivadas(h["ev"].fillna(0.0), h["rep"].fillna(0.0), h["nn"].fillna(0.0), h["sn"].fillna(0.0))
    for s, v in d.items():
        out[f"tipo_{s}_prev"] = np.where(tiene, v, np.nan)
    out["tipo_n_p58_prev"] = np.where(tiene, h["p58"].fillna(0.0).to_numpy("float64"), np.nan)
    return out[["intento_id", *COLS_T2]]
