# DAI Neural: actualizar las tareas al Reglamento de Pregrado 2024

**Fecha:** 02-12-2026 · **Estado:** borrador para aprobación · **Enfoque elegido por el usuario:** «Reglas + recalibrar»

## 1. Intención

La UCN cambió las reglas de eliminación académica: el *Reglamento General de Docencia de Pregrado* (Decreto 64/2024, vigencia desde el 4-6-2024 por el Decreto 67/2024) da más oportunidades (hasta una cuarta), una alerta previa y reintegros más amplios. La DAI confirmó al usuario que la caída de las eliminaciones desde 2024-2 se debe a ese cambio. Los modelos de DAI Neural aprendieron con las reglas antiguas (cohortes 2015–2019) y hoy:

- clasifican mal la letra C del Art. 46 (la suponen «avance o permanencia»; es «reprobar cualquier asignatura en cuarta oportunidad»);
- tratan la caída como «registro incompleto» (P75), cuando es un cambio de reglas;
- sobrestiman la eliminación (T5: esperado / observado 4,0 en `k=2` y 24 en `k=4` en las generaciones recientes) y, por arrastre, las salidas de T3 y la no continuidad de T1.

El usuario quiere que **todas las tareas donde la eliminación influye** reflejen el reglamento vigente.

## 2. Hechos medidos (base del diseño)

Fuente: PDF oficial (Secretaría General UCN), Título X, arts. 45–51, leído el 02-12-2026; `neural_stg.ban_estados_academicos`.

| Regla (Art.) | Texto |
|---|---|
| 45 alerta | 2 asignaturas reprobadas en 2.ª oportunidad en el semestre, o primera reprobación en 3.ª → alerta y máximo 15 SCT |
| 46 a | 6 o más reprobaciones en 2.ª oportunidad en la carrera |
| 46 b | 2 o más asignaturas distintas reprobadas en 3.ª oportunidad |
| 46 c | reprobar cualquier asignatura en 4.ª oportunidad |
| 46 d | no inscribir sin interrupción aprobada (1.ª vez: reintegro automático) |
| 47–49 | reintegro dentro de 4 semestres, hasta 4 veces en la carrera |

| Período | Eliminaciones académicas | Reintegros `I` |
|---|---|---|
| ≤ 202410 | 600–900 por semestre (códigos `0x`, `2x`) | 600–700 |
| 202420, 202510 | 12 y 6 (transición: casi solo «no inscribe» y egresados) | 43 y 39 |
| 202520, 202610 | ≈ 81 y ≈ 85 (códigos `5x`; `5D` = 46-c: 24 y 41) | 119 y 117 |

## 3. Objetivos

1. **Reglas:** `5D` → grupo nuevo «4.ª oportunidad»; `5E`/`5F` siguen «varias». Constante de transición 202420–202510. Responder P128 y reformular P75.
2. **T5 (eliminación):** el bloque principal pasa a ser el conteo por reglamento vigente al corte 202610: en umbral / a 1 / a 2 reprobaciones del Art. 46 **incluyendo la letra c** (asignaturas con 3.ª oportunidad reprobada y pendientes), más **en alerta (Art. 45)**. La estimación del modelo `lr_umb` queda como cifra orientativa, con su nivel ajustado a la tasa observada bajo las reglas nuevas.
3. **T3 (egreso / salida) y T1 (continuidad):** ajuste de nivel (desplazamiento del logit) estimado con lo ocurrido bajo las reglas nuevas, **solo si mejora** en el período que no se usó para estimarlo (regla de adopción en §5).
4. **T4 (cambio de carrera) y T6 (postgrado):** medir si su nivel cambió desde 202520; si no cambió, documentar por qué no se tocan.
5. **Histórico y textos:** el aviso «registro incompleto» pasa a explicar el cambio de reglamento y la transición; la lista de causas muestra «4.ª oportunidad».
6. **Documentación:** decisión D130 en `Redes/docs/00_plan.md`, secciones en los benchmarks de T1, T3, T4/T5 y T6, P75/P128 y el expediente de revisión.

## 4. No objetivos y antiobjetivos

- **No** reentrenar modelos: no hay resultados suficientes bajo las reglas nuevas (2 semestres; ninguna trayectoria completa).
- **No** cambiar el orden de riesgo (AP/AUC) ni los archivos de predicciones guardados (156, mismos hashes).
- **No** listas de personas ni cifras individuales; solo agregados.
- **Antiobjetivo:** un ajuste que se vea bien en el período con que se estimó y empeore en el otro. Por eso la regla de adopción de §5 se fija antes de mirar.
- Fuera de alcance: el listado de estudiantes en seguimiento (llegará después; es una intervención y se tratará aparte).

## 5. Enfoques

| Enfoque | Qué hace | Costo | Decisión |
|---|---|---|---|
| A. Reglas + recalibrar | Corrige reglas y textos, T5 por reglamento, ajuste de nivel en T1/T3 (y T4/T6 si corresponde) con datos desde 202520 | Ajuste con 2 semestres: aproximado | **Elegido** |
| B. Solo reglas y textos | Corrige la letra C y los avisos | Proyecciones de T5 y T3 siguen sesgadas | Descartado |
| C. Reentrenar con indicador de régimen | Modelos nuevos con el período reciente | No hay resultados suficientes | Descartado por ahora |

