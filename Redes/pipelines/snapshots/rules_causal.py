"""Meaning of the causal code of an ``E`` (Eliminado) state: ONE definition of "academic elimination" for the whole module.

Source text: ``neural_stg.ban_estados_academicos.causal`` (the core keeps only ``cod_causal``). The text of every code is
"Afecto Art. <article> <letters>" (``0x`` Art. 50, ``2x`` Art. 52, ``5x`` Art. 46 from the 2025 regulation); combined codes list
several letters ("A y B", "A, B y C"). ``TABLA_CAUSAL`` is the static copy of that reading (verified against staging, see
``tests/unit/test_rules_causal.py``), so no pipeline reads the text at run time; ``construir_tabla`` rebuilds it from the text.

Letters per article (``LETRAS``): Art. 50 A = avance o permanencia, B = 3.a oportunidad, C = 2.a oportunidad, D = no inscribe;
Art. 52 A = 2.a oportunidad, B = 3.a oportunidad, C = avance o permanencia, D = no inscribe; Art. 46 A = 2.a oportunidad,
B = 3.a oportunidad, D = no inscribe, and C = avance o permanencia, UNCONFIRMED by the DAI (``ART46_C_SIN_CONFIRMAR``).

Classification of a code (``tipo_causal``):

* ``academica``: at least one academic letter (A, B, C) or the codes ``29``, ``3C``, ``3D`` (Art. 29, Medicine). Its group is the
  single group of its academic letters, or ``varias`` ("Varias causas académicas") when they differ.
* ``administrativa``: only the letter D (no inscribe: ``0D``, ``2D``, ``5I``) or an egresado eliminado (``84``, ``5Z``).
* ``otras``: ``0Z``, ``2Z`` ("Otros/Migración"), a missing code and anything not recognised.
* ``no_eliminacion``: ``00`` ("Apto") is not an elimination at all.
"""
from __future__ import annotations

import math
import re
from typing import Any, Dict, Iterable, Mapping, Optional, Tuple

# group -> (label, kind). The order is the order of the published lists.
GRUPOS_CAUSAL: Dict[str, str] = {
    "tercera": "3.ª oportunidad",
    "segunda": "2.ª oportunidad",
    "avance": "Avance o permanencia",
    "varias": "Varias causas académicas",
    "no_inscribe": "No inscribe asignaturas",
    "egresado": "Egresado sin titularse",
    "otras": "Otras causas",
}
GRUPOS_ACADEMICOS = ("tercera", "segunda", "avance", "varias")
GRUPOS_ADMINISTRATIVOS = ("no_inscribe", "egresado")
APTO = "apto"                                      # code 00: not an elimination, dropped where the states are read

LETRAS: Dict[int, Dict[str, str]] = {
    50: {"A": "avance", "B": "tercera", "C": "segunda", "D": "no_inscribe"},
    52: {"A": "segunda", "B": "tercera", "C": "avance", "D": "no_inscribe"},
    46: {"A": "segunda", "B": "tercera", "C": "avance", "D": "no_inscribe"},
}
ART46_C_SIN_CONFIRMAR = True                       # Art. 46 C read as "avance o permanencia" until the DAI confirms it
CODIGOS_ART46_C = ("5D", "5E", "5F")               # the codes whose group depends on that reading
EGRESADO_ELIMINADO = ("84", "5Z")                  # Art. 77 (84) and Art. 51 "Egres.Elim."
OTRAS_ARTICULOS = ("0Z", "2Z")                     # "Otros/Migración" of Art. 50 / 52 (2008-2023)
ART29 = ("29", "3C", "3D")                         # Art. 29 (Medicine), alone or together with Art. 52 C / D: academic

_TEXTO = re.compile(r"Art\.?\s*(\d+)\s+([A-Z](?:\s*(?:,|\by\b)\s*[A-Z])*)\b")


def parsear_causal(texto: Optional[str]) -> Optional[Tuple[int, Tuple[str, ...]]]:
    """``(article, letters)`` of the first "Art. NN <letters>" of a causal text, ``None`` when there is none ("Otros/Migración",
    "Apto", "Egres.Elim.", a missing text)."""
    if not texto:
        return None
    m = _TEXTO.search(str(texto))
    if m is None:
        return None
    return int(m.group(1)), tuple(re.findall(r"[A-Z]", m.group(2)))


