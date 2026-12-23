"""Quantum Core: the T3 episodes as they were on record at a backtest origin.

``quantum_tasas.censurar_en`` starts from the FINAL episodes, where an exit that was later undone (the person enrolled again) never happened: a
backtest built on it already knows who came back. Production does not know that at its cut. ``conocido_en`` resolves the event of every episode
again with the T3 rules (``features_t3``) and only the states and titles of periods up to the origin, so an exit on record at the origin counts
as an exit even if the person returned later.

The date of a fact is its academic period: a state recorded late under an earlier period is read as if it had been on time.
"""
from __future__ import annotations

from typing import Any, Dict, Mapping, Sequence

import pandas as pd

from evaluation import quantum_tasas as QT
from pipelines.marts.rules import periodo_de_fecha
from pipelines.snapshots import features_t3 as F3

Q_EPISODIOS = """
SELECT e.episodio_id, e.persona_key, e.cod_programa, e.periodo_admision, e.cod_admision, e.catalogo_inicial, p.id_nivel
FROM neural_core.episodio_programa e LEFT JOIN neural_core.programa p ON p.cod_programa = e.cod_programa
WHERE e.periodo_admision <= %s
"""
Q_ESTADOS = """
SELECT persona_key, episodio_id, periodo, cod_estado, es_correccion_sistema FROM neural_core.evento_estado WHERE periodo <= %s
"""
Q_TITULACION = """
SELECT persona_key, episodio_id, fecha_titulacion FROM neural_core.titulacion WHERE fecha_titulacion IS NOT NULL AND fecha_titulacion <= %s
"""
_EVENTO = ("tiempo", "causa", "salida_tipo")


def cargar_hechos(conn, hasta: str, fecha_limite) -> Dict[str, pd.DataFrame]:
    """The facts ``conocido_en`` reads, bounded at the period ``hasta`` (titles: at the day ``fecha_limite``)."""
    from evaluation.vista_historica import _leer

    ep, es, tit = _leer(conn, Q_EPISODIOS, (hasta,)), _leer(conn, Q_ESTADOS, (hasta,)), _leer(conn, Q_TITULACION, (fecha_limite,))
    ep["id_nivel"] = pd.to_numeric(ep["id_nivel"]).astype("Int64")
    es["episodio_id"] = es["episodio_id"].astype("Int64")
    tit["periodo"] = tit["fecha_titulacion"].map(periodo_de_fecha)
    return {"episodios": ep, "estados": es, "titulacion": tit[["persona_key", "episodio_id", "periodo"]]}


def conocido_en(t3: pd.DataFrame, traslados: pd.DataFrame, hechos: Mapping[str, pd.DataFrame], origen: str) -> pd.DataFrame:
    """``t3`` (same columns, the rows admitted by ``origen``) with ``tiempo``, ``causa`` and ``salida_tipo`` resolved from the ``hechos`` of
    periods up to ``origen``. The transfer dates follow ``quantum_tasas.censurar_en``."""
    ep, es, tit = (hechos[k] for k in ("episodios", "estados", "titulacion"))
    ep, es, tit = ep[ep["periodo_admision"] <= origen], es[es["periodo"] <= origen], tit[tit["periodo"] <= origen]
    u = F3.unidades_t3(ep, es, tit)
    siguiente = QT.periodo_de_slot(origen, 2)          # the period in progress: the origin is the last closed one
    eventos = F3.resolver_eventos(F3.hechos_episodio(u.pop, u.estados, u.egreso, siguiente))
    d = QT.censurar_en(t3, traslados, origen)
    faltan = ~d["episodio_id"].isin(eventos.index)
    if faltan.any():
        raise ValueError(f"{int(faltan.sum())} episodes of the T3 population are not in the facts known at {origen}: load both from the same data")
    e = eventos.loc[d["episodio_id"], list(_EVENTO)].set_axis(d.index)
    return d.assign(tiempo=e["tiempo"].astype(int), causa=e["causa"].astype(int), salida_tipo=e["salida_tipo"].astype(object))


def conocidos(entradas: Mapping[str, Any], origenes: Sequence[str]) -> Dict[str, pd.DataFrame]:
    """``{origin: conocido_en}`` of the inputs of ``quantum_documento.cargar_entradas`` (``{}`` when they hold no ``hechos``)."""
    if "hechos" not in entradas:
        return {}
    return {o: conocido_en(entradas["t3"], entradas["traslados"], entradas["hechos"], o) for o in origenes}
