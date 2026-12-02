# DAI Quantum, fase 1 «Quantum Core»: método, supuestos y validación

**Versión:** 0.1 · 02-12-2026 · Decisión D132 (`00_plan.md`). Diseño: `docs/superpowers/specs/2026-12-02-quantum-core-design.md`. Diagnóstico de la fase 0: `docs/quantum/fase0-diagnostico.md`. Cifras de validación medidas sobre la versión de datos de desarrollo `q202612022159`.

## 1. Qué responde

Si una carrera, una facultad, una sede o la UCN cambia la matrícula nueva, las vacantes, la retención de primer año, la salida en años posteriores o el egreso oportuno, ¿cuántos estudiantes habría cada año (hasta 15 años), cuántos egresarían y titularían por año y por cohorte, y cuánto cambia frente al escenario base? Cada resultado lleva un rango y los supuestos a la vista. Solo agregados: ninguna cifra por estudiante.

DAI Quantum es una evolución del módulo DAI Simulador (ruta `/simulador`): la pestaña «Escenarios» va primera y «Vacantes» (D131) segunda. No está en el modo Pages.

## 2. Arquitectura

| Capa | Pieza | Qué hace |
|---|---|---|
| Redes | `evaluation/quantum_tasas.py` | funciones puras: exposición, tasas por programa y semestre desde el ingreso, stock, series, traslados, titulación y entradas del backtest |
| Redes | `evaluation/quantum_documento.py` | arma el documento agregado `artefactos/quantum_tasas.json` desde las tablas `neural_*` (solo lectura) |
| Redes | `pipelines/marts/quantum_tasas.py`, `sql/core/042_quantum_tasas.sql` | escribe una versión nueva en `neural_mart.quantum_tasas`; nunca borra ni actualiza |
| Backend | `services/simulador/quantum/datos.py` | lee el mart y arma objetos inmutables (único lugar con SQL del mart) |
| Backend | `motor.py` | proyección y Monte Carlo con `numpy`, sin E/S |
| Backend | `palancas.py` | validación, precedencia y resolución de factores |
| Backend | `validacion.py` | backtest con el mismo motor sobre las entradas del mart; ensanchado de rangos |
| Backend | `escenarios.py`, `servicio.py` | repositorio de escenarios (esquema `boveda`), ejecución, duplicado, exportación |
| Backend | `routers/simulador.py` | rutas `/simulador/quantum/*` con `require_module("simulador")` |
| Frontend | `SimuladorQuantum*.tsx`, `lib/quantum*.ts` | pestaña «Escenarios» |

Hay un solo motor: el backtest corre con el mismo código que se sirve, así que no hay dos implementaciones que puedan divergir. El motor no usa modelos de ML: las tasas son empíricas. La dependencia nueva del backend es `numpy`.

## 3. Definiciones

- **Población:** el pregrado de DAI Neural, es decir, las filas de `neural_mart.snapshot_t3` con `k = 0` (la misma de `vista_historica`). Postgrado, planes especiales y continuidad de estudios quedan fuera.
- **Desenlaces:** cinco, mutuamente excluyentes: `egreso`, `cambio_programa`, `eliminacion`, `dejo_ucn` y `sigue`. Las clases de salida son exactamente las de `vista_historica.clasificar` (más la eliminación académica). Un traslado cuenta como cambio de programa solo donde `programa_traslados.cuenta_abandono`. La interrupción no es salida.
- **Semestre desde el ingreso `j`:** semestres regulares desde la admisión; `j = 1` es el semestre de admisión.
- **Matrícula activa anual:** el stock al primer semestre del año (`AAAA10`), después de que entra la cohorte nueva. Los flujos del año suman sus dos semestres. Es la definición de DAI Neural, **no** la cifra oficial (SIES), que se cuenta de otra forma.
- **Cohortes nuevas:** entran solo en `AAAA10`, en `j = 1`.
- **Titulación:** Redes mide por programa la proporción de egresos con fila enlazada en `neural_core.titulacion` y la distribución del rezago egreso → título. El motor convierte egresos en titulados por año y por cohorte sin restarlos del stock. Con una proporción enlazada menor a 0,80 la página muestra solo egresos y el aviso «titulación no medible con los datos actuales». En la UCN la proporción enlazada es 0,9254 (7.337 egresos).

