"""Financial health of the whole UCN (D151): total income, total cost and result by year, base against scenario.

Pure numpy, no I/O. The model projects only the direct teaching income (tuition) and cost of the programs; the planilla «Análisis de Ingresos y Costos»
(``Costos.institucional``) adds what the model leaves out: postgraduate and other income, AFD and FBD, and the central and unallocated costs. This module
anchors the model to the planilla at a REFERENCE YEAR ``R`` (one of the last two years of the planilla with a UCN enrolment figure). With ``y`` indexing
``anios`` (0 = cut year), ``I`` the expected tuition of ALL programs (income payers only), ``G`` its gratuidad part, ``M`` the expected active
enrolment, ``C`` the direct cost (``costos.costo``: scenario with its cost levers, BASE enrolment for the fixed part) and ``H`` its fee part::

    escala        = (aranceles_pregrado[R] / Ib[0]) * (Mb[0] / N[R])        # tuition per student of the planilla carried to the model
    arancel[y]    = I[y] * escala                                           # base and scenario
    afd[y]        = afd[R] * (1 + afd_pct[y] / 100)                         # the same for the FBD
    costo_ref     = Cb[0] - Hb[0] * (1 - N[R] / Mb[0])                      # direct cost of the model at the enrolment of R
    costos[y]     = costos[R] + (C[y] - costo_ref)                          # central, unallocated and common costs stay as in the planilla
    ingresos[y]   = arancel[y] + aranceles_postgrado[R] + otros_ingresos[R] + afd[y] + fbd[y]
    resultado[y]  = ingresos[y] - costos[y]
    estado[y]     = G[y] * escala + afd[y] + fbd[y]                         # what depends on the State

``N[R]`` is the official UCN enrolment of ``R`` (``meta.oficial_ucn``), else the sum of the active enrolment of the series of that year. AFD, FBD,
postgraduate and the central costs do not respond to the enrolment of the model. The range of the result covers ONLY the enrolment error: the width of
the widened UCN enrolment band times the tuition (``arancel * (1 - p5 / esperado)`` below, ``arancel * (p95 / esperado - 1)`` above); never the amounts,
the costs or the State funds. A reference with no base income, no enrolment or a non-positive band is skipped; with none left there is no result.
Amounts are pesos of the reference year, with no inflation adjustment.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Mapping, Tuple

import numpy as np

from . import costos as modulo_costos
from .costos import Costos
from .finanzas import Finanzas
from .schemas import FilaHistoriaSalud, LadoSalud, ReferenciaSalud, ResultadoSalud

N_REFERENCIAS = 2
NOTA = ("Resultado de toda la UCN con los montos de la planilla «Análisis de Ingresos y Costos» del año de referencia, en pesos de ese año sin inflación. "
        "El rango recoge solo el error de la matrícula; no incluye error en los montos, los costos ni los aportes del Estado.")

# (expected, p5, p95), each ``(A,)``: the widened enrolment band of the whole UCN, as the page shows it.
BandaMatricula = Tuple[np.ndarray, np.ndarray, np.ndarray]


@dataclass(frozen=True)
class Referencia:
    """One reference year already anchored to the base: ``fila`` is its planilla row, ``n`` the UCN enrolment of that year."""

    anio: int
    n: float
    fila: Mapping[str, float]
    escala: float
    postgrado_otros: float
    costo_ref: float


@dataclass(frozen=True)
class BaseSalud:
    """What ``preparar`` derives from the base run: the references (ascending year), the whole planilla and the payer columns."""

    referencias: Tuple[Referencia, ...]
    historia: Tuple[Mapping[str, float], ...]
    n_ingreso: int
    i_gratuidad: int | None


def _matricula_por_anio(paquete) -> Dict[int, float]:
    """UCN enrolment by year: the sum of the active enrolment of the series, replaced by the official institution total where there is one."""
    suma: Dict[int, float] = {}
    for filas in (paquete.serie or {}).values():
        for f in filas or []:
            if f.get("matricula_activa") is not None:
                suma[int(f["anio"])] = suma.get(int(f["anio"]), 0.0) + float(f["matricula_activa"])
    for f in (paquete.meta or {}).get("oficial_ucn") or []:
        suma[int(f["anio"])] = float(f["matricula_oficial"])
    return suma


def preparar(paquete, fin: Finanzas | None, costos: Costos | None, mat_b: np.ndarray, montos_b: np.ndarray) -> BaseSalud | None:
    """The references of the base run (``mat_b`` ``(A, P)`` expected stock, ``montos_b`` ``(A, P, K)`` amounts of the base rules); ``None`` without
    finance, costs, institutional totals or any valid reference."""
    if fin is None or costos is None or not costos.institucional:
        return None
    k = fin.n_ingreso
    ib0 = float((mat_b[0] * montos_b[0, :, :k].sum(-1)).sum())
    mb0 = float(mat_b[0].sum())
    if not (ib0 > 0 and mb0 > 0):
        return None
    hb0 = float(modulo_costos.componentes(costos, mat_b, mat_b)["honorarios"][0].sum())
    cb0 = float(modulo_costos.costo(costos, mat_b, mat_b)[0].sum())
    n_anio = _matricula_por_anio(paquete)
    con_matricula = [f for f in costos.institucional if n_anio.get(int(f["anio"]), 0.0) > 0]
    referencias = []
    for f in con_matricula[-N_REFERENCIAS:]:
        n = n_anio[int(f["anio"])]
        if not f["aranceles_pregrado"] > 0:
            continue
        referencias.append(Referencia(
            anio=int(f["anio"]), n=n, fila=f, escala=f["aranceles_pregrado"] / ib0 * mb0 / n,
            postgrado_otros=f["aranceles_postgrado"] + f["otros_ingresos"], costo_ref=cb0 - hb0 * (1.0 - n / mb0)))
    if not referencias:
        return None
    gratuidad = fin.pagadores.index("gratuidad") if "gratuidad" in fin.pagadores[:k] else None
    historia = tuple({**f, "resultado": f["ingresos"] - f["costos"]} for f in costos.institucional)
    return BaseSalud(referencias=tuple(referencias), historia=historia, n_ingreso=k, i_gratuidad=gratuidad)


def evaluar(base: BaseSalud, ref: Referencia, costos: Costos, mat: np.ndarray, mat_b: np.ndarray, montos: np.ndarray, planta_pct: np.ndarray | None,
            honorarios_pct: np.ndarray | None, afd_pct: np.ndarray | None, fbd_pct: np.ndarray | None) -> Dict[str, np.ndarray]:
    """The health of the whole UCN by year (each ``(A,)``) for the expected stock ``mat`` ``(A, P)`` with the amounts per student ``montos`` ``(A, P, K)``,
    the cost levers (``planta_pct`` / ``honorarios_pct``, ``(A, P)``, ``None``: none) and the AFD / FBD percentages (``(A,)``, ``None``: none). ``mat_b``
    is the base stock (the fixed cost follows it). Keys: ``arancel``, ``afd``, ``fbd``, ``ingresos``, ``costos``, ``resultado``, ``estado``."""
    k = base.n_ingreso
    ingreso = (mat * montos[..., :k].sum(-1)).sum(-1)
    gratuidad = 0.0 if base.i_gratuidad is None else (mat * montos[..., base.i_gratuidad]).sum(-1)
    arancel = ingreso * ref.escala
    cero = np.zeros(mat.shape[0])
    afd = ref.fila["afd"] * (1.0 + (cero if afd_pct is None else np.asarray(afd_pct, dtype=float)) / 100.0)
    fbd = ref.fila["fbd"] * (1.0 + (cero if fbd_pct is None else np.asarray(fbd_pct, dtype=float)) / 100.0)
    directo = modulo_costos.costo(costos, mat, mat_b, planta_pct, honorarios_pct).sum(-1)
    costo = ref.fila["costos"] + (directo - ref.costo_ref)
    ingresos = arancel + ref.postgrado_otros + afd + fbd
    return {"arancel": arancel, "afd": afd, "fbd": fbd, "ingresos": ingresos, "costos": costo, "resultado": ingresos - costo,
            "estado": gratuidad * ref.escala + afd + fbd}


def _lado(r: Mapping[str, np.ndarray], banda: BandaMatricula) -> LadoSalud | None:
    """``LadoSalud`` of one side: the range from the widened enrolment band; ``None`` when the band has a non-positive expectation."""
    esperado, p5, p95 = banda
    if not np.all(esperado > 0):
        return None
    abajo = np.maximum(1.0 - p5 / esperado, 0.0)
    arriba = np.maximum(p95 / esperado - 1.0, 0.0)
    lista = lambda v: [float(x) for x in v]
    return LadoSalud(arancel=lista(r["arancel"]), afd=lista(r["afd"]), fbd=lista(r["fbd"]), ingresos=lista(r["ingresos"]), costos=lista(r["costos"]),
                     resultado=lista(r["resultado"]), resultado_p5=lista(r["resultado"] - r["arancel"] * abajo),
                     resultado_p95=lista(r["resultado"] + r["arancel"] * arriba), estado=lista(r["estado"]))


def calcular(base: BaseSalud, costos: Costos, mat_b: np.ndarray, mat_e: np.ndarray, montos_b: np.ndarray, montos_e: np.ndarray, planta_pct: np.ndarray,
             honorarios_pct: np.ndarray, afd_pct: np.ndarray, fbd_pct: np.ndarray, banda_b: BandaMatricula, banda_e: BandaMatricula) -> ResultadoSalud | None:
    """Base against scenario for every reference of ``base`` (the scenario with its cost levers and AFD / FBD percentages); the references whose band
    cannot give a range are left out, and ``None`` when none is left."""
    referencias: List[ReferenciaSalud] = []
    for ref in base.referencias:
        lado_b = _lado(evaluar(base, ref, costos, mat_b, mat_b, montos_b, None, None, None, None), banda_b)
        lado_e = _lado(evaluar(base, ref, costos, mat_e, mat_b, montos_e, planta_pct, honorarios_pct, afd_pct, fbd_pct), banda_e)
        if lado_b is not None and lado_e is not None:
            referencias.append(ReferenciaSalud(anio=ref.anio, matricula=ref.n, postgrado_otros=ref.postgrado_otros, base=lado_b, escenario=lado_e))
    if not referencias:
        return None
    historia = [FilaHistoriaSalud(**{c: f[c] for c in FilaHistoriaSalud.model_fields}) for f in base.historia]
    return ResultadoSalud(historia=historia, referencias=referencias, nota=NOTA)
