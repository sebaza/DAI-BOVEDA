"""Program and faculty names for the by-programa / by-facultad tables (stage B, P76 / P85: ``common.facultad_d``).

Every report table labels a faculty with its NAME; the numeric code stays an internal join key (``programa.facultad``).
"""
from __future__ import annotations

import pandas as pd

Q_PROGRAMAS = """
SELECT p.cod_programa, p.nombre_programa, p.facultad::text AS facultad, f.nombre_facultad, p.sede::text AS sede
FROM neural_core.programa p LEFT JOIN neural_core.facultad f ON f.facultad_id::text = p.facultad::text
"""


SEDES = {"1": "Antofagasta", "2": "Coquimbo"}        # neural_core.programa.sede (same map as vista_egreso.SEDES)


def nombre_con_sede(nombre, sede) -> str:
    """``nombre`` followed by the campus after a middle dot («DERECHO · Coquimbo»): several programs share a name in different campuses. A
    sede that is not known (or missing) leaves the name as it is; a name that already carries it is not repeated."""
    if sede is None or (isinstance(sede, float) and sede != sede):
        return str(nombre)
    lugar = SEDES.get(str(sede).strip())
    return str(nombre) if lugar is None or str(nombre).endswith(f" · {lugar}") else f"{nombre} · {lugar}"


def nombre_facultad(codigo, nombre) -> str:
    """Name of a faculty; a code without a name in the dictionary is labelled as such (never a bare number)."""
    if isinstance(nombre, str) and nombre.strip():
        return " ".join(nombre.split())
    if codigo is None or (isinstance(codigo, float) and codigo != codigo) or str(codigo) in ("", "None", "nan"):
        return "Sin facultad"
    return f"Facultad sin nombre (código {codigo})"


def cargar_programas(conn) -> pd.DataFrame:
    """One row per program (index ``cod_programa``) with ``nombre_programa``, ``facultad`` (code), ``facultad_nombre`` and ``sede`` (code, text)."""
    with conn.cursor() as cur:
        cur.execute(Q_PROGRAMAS)
        d = pd.DataFrame(cur.fetchall(), columns=["cod_programa", "nombre_programa", "facultad", "nombre_facultad", "sede"])
    d["facultad_nombre"] = [nombre_facultad(c, n) for c, n in zip(d["facultad"], d["nombre_facultad"])]
    return d.drop(columns="nombre_facultad").drop_duplicates("cod_programa").set_index("cod_programa")


def facultad_de(cod_programa: pd.Series, programas: pd.DataFrame) -> pd.Series:
    """Faculty name of each program code (``None`` for a program that is not in the dictionary)."""
    return cod_programa.map(programas["facultad_nombre"]).astype(object).where(cod_programa.isin(programas.index), None)
