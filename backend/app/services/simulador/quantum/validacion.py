"""Temporal backtest of the DAI Quantum engine (same ``proyectar`` as production) and the widening of its bands.

For each origin ``O`` of the document the engine is built ONLY from the inputs stored for that origin (rates, stock, destinations and graduation
lags censored at ``O``), the real entrants of each later year are fed as ``Ajustes.ingresos`` and the projection to 2026 is compared with what
happened. Scopes (``ambito``): ``"ucn"``, ``"facultad:<name>"`` and ``"programa:<cod>"`` (programs with >= 30 active in every compared year); only
programs that the origin could model (own rates) take part, on both sides. Series: ``matricula_activa``, ``egresos`` and ``salidas``
(= ``cambio_programa + eliminacion + dejo_ucn``, summed over programs as the observed series is, so internal transfers are not netted).

Gate (controller ruling): the source is left-truncated before 2015, which biases the flat and trend baselines of early origins, so
``gana_a_persistencia`` is evaluated only for origin ``202210`` at UCN, horizons >= 2, on ``matricula_activa`` and ``egresos``; earlier origins
are reported with ``poblacion_truncada = True``. ``escala_relativa`` / ``cobertura_ucn`` refer to ``matricula_activa``;
``escala_relativa_series`` / ``cobertura_ucn_series`` hold the same measures for each of ``SERIES`` (the service widens each projected series
with its own: ``salidas`` for each exit series).
Flows (``egresos``, ``salidas``) are compared only on full calendar years (year(O)+1 .. 2025; 2026 holds one semester) and their baselines use
only what is known at the origin; the stock baselines use the origin's censored stock. A missing observed year is skipped (``incompleto``).
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional, Sequence

import numpy as np

from app.services.simulador.quantum.datos import CacheVersiones, Paquete, armar_motor
from app.services.simulador.quantum.motor import Ajustes, proyectar

SERIES = ("matricula_activa", "egresos", "salidas")
ANIO_FINAL = 2026
ORIGEN_GATE = "202210"
PRIMER_ORIGEN_COMPLETO = 2022  # origins before this year have a truncated population
MIN_ACTIVOS = 30
UMBRAL_COBERTURA = 0.80
Z90 = 1.96
UCN = "ucn"


# ------------------------------------------------------------------------------------------------------ metrics
def _num(x: float) -> Optional[float]:
    x = float(x)
    return x if math.isfinite(x) else None


def _metricas(pred: np.ndarray, obs: np.ndarray, p5: Optional[np.ndarray] = None, p95: Optional[np.ndarray] = None) -> Dict[str, Optional[float]]:
    """``wape`` (sum |e| / sum |obs|), ``mae``, ``sesgo`` (mean pred - obs) and ``cobertura_90`` (share of points inside [p5, p95]; ``None`` for
    point forecasts)."""
    ok = np.isfinite(obs)  # missing observed years are NaN: skipped
    if not ok.any():
        return {"wape": None, "mae": None, "sesgo": None, "cobertura_90": None}
    pred, obs = pred[ok], obs[ok]
    p5, p95 = (None if v is None else v[ok] for v in (p5, p95))
    err = pred - obs
    suma = float(np.abs(obs).sum())
    cobertura = None if p5 is None or p95 is None else float(np.mean((obs >= p5) & (obs <= p95)))
    return {"wape": _num(np.abs(err).sum() / suma) if suma > 0 else None, "mae": _num(np.abs(err).mean()),
            "sesgo": _num(err.mean()), "cobertura_90": cobertura}


def _valor(fila: Mapping[str, Any], serie: str) -> float:
    if serie == "salidas":
        if "salidas" in fila:
            return float(fila["salidas"])
        return float(fila.get("cambio_programa", 0)) + float(fila.get("eliminacion", 0)) + float(fila.get("dejo_ucn", 0))
    return float(fila.get(serie, 0))


def _indexar(series: Mapping[str, Sequence[Mapping[str, Any]]]) -> Dict[str, Dict[int, Mapping[str, Any]]]:
    return {str(c): {int(r["anio"]): r for r in filas} for c, filas in series.items()}


def _suma(indice: Mapping[str, Mapping[int, Mapping[str, Any]]], cods: Sequence[str], anio: int, serie: str) -> Optional[float]:
    """Sum of ``serie`` over ``cods`` in ``anio``; ``None`` when no program has that year."""
    filas = [indice[c][anio] for c in cods if c in indice and anio in indice[c]]
    return sum(_valor(f, serie) for f in filas) if filas else None


def _extrapolar(puntos: Sequence[tuple], anio0: int, horizontes: int) -> Optional[np.ndarray]:
    """Least-squares line on ``(year, value)`` points, evaluated at ``anio0 + 1 .. anio0 + horizontes`` and clipped at 0."""
    puntos = [(a, v) for a, v in puntos if v is not None]
    if not puntos:
        return None
    if len(puntos) == 1:
        return np.full(horizontes, float(puntos[0][1]))
    x, y = np.array([a for a, _ in puntos], dtype=float), np.array([v for _, v in puntos], dtype=float)
    pendiente, base = np.polyfit(x, y, 1)
    return np.maximum(base + pendiente * (anio0 + np.arange(1, horizontes + 1)), 0.0)


def _linea_base(historia, cods: Sequence[str], anio0: int, serie: str, horizontes: int, stock_origen: float):
    """``(persistencia, tendencia)`` using only what is known at the origin. Stock: persistence = the origin's censored stock, trend = line on
    the years ``anio0 - 2``, ``anio0 - 1`` and the origin stock as the ``anio0`` point. Flows (the year of the origin is incomplete):
    persistence = the flow of ``anio0 - 1``, trend = line on ``anio0 - 3 .. anio0 - 1``."""
    if serie == "matricula_activa":
        puntos = [(a, _suma(historia, cods, a, serie)) for a in (anio0 - 2, anio0 - 1)] + [(anio0, stock_origen)]
        return np.full(horizontes, stock_origen), _extrapolar(puntos, anio0, horizontes)
    v = _suma(historia, cods, anio0 - 1, serie)
    pers = None if v is None else np.full(horizontes, v)
    return pers, _extrapolar([(a, _suma(historia, cods, a, serie)) for a in range(anio0 - 3, anio0)], anio0, horizontes)


def _con_huecos(x: Optional[np.ndarray]) -> Optional[list]:
    return None if x is None else [None if not np.isfinite(v) else float(v) for v in x]


# ------------------------------------------------------------------------------------------------------ one origin
def _filas_programa(entrada: Mapping[str, Any], cod: str, motor_fac: Optional[str] = None) -> Dict[str, Any]:
    return {"cod_programa": cod, "facultad": entrada.get("facultad") or motor_fac or "", "sede": "",
            "duracion_nominal_sem": entrada.get("duracion_nominal_sem"), "tasas": entrada.get("tasas"),
            "stock_inicial": entrada.get("stock_inicial") or [], "destinos": entrada.get("destinos") or {},
            "titulacion": entrada.get("titulacion"), "matriculados": entrada.get("matriculados")}


def _origen(paquete: Paquete, o: Mapping[str, Any], realizaciones: int, semilla: int) -> Optional[Dict[str, Any]]:
    origen = str(o["origen"])
    anio0 = int(origen[:4])
    h_max = ANIO_FINAL - anio0
    if h_max < 1:
        return None
    entradas = [_filas_programa(e, str(c)) for c, e in sorted((o.get("programas") or {}).items()) if e.get("tasas")]
    if not entradas:
        return None
    datos = armar_motor(entradas, origen)
    cods = list(datos.programas)
    n_prog, j = datos.stock.shape
    reales = o.get("ingresos_reales") or {}
    ingresos = np.zeros((h_max + 1, n_prog))
    for i, c in enumerate(cods):
        por_anio = {int(a): float(v) for a, v in (reales.get(c) or {}).items()}
        for h in range(1, h_max + 1):
            ingresos[h, i] = por_anio.get(anio0 + h, 0.0)
    # 2 * h_max semesters (origin AAAA20 .. 202610): 202610 is the last observed semester, so the backtest does not use the production
    # horizon (``semestres_del_horizonte``, which adds the AAAA20 of the last year); 2026 flows are never compared.
    proy = proyectar(datos, Ajustes(ingresos=ingresos, mult=np.ones((2 * h_max, n_prog, j, 5))), 2 * h_max, realizaciones, semilla)

    obs_idx = _indexar(o.get("observado") or {})
    hist = _indexar(paquete.serie_completa)
    anios = list(range(anio0 + 1, ANIO_FINAL + 1))
    pred_por_serie = {
        "matricula_activa": proy.matricula_activa,
        "egresos": proy.egresos,
        "salidas": proy.cambio_programa + proy.eliminacion + proy.dejo_ucn}

    ambitos: Dict[str, List[int]] = {UCN: list(range(n_prog))}
    for i, f in enumerate(datos.facultad):
        ambitos.setdefault(f"facultad:{f}", []).append(i)
    for i, c in enumerate(cods):
        filas = [obs_idx.get(c, {}).get(a) for a in anios]
        if all(f is not None and float(f["matricula_activa"]) >= MIN_ACTIVOS for f in filas):
            ambitos[f"programa:{c}"] = [i]

    resultado: Dict[str, Any] = {}
    for nombre, idx in ambitos.items():
        codigos = [cods[i] for i in idx]
        stock_origen = float(proy.matricula_activa[0, 0, idx].sum())
        series: Dict[str, Any] = {}
        for s in SERIES:
            n = h_max if s == "matricula_activa" else h_max - 1  # flows: only full calendar years (2026 holds one semester)
            anios_s = anios[:n]
            if n < 1:
                continue
            obs = np.array([np.nan if v is None else v for v in (_suma(obs_idx, codigos, a, s) for a in anios_s)], dtype=float)
            sim = pred_por_serie[s][:, 1:n + 1, :][:, :, idx].sum(-1)  # (R+1, n) horizons 1..n
            esperado, muestras = sim[0], sim[1:]
            if len(muestras):
                p5, p50, p95 = np.percentile(muestras, [5, 50, 95], axis=0)
            else:
                p5 = p50 = p95 = esperado
            pers, tend = _linea_base(hist, codigos, anio0, s, n, stock_origen)
            series[s] = {
                "anios": anios_s, "observado": _con_huecos(obs), "incompleto": bool(np.isnan(obs).any()), "esperado": esperado.tolist(),
                "p5": p5.tolist(), "p50": p50.tolist(), "p95": p95.tolist(), "persistencia": _con_huecos(pers), "tendencia": _con_huecos(tend),
                "motor": _metricas(p50, obs, p5, p95),
                "base_persistencia": None if pers is None else _metricas(pers, obs),
                "base_tendencia": None if tend is None else _metricas(tend, obs)}
        resultado[nombre] = series
    return {"origen": origen, "poblacion_truncada": anio0 < PRIMER_ORIGEN_COMPLETO, "ventana_corta": bool(o.get("ventana_corta", False)),
            "horizontes": list(range(1, h_max + 1)), "ambitos": resultado}


# ------------------------------------------------------------------------------------------------------ whole backtest
def backtest(paquete: Paquete, realizaciones: int = 300, semilla: int = 20261202) -> Dict[str, Any]:
    """Backtest of every origin of ``paquete.backtest``: ``{"origenes": [...], "escala_relativa", "cobertura_ucn",
    "cobertura_ucn_ensanchada", "gana_a_persistencia", "gate"}`` (see the module doc). Only the stored origin inputs feed the engine."""
    origenes = [r for r in (_origen(paquete, o, realizaciones, semilla) for o in (paquete.backtest or {}).get("origenes", [])) if r is not None]
    escalas, coberturas = {}, {}
    for s in SERIES:
        escalas[s], coberturas[s] = _escala_y_cobertura(origenes, s)
    escala, cobertura = escalas["matricula_activa"], coberturas["matricula_activa"]

    ensanchada: Dict[int, List[bool]] = {}
    for r in origenes:
        m = r["ambitos"][UCN]["matricula_activa"]
        ens = ensanchar({"p5": np.array(m["p5"]), "p50": np.array(m["p50"]), "p95": np.array(m["p95"]), "cobertura": cobertura},
                        escala.get(UCN, {}), np.array(m["esperado"]))
        for i, h in enumerate(r["horizontes"]):
            if m["observado"][i] is None:
                continue
            ensanchada.setdefault(h, []).append(bool(ens["p5"][i] <= m["observado"][i] <= ens["p95"][i]))
    cobertura_ens = {h: float(np.mean(v)) for h, v in sorted(ensanchada.items())}

    gate = _gate(origenes)
    return {"origenes": origenes, "escala_relativa": escala, "cobertura_ucn": cobertura, "cobertura_ucn_ensanchada": cobertura_ens,
            "escala_relativa_series": escalas, "cobertura_ucn_series": coberturas, "gana_a_persistencia": gate["gana"], "gate": gate}


def _escala_y_cobertura(origenes: Sequence[Mapping[str, Any]], serie: str):
    """Relative error scale ``{ambito: {h: RMS of (obs - p50) / obs}}`` and UCN coverage ``{h: share of obs inside [p5, p95]}`` of ``serie``."""
    errores: Dict[str, Dict[int, List[float]]] = {}
    dentro: Dict[int, List[bool]] = {}
    for r in origenes:
        for nombre, series in r["ambitos"].items():
            m = series.get(serie)
            if m is None:
                continue
            for i, (obs, p50) in enumerate(zip(m["observado"], m["p50"])):
                h = r["horizontes"][i]
                if obs is None:
                    continue
                if obs > 0:
                    errores.setdefault(nombre, {}).setdefault(h, []).append((obs - p50) / obs)
                if nombre == UCN:
                    dentro.setdefault(h, []).append(bool(m["p5"][i] <= obs <= m["p95"][i]))
    escala = {n: {h: float(np.sqrt(np.mean(np.square(v)))) for h, v in sorted(por_h.items())} for n, por_h in errores.items()}
    return escala, {h: float(np.mean(v)) for h, v in sorted(dentro.items())}


def _gate(origenes: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """Engine vs persistence at UCN, origin ``ORIGEN_GATE``, horizons >= 2, ``matricula_activa`` and ``egresos`` (WAPE of the p50): stock years 2024-2026, flow years 2024-2025."""
    r = next((x for x in origenes if x["origen"] == ORIGEN_GATE), None)
    if r is None:
        return {"origen": ORIGEN_GATE, "gana": None, "series": {}}
    detalle: Dict[str, Any] = {}
    for s in ("matricula_activa", "egresos"):
        m = r["ambitos"][UCN][s]
        if m["persistencia"] is None:
            return {"origen": ORIGEN_GATE, "gana": None, "series": detalle}
        obs, p50, pers = (np.array([np.nan if v is None else v for v in m[k]], dtype=float)[1:] for k in ("observado", "p50", "persistencia"))
        if not np.isfinite(obs).any():
            return {"origen": ORIGEN_GATE, "gana": None, "series": detalle}
        w_motor, w_pers = _metricas(p50, obs)["wape"], _metricas(pers, obs)["wape"]
        detalle[s] = {"wape_motor": w_motor, "wape_persistencia": w_pers}
    gana = all(d["wape_motor"] is not None and d["wape_persistencia"] is not None and d["wape_motor"] < d["wape_persistencia"] for d in detalle.values())
    return {"origen": ORIGEN_GATE, "gana": bool(gana), "series": detalle}


def cargar_backtest(version: str, paquete: Paquete, realizaciones: int = 300, semilla: int = 20261202) -> Dict[str, Any]:
    """``backtest`` cached per loaded data version (the ``version`` argument, as passed to ``datos.cargar``) and parameters."""
    clave = (str(version), int(realizaciones), int(semilla))
    return _CACHE.obtener(clave, lambda: backtest(paquete, realizaciones, semilla))


_CACHE = CacheVersiones(4)
cargar_backtest.cache_clear = _CACHE.limpiar  # type: ignore[attr-defined]


# ------------------------------------------------------------------------------------------------------ widening
def _mas_cercano(h: int, medidos: Sequence[int]) -> int:
    return min(medidos, key=lambda k: (abs(k - h), k))


def ensanchar(bandas: Mapping[str, Any], escala: Mapping[int, float], esperado: np.ndarray) -> Dict[str, Any]:
    """Widens the bands ``p5`` / ``p50`` / ``p95`` (arrays over horizons 1..H) where the UCN backtest coverage at that horizon
    (``bandas["cobertura"][h]``) is below 0.80: ``1.96 * escala[h] * esperado`` is added linearly to both sides (lower side clipped at 0).
    The widening never shrinks with the horizon (D157): once the coverage fails at a horizon, every longer one is widened too, with the largest
    scale that failed up to it. The longest horizons are measured with a single origin, so a small error there is luck, not certainty.
    Horizons beyond the measured ones use the nearest measured one and are flagged in ``extrapolado``. ``rango`` is ``"ensanchado_backtest"``
    when any horizon was widened, else ``"monte_carlo"``."""
    p5, p50, p95 = (np.asarray(bandas[k], dtype=float).copy() for k in ("p5", "p50", "p95"))
    esperado = np.asarray(esperado, dtype=float)
    cobertura = dict(bandas.get("cobertura") or {})
    medidos = sorted(set(escala) & set(cobertura))
    ensanchado = np.zeros(len(p5), dtype=bool)
    extrapolado = np.zeros(len(p5), dtype=bool)
    if medidos:
        for i in range(len(p5)):
            h = i + 1
            h_med = h if h in medidos else _mas_cercano(h, medidos)
            extrapolado[i] = h_med != h
            fallidos = [escala[k] for k in medidos if k <= h_med and cobertura[k] < UMBRAL_COBERTURA]
            if fallidos:
                ancho = Z90 * max(fallidos) * esperado[i]
                p5[i], p95[i] = max(p5[i] - ancho, 0.0), p95[i] + ancho
                ensanchado[i] = True
    return {"p5": p5, "p50": p50, "p95": p95, "ensanchado": ensanchado.tolist(), "extrapolado": extrapolado.tolist(),
            "rango": "ensanchado_backtest" if ensanchado.any() else "monte_carlo"}


def aviso_validacion(resultado_backtest: Mapping[str, Any]) -> bool:
    """``True`` when the engine does not beat persistence at UCN for horizons >= 2 (also when the gate could not be evaluated) or when the UCN
    coverage stays below 0.80 after widening. It never blocks: it only flags."""
    if resultado_backtest.get("gana_a_persistencia") is not True:
        return True
    return any(c < UMBRAL_COBERTURA for c in (resultado_backtest.get("cobertura_ucn_ensanchada") or {}).values())
