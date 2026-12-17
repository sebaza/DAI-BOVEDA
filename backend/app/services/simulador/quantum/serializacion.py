"""JSON package of the inputs of the DB-free core (``nucleo.Insumos``): the wire format the browser downloads and feeds to the same Python
modules (Pyodide). Exact round trip, no pickle (unpickling untrusted data runs code).

Encoding (every value is plain JSON; ``json.dumps(..., allow_nan=False)`` always works on the output):

* ``None``, ``bool``, ``int``, ``str`` and finite ``float`` are themselves (Python's ``repr`` of a float64 is exact; numpy scalars become Python ones).
* Non-finite floats: ``{"$f": "nan" | "inf" | "-inf"}``.
* ``tuple``: ``{"$t": [...]}`` (a ``list`` stays a JSON list: the engine relies on both).
* ``dict`` with only string keys not starting with ``$``: a JSON object (insertion order kept); any other dict: ``{"$d": [[key, value], ...]}``
  (int keys of the backtest, for instance, survive).
* ``numpy.ndarray``: ``{"$a": {"dtype": "float64", "forma": [...], "datos": [flat values]}}``; non-finite elements are the strings ``"nan"``,
  ``"inf"``, ``"-inf"`` inside ``datos``.
* The dataclasses of the package (``Paquete``, ``DatosMotor``, ``Matriculados``, ``Finanzas``): ``{"$o": "<name>", "campos": {field: value}}``.

Top level: ``formato`` (this layout, ``FORMATO``), ``version_motor`` (``VERSION_MOTOR`` of the exporter: the reader refuses another engine),
``version_datos``, ``paquete``, ``vacantes`` (the D131 steps with their yearly ``anios``: the curves of D138), ``finanzas`` (``null`` without finance data) and ``backtest`` (``null`` only for inputs without one).

The direct teaching cost (``Costos``) is internal and the published package is public behind one shared PIN, so it is NOT part of the package by
default: only ``insumos_a_json(..., con_costos=True)`` adds a ``costos`` key (and only when there are costs). The default output is byte-identical
to a package without cost support. ``insumos_de_json`` reads packages with and without that key.
"""
from __future__ import annotations

import dataclasses
import math
from typing import Any, Dict

import numpy as np

from app.services.simulador.quantum.costos import Costos
from app.services.simulador.quantum.datos import Paquete
from app.services.simulador.quantum.finanzas import Finanzas
from app.services.simulador.quantum.motor import VERSION_MOTOR, DatosMotor, Matriculados
from app.services.simulador.quantum.nucleo import Insumos

FORMATO = 1
_OBJETOS = {c.__name__: c for c in (Paquete, DatosMotor, Matriculados, Finanzas, Costos)}
_NO_FINITOS = {"nan": math.nan, "inf": math.inf, "-inf": -math.inf}


class PaqueteIncompatible(ValueError):
    """The package was written by another layout or another engine version (or is malformed): it must not be used."""


# ------------------------------------------------------------------------------------------------------ encode
def _nombre_no_finito(x: float) -> str:
    return "nan" if math.isnan(x) else ("inf" if x > 0 else "-inf")


def _codificar(x: Any) -> Any:
    if x is None or isinstance(x, (bool, str)):
        return x
    if isinstance(x, (int, np.integer)) and not isinstance(x, np.bool_):
        return int(x)
    if isinstance(x, np.bool_):
        return bool(x)
    if isinstance(x, (float, np.floating)):
        f = float(x)
        return f if math.isfinite(f) else {"$f": _nombre_no_finito(f)}
    if isinstance(x, np.ndarray):
        if x.dtype.kind not in "fiub":
            raise TypeError(f"array dtype {x.dtype} cannot be packaged")
        plano = np.ascontiguousarray(x).reshape(-1)
        if x.dtype.kind == "f":
            datos = [v if math.isfinite(v) else _nombre_no_finito(v) for v in plano.tolist()]
        else:
            datos = plano.tolist()
        return {"$a": {"dtype": x.dtype.name, "forma": list(x.shape), "datos": datos}}
    if isinstance(x, tuple):
        return {"$t": [_codificar(v) for v in x]}
    if isinstance(x, list):
        return [_codificar(v) for v in x]
    if isinstance(x, dict):
        if all(isinstance(k, str) and not k.startswith("$") for k in x):
            return {k: _codificar(v) for k, v in x.items()}
        return {"$d": [[_codificar(k), _codificar(v)] for k, v in x.items()]}
    if dataclasses.is_dataclass(x) and type(x).__name__ in _OBJETOS and type(x) is _OBJETOS[type(x).__name__]:
        return {"$o": type(x).__name__, "campos": {f.name: _codificar(getattr(x, f.name)) for f in dataclasses.fields(x)}}
    raise TypeError(f"{type(x).__name__} cannot be packaged")