## 4. Ventanas, contracción y stock

- **Corte:** `CORTE = "202610"`, el último periodo regular cerrado. Nunca se lee 202620.
- **Ventana de tasas:** los últimos 10 periodos regulares cerrados (202120–202610, 5 años), para representar las condiciones actuales y no las de 2015.
- **Reparto de la salida:** la salida total usa toda la ventana. El reparto entre `eliminacion` y `dejo_ucn` usa solo periodos hasta `CAUSA_HASTA = "202410"`, porque el estado `E` está incompleto desde 202420, y se aplica como proporción a la salida total.
- **Estimación y contracción:** las tasas de cada programa y `j` son probabilidades condicionales sobre quienes siguen en riesgo al inicio del semestre. Se estiman con una Dirichlet sobre los cinco desenlaces (la generalización de la Beta a riesgos competitivos): `alfa = conteos + m · p_facultad(j)` con `m = 30` pseudo-personas hacia la tasa de su facultad en el mismo `j`. Los parámetros se guardan, y de ellos sale la incertidumbre.
- **Semestres con tasas propias:** un `j` tiene tasas propias con al menos 30 personas en riesgo (`MIN_RIESGO = 30`). `J` es el último semestre que lo cumple; después la tasa de cola es constante. Un programa con menos de 30 personas en riesgo en `j = 1` usa las tasas de su facultad (`fuente = "facultad"`; 12 de 61 programas en la versión de desarrollo).
- **Stock inicial:** episodios vigentes en `202610` (sin egreso ni salida al corte, con los que están en interrupción) por programa y `j`. La proporción en interrupción se informa como característica. El stock por (programa, `j`) vive en el mart y no sale del backend.
- **Ingresos base:** los ingresos regulares de 2026 por programa, constantes. Los traslados entrantes se excluyen porque los genera el motor.

## 5. Motor

Paso semestral desde 202620 hasta el horizonte (1, 3, 5, 10 o 15 años; se muestra por año):

1. entra la cohorte nueva en `j = 1` (solo en semestres `10`);
2. cada `S[p, j]` se reparte entre los cinco desenlaces con las probabilidades del semestre;
3. los que siguen pasan a `j + 1` (el último `j` conserva a sus sobrevivientes);
4. los cambios de programa se reparten entre las carreras de destino con la matriz histórica de traslados (ventana de 5 años) y entran en `j = 1` del destino desde el semestre siguiente; lo que va fuera del alcance sale del sistema;
5. se acumulan egresos, titulados, salidas por causa y matrícula activa.

**Conservación**, verificada en las pruebas: por carrera, activos(t+1) = activos(t) + ingresos + traslados entrantes − egresos − salidas por causa − traslados salientes. En la UCN los traslados internos suman cero. Nada es negativo, y las tasas están en [0, 1] con suma ≤ 1 en cada `j`.

El valor central es determinista (valor esperado con las medias de la Dirichlet). El rango sale de **Monte Carlo** con semilla: en cada realización se sortea cada fila de tasas desde su Dirichlet (incertidumbre del parámetro) y luego los eventos como multinomiales sobre el stock (variación del proceso). Se informan los percentiles 5, 50 y 95. Por defecto son 500 realizaciones; el máximo es 1.000 con alcance UCN y 2.000 en otro caso. Base y escenario comparten los mismos sorteos (números aleatorios comunes), de modo que las diferencias son pareadas. El resultado depende solo de las entradas y de la semilla, nunca del número de hilos.

## 6. Palancas

Cada palanca se aplica **igual a cada carrera del grupo** (la misma variación en %, en pp o en pasos de vacantes; no se reparte un total). Puede aplicarse de inmediato, desde un año o gradualmente entre dos años.

