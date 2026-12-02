"""Response models of the DAI Simulador API: an allow-list.

``response_model`` drops every field not declared here, so a column added to the mart can never leak by accident. Every number is an
aggregate over steps of 5 people; there is no RUT, name, score, rank or person-level row in any model.
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class SimCantidad(BaseModel):
    """One quantity of a step and year. ``esperado`` is the signed expected change; ``semiancho`` the D129 half-width (``None`` = sin rango validado)."""

    esperado: float
    var_muestreo: float
    semiancho: float | None = None
    sin_rango: bool = False
    rango_extrapolado: bool = False


class SimAnio(BaseModel):
    anio: int
    siguen: SimCantidad
    egresados: SimCantidad
    salidas: SimCantidad


class SimPerfil(BaseModel):
    ponderado_medio: float | None = None
    tipo_colegio: dict[str, float] = Field(default_factory=dict)


class SimTramo(BaseModel):
    delta: int
    n: float
    n_traslado: float = 0.0
    vacantes_sin_llenar: float = 0.0
    extrapolado: bool = False
    anios: list[SimAnio] = Field(default_factory=list)
    perfil: SimPerfil | None = None


class SimPrograma(BaseModel):
    cod_programa: str
    nombre: str
    facultad: str
    duracion_nominal_sem: int
    base_matriculados: int
    base_ponderado_medio: float | None = None
    nota: str | None = None
    tramos: list[SimTramo] = Field(default_factory=list)


class SimuladorVacantes(BaseModel):
    disponible: bool
    version: int | None = None
    pool: str | None = None
    tramo: int | None = None
    anio_ingreso_simulado: int | None = None
    aviso_validacion: bool = False
    supuestos: list[str] = Field(default_factory=list)
    programas: list[SimPrograma] = Field(default_factory=list)
    notas: list[str] = Field(default_factory=list)
