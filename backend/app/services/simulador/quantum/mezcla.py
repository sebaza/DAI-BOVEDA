"""Trajectory of the people who enter through extra vacancies (D138): D131's own curve mixed into the cohort they join.

Pure numpy, no I/O. ``palancas.resolver`` calls ``aplicar`` after every rate lever has written its multipliers.

A ``vacantes`` lever adds ``Delta`` entrants (negative for a removal step) to the cohort of a program. Without this module they follow the program's
mean rates. D131 predicts a trajectory of their own (waiting-list applicants, lower score): its step carries, per calendar year ``Y``, the expected
people still enrolled, graduated and gone, the year ``Y`` being ``u = 2 (Y - 2027) + 2`` semesters after entry. For the cohort of ``N_b`` base
entrants and ``Delta`` extras the target survival after ``u`` semesters is

    S(u) = (N_b S_q(u) + Delta S_d(u)) / (N_b + Delta)

with ``S_q`` the engine's survival of the program (expected rates, every other lever already included) and ``S_d(u) = siguen_u / n`` that of the
step (``n`` = effective extras of the step; a removal step carries negative changes, so its absolute value is the survival of the people removed).
The semesters between two D131 years split the hazard of the year evenly (geometric interpolation of the survival).

How it is applied. The engine multiplies the event rates of ``Ajustes.mult[s, p, j, k]`` by the multiplier of semester ``s`` and slot ``j``. The cell
``(s, j)`` holds a single entry semester, ``s - j``, so the cohort entering in a ``AAAA10`` semester ``e`` (``e = 2a - 1`` for the year ``y0 + a``)
owns the cells ``(e + j, j)``: that is where its multiplier goes. For each semester the target total hazard is ``1 - S(u) / S(u - 1)`` (clipped to
``[0, 1]``) against the realized path, so a clipped semester does not carry its error forward. It is split between egress and the exit outcomes with
the share of egress in the mixture's expected flow of that semester: the cohort's base people keep the engine's split and the extras use D131's
(egress against exits increment of the year). The egress event gets one factor and ``cambio_programa``, ``eliminacion`` and ``dejo_ucn`` share another
one, so the engine's relative split among the three exits is kept. A multiplier within ``1e-12`` of 1 is set to exactly 1, so a mixture that equals
the engine's own trajectory (or ``Delta = 0``) leaves ``mult`` bit for bit as it was.

Limits. Cells past the horizon of the D131 curve (``u`` beyond its last year) and the tail slot are not touched. The cohorts of every year reuse the
2027 curve. A cell is shared by every person in that slot of the program at that semester, so the people who arrive by a change of program into that
entry semester get the multiplier too. The mixture is computed on expected rates (Dirichlet means): every Monte Carlo realization uses the same
multipliers. A program whose step has no usable curve (saved before D138, or without people) keeps the program's mean rates for its extras.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

import numpy as np

_N_MIN = 1e-9  # a step with fewer effective people than this has no curve
_SNAP = 1e-12  # a multiplier this close to 1 is exactly 1
_TOL_RECORTE = 1e-9  # a hazard moved by more than this by the clip is reported as saturated
_CAMPOS = ("siguen", "egresados", "salidas")


@dataclass(frozen=True)
class CurvaD131:
    """Shares of the extras of one D131 step by calendar year (index ``k`` = ``u = 2 (k + 1)`` semesters after entry): still enrolled, and the
    cumulative shares that graduated and that left. Consecutive years from the first one."""

    siguen: np.ndarray  # (K,) non-increasing, in [0, 1]
    egresados: np.ndarray  # (K,) non-decreasing
    salidas: np.ndarray  # (K,) non-decreasing


def _numero(x: Any) -> Optional[float]:
    """A finite number from a plain value or from the mart's ``{"esperado": ...}`` quantity; ``None`` otherwise."""
    if isinstance(x, Mapping):
        x = x.get("esperado")
    if isinstance(x, bool) or not isinstance(x, (int, float, np.integer, np.floating)):
        return None
    valor = float(x)
    return valor if np.isfinite(valor) else None


def _filas(tramo: Mapping[str, Any]) -> Optional[Tuple[float, List[Tuple[int, float, float, float]]]]:
    """``(n, [(year, siguen, egresados, salidas)])`` of a step with its years consecutive from the first one; ``None`` without a usable curve. The
    quantities keep their sign."""
    n = _numero(tramo.get("n"))
    anios = tramo.get("anios")
    if n is None or abs(n) <= _N_MIN or not isinstance(anios, Sequence) or isinstance(anios, (str, bytes)):
        return None
    por_anio: Dict[int, Tuple[float, float, float]] = {}
    for fila in anios:
        if not isinstance(fila, Mapping) or _numero(fila.get("anio")) is None:
            continue
        valores = [_numero(fila.get(c)) for c in _CAMPOS]
        if any(v is None for v in valores):
            continue
        por_anio[int(fila["anio"])] = (valores[0], valores[1], valores[2])
    if not por_anio:
        return None
    primero = min(por_anio)
    filas = []
    while primero + len(filas) in por_anio:
        filas.append((primero + len(filas), *por_anio[primero + len(filas)]))
    return n, filas


