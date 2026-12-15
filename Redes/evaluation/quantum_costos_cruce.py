"""Quantum cost layer (D142): reviewable table from the Banner department names to the cost sections of R101.

Keys are normalized (accent-free, lower case, no dots or commas, single spaces) with ``normalizar``. A name that is in neither ``CRUCE`` nor
``SIN_CRUCE`` is reported by the allocation report, never guessed. ``REVISAR`` marks pairs that are mapped but not evident.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Dict, List, Set, Tuple

FCIENCIAS = "Facultad de Ciencias"
FCIC = "Facultad de Ciencias de Ingeniería y Construcción"
FMAR = "Facultad de Ciencias del Mar"
FJURIDICAS = "Facultad de Ciencias Jurídicas"
FEA = "Facultad de Economía y Administración"
FEDUCACION = "Facultad de Educación"
FHUMANIDADES = "Facultad de Humanidades"
FICG = "Facultad de Ingeniería y Ciencias Geológicas"
FMEDICINA = "Facultad de Medicina"
ICRF = "Instituto de Ciencias Religiosas y Filosofía"
IPP_A = "Instituto de Políticas Públicas - Antofagasta"
IPP_C = "Instituto de Políticas Públicas - Coquimbo"


def normalizar(texto: str) -> str:
    """Accent-free, lower case, dots and commas dropped, single spaces: ``"Depto. De Química"`` and ``"DEPTO DE QUIMICA"`` give the same key."""
    sin_tildes = "".join(c for c in unicodedata.normalize("NFKD", str(texto)) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[.,]", " ", sin_tildes.lower())).strip()


# Banner department (normalized) -> (unidad_analisis, seccion_analisis) of R101.
CRUCE: Dict[str, Tuple[str, str]] = {
    "departamento administracion": (FEA, "Departamento de Administración"),
    "departamento de fisica": (FCIENCIAS, "Departamento de Física"),
    "depto aud cont y c de g": (FEA, "Departamento de Auditoría, Contabilidad y Control de Gestión"),
    "depto de acuicultura": (FMAR, "Departamento de Acuicultura"),
    "depto de biologia marina": (FMAR, "Departamento de Biología Marina"),
    "depto de c farmaceuticas": (FCIENCIAS, "Departamento de Ciencias Farmacéuticas"),
    "depto de ciencias biomedicas": (FMEDICINA, "Departamento de Ciencias Biomédicas"),
    "depto de ciencias geologicas": (FICG, "Departamento de Ciencias Geológicas"),
    "depto de clinicas": (FMEDICINA, "Departamento de Clínicas"),
    "depto de economia": (FEA, "Departamento de Economía"),
    "depto de g de la construc": (FCIC, "Departamento de Gestión de La Construcción"),
    "depto de ing de sist y com": (FICG, "Departamento de Ingeniería de Sistemas y Computación"),
    "depto de ingenieria civil": (FCIC, "Departamento de Ingeniería Civil"),
    "depto de ing industrial": (FICG, "Departamento de Ingeniería Industrial"),
    "depto de ing met y minas": (FICG, "Departamento de Ingeniería Metalúrgica y Minas"),
    "depto de ing quimica": (FICG, "Departamento de Ingeniería Química y de Medio Ambiente"),
    "depto de matematicas": (FCIENCIAS, "Departamento de Matemáticas"),
    "depto de quimica": (FCIENCIAS, "Departamento de Química"),
    "depto de salud publica": (FMEDICINA, "Departamento de Salud Pública"),
    "depto de teologia afta": (ICRF, "Departamento de Teología - Antofagasta"),
    "depto de teologia cqbo": (ICRF, "Departamento de Teología - Coquimbo"),
    "depto ens cs basicas": ("Departamento de Enseñanza de las Ciencias Básicas", "Departamento de Enseñanza de las Ciencias Básicas"),
    "escuela de arquitectura": ("Escuela de Arquitectura", "Escuela de Arquitectura"),
    "escuela de cs empresariales": ("Escuela de Ciencias Empresariales", "Escuela de Ciencias Empresariales"),
    "escuela de derecho antofagasta": (FJURIDICAS, "Escuela de Derecho - Antofagasta"),
    "escuela de derecho coquimbo": (FJURIDICAS, "Escuela de Derecho - Coquimbo"),
    "escuela de educacion": (FEDUCACION, "Escuela de Educación"),
    "escuela de educacion coquimbo": ("Escuela de Educación Coquimbo", "Escuela de Educación Coquimbo"),
    "escuela de ingenieria": ("Escuela de Ingeniería", "Escuela de Ingeniería"),
    "escuela de ingles": (FEDUCACION, "Escuela de Lenguas y Literatura"),
    "escuela de periodismo": (FHUMANIDADES, "Escuela de Periodismo"),
    "escuela de prev de r y ma": (FMAR, "Escuela de Prevención de Riesgos y MA"),
    "escuela de psicologia": (FHUMANIDADES, "Escuela de Psicología"),
    "fac de ing y cs geologicas": (FICG, FICG),
    "facultad ciencias del mar": (FMAR, FMAR),
    "facultad cs ing y construccion": (FCIC, FCIC),
    "inst pol publicas afta": (IPP_A, IPP_A),
    "inst pol publicas cqbo": (IPP_C, IPP_C),
    "unidad usqai": (FICG, "Unidad USQAI"),
}

# Banner department names deliberately left without a cost section, each with its reason.
SIN_CRUCE: Dict[str, str] = {
    "sindepto": "sections without a department: nothing to attach a cost to",
    "otras unidades antofagasta": "miscellaneous units with no matching cost section",
    "programa delta": "support program with no cost section of its own (the source has a centre, not a department)",
    "programa exito academico afta": "student-support program, not an academic department",
    "programa exito academico cqbo": "student-support program, not an academic department",
    "formacion profesional": "two sections in one term; no matching cost section",
    "dir gral de pregrado": "belongs to a vice-rectory: common cost",
    "secretaria de sede": "belongs to the sede vice-rectory: common cost",
}

# Mapped pairs that are plausible but not evident: they are used, and printed in the report for review.
REVISAR: Set[str] = {
    "escuela de ingles",
    "fac de ing y cs geologicas",
    "facultad ciencias del mar",
    "facultad cs ing y construccion",
    "unidad usqai",
}


def nombres_banner(texto: str) -> List[str]:
    """Normalized department names of block ``R10 |`` of the Banner extract (tab separated, header on the next line), without repeats."""
    lineas = texto.splitlines()
    inicio = next((i for i, l in enumerate(lineas) if l.startswith("R10 |")), None)
    if inicio is None or inicio + 1 >= len(lineas):
        raise ValueError("block R10 not found")
    ncols = len(lineas[inicio + 1].split("\t"))
    nombres: List[str] = []
    for linea in lineas[inicio + 2:]:
        partes = linea.split("\t")
        if len(partes) != ncols:
            break
        clave = normalizar(partes[0])
        if clave not in nombres:
            nombres.append(clave)
    return nombres