| Palanca | Unidad | Rango | Cómo actúa | Tipo |
|---|---|---|---|---|
| Matrícula nueva | absoluto o % | −50 % a +50 %, y ≥ 0 | cambia el tamaño de la cohorte que entra | controlable |
| Vacantes | personas, pasos de 5 | solo los tramos que existen en D131 | matrícula esperada del tramo = vacantes − vacantes sin llenar; la curva se supone estable después de 2027 | controlable |
| Retención de primer año | pp | −20 a +20 | escala `eliminacion` + `dejo_ucn` en `j = 1, 2` con un factor que se resuelve por carrera (bisección) para lograr el Δ pp sobre su retención base | supuesto de efecto |
| Salida en años posteriores | % | −50 % a +50 % | multiplica `eliminacion` + `dejo_ucn` en `j ≥ 3` | supuesto de efecto |
| Egreso oportuno | pp | −20 a +20 | escala solo `egreso` en `j ≥ duración nominal − 1` para lograr el Δ pp al plazo nominal + 2 semestres | supuesto de efecto |

- El cambio de programa no se escala: no es una pérdida para la UCN. Lo que deja de salir (o de egresar) pasa a «sigue».
- Si un escalamiento haría que la suma de una fila supere 1, se recorta y la palanca se informa `saturada`.
- **Palancas de tasa apiladas:** cuando varias palancas de tasa actúan sobre las mismas filas, los factores se **multiplican**; no se suman en pp.
- «Vacantes» y «matrícula nueva» sobre la misma carrera y el mismo año se rechazan con HTTP 422.
- Los resultados (matrícula, egresos) son endógenos y nunca se fijan. Las palancas de efecto llevan el aviso «el simulador no sabe qué acción logra este cambio»: no son causales.

## 7. Escenarios guardados

Se crean, editan, duplican, archivan (no hay DELETE), comparan y exportan a CSV y JSON. Cada uno guarda palancas, alcance, horizonte, semilla, realizaciones, `version_datos` del mart y `version_motor`. Ejecutar dos veces el mismo escenario da el mismo resultado, porque el mart conserva las versiones anteriores y el resultado se recalcula (una caché en memoria indexa por la huella). El escenario base viene incluido: ingresos de 2026 constantes y tasas actuales constantes.

Todo usuario con acceso al módulo ve y ejecuta los escenarios no archivados y puede duplicarlos; solo el autor o un administrador edita y archiva. Cada ejecución se audita en `boveda.simulador_ejecucion`; si no se puede registrar, la ejecución falla (falla cerrado). La persistencia exige la migración `backend/sql/010_simulador_escenarios.sql` (tablas `simulador_escenario` y `simulador_ejecucion`; `boveda_app` recibe SELECT, INSERT y UPDATE sobre la primera e INSERT sobre la segunda, sin DELETE).

## 8. Validación temporal (backtest)

**Método.** Para cada origen (202010, 202110 y 202210), Redes reconstruye con la información disponible en ese momento las tasas (ventana de 5 años previa al origen), el stock inicial, la matriz de traslados y el rezago de titulación. Los ingresos reales de los años siguientes se dan al motor como conocidos, para aislar el motor. El motor proyecta hasta 2026 y se compara con lo observado en matrícula activa, egresos y salidas. Referencias: **persistencia** (stock constante; en flujos, el flujo del año previo al origen) y **tendencia lineal** de los últimos 3 años. Los flujos se comparan solo en años completos (año del origen + 1 a 2025). Se miden WAPE, MAE, sesgo y cobertura del rango 5–95 %.

**Censura en el origen (corrección de la Tarea 6b).** La primera versión censuraba toda salida definitiva en `fin ≤ O − 2`. Eso descartaba dos periodos de salidas explícitas que sí se conocían en el origen. Esas personas seguían en el stock del backtest: en 202210 el stock inicial era 11.254 contra 10.143 reales (+1.111), y los riesgos de salida quedaban sesgados a la baja (−20,7 % de salidas distintas del egreso). Con eso el backtest sobreproyectaba la matrícula: el WAPE de 202210 era 0,150. La regla vigente es: una **salida explícita** se conoce si `fin ≤ O`; una **salida por ausencia**, si `fin ≤ O − 1`; el egreso, si `fin ≤ O`; un traslado, si su primer periodo de destino no es posterior al origen. Con la corrección el WAPE de matrícula de 202210 baja de 0,150 a 0,041 y el stock inicial de 202210 es 10.182. La producción no cambia: el stock al corte (12.143) y las tasas de los programas son idénticos (61 de 61 programas, misma huella).

