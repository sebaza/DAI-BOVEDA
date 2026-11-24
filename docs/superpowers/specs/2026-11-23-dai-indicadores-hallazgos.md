# Hallazgos — indicadores oficiales SIES en `dai_indicadores`

Fecha: 2026-11-23. Fuente: consultas de solo lectura en `Redes/sql/discovery/dai_indicadores_2026-11-23.sql` (bloques R01–R12) contra el warehouse, más la base local para los códigos de Neural. Solo agregados.

## Vistas

| indicador | vista | columnas clave | unidad |
|---|---|---|---|
| `retencion_1er_anio` | `dai_indicadores.mv_retencion_carrera` | `cohorte, cod_inst, cod_carrera, region_sede, nivel_global, cohorte_n, retenidos_1` | persona por cohorte, institución y programa |
| `matricula_pregrado` | `dai_indicadores.mv_matricula_carrera` | `cat_periodo, cod_inst, cod_carrera, region_sede, nivel_global, matriculados` | persona-programa al 30 de abril |
| `matricula_1er_anio` | `dai_indicadores.mv_matricula_carrera` | `matricula_primer_anio` | persona-programa al 30 de abril |
| `titulacion_oportuna` | `dai_indicadores.mv_titulacion_oportuna_carrera` | `cohorte, cod_carrera, region_sede, nivel_global, dur_anios, cohorte_n, titulados_oportunos` | persona de la cohorte |

Filtro común: `cod_inst = '91' AND nivel_global = 'Pregrado'`.

`mv_retencion_inst` **no** sirve para pregrado: no tiene `nivel_global` y mezcla niveles (2025: 2.778, no 2.483).

## Definiciones

- **Retención de 1.er año:** la cohorte es el año de ingreso a la carrera de origen. Retenido es quien sigue matriculado en la UCN con la misma cohorte de origen, en cualquier carrera, o ya se tituló. Regla DAI: en pregrado se excluyen los programas de menos de 3 años.
- **Matrícula:** censo SIES al 30 de abril (`cat_periodo` = año). Pregrado UCN 2025: 11.645 matriculados, de ellos 2.654 de 1.er año.
- **Titulación oportuna** (texto de la vista): oportuno es quien tiene `anio_tit <= cohorte + dur_anios`, donde `dur_anios` es la duración formal en años. Cuenta el **año de titulación**, no el egreso. Como el año de ingreso cuenta como primer año, el plazo efectivo es la duración formal más un año calendario: 2 semestres sobre la duración en semestres.
- **La cohorte de retención no es la matrícula de 1.er año.** En 2025 son 2.483 frente a 2.654, porque la retención excluye los programas de menos de 3 años y cuenta solo el ingreso a la carrera de origen.

## Granularidad

| indicador | ucn | facultad | programa | años o cohortes disponibles |
|---|---|---|---|---|
| `retencion_1er_anio` | sí (suma de carreras) | sí (suma de carreras mapeadas) | sí, por `cod_carrera` + `region_sede` | cohortes 2007–2025 (2014–2025 verificadas) |
| `matricula_pregrado` | sí | sí | sí | 2007–2026 |
| `titulacion_oportuna` | sí | sí | sí | cohortes 2007–2026 |

`region_sede` toma solo dos valores en pregrado UCN: Antofagasta y Coquimbo (es la región, no la sede: San Pedro de Atacama cae en Antofagasta).

## Mapeo de programas

- Tabla puente: `common.programa_catalogos_d` del warehouse (`cod_banner`, `codigo_sies`; 353 filas). La copia local está vacía.
- `codigo_sies` tiene la forma `I91S{sede}C{carrera}J{jornada}V{versión}`. La clave contra las vistas SIES es `(C, región)`, con `S1` y `S3` → Antofagasta y `S2` → Coquimbo.
- Jornada y versión se funden en las vistas SIES: por ejemplo, Contador Auditor diurno y vespertino comparten un grupo.
- **Cobertura:** de los 98 programas de pregrado de Neural (`neural_core.programa`, `id_nivel = 1`), **78** se mapean. Ninguno se mapea a dos grupos SIES. Hay **8** grupos SIES compartidos por más de un programa de Neural, y **1** de ellos cruza facultades.
- Regla: un programa tiene cifra oficial propia solo si su grupo SIES no es compartido. Un grupo compartido dentro de una facultad cuenta para la facultad. Un grupo que cruza facultades cuenta solo para «Toda la UCN». Los programas sin mapeo no tienen cifra oficial propia.

## Comprobación

Suma de `mv_retencion_carrera`, pregrado UCN, `retenidos_1 / cohorte_n`:

| cohorte | cohorte_n | retenidos_1 | % | publicado |
|---|---|---|---|---|
| 2022 | 2.030 | 1.717 | 84,58 | 84,58 |
| 2023 | 2.393 | 2.050 | 85,67 | 85,67 |
| 2024 | 2.472 | 2.124 | 85,92 | 85,92 |
| 2025 | 2.483 | 2.096 | 84,41 | 84,41 |

Reproduce exactamente las cifras publicadas.

## Decisiones para las tareas 2–5

- `NIVEL = {"retencion_1er_anio": "programa", "matricula_pregrado": "programa", "titulacion_oportuna": "programa"}`, con la regla de grupos compartidos de arriba. «Toda la UCN» es la suma de **todas** las carreras de pregrado UCN (también las no mapeadas), que es lo que reproduce la cifra publicada.
- `PLAZO_TITULACION_SEM = 2`: oportuno es titulado dentro de la duración formal más 2 semestres. SIES mide año de titulación y Neural mide semestre de titulación; la línea de cuadre lo dice.
- `DENOMINADOR_ELIMINADOS = "banner"`: SIES tiene matrícula por programa, pero 20 de los 98 programas no se mapean, y SIES cuenta persona-programa mientras los eliminados se cuentan por persona. Se usa Banner (personas, mismos filtros que el numerador) en todos los niveles, y SIES aparece como cuadre en «Toda la UCN».
- `matricula_1er_anio` no se usa para el cuadre de la sección 1: la cohorte oficial que corresponde a «ingresos de la cohorte» es `cohorte_n` de la retención, que ya va como denominador del cuadre de retención.