# ------------------------------------------------------------------------------------------------------ decode
def _decodificar(x: Any) -> Any:
    if isinstance(x, list):
        return [_decodificar(v) for v in x]
    if not isinstance(x, dict):
        return x
    if len(x) == 1:
        (marca, valor), = x.items()
        if marca == "$f":
            return _NO_FINITOS[valor]
        if marca == "$t":
            return tuple(_decodificar(v) for v in valor)
        if marca == "$d":
            return {_clave(_decodificar(k)): _decodificar(v) for k, v in valor}
        if marca == "$a":
            return _array(valor)
    if "$o" in x:
        cls = _OBJETOS[x["$o"]]
        return cls(**{k: _decodificar(v) for k, v in x["campos"].items()})
    return {k: _decodificar(v) for k, v in x.items()}


def _clave(k: Any) -> Any:
    return tuple(k) if isinstance(k, list) else k  # a list cannot be a key (only tuples are packaged as keys, as ``$t``)


def _array(a: Dict[str, Any]) -> np.ndarray:
    dtype = np.dtype(a["dtype"])
    datos = a["datos"]
    if dtype.kind == "f":
        datos = [_NO_FINITOS[v] if isinstance(v, str) else v for v in datos]
    return np.array(datos, dtype=dtype).reshape(tuple(a["forma"]))


# ------------------------------------------------------------------------------------------------------ public
def insumos_a_json(insumos: Insumos, *, con_costos: bool = False) -> dict:
    """The JSON-ready package of ``insumos`` (see the module docstring). Costs are left out unless ``con_costos`` is true (and they exist)."""
    doc = {"formato": FORMATO, "version_motor": VERSION_MOTOR, "version_datos": insumos.version_datos,
           "paquete": _codificar(insumos.paquete), "vacantes": _codificar(insumos.vacantes), "finanzas": _codificar(insumos.fin),
           "backtest": _codificar(insumos.bt)}
    if con_costos and insumos.costos is not None:
        doc["costos"] = _codificar(insumos.costos)
    return doc


def insumos_de_json(doc: dict) -> Insumos:
    """The ``Insumos`` of a package. ``PaqueteIncompatible`` when ``formato`` or ``version_motor`` differ from this code's, or a key is missing."""
    if not isinstance(doc, dict):
        raise PaqueteIncompatible("the package is not an object")
    if doc.get("formato") != FORMATO:
        raise PaqueteIncompatible(f"package layout {doc.get('formato')!r}, this code reads {FORMATO}")
    if doc.get("version_motor") != VERSION_MOTOR:
        raise PaqueteIncompatible(f"package of engine {doc.get('version_motor')!r}, this code is {VERSION_MOTOR}")
    try:
        paquete = _decodificar(doc["paquete"])
        if not isinstance(paquete, Paquete):
            raise PaqueteIncompatible("the package has no data package")
        return Insumos(version_datos=str(doc["version_datos"]), paquete=paquete, vacantes=_decodificar(doc["vacantes"]),
                       fin=_decodificar(doc["finanzas"]), bt=_decodificar(doc["backtest"]),
                       costos=_decodificar(doc["costos"]) if doc.get("costos") is not None else None)
    except KeyError as exc:
        raise PaqueteIncompatible(f"the package lacks {exc.args[0]!r}") from exc