**Resultados por origen** (UCN, 300 realizaciones, semilla 20261202):

| Origen | Serie | WAPE motor | WAPE persistencia | WAPE tendencia |
|---|---|---|---|---|
| 202010 | matrícula activa | 0,130 | 0,080 | 0,297 |
| 202010 | egresos | 0,529 | 0,941 | 0,844 |
| 202010 | salidas | 0,205 | 0,190 | 0,773 |
| 202110 | matrícula activa | 0,068 | 0,045 | 0,164 |
| 202110 | egresos | 0,304 | 0,707 | 0,260 |
| 202110 | salidas | 0,193 | 0,328 | 0,935 |
| 202210 | matrícula activa | 0,041 | 0,070 | 0,015 |
| 202210 | egresos | 0,280 | 0,384 | 0,444 |
| 202210 | salidas | 0,219 | 0,119 | 0,564 |

Sesgo de la matrícula activa del motor (proyectado − observado): +1.361 en 202010, +719 en 202110 y +454 en 202210. Sesgo de los egresos: −696, −433 y −421. En 202210 la matrícula observada fue 10.403, 10.571, 11.174 y 11.668 (2023–2026) y la esperada, 10.773, 11.213, 11.612 y 12.016.

**Lectura honesta.**

- **Puerta.** En el origen 202210, la UCN y a 2 o más años, el motor le gana a la persistencia: matrícula activa 0,0433 contra 0,0858 y egresos 0,2756 contra 0,3903. Resultado: `gana_a_persistencia = true` y `aviso_validacion = false`. La puerta solo se evalúa en 202210 porque la población de los orígenes anteriores está truncada por la izquierda y sesga las referencias. No bloquea: si falla, la página muestra un aviso destacado.
- **La tendencia lineal le gana al motor en 202210** (0,015 contra 0,041). En 202110 y 202010 le gana la persistencia (0,045 contra 0,068 y 0,080 contra 0,130), con la población truncada antes de 2022. El motor sobreproyecta la matrícula en los tres orígenes (+3 % a +12 %).
- **Cobertura.** El rango 5–95 % del Monte Carlo cubre 0 en todos los plazos (1 a 6 años): las bandas son demasiado angostas (≈ ±0,6 %) frente a un sesgo residual de ≈ 3 %. Por eso el rango se **ensancha**: donde la cobertura del backtest en el plazo es menor a 0,80, se suma linealmente `1,96 × escala(plazo) × esperado` a ambos lados (extremo inferior en 0), con la escala de error de nivel medida en el backtest, como en D129. La cobertura ensanchada es 1,0 en todos los plazos, pero es **dentro de la muestra**: la escala se calibra con los mismos tres orígenes, así que 1,0 es por construcción. Con tres orígenes la cobertura es además gruesa (pasos de 1/3). La página dice cuál de los dos rangos muestra.

## 9. Conciliación con el dato oficial (SIES)

La matrícula activa de Quantum no es la oficial. En la UCN, frente a `mv_matricula_carrera`:

| Año | Matrícula activa Quantum | Oficial | Diferencia |
|---|---|---|---|
| 2016 | 4.297 | 10.407 | −58,7 % |
| 2017 | 6.025 | 10.643 | −43,4 % |
| 2018 | 7.403 | 10.837 | −31,7 % |
| 2019 | 8.666 | 11.124 | −22,1 % |
| 2020 | 9.570 | 10.634 | −10,0 % |
| 2021 | 10.058 | 10.903 | −7,8 % |
| 2022 | 10.143 | 10.748 | −5,6 % |
| 2023 | 10.442 | 10.818 | −3,5 % |
| 2024 | 10.714 | 11.138 | −3,8 % |
| 2025 | 11.505 | 11.645 | −1,2 % |
| 2026 | 12.143 | 12.139 | 0,0 % |