def curva_de_tramo(tramo: Mapping[str, Any]) -> Optional[CurvaD131]:
    """The curve of a D131 step (the mart's nested quantities or the compact rows of ``compactar``); ``None`` when the step has no people, no years
    or non-finite values."""
    leido = _filas(tramo)
    if leido is None:
        return None
    n, filas = leido
    n = abs(n)
    siguen = np.minimum.accumulate(np.clip([abs(f[1]) / n for f in filas], 0.0, 1.0))
    egresados = np.maximum.accumulate(np.clip([abs(f[2]) / n for f in filas], 0.0, 1.0))
    salidas = np.maximum.accumulate(np.clip([abs(f[3]) / n for f in filas], 0.0, 1.0))
    return CurvaD131(siguen=siguen, egresados=egresados, salidas=salidas)


def compactar(tramo: Mapping[str, Any]) -> Optional[dict]:
    """What a saved scenario keeps of the curve of a step: ``{"n", "anios": [{"anio", "siguen", "egresados", "salidas"}]}`` with the expected values of
    the step as they are (signed); ``None`` without a usable curve. ``curva_de_tramo`` reads it back."""
    leido = _filas(tramo)
    if leido is None:
        return None
    n, filas = leido
    return {"n": float(n), "anios": [{"anio": int(a), "siguen": float(s), "egresados": float(e), "salidas": float(x)} for a, s, e, x in filas]}


def acumulado(tramos: Optional[Sequence[Mapping[str, Any]]], valor: float) -> Optional[dict]:
    """Compact curve (``{"n", "anios", "acumulado": True}``) of the people a change of ``valor`` vacancies brings in or takes out. D131 steps are
    5-vacancy slices (the +10 step holds only the people between +5 and +10), so the curve adds the same-sign slices up to ``|valor|``. A row
    marked ``acumulado`` (what a saved scenario stores) already holds that sum and is returned as is. ``None`` when the step is missing or any
    slice up to it has no usable curve."""
    pasos = [t for t in (tramos or []) if isinstance(t, Mapping) and _numero(t.get("delta")) is not None]
    objetivo = next((t for t in pasos if abs(float(t["delta"]) - valor) < 1e-9), None)
    if objetivo is None or valor == 0:
        return None
    if objetivo.get("acumulado"):
        compacto = compactar(objetivo)
        return None if compacto is None else {**compacto, "acumulado": True}
    signo = 1.0 if valor > 0 else -1.0
    capas = [_filas(t) for t in pasos if float(t["delta"]) * signo > 0 and abs(float(t["delta"])) <= abs(valor) + 1e-9]
    if not capas or any(c is None for c in capas):
        return None
    comunes = set.intersection(*({f[0] for f in c[1]} for c in capas))
    primero = min(comunes) if comunes else None
    anios: List[dict] = []
    while primero is not None and primero + len(anios) in comunes:
        anio = primero + len(anios)
        filas = [next(f for f in c[1] if f[0] == anio) for c in capas]
        anios.append({"anio": anio, **{campo: float(sum(f[k + 1] for f in filas)) for k, campo in enumerate(_CAMPOS)}})
    if not anios:
        return None
    return {"n": float(sum(abs(c[0]) for c in capas)), "anios": anios, "acumulado": True}


def _semestral(curva: CurvaD131) -> Tuple[np.ndarray, np.ndarray]:
    """``(S_d, egreso)``: survival after 0 .. ``2K`` semesters ``(2K + 1,)`` and, per semester ``u = 1 .. 2K``, the share of egress among the people
    who leave in its year (``nan`` when nobody leaves)."""
    anual = np.r_[1.0, curva.siguen]
    s = np.empty(2 * len(curva.siguen) + 1)
    s[0] = 1.0
    s[1::2] = np.sqrt(anual[:-1] * anual[1:])
    s[2::2] = anual[1:]
    d_egreso = np.diff(np.r_[0.0, curva.egresados])
    d_salida = np.diff(np.r_[0.0, curva.salidas])
    total = d_egreso + d_salida
    con = total > 1e-12
    por_anio = np.where(con, d_egreso / np.where(con, total, 1.0), np.nan)
    return s, np.repeat(por_anio, 2)


