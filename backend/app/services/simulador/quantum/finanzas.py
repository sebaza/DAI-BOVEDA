"""Revenue layer of DAI Quantum (stage 1): tuition income as the projected stock times the amount per student of each payer.

Pure numpy, no I/O. The mart document (``quantum_finanzas``, written by ``Redes/evaluation/quantum_finanzas.py``) holds, per program, the mean
amount per student and payer of the base year, apart for students with and without gratuidad, plus the share with gratuidad. The three accounting
levers (arancel, cobertura de gratuidad, becas propias) act on that composition only: they never change the cohort-flow engine, ``Ajustes`` or
the stock. Amounts are annual pesos per student of the base year, with no inflation adjustment; they are billed, not collected.

Payer order is fixed: the income payers first (``PAGADORES_INGRESO``), then the amounts the UCN forgoes (``PAGADORES_NO_PERCIBIDO``).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

from .palancas import CONTABLES, CONTABLES_COSTO, CONTABLES_INSTITUCION, RANGOS, ErrorPalanca, Escenario, _anios_proyectados, _fracciones, _indices

PAGADORES_INGRESO = ("gratuidad", "cae", "fscu", "becas_externas", "otros_beneficios", "saldo")
PAGADORES_NO_PERCIBIDO = ("gratuidad_ucn", "rebaja_gratuidad", "becas_internas", "posicionamiento", "decil")
PAGADORES = PAGADORES_INGRESO + PAGADORES_NO_PERCIBIDO
_COL = {p: i for i, p in enumerate(PAGADORES)}
_REBAJAS_PROPIAS = [_COL["becas_internas"], _COL["posicionamiento"], _COL["decil"]]
_TODOS = list(range(len(PAGADORES)))
_EPS = 1e-12
ETIQUETAS = {
    "gratuidad": "Gratuidad (Estado)", "cae": "CAE", "fscu": "FSCU", "becas_externas": "Becas externas",
    "otros_beneficios": "Otros beneficios sin desglose", "saldo": "Pago del estudiante",
    "gratuidad_ucn": "Brecha de gratuidad absorbida por la UCN", "rebaja_gratuidad": "Rebaja asociada a gratuidad",
    "becas_internas": "Becas internas", "posicionamiento": "Rebaja por posicionamiento", "decil": "Rebaja por decil"}
SIN_DATOS = "No hay datos de ingresos cargados."
SIN_COSTOS = "No hay datos de costos cargados."
SIN_INSTITUCIONAL = "No hay datos de aportes del Estado cargados."


@dataclass(frozen=True, eq=False)
class Finanzas:
    """The finance document of one data version aligned to the engine's programs (row ``i`` is ``DatosMotor.programas[i]``).

    ``con`` / ``sin``: mean annual amount per student by payer (``pagadores`` order) of students with / without gratuidad; ``prop_gratuidad``:
    share with gratuidad; ``totales_fuente``: the source totals of the base year (``meta.totales``), only to reconcile."""

    version: str
    anio_base: int
    pagadores: Tuple[str, ...]
    n_ingreso: int
    programas: Tuple[str, ...]
    prop_gratuidad: np.ndarray  # (P,)
    con: np.ndarray  # (P, K)
    sin: np.ndarray  # (P, K)
    avisos: Tuple[str, ...] = ()
    totales_fuente: Dict[str, Any] = field(default_factory=dict)
    n: np.ndarray | None = None  # (P,) students of the base year in the source (0 for a program without data); only to reconcile


@dataclass
class AjustesFinanzas:
    """The three accounting levers by projected year and program, all ``(A, P)``: ``arancel_pct`` (% of the arancel), ``cobertura_pp`` (percentage
    points of students with gratuidad) and ``becas_pct`` (% of the UCN's own rebates)."""

    arancel_pct: np.ndarray
    cobertura_pp: np.ndarray
    becas_pct: np.ndarray

    @classmethod
    def neutro(cls, anios: int, programas: int) -> "AjustesFinanzas":
        return cls(np.zeros((anios, programas)), np.zeros((anios, programas)), np.zeros((anios, programas)))

    def es_neutro(self) -> bool:
        return not (np.any(self.arancel_pct) or np.any(self.cobertura_pp) or np.any(self.becas_pct))


# ------------------------------------------------------------------------------------------------------ alignment
def _ponderada(filas: Sequence[Tuple[np.ndarray, float]]) -> np.ndarray | None:
    peso = sum(w for _, w in filas)
    if peso <= 0:
        return None
    return sum(v * w for v, w in filas) / peso


def _vector(d: Mapping[str, Any]) -> np.ndarray:
    return np.array([float(d.get(p) or 0.0) for p in PAGADORES])


def alinear(doc_programas: Sequence[Mapping[str, Any]], meta: Mapping[str, Any], datos) -> Finanzas:
    """Aligns the program documents to ``datos.programas`` using the ``anio_base`` entry of each one.

    A program that is not in the document, has no base-year entry or has no students there (opened after the base year, or every cell suppressed)
    takes the mean of its faculty (weighted by the students of each group), else the UCN mean, and gets the notice ``finanzas_sin_datos:<cod>``
    (a program the document already holds with ``n == 0`` keeps the fallback values the document computed)."""
    anio = int(meta["anio_base"])
    entradas: Dict[str, Mapping[str, Any]] = {}
    for d in doc_programas:
        base = next((a for a in d.get("anios") or [] if int(a["anio"]) == anio), None)
        if base is not None:
            entradas[str(d["cod_programa"])] = {**base, "_facultad": d.get("facultad")}
    facultad_de = dict(zip(datos.programas, datos.facultad))

    def pesos(e: Mapping[str, Any]) -> Tuple[float, float]:
        n = float(e.get("n") or 0.0)
        n_con = float(e["n_con"]) if e.get("n_con") is not None else n * float(e.get("prop_gratuidad") or 0.0)
        return n_con, float(e["n_sin"]) if e.get("n_sin") is not None else max(n - n_con, 0.0)

    presentes = {c: e for c, e in entradas.items() if float(e.get("n") or 0.0) > 0}

    def media(cods: Sequence[str]) -> Tuple[np.ndarray, np.ndarray, float] | None:
        con = _ponderada([(_vector(presentes[c]["con_gratuidad"]), pesos(presentes[c])[0]) for c in cods])
        sin = _ponderada([(_vector(presentes[c]["sin_gratuidad"]), pesos(presentes[c])[1]) for c in cods])
        total = sum(sum(pesos(presentes[c])) for c in cods)
        if total <= 0:
            return None
        prop = sum(pesos(presentes[c])[0] for c in cods) / total
        zeros = np.zeros(len(PAGADORES))
        return (zeros if con is None else con), (zeros if sin is None else sin), float(prop)

    ucn = media(list(presentes))
    por_facultad = {}
    for fac in {f for f in facultad_de.values()}:
        cods = [c for c in presentes if (entradas[c].get("_facultad") or facultad_de.get(c)) == fac]
        por_facultad[fac] = media(cods) if cods else None

    p, k = len(datos.programas), len(PAGADORES)
    con, sin, prop, alumnos = np.zeros((p, k)), np.zeros((p, k)), np.zeros(p), np.zeros(p)
    avisos: List[str] = []
    for i, cod in enumerate(datos.programas):
        e = entradas.get(cod)
        if e is not None:
            con[i], sin[i], prop[i] = _vector(e["con_gratuidad"]), _vector(e["sin_gratuidad"]), float(e["prop_gratuidad"])
            alumnos[i] = float(e.get("n") or 0.0)
            if float(e.get("n") or 0.0) <= 0:
                avisos.append(f"finanzas_sin_datos:{cod}")
            continue
        avisos.append(f"finanzas_sin_datos:{cod}")
        fallback = por_facultad.get(facultad_de.get(cod)) or ucn
        if fallback is not None:
            con[i], sin[i], prop[i] = fallback
    return Finanzas(version=str(meta["version_datos"]), anio_base=anio, pagadores=PAGADORES, n_ingreso=len(PAGADORES_INGRESO),
                    programas=tuple(datos.programas), prop_gratuidad=prop, con=con, sin=sin, avisos=tuple(avisos),
                    totales_fuente=dict((meta.get("totales") or {}).get(str(anio)) or {}), n=alumnos)


# ------------------------------------------------------------------------------------------------------ accounting rules
def _descontar(m: np.ndarray, cantidad: np.ndarray, grupos: Sequence[Sequence[int]]) -> None:
    """Takes ``cantidad`` (``(A, P)``, >= 0) off the payers of ``m`` (``(A, P, K)``), group by group and proportionally within each group, never
    below zero. Whatever the groups cannot cover is left over (it never happens when the last group holds every payer and ``cantidad`` is at most
    the row total)."""
    restante = cantidad.copy()
    for g in grupos:
        columnas = m[..., g]
        capacidad = np.clip(columnas, 0.0, None).sum(-1)
        quitar = np.minimum(restante, capacidad)
        factor = np.where(capacidad > 0, quitar / np.where(capacidad > 0, capacidad, 1.0), 0.0)
        m[..., g] = columnas - np.clip(columnas, 0.0, None) * factor[..., None]
        restante = restante - quitar


def _arancel(m: np.ndarray, delta: np.ndarray, sube: int, grupos_baja: Sequence[Sequence[int]]) -> None:
    """Applies a change of the arancel of ``delta`` pesos (``(A, P)``): a rise goes to payer ``sube``; a fall is taken off ``grupos_baja`` in order."""
    m[..., sube] += np.where(delta > 0, delta, 0.0)
    _descontar(m, np.where(delta < 0, -delta, 0.0), grupos_baja)


def montos_por_estudiante(fin: Finanzas, aj: AjustesFinanzas) -> Tuple[np.ndarray, List[str]]:
    """Mean annual amount per student by payer, ``(A, P, K)``, and the notices (``cobertura_recortada:<cod>``).

    Rules, in this order, per year and program:

    1. Arancel ``x``: students WITH gratuidad: the State still pays the regulated fee, so ``arancel * x`` is added to ``gratuidad_ucn`` (income
       the UCN does not receive); a cut takes it off ``gratuidad_ucn`` first, then ``gratuidad``. Students WITHOUT gratuidad: ``arancel * x`` goes
       to ``saldo``; a cut that exhausts the saldo continues on the three own rebates (proportionally) and then on every other payer.
    2. Becas ``y`` (students without gratuidad only): the three own rebates scale by ``1 + y`` and the saldo takes the opposite change; a rise is
       capped at the saldo left.
    3. Cobertura: the share with gratuidad moves by ``cobertura_pp`` and is clipped to [0, 1].
    4. Blend of the two groups by that share.

    ``arancel = beneficios + saldo`` holds per group after every rule."""
    a, p = aj.arancel_pct.shape
    k = len(fin.pagadores)
    con = np.broadcast_to(fin.con, (a, p, k)).astype(float).copy()
    sin = np.broadcast_to(fin.sin, (a, p, k)).astype(float).copy()
    x = aj.arancel_pct / 100.0
    _arancel(con, fin.con.sum(-1)[None, :] * x, _COL["gratuidad_ucn"], [[_COL["gratuidad_ucn"]], [_COL["gratuidad"]], _TODOS])
    _arancel(sin, fin.sin.sum(-1)[None, :] * x, _COL["saldo"], [[_COL["saldo"]], _REBAJAS_PROPIAS, _TODOS])

    y = aj.becas_pct / 100.0
    rebajas = np.clip(sin[..., _REBAJAS_PROPIAS], 0.0, None).sum(-1)
    cambio = rebajas * y
    cambio = np.where(y > 0, np.minimum(cambio, np.clip(sin[..., _COL["saldo"]], 0.0, None)), cambio)
    efectivo = np.where(rebajas > 0, cambio / np.where(rebajas > 0, rebajas, 1.0), 0.0)
    sin[..., _REBAJAS_PROPIAS] = sin[..., _REBAJAS_PROPIAS] * (1.0 + efectivo)[..., None]
    sin[..., _COL["saldo"]] -= cambio

    bruta = fin.prop_gratuidad[None, :] + aj.cobertura_pp / 100.0
    prop = np.clip(bruta, 0.0, 1.0)
    recortada = ((bruta < -_EPS) | (bruta > 1.0 + _EPS)).any(0)
    avisos = [f"cobertura_recortada:{cod}" for cod, r in zip(fin.programas, recortada) if r]
    montos = prop[..., None] * con + (1.0 - prop[..., None]) * sin
    return montos, sorted(avisos)


def ingresos(matricula: np.ndarray, montos: np.ndarray) -> np.ndarray:
    """Income by payer of every realization: ``(R+1, A, P)`` stock times ``(A, P, K)`` amounts per student, ``(R+1, A, P, K)``."""
    return matricula[..., None] * montos[None, ...]


# ------------------------------------------------------------------------------------------------------ levers
def usa_finanzas(esc: Escenario) -> bool:
    return any(lever.tipo in CONTABLES for lever in esc.palancas)


def usa_costos(esc: Escenario) -> bool:
    """``esc`` uses a lever of the cost layer (D142); it then needs the cost document as well as the finance one."""
    return any(lever.tipo in CONTABLES_COSTO for lever in esc.palancas)


_CAMPO = {"arancel": "arancel_pct", "cobertura_gratuidad": "cobertura_pp", "becas_propias": "becas_pct"}
_CAMPO_COSTO = {"planta_academica": "planta_pct", "honorarios_hora": "honorarios_pct"}
_CAMPO_INSTITUCION = {"afd": "afd_pct", "fbd": "fbd_pct"}


def usa_institucion(esc: Escenario) -> bool:
    """``esc`` uses an AFD or FBD lever (D151); it then needs finance, costs and the institutional totals."""
    return any(lever.tipo in CONTABLES_INSTITUCION for lever in esc.palancas)


def acumular(esc: Escenario, datos, campos: Mapping[str, str]) -> Dict[str, np.ndarray]:
    """The levers of ``esc`` whose type is in ``campos`` (type -> name of its adjustment) as ``(A, P)`` arrays by name (``A = horizon + 1``: row 0
    is the cut year, which no lever touches). Levers of the same type add up where their scope and timing overlap; a sum beyond the range of the
    lever is an error. The other levers are ignored. ``esc`` is assumed validated."""
    anios = _anios_proyectados(datos, esc)
    salida = {campo: np.zeros((len(anios) + 1, len(datos.programas))) for campo in campos.values()}
    for lever in esc.palancas:
        if lever.tipo not in campos:
            continue
        idx = _indices(lever.alcance, datos, "palancas")
        fr = _fracciones(lever.aplicacion, anios)
        destino = salida[campos[lever.tipo]]
        for a, f in enumerate(fr, start=1):
            destino[a, idx] += lever.valor * f
    for tipo, campo in campos.items():
        minimo, maximo = RANGOS[tipo]
        suma = salida[campo]
        if np.any(suma < minimo - 1e-9) or np.any(suma > maximo + 1e-9):
            raise ErrorPalanca("palancas", f"La suma de las variables de «{tipo}» en una carrera y año debe estar entre {minimo:g} y {maximo:g}.")
    return salida


def resolver_finanzas(esc: Escenario, datos) -> AjustesFinanzas:
    """The accounting levers of the revenue layer as ``(A, P)`` adjustments (see ``acumular``); the cost levers are not read here."""
    return AjustesFinanzas(**acumular(esc, datos, _CAMPO))


def resolver_institucion(esc: Escenario, datos) -> Tuple[np.ndarray, np.ndarray]:
    """``(afd_pct, fbd_pct)``, each ``(A,)`` by year (row 0 the cut year, always 0): the AFD and FBD levers of ``esc`` with the timing and summing rules
    of ``acumular``. Their scope is the UCN, so every program carries the same value and the first one is read. ``esc`` is assumed validated."""
    a = acumular(esc, datos, _CAMPO_INSTITUCION)
    columna = lambda campo: a[campo][:, 0] if a[campo].shape[1] else np.zeros(a[campo].shape[0])
    return columna("afd_pct"), columna("fbd_pct")


def validar_finanzas(esc: Escenario, datos, fin: Finanzas | None, costos: Any = None) -> None:
    """``ErrorPalanca`` when ``esc`` uses an accounting lever and there is no finance data, uses a cost lever and there is no cost document
    (``costos``: the aligned ``Costos`` or ``None``), uses AFD or FBD and the cost document carries no institutional totals, or the levers add up
    beyond their range."""
    if not usa_finanzas(esc):
        return
    if fin is None:
        raise ErrorPalanca("palancas", SIN_DATOS)
    if (usa_costos(esc) or usa_institucion(esc)) and costos is None:
        raise ErrorPalanca("palancas", SIN_COSTOS)
    if usa_institucion(esc) and getattr(costos, "institucional", None) is None:
        raise ErrorPalanca("palancas", SIN_INSTITUCIONAL)
    resolver_finanzas(esc, datos)
    if usa_costos(esc):
        acumular(esc, datos, _CAMPO_COSTO)
    if usa_institucion(esc):
        acumular(esc, datos, _CAMPO_INSTITUCION)
