# Quantum Escenarios: capa de ingresos por arancel (etapa 1)

**Fecha:** 07-12-2026 · **Plan general:** `docs/quantum/plan-docentes-finanzas.md` · **Datos:** `Redes/docs/17_quantum_datos_docentes_finanzas.md` y `Redes/tools/sql_viabilidad/q03_quantum_finanzas.sql`

## Intención

Que la dirección vea que **si baja la matrícula, bajan los ingresos**, y cuánto, por carrera y por quién paga. También debe poder probar tres decisiones financieras: subir el arancel, cambiar la cobertura de gratuidad y cambiar las becas propias.

## Qué dicen los datos (2024, `banner.reportes_deudas`)

La identidad `arancel = beneficios + saldo` cuadra en el 100 % de las filas. Los beneficios se reparten así:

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
- **Gratuidad:** quienes la tienen cuadran exactamente (el Estado paga el arancel regulado y la UCN absorbe la brecha, ≈ $0,95 M por estudiante).
- **Residuo:** el residuo aparece solo en ≈ 1.350 estudiantes **sin** gratuidad, con ≈ $3,4 M cada uno; probablemente son becas del Mineduc.
- **Conciliación con el SES:** sin el residuo, el ingreso es $45.005 M, frente a $46.500 M del SES (0,97).

## Enfoques considerados

1. **Contable por estudiante (elegido).** Ingreso = estudiantes proyectados por el motor × monto medio por estudiante y por pagador, por carrera, con la composición de 2024. Es transparente, cuadra con la fuente y usa las mismas simulaciones del motor.
2. **Serie de ingresos por unidad (`ingresos_gastos`).** Solo cubre 2023–2025, viene por unidad y no por carrera, y no separa quién paga. Sirve para conciliar, no para simular.
3. **Modelo con respuesta de la demanda al precio.** Requiere una elasticidad que hoy no se puede estimar con datos propios. Queda para la etapa 3, como «supuesto de efecto» explícito.

## Diseño

- **Mart.** `neural_mart.quantum_finanzas` (append-only, con `version_datos`), con una fila por carrera y año de 2017 a 2024. Contiene:
  - el número de estudiantes;
  - el monto medio por estudiante de cada pagador de la tabla anterior;
  - la proporción con gratuidad, CAE y FSCU.

  Las celdas con menos de 5 estudiantes se suprimen y caen al promedio de la facultad (o de la UCN, si la facultad no tiene datos). Los montos se guardan en pesos nominales del año; la simulación usa la composición de 2024 en pesos de 2024. No se deflacta: no hay índice de precios en el warehouse, y la serie histórica se muestra en nominal con esa nota.
- **Motor.** Para cada simulación, año y carrera, el ingreso es el stock proyectado por los montos por estudiante, separado por pagador. Las bandas p5/p50/p95 se calculan sobre la suma de cada simulación, no sumando percentiles. Sube `VERSION_MOTOR`.
- **Palancas (reglas contables, sin efecto en la matrícula):**
  - **Arancel ± %.** Sube el arancel real. En quienes tienen gratuidad, el Estado sigue pagando el regulado, de modo que la diferencia se suma a `gratuidad_ucn` y no genera ingreso. En los demás, los créditos y las becas quedan fijos y el saldo absorbe el cambio.
  - **Cobertura de gratuidad ± puntos porcentuales.** Mueve estudiantes entre la composición con y sin gratuidad de cada carrera.
  - **Becas propias ± %.** Escala las rebajas propias de quienes no tienen gratuidad; el saldo se ajusta en sentido contrario.
- **Interfaz.** Sección «Ingresos» en los resultados de Quantum Escenarios (usa la misma corrida del escenario) con:
  - un área apilada por pagador (base contra escenario) y el ingreso que se deja de percibir aparte;
  - una tabla por facultad y carrera;
  - las tres palancas;
  - el texto «monto facturado, no recaudado».
- **Validación.** El año 2024 reconstruido debe igualar los totales de `reportes_deudas` (tolerancia de $1 por estudiante). Se informa la razón con el SES. Las pruebas cubren las tres palancas en casos simples, por ejemplo: con 100 % de gratuidad, subir el arancel no cambia el ingreso.

## Fuera de alcance

- La respuesta de la matrícula al precio (etapa 3).
- La morosidad: el saldo se trata como facturado.
- El postgrado, el AFD y otros ingresos.
- Los costos docentes (etapa 2).
- 2025–2026, porque `reportes_deudas` no los tiene (P119).

## Supuestos para la DAI

- **P-A.** ¿Quién financia `rebaja_gratuidad`, y a quién corresponde (¿estudiantes fuera de la duración nominal)? Hoy se trata como costo de la UCN.
- **P-B.** ¿Qué beneficio explica el monto de `total_beneficios` que no aparece en ninguna columna (≈ $4.500 M al año, solo en estudiantes sin gratuidad)? Hoy se trata como beca externa, probablemente del Mineduc.

## Decisiones que quedan al constructor

- La forma exacta de las columnas del mart y del JSON por carrera, siguiendo el patrón de `quantum_tasas`.
- El diseño visual, siguiendo los gráficos existentes de Quantum.
