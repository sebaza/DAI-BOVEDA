# DAI Simulador: datos de docentes, aranceles, beneficios e ingresos (etapa 0)

**Fecha:** 07-12-2026 · **Plan:** `docs/quantum/plan-docentes-finanzas.md` · **Consultas:** `tools/sql_viabilidad/q01_quantum_fuentes.sql` y `q02_quantum_fuentes.sql`. Solo lectura y solo agregados; los conteos de personas menores que 5 se omiten. Los resultados quedan en `artefactos/quantum_fuentes/` (fuera de git) y no contienen RUT ni nombres: se revisó con un patrón de RUT con guion (0 coincidencias).

## 1. Resumen por fuente

| Fuente | ¿Sirve? | Años | Nota |
|---|---|---|---|
| `sigda.sigda_carga_academica_*` (jornada y horas por función) | Parcial | 2018–2021 | Distingue jornada completa, media, ¾, ¼, ⅓ y «por horas». **Se detiene en 2021**, y en 2021 la mayoría aparece sin jornada (958 de 1.505) |
| `vcm.sivcm_etl_funcionarios_carga_2_full` (contrato, tipo académico, jornada, JCE) | No para series | foto ≈ 2019 | Todas las cargas repiten la misma foto (2.646 filas, inicios de contrato hasta 07-2019). La facultad viene vacía |
| `banner.oferta_profesor_f` (sección, docente, horas directas) | Sí | 2018–2026 | 3.200–4.800 secciones por semestre. `tipo_profesor` es «TITULAR» / «NO TITULAR»: **rol en la sección**, no contrato |
| `ingresos_gastos."PH_HONOR"` (pagos a profesores por hora) | Sí | 202310–202520 | ~1.460–1.800 profesores por semestre y $2.600–3.100 millones por semestre, con unidad orgánica y NRC |
| `ingresos_gastos.resumen_ingresos_costos_f` (ingresos y costos por unidad) | Sí | 2023–2025 | Aranceles de pregrado y postgrado, AFD, FBD, rentas de docencia e investigación, honorarios, gastos y margen por unidad (189 filas). Fuente: planillas «Análisis de Ingresos y Costos» |
| `ingresos_gastos."11/12_Aranc_Preg_*"` (aranceles por unidad) | Sí | 2023–2024 | Por crédito: $40.048 millones (2023) y $43.318 millones (2024); sin crédito: $430 y $768 millones |
| `ingresos_gastos.benef_econom` | Por aclarar | 2023–2025 | Un monto por carrera, positivo o negativo (p. ej., −$11,3 millones en Ing. en Procesos Químicos 2025). Parece un resultado económico por estudiante; **falta su definición** |
| `banner.reportes_deudas` (arancel, rebajas, beneficios, saldo) | Sí | 2017–2024 | Una fila por estudiante, carrera y año (verificado). 2025 y 2026 no existen (P119) |
| `common.oferta_sies_d` (arancel publicado y vacantes) | Sí | 2010–2024 | Por carrera (UCN, código 91). Incluye diplomados: filtrar por pregrado |
| `banner.ban_encuesta_full` (encuesta docente) | Parcial | 202310–202610 confirmado | «Encuesta General Pregrado» (ENC_GPR): 1.900–2.700 secciones por semestre, escala Siempre–Nunca. La consulta completa (todos los años) excede 5 minutos. Semántica de `cantidad` por aclarar (P31) |
| `bench.sies_finanzas_f`, `bench.afd_f` | Sí (institución) | por medir | Solo nivel institución; sirve para conciliar |

## 2. Profesores de planta y por hora

- **2018–2020 (SIGDA):** cruzando la oferta con SIGDA por RUT sin dígito verificador (la oferta trae el dígito; SIGDA no), se atribuye **≈ 87 %** de las horas directas.
  - **2018, como ejemplo:** jornada completa 45 %, por horas 29 %, media jornada 9 %, otras 3 %, sin cruce 13 %.
  - **Carga docente anual:** las personas de jornada completa promedian 700–860 horas de docencia, y las de «por horas», 380–470.
- **2021:** el cruce cae (la mayoría sin jornada en SIGDA).
- **2023–2025 (propuesta):** el método es tomar como **«por hora»** a quien recibe pago en `PH_HONOR` ese semestre, y como **planta o contrata** al resto de los docentes de la oferta.
  - `PH_HONOR` trae unidad orgánica y NRC, de modo que también da el **costo** del profesor por hora por unidad.
  - El cruce con la foto de VCM (≈ 2019) solo cubre ~45 % de las horas de 2024–2026 y no sirve.
- **Brecha:** 2022 no tiene fuente para distinguir planta de por hora.

## 3. Arancel efectivo e ingresos

`reportes_deudas` permite el arancel efectivo por carrera y año hasta 2024.

**Cifras de toda la UCN:**

| Año | Estudiantes | Arancel medio | Arancel facturado | Cubierto por beneficios | Saldo |
|---|---|---|---|---|---|
| 2017 | 10.723 | $3,22 M | $34.898 M | $21.910 M | $12.988 M |
| 2024 | 11.083 | $5,14 M | $57.199 M | $39.823 M | $17.376 M |