**Regla de ajuste y adopción (fija):**

- Un desplazamiento del logit por tarea y corte (en T3, uno por causa: egreso y salida, como la variante V1 de `evaluation/recalibracion_t3.py`), estimado por máxima verosimilitud con los resultados observados en **202520**.
- Se comprueba en **202610**: se adopta solo si el Brier mejora y el esperado / observado se acerca a 1 en 202610; si no, se deja el modelo sin ajuste y se documenta. Luego, si se adopta, se reestima con 202520 + 202610 para publicar.
- En T5 el nivel se ajusta con la misma regla; si no hay eventos suficientes (menos de 20 en el período de comprobación), se publica solo el conteo por reglamento.
- Los rangos de D129 siguen igual (error de generaciones pasadas). Se agrega una advertencia: el ajuste usa 1–2 semestres del régimen nuevo.

### 5.1 Precisiones (respuestas a la revisión del constructor; decisiones del controlador)

| Tema | Decisión |
|---|---|
| Unidad del conteo de T5 | **Estudiantes** vigentes al corte 202610. Cada uno cae en una categoría (`en_umbral`, `a_1`, `a_2`, `lejos`) según la **menor** distancia entre las letras a, b y c; se publica además qué letra es la más cercana. Letra c: una asignatura con la 3.ª oportunidad reprobada y no aprobada después deja a la persona «a 1»; una con la 2.ª reprobada y pendiente, «a 2» por esa vía. La alerta del Art. 45 (situación del último semestre cerrado, 202610) es una **cifra aparte** que se superpone con las categorías. 201920 y 202010 no cuentan reprobaciones (P58): las cifras son un mínimo, como hoy |
| Regla de adopción | Se adopta el ajuste solo si el Brier en el período de comprobación baja y el IC 95 % del bootstrap pareado por persona (1.000 remuestreos) excluye 0. Esperado / observado se informa, no decide. Mínimo 20 eventos en el período de comprobación por celda (tarea, `k`, causa); si no se alcanza, o si no existe un período de comprobación separado del de estimación, no se adopta y se informa. Misma regla para T1, T3, T4, T5 y T6 («medir» en T4 y T6 = aplicar esta regla) |
| Unidad del ajuste | Un desplazamiento por (tarea, `k`); en T3 por (`k`, causa) sobre el riesgo por semestre (variante V1), aplicado igual a todos los horizontes. Se estima con los semestres observables bajo el régimen nuevo (en la práctica, el primer semestre siguiente). **Supuesto explícito:** el mismo desplazamiento vale para horizontes largos; se declara en la interfaz y en la documentación |
| Dónde se aplica | Fuera de las predicciones guardadas: parámetros en `artefactos/ajuste_reglamento_2024.json`, aplicados en la capa de vista (`vista_proyeccion`, `perspectiva_t3`). V1 conserva incidencias acumuladas coherentes (egreso + salida + siguen = 1) |
| Coherencia T1 / T3 / T5 | Ajustes independientes. Se informa la eliminación implícita de cada uno como comprobación, sin forzarla |
| Etiqueta de T5 | `5D` → grupo nuevo `cuarta` («4.ª oportunidad»), **académico** (dentro de `GRUPOS_ACADEMICOS`). `5E` (A y C) y `5F` (B y C) quedan `varias`, ahora confirmados; se retira la marca «sin confirmar». `5I` (letra d) sigue administrativa. Las eliminaciones históricas no cambian de número. Las variables de los modelos congelados no se tocan |
| Resultado observado | T5: eliminación académica según la tabla de causales corregida. T1 y T3: sus etiquetas actuales basadas en estados (no cambian) |
| Alcance | Redes, backend (si el esquema necesita un campo) y frontend (textos, bloque de T5, aviso del Histórico). Se construye **encima** de los cambios de D129 que siguen sin commit |

## 6. Restricciones

Almacén de solo lectura; credenciales de desarrollo solo en línea por comando; nunca leer 202620; solo agregados; `sexo` solo para equidad; variables en el punto del tiempo; código y comentarios en inglés, documentos y textos de la interfaz en español neutro; TDD; sin commit sin el OK del usuario.

## 7. Lo que queda al constructor

- Qué filas exactas sirven para estimar y comprobar cada ajuste (cortes cuyo horizonte cae en 202520 o 202610) y cómo obtener sus predicciones con los modelos conservados (`modelos_conservados.cargar_o_ajustar`) sin reentrenar.
- Si la transición 202420–202510 entra en algún ajuste (propuesta: no).
- Cómo calcular «asignatura pendiente con 3.ª oportunidad reprobada» con los intentos hasta 202610 (P58: 201920 y 202010 no cuentan reprobaciones).
- Forma exacta del bloque de T5 en `vista_proyeccion` y en la interfaz, reutilizando el bloque «umbral» existente.