La diferencia grande antes de 2022 se debe a la **truncación por la izquierda**: la población de `snapshot_t3` no incluye las cohortes anteriores a 2015, así que la matrícula previa a 2021 está subestimada. Por eso el backend sirve la historia desde 2022 y el documento trae la serie oficial como referencia. Cifras de la versión de desarrollo `q202612021944` (las de 2016–2026 no cambiaron en las versiones siguientes).

## 10. Lo que no considera y límites conocidos

- **No modela admisión ni demanda** (postulaciones, puntajes, elasticidades), capacidad (secciones, docentes, salas), finanzas ni el efecto de una carrera sobre otra. Las vacantes solo usan lo que mide D131.
- **No modela el reingreso.** Una salida es definitiva, como en T3. Cerca del 27 % de las salidas explícitas recientes se reincorporan, y el motor no tiene flujo de reingreso. En producción esos reingresos quedan fuera del stock, así que la proyección probablemente **subestima en torno a 2 %** (≈ 250–300 personas). El backtest no lo ve, porque conserva en el stock a quienes aún no se sabía que saldrían.
- **Egresos subproyectados** en el backtest (sesgo −696, −433 y −421; WAPE 0,28–0,53). Las tasas de egreso de la ventana vienen de las cohortes 2015–2017 que egresaron en 2020–2022, años de pandemia; en 202310 los egresos de los semestres `j ≥ 10` quedan unos 30 % bajo lo observado.
- **Salidas peores que la persistencia en 202210** (0,219 contra 0,119). La caída observada en 2024–2025 coincide con estados `E` que faltan aguas arriba (las eliminaciones son ≈ 0 en 202420 y 202510): es un problema de datos que hay que corregir en origen, no en el motor.
- **Bandas demasiado angostas antes del ensanchado** (cobertura 0 sin ensanchar; 1,0 dentro de la muestra al ensanchar).
- **Truncación por la izquierda:** la historia sirve desde 2022 (brecha con SIES de −58,7 % en 2016 a 0,0 % en 2026).
- **Rezago de una casilla en los entrantes del segundo semestre:** quien entra en `AAAA20` aparece un semestre después en el flujo de entrantes.
- **Salidas del backtest sin neteo de traslados internos:** se suman por programa, igual que lo observado, así que no descuentan los traslados que entran a otra carrera de la UCN.
- **Egresos previos al corte no convertidos en titulados:** los egresos anteriores al corte no se traducen a titulaciones en el motor.
- **Palancas de tasa apiladas** multiplican factores; no suman pp (ver sección 6).
- **Umbral de titulación medible 0,80:** bajo él solo se muestran egresos.
- **Matrícula de DAI Neural, no la oficial.** Quantum no produce la cifra SIES.
- Se supone que las tasas de los últimos 5 años se mantienen, que los traslados se reparten como en la ventana, que el rezago egreso → título es el observado y que los postulantes de los años siguientes se parecerán a los de 2026.

## 11. Seguridad y divulgación

Solo agregados: ninguna fila por persona sale del backend y el mart no guarda claves de persona. Los agregados por carrera se muestran sin supresión, con el mismo criterio de D122 y al mismo público autorizado del módulo; Quantum no publica nada más fino que Neural. El stock por (carrera, `j`) no se expone, solo por (carrera, cohorte). Las respuestas son listas permitidas. Sin acceso al módulo, 403; sin base de datos, la petición se niega.

## 12. Operación y pendientes

Cómo construir y cargar el documento y cómo aplicar la migración 010 está en el `README.md` (sección «DAI Simulador»). Variables del backend: `QUANTUM_HILOS` (hilos del Monte Carlo; por defecto `min(8, núcleos)`) y `QUANTUM_SKIP_PERF=1` (omite la prueba de rendimiento en las pruebas).

Pendiente: la verificación en navegador de la pestaña «Escenarios». La migración 010 no está aplicada en el esquema `boveda` local de desarrollo y aplicarla es decisión del dueño.
