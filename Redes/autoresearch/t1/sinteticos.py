"""Deterministic synthetic data for ``--humo`` and the tests (no real rows, no database).

``generar_crudo`` mimics what ``congelar`` reads (snapshot, semester table and the two side tables, with cohorts
2015-2023, both admission semesters, repeated persons, reserved cohorts and non-observed rows); ``generar_congelado``
runs the pure freeze on it, so the harness is exercised on the same frame layout it sees on real data.
"""
from __future__ import annotations

from typing import Dict, Tuple

import numpy as np
import pandas as pd

from models import data as D
from pipelines.snapshots import rules as R

COHORTES = tuple(range(2015, 2024))
KS = (1, 2)
SEMESTRES_GENERADOS = 3                                  # slots 1..3 so that the freeze has to cut ``j <= k``
PROGRAMAS = ("P01", "P02", "P03", "P04", "P05", "P06")
CATEGORIAS = {
    "via_clase": ("regular", "especial", "otra"),
    "cod_admision": ("RE", "SP", "AA"),
    "sede": ("Antofagasta", "Coquimbo"),
    "tipo_colegio": ("H1", "T2", "H3"),
    "depend_colegio": ("1", "2", "3", "4"),
    "region_colegio": ("II", "IV", "V", "RM"),
    D.PRUEBA_COL: ("PSU", "PDT", "PAES"),
}


def _normal(rng: np.random.Generator, n: int, media: float = 0.0, desvio: float = 1.0, faltante: float = 0.0) -> np.ndarray:
    x = rng.normal(media, desvio, n)
    if faltante:
        x[rng.random(n) < faltante] = np.nan
    return x


def generar_crudo(n_por_cohorte: int = 300, semilla: int = 0) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """``(snapshot, semestres, ramos_basicos, tipo_ramo)`` with ``n_por_cohorte`` episodes per cohort and ``k`` in (1, 2)."""
    rng = np.random.default_rng(semilla)
    filas = []
    n_personas = 0
    pool_personas: Dict[int, list] = {}
    for anio in COHORTES:
        for i in range(n_por_cohorte):
            if pool_personas and rng.random() < 0.08:        # a returning person: a second episode in a later cohort
                anio_previo = int(rng.choice(list(pool_personas)))
                if anio_previo < anio:
                    persona = int(rng.choice(pool_personas[anio_previo]))
                else:
                    persona = n_personas
                    n_personas += 1
            else:
                persona = n_personas
                n_personas += 1
            pool_personas.setdefault(anio, []).append(persona)
            filas.append((persona, anio, "10" if rng.random() < 0.6 else "20"))
    ep = pd.DataFrame(filas, columns=["persona", "cohorte_anio", "semestre"])
    n = len(ep)
    ep["episodio_id"] = np.arange(1_000_000, 1_000_000 + n)
    ep["persona_key"] = [f"PK{p:07d}" for p in ep["persona"]]
    ep["periodo_admision"] = ep["cohorte_anio"].astype(str) + ep["semestre"]
    latente = rng.normal(size=n)                              # academic standing: drives features and the event

    base = pd.DataFrame({
        "episodio_id": ep["episodio_id"], "persona_key": ep["persona_key"], "cod_programa": rng.choice(PROGRAMAS, n),
        "periodo_admision": ep["periodo_admision"], "cohorte_anio": ep["cohorte_anio"],
    })
    for c, valores in CATEGORIAS.items():
        base[c] = rng.choice(valores, n)
    base["preferencia"] = rng.integers(1, 6, n).astype(float)
    base["con_postulacion"] = (rng.random(n) < 0.9).astype(float)
    for c in D.MM_COLS:
        base[c] = np.clip(0.5 + 0.15 * (0.5 * latente + rng.normal(size=n)), 0, 1)
        base.loc[rng.random(n) < 0.05, c] = np.nan
    for c in D.PCT_COLS:
        base[c] = rng.random(n) * 100
    base["tasa_aprobacion"] = np.clip(0.75 + 0.12 * latente + 0.05 * rng.normal(size=n), 0, 1)
    base["promedio_evaluado"] = 4.6 + 0.5 * latente + 0.2 * rng.normal(size=n)
    base["creditos_aprobados"] = np.clip(45 + 8 * latente + 4 * rng.normal(size=n), 0, None)
    for c in D.ACAD_NUM:
        if c not in base:
            base[c] = np.abs(_normal(rng, n, 2.0, 1.5, faltante=0.04))
    for c in (*D.RAMOS_NUM, *D.TIPO_NUM, *D.NUEVAS_NUM):
        base[c] = _normal(rng, n, 0.0, 1.0, faltante=0.1)
    base["sexo_equidad"] = rng.choice(["F", "M"], n)
    base["split"] = np.where(base["cohorte_anio"] <= 2019, "train", np.where(base["cohorte_anio"] <= 2021, "valid", "test"))

    prob = 1.0 / (1.0 + np.exp(-(-2.5 - 0.9 * latente + 0.05 * (base["cohorte_anio"].to_numpy() - 2018))))
    no_continua = rng.random(n) < prob
    estado = np.full(n, "observada", dtype=object)
    estado[(rng.random(n) < 0.03) & (base["cohorte_anio"].to_numpy() == 2018)] = "censurada"

    partes, sem_filas = [], []
    for k in KS:
        d = base.copy()
        d["k"] = k
        d["periodo_corte"] = [R.corte_periodo(p, k) for p in d["periodo_admision"]]
        d["periodo_horizonte"] = [R.horizonte_periodo(c) for c in d["periodo_corte"]]
        d["estado_muestra"] = estado
        d["continua"] = pd.array(~no_continua, dtype="boolean")
        d["continua_mismo_programa"] = pd.array(~no_continua, dtype="boolean")
        d["no_continua_tipo"] = np.where(no_continua, "desercion", None)
        partes.append(d)
    snap = pd.concat(partes, ignore_index=True)

    for j in range(1, SEMESTRES_GENERADOS + 1):
        sem_filas.append(pd.DataFrame({
            "episodio_id": ep["episodio_id"], "j": j, "matriculado": 1, "interrupcion": 0,
            "intentos_evaluados": rng.integers(3, 8, n), "aprobados": rng.integers(1, 7, n), "reprobados": rng.integers(0, 3, n),
            "convalidaciones": 0, "creditos_aprobados": 20.0 + rng.random(n) * 10, "cursos_verano_invierno": 0,
            "promedio": 4.5 + 0.5 * latente, "n_notas_promedio": 5, "creditos_acumulados": 20.0 * j + rng.random(n) * 10,
        }))
    sem = pd.concat(sem_filas, ignore_index=True)
    ramos = snap[["episodio_id", "k", *D.RAMOS_NUM]].copy()
    tipo = snap[["episodio_id", "k", *D.TIPO_NUM]].copy()
    snap = snap.drop(columns=[*D.RAMOS_NUM, *D.TIPO_NUM])
    return snap, sem, ramos, tipo


def generar_congelado(n_por_cohorte: int = 300, semilla: int = 0, k: int = 2) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Frozen-like ``(frame, semestres)`` for the requested ``k``."""
    from .congelar import preparar_congelado

    snap, sem, ramos, tipo = generar_crudo(n_por_cohorte, semilla)
    frame, sem_out, _ = preparar_congelado(snap, sem, ramos, tipo, k=k)
    return frame, sem_out