def _grupo_de_letras(articulo: int, letras: Iterable[str]) -> str:
    """Group of a parsed code: the single group of its academic letters, ``varias`` when they differ, ``no_inscribe`` for only D."""
    mapa = LETRAS[articulo]
    academicos = {mapa[x] for x in letras if mapa.get(x) not in (None, "no_inscribe")}
    if not academicos:
        return "no_inscribe" if any(mapa.get(x) == "no_inscribe" for x in letras) else "otras"
    return next(iter(academicos)) if len(academicos) == 1 else "varias"


def grupo_desde_texto(codigo: str, texto: Optional[str]) -> str:
    """Group of one code from its staging text (the rule that produced ``TABLA_CAUSAL``)."""
    cod = str(codigo).strip().upper()
    if cod == "00":
        return APTO
    if cod in EGRESADO_ELIMINADO:
        return "egresado"
    if cod in ART29:
        return "varias"
    parsed = parsear_causal(texto)
    if parsed is None or parsed[0] not in LETRAS or cod in OTRAS_ARTICULOS or "Otros" in str(texto):
        return "otras"
    return _grupo_de_letras(*parsed)


def construir_tabla(textos: Mapping[str, Optional[str]]) -> Dict[str, str]:
    """``{code: group}`` from ``{code: causal text}`` (the table read from ``ban_estados_academicos``)."""
    return {str(c).strip().upper(): grupo_desde_texto(c, t) for c, t in textos.items() if c is not None}


# Static copy (verified against staging, 2008-2026): code -> group.
TABLA_CAUSAL: Dict[str, str] = {
    # Art. 50: A avance, B tercera, C segunda, D no inscribe
    "0A": "avance", "0B": "tercera", "0C": "segunda", "0D": "no_inscribe",
    "0E": "varias",      # A y B
    "0F": "varias",      # A y C
    "0G": "avance",      # A y D (academic letter A + D)
    "0H": "varias",      # B y C
    "0K": "varias",      # A, B y C
    "0Z": "otras",
    # Art. 52: A segunda, B tercera, C avance, D no inscribe
    "2A": "segunda", "2B": "tercera", "2C": "avance", "2D": "no_inscribe",
    "2F": "varias",      # A y B
    "2G": "varias",      # A y C
    "2J": "varias",      # B y C
    "2O": "varias",      # A, B y C
    "2Z": "otras",
    # Art. 46 (2025 regulation): A segunda, B tercera, C avance (unconfirmed), D no inscribe
    "5A": "segunda", "5B": "tercera",
    "5C": "varias",      # A y B
    "5D": "avance",      # C (unconfirmed)
    "5E": "varias",      # A y C (unconfirmed)
    "5F": "varias",      # B y C (unconfirmed)
    "5I": "no_inscribe",
    # egresado eliminado, Art. 29 (Medicine) and "Apto"
    "84": "egresado", "5Z": "egresado",
    "29": "varias", "3C": "varias", "3D": "varias",
    "00": APTO,
}


def _normalizar(cod: Any) -> Optional[str]:
    if cod is None or (isinstance(cod, float) and math.isnan(cod)):
        return None
    texto = str(cod).strip().upper()
    return texto or None


def grupo_causal(cod: Any) -> str:
    """Group of a causal code: one of ``GRUPOS_CAUSAL`` or ``APTO``; a missing or unknown code is ``otras``."""
    return TABLA_CAUSAL.get(_normalizar(cod) or "", "otras")


def es_academica(cod: Any) -> bool:
    return grupo_causal(cod) in GRUPOS_ACADEMICOS


def es_administrativa(cod: Any) -> bool:
    return grupo_causal(cod) in GRUPOS_ADMINISTRATIVOS


def tipo_causal(cod: Any) -> str:
    """``academica`` / ``administrativa`` / ``otras`` / ``no_eliminacion`` (code ``00``)."""
    g = grupo_causal(cod)
    if g in GRUPOS_ACADEMICOS:
        return "academica"
    if g in GRUPOS_ADMINISTRATIVOS:
        return "administrativa"
    return "no_eliminacion" if g == APTO else "otras"