Las rebajas por tipo (gratuidad, posicionamiento, decil, becas internas y externas, CAE, FSCU) vienen por estudiante. Los promedios del cuadro de rebajas se calculan **solo entre quienes tienen cada rebaja**.

### Conciliación 2024

Las cifras del SES están en miles de pesos y se expresan aquí en millones.

| Concepto | Monto | Comparación |
|---|---|---|
| Aranceles de pregrado por unidad (`ingresos_gastos`, por crédito + sin crédito) | $44.086 M | — |
| SES: recursos propios + gratuidad + CAE | $18.893 M + $25.067 M + $2.540 M = $46.500 M | `ingresos_gastos` / SES = **0,95** |
| `reportes_deudas`: arancel facturado | $57.199 M | Mayor, porque incluye rebajas que no se recaudan (becas internas, posicionamiento, decil) |
| `reportes_deudas`: saldo pagado por el estudiante | $17.376 M | Frente a recursos propios del SES ($18.893 M): **0,92** |

Las fuentes son coherentes en orden de magnitud. La diferencia entre lo facturado y lo recaudado es justamente el costo de las becas y rebajas propias, que el simulador debe modelar.

### Reparto por pagador (2024)

La identidad `arancel = beneficios + saldo` cuadra en el 100 % de las filas de `reportes_deudas`. Los beneficios se reparten así (fuente: `Redes/tools/sql_viabilidad/q03_quantum_finanzas.sql`):

| Quién financia | Columnas | Monto 2024 | Tipo |
|---|---|---|---|
| Estado, gratuidad | `gratuidad` | $23.271 M | Ingreso |
| UCN, brecha entre arancel real y regulado | `gratuidad_ucn` | $5.114 M | Ingreso que se deja de percibir |
| UCN, rebaja asociada a gratuidad | `rebaja_gratuidad` | $1.643 M | Ingreso que se deja de percibir (supuesto, P-A) |
| UCN, becas y rebajas propias | `rebaja_becas_internas`, `rebaja_posicionamiento`, `rebaja_decil` | $906 M | Ingreso que se deja de percibir |
| Créditos | `rebaja_cae`, `rebaja_fscu` | $4.353 M | Ingreso |
| Becas externas | `rebaja_becas_externas` | $5 M | Ingreso |
| Sin desglose | residuo de `total_beneficios` | $4.532 M | Ingreso (supuesto, P-B) |
| Estudiante y familia | `saldo_por_pagar` | $17.376 M | Ingreso facturado, no necesariamente recaudado |

- **Total:** $57.199 M facturados = $49.537 M de ingreso + $7.663 M que la UCN deja de percibir.
- **Gratuidad:** quienes la tienen cuadran exactamente: el Estado paga el arancel regulado y la UCN absorbe la brecha (≈ $0,95 M por estudiante).
- **Residuo:** aparece solo en ≈ 1.350 estudiantes sin gratuidad, con ≈ $3,4 M cada uno; probablemente son becas del Mineduc.
- **Conciliación con el SES:** sin el residuo, el ingreso es $45.005 M, frente a $46.500 M del SES (0,97).

## 4. Encuesta docente

- **Desde 2023 solo aparece la Encuesta General Pregrado.** El tipo ENC_TRA5 no tiene preguntas desde 202310.
- **Una de sus escalas se refiere a la modalidad no presencial (2020–2021).** Hay que identificar las preguntas estables de evaluación docente antes de armar un índice.
- **Faltan dos consultas, que conviene correr por periodo para no exceder el tiempo:**
  - el catálogo de preguntas de ENC_GPR;
  - la cobertura anterior a 2023.

## 5. Preguntas para la DAI

1. ¿Qué es `benef_econom` (definición del monto por carrera y si es por estudiante)?
2. ¿Hay una fuente de jornada o contrato del personal académico para 2022 en adelante (SIGDA se detiene en 2021 y VCM es una foto de 2019)?
3. ¿`reportes_deudas` puede generarse para 2025 y 2026, y en qué fecha de corte (P119)?
4. ¿Cuál es el arancel regulado por carrera (el que paga la gratuidad), y dónde está?
5. Semántica de `ban_encuesta.cantidad` y de las preguntas de ENC_GPR (P31).
6. ¿Se cargará la planilla «Análisis de Ingresos y Costos» de 2026 y de años anteriores a 2023?
7. **P-A.** ¿Quién financia `rebaja_gratuidad`, y a quién corresponde (¿estudiantes fuera de la duración nominal)? Hoy se trata como un monto que la UCN deja de percibir.
8. **P-B.** ¿Qué beneficio explica el monto de `total_beneficios` que no aparece en ninguna columna (≈ $4.500 M al año, solo en estudiantes sin gratuidad)? Hoy se trata como beca externa, probablemente del Mineduc.

## 6. Recomendación

- **Etapa 1 (ingresos): puede empezar.** Hay arancel efectivo por carrera de 2017 a 2024, ingresos por unidad de 2023 a 2025 y conciliación razonable con el SES.
- **Etapa 2 (docentes): puede empezar con dos tramos de datos.** 2018–2020 viene de SIGDA y 2023–2025 de `PH_HONOR` y la oferta. 2021–2022 queda como hueco declarado.
- **Etapas 3 (efectos) y 4 (satisfacción): esperan.** Dependen de las preguntas 2 y 5.