def aplicar(mult: np.ndarray, medias: np.ndarray, base: np.ndarray, aportes: Mapping[Tuple[int, int], Sequence[Tuple[float, Optional[CurvaD131]]]]
            ) -> Set[int]:
    """Writes the mixture multipliers of every cohort in ``aportes`` into ``mult`` ``(S, P, J, 5)`` (in place, on top of what is there) and returns
    the programs where a target hazard fell outside ``[0, 1]`` (or could not be reached by the events the engine has) and was clipped.

    ``medias`` ``(P, J, 5)``: expected rates; ``base`` ``(P,)``: base entrants; ``aportes[(a, p)]``: the extras ``Delta`` (signed people) of the cohort
    of projected year ``a`` of program ``p`` that each lever adds, with the curve of its step (``None``: the extras follow the program's rates)."""
    semestres, _, slots = mult.shape[:3]
    saturadas: Set[int] = set()
    for (a, p), lista in sorted(aportes.items()):
        lista = [(float(d), c) for d, c in lista if abs(d) > 1e-12]
        delta = sum(d for d, _ in lista)
        n_b = float(base[p])
        n_total = n_b + delta
        con_curva = [c for _, c in lista if c is not None]
        entrada = 2 * a - 1  # semester of slot 1 of the cohort entering in the year ``y0 + a``
        if not con_curva or n_total <= 1e-9 or n_b < 0 or entrada >= semestres:
            continue
        u = min(min(2 * len(c.siguen) for c in con_curva), semestres - entrada, slots - 1)  # the tail slot pools several cohorts
        if u < 1:
            continue
        j = np.arange(u)
        ev_sin = medias[p, j, :4] * mult[entrada + j, p, j, :4]  # events before the mixture, as the engine would read them
        total = ev_sin.sum(-1)
        ev = ev_sin * np.where(total > 1.0, 1.0 / np.where(total > 1.0, total, 1.0), 1.0)[:, None]  # the engine rescales a row above 1
        e_tot, e_egreso = ev.sum(-1), ev[:, 0]
        w_motor = np.where(e_tot > 0, e_egreso / np.where(e_tot > 0, e_tot, 1.0), 0.0)
        s_q = np.r_[1.0, np.cumprod(1.0 - e_tot)]

        mezcla_s, flujo, flujo_egreso = n_b * s_q, n_b * s_q[:-1] * e_tot, n_b * s_q[:-1] * e_egreso
        for d, c in lista:
            if c is None:  # no curve: these extras follow the program, which adds the program's own path
                s_d, w_d = s_q, w_motor
            else:
                s_d, w_d = _semestral(c)
                s_d, w_d = s_d[:u + 1], np.where(np.isnan(w_d[:u]), w_motor, w_d[:u])
            mezcla_s = mezcla_s + d * s_d
            salidas_d = s_d[:-1] - s_d[1:]
            flujo = flujo + d * salidas_d
            flujo_egreso = flujo_egreso + d * salidas_d * w_d

        realizada, recortada = 1.0, False
        for k in range(u):
            if realizada <= 1e-12:
                break  # nobody left in the cohort under the target
            meta = max(float(mezcla_s[k + 1]) / n_total, 0.0)
            crudo = 1.0 - meta / realizada
            tau = min(max(crudo, 0.0), 1.0)
            recortada |= abs(crudo - tau) > _TOL_RECORTE
            realizada *= 1.0 - tau
            w = float(np.clip(flujo_egreso[k] / flujo[k], 0.0, 1.0)) if flujo[k] > 1e-12 * n_total else float(w_motor[k])
            tau_e, tau_x = w * tau, (1.0 - w) * tau
            egreso_sin, salida_sin = float(ev_sin[k, 0]), float(ev_sin[k, 1:].sum())
            if egreso_sin <= 0.0 and salida_sin <= 0.0:  # the program has no event to scale in this slot
                recortada |= tau > _TOL_RECORTE
                continue
            if egreso_sin <= 0.0:
                recortada |= tau_e > _TOL_RECORTE
                tau_e, tau_x = 0.0, tau
            elif salida_sin <= 0.0:
                recortada |= tau_x > _TOL_RECORTE
                tau_e, tau_x = tau, 0.0
            factor_e = tau_e / egreso_sin if egreso_sin > 0.0 else 1.0
            factor_x = tau_x / salida_sin if salida_sin > 0.0 else 1.0
            s = entrada + k
            mult[s, p, k, 0] *= 1.0 if abs(factor_e - 1.0) < _SNAP else factor_e
            mult[s, p, k, 1:4] *= 1.0 if abs(factor_x - 1.0) < _SNAP else factor_x
        if recortada:
            saturadas.add(int(p))
    return saturadas
