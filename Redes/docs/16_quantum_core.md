# DAI Quantum, fase 1 «Quantum Core»: método, supuestos y validación

**Versión:** 0.6 · 10-12-2026 (D135: radiografía del motor; motor 1.4.0) · 0.5 · 07-12-2026 (D134: capa de ingresos por arancel; motor 1.3.0) · 0.4 · 03-12-2026 (tasas de egreso con pesos recientes y sin el último periodo de la ventana; motor 1.2.0, versión de datos q202612031430) · 0.3 · 03-12-2026 (el último año proyectado suma sus dos semestres; motor 1.2.0) · 0.2 · 03-12-2026 (correcciones de la revisión final) · 0.1 · 02-12-2026 · Decisión D132 (`00_plan.md`). Diseño: `docs/superpowers/specs/2026-12-02-quantum-core-design.md`. Diagnóstico de la fase 0: `docs/quantum/fase0-diagnostico.md`. Cifras de validación medidas sobre la versión de datos de desarrollo `q202612022159`.

## 1. Qué responde

Si una carrera, una facultad, una sede o la UCN cambia la matrícula nueva, las vacantes, la retención de primer año, la salida en años posteriores o el egreso oportuno, ¿cuántos estudiantes habría cada año (hasta 15 años), cuántos egresarían y titularían por año y por cohorte, y cuánto cambia frente al escenario base? Cada resultado lleva un rango y los supuestos a la vista. Solo agregados: ninguna cifra por estudiante. En la fase 1 la página compara **un** escenario (el que se edita o uno guardado) con el escenario base; comparar varios escenarios guardados a la vez queda para la fase 2.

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
- **Matrícula activa anual:** el stock al primer semestre del año (`AAAA10`), después de que entra la cohorte nueva. Los flujos del año suman sus dos semestres. Con un horizonte de `H` años el motor da `2H + 1` pasos semestrales desde 202620 (hasta el `AAAA20` del último año), así que cada año proyectado tiene sus dos semestres y solo el año de corte es de medio año (solo 202620). La respuesta informa los semestres de cada año en `periodos_por_anio`, el CSV en la columna `periodos` y la página rotula el año de corte («2026 (solo 2.º semestre)»). Es la definición de DAI Neural, **no** la cifra oficial (SIES), que se cuenta de otra forma.
- **Cohortes nuevas:** entran solo en `AAAA10`, en `j = 1`.
- **Titulación:** Redes mide por programa la proporción de egresos con fila enlazada en `neural_core.titulacion` y la distribución del rezago egreso → título. El motor convierte egresos en titulados por año y por cohorte sin restarlos del stock. Los egresos anteriores al corte no se convierten, así que la titulación de los primeros años proyectados queda subestimada (supuesto servido con cada resultado). Con una proporción enlazada menor a 0,80 la página muestra solo egresos y el aviso «titulación no medible con los datos actuales». En la UCN la proporción enlazada es 0,9254 (7.337 egresos).

## 4. Ventanas, contracción y stock

- **Corte:** `CORTE = "202610"`, el último periodo regular cerrado. Nunca se lee 202620.
- **Ventana de tasas:** los últimos 10 periodos regulares cerrados (202120–202610, 5 años), para representar las condiciones actuales y no las de 2015.
- **Reparto de la salida:** la salida total usa toda la ventana. El reparto entre `eliminacion` y `dejo_ucn` usa solo periodos hasta `CAUSA_HASTA = "202410"`, porque el estado `E` está incompleto desde 202420, y se aplica como proporción a la salida total.
- **Tasa de egreso (D133):** solo para el egreso, (1) se deja fuera el último periodo de la ventana cuando esta termina en el corte real de los datos (`periodo_incompleto`: 202610 en producción), porque su registro de egresos está incompleto (194 egresos registrados en 202610 contra 541–1.010 en los periodos anteriores), tanto en el numerador como en el denominador; en el backtest el periodo del origen se conserva, porque ahí está completo (`censurar_en` trabaja con los datos finales); (2) cada fila de exposición pesa `0,5 ** (edad / 4)`, con `edad` los semestres regulares entre su periodo y el último periodo usado (`VIDA_MEDIA_EGRESO_SEM = 4`, vida media de 2 años). La proporción de egreso es `p_e = Σw·[egreso] / Σw`. El vector de conteos que consumen la Dirichlet y la contracción es: total = tamaño efectivo de Kish `n_ef = (Σw)² / Σw²`; egreso = `n_ef · p_e`; cada otro desenlace = `n_ef · (1 − p_e)` por su proporción sin ponderar entre los desenlaces que no son egreso (con el reparto `eliminacion` / `dejo_ucn` de siempre). El objetivo de la contracción hacia la facultad se arma igual. La regla de 30 personas en riesgo, `J`, la cola constante, la decisión de usar la facultad y `n_riesgo` siguen sobre los conteos sin ponderar. Los demás desenlaces y el motor no cambian.
- **Estimación y contracción:** las tasas de cada programa y `j` son probabilidades condicionales sobre quienes siguen en riesgo al inicio del semestre. Se estiman con una Dirichlet sobre los cinco desenlaces (la generalización de la Beta a riesgos competitivos): `alfa = conteos + m · p_facultad(j)` con `m = 30` pseudo-personas hacia la tasa de su facultad en el mismo `j`. Los parámetros se guardan, y de ellos sale la incertidumbre.
- **Semestres con tasas propias:** un `j` tiene tasas propias con al menos 30 personas en riesgo (`MIN_RIESGO = 30`). `J` es el último semestre que lo cumple; después la tasa de cola es constante. Un programa con menos de 30 personas en riesgo en `j = 1` usa las tasas de su facultad (`fuente = "facultad"`; 12 de 61 programas en la versión de desarrollo).
- **Stock inicial:** episodios vigentes en `202610` (sin egreso ni salida al corte, con los que están en interrupción) por programa y `j`. La proporción en interrupción se informa como característica. El stock por (programa, `j`) vive en el mart y no sale del backend.
- **Ingresos base:** los ingresos regulares de 2026 por programa, constantes. Los traslados entrantes se excluyen porque los genera el motor.

## 5. Motor

Paso semestral desde 202620 hasta el `AAAA20` del último año del horizonte (1, 3, 5, 10 o 15 años, `2H + 1` semestres; se muestra por año):

1. entra la cohorte nueva en `j = 1` (solo en semestres `10`);
2. cada `S[p, j]` se reparte entre los cinco desenlaces con las probabilidades del semestre;
3. los que siguen pasan a `j + 1` (el último `j` conserva a sus sobrevivientes);
4. los cambios de programa se reparten entre las carreras de destino con la matriz histórica de traslados (ventana de 5 años) y entran en `j = 1` del destino desde el semestre siguiente; lo que va fuera del alcance sale del sistema;
5. se acumulan egresos, titulados, salidas por causa y matrícula activa.

**Conservación**, verificada en las pruebas: por carrera, activos(t+1) = activos(t) + ingresos + traslados entrantes − egresos − salidas por causa − traslados salientes. En la UCN los traslados internos suman cero. Nada es negativo, y las tasas están en [0, 1] con suma ≤ 1 en cada `j`.

El valor central es determinista (valor esperado con las medias de la Dirichlet). El rango sale de **Monte Carlo** con semilla: en cada realización se sortea cada fila de tasas desde su Dirichlet (incertidumbre del parámetro) y luego los eventos como multinomiales sobre el stock (variación del proceso). Se informan los percentiles 5, 50 y 95. Por defecto son 500 realizaciones; el máximo es 1.000 con alcance UCN y 2.000 en otro caso. Base y escenario comparten los mismos sorteos (números aleatorios comunes): los parámetros se sortean una sola vez por semilla y se pasan a ambas corridas, de modo que las diferencias son pareadas. El resultado depende solo de las entradas y de la semilla, nunca del número de hilos.

**Flujos de un año (Sankey).** `previo` es el stock que llega al `AAAA10` antes de que entre la cohorte nueva, y `siguen` el stock después del `AAAA20` del año (también en el último año, que es completo). Entradas y salidas cuadran exactamente: `previo + ingresos + traslados entrantes − egresos − cambios de programa − eliminación − dejó la UCN = siguen`, y `siguen` de un año es `previo` del siguiente.

**Matriz de cohortes.** Por cohorte de ingreso y año se sirven los activos, los egresados y los titulados esperados (estos últimos solo si la titulación es medible); la página tiene un selector entre las tres.

## 6. Palancas

Cada palanca se aplica **igual a cada carrera del grupo** (la misma variación en %, en pp o en pasos de vacantes; no se reparte un total). Puede aplicarse de inmediato, desde un año o gradualmente entre dos años. En un alcance de grupo la interfaz muestra a cuántas carreras llega cada palanca («N carreras · por carrera») y la matrícula nueva parte en %. En personas, el valor se suma a **cada** carrera del grupo con ingresos base (las que no tienen ingresos no cambian) y el backend rechaza con 422 un valor mayor que el 50 % de los ingresos base de la carrera con menos ingresos del alcance; con los datos de desarrollo, en la UCN ese tope es ±1,5 personas por carrera (la carrera con menos ingresos tiene 3).

| Palanca | Unidad | Rango | Cómo actúa | Tipo |
|---|---|---|---|---|
| Matrícula nueva | % o personas | en %: −50 % a +50 %; en personas: ± el 50 % de los ingresos base de la carrera con menos ingresos del alcance (por carrera) | cambia el tamaño de la cohorte que entra | controlable |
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

Se crean, editan, duplican, archivan (botón «Archivar» con confirmación, visible solo para el autor o un administrador; no hay DELETE) y exportan a CSV y JSON. Cada uno guarda palancas, alcance, horizonte, semilla, realizaciones, `version_datos` del mart, `version_motor` y, si usa la palanca de vacantes, **una copia de los tramos D131 que usó** (cambio de vacantes y vacantes sin llenar por carrera, dentro de `parametros`): el mart de D131 se reescribe sin versiones, así que el escenario se ejecuta sobre su copia. Un escenario guardado antes de existir la copia usa los tramos vigentes y lo avisa. Las ejecuciones sin guardar incluyen en la huella (y en la respuesta, `huella_d131`) un hash de los tramos D131 que usaron; el CSV y el JSON exportados lo llevan. Ejecutar dos veces el mismo escenario da el mismo resultado, porque el mart conserva las versiones anteriores y el resultado se recalcula. Al editar un escenario guardado con una versión de datos anterior, la vista previa usa la vigente y la página avisa que al guardar conserva la suya. El escenario base viene incluido: ingresos de 2026 constantes y tasas actuales constantes.

**Caché y latencia.** Cada proceso del backend guarda en memoria (sin infraestructura compartida) las corridas del motor, indexadas por sus entradas (versión de datos, versión del motor, horizonte, realizaciones, semilla y ajustes), los sorteos de parámetros de cada semilla y los resultados, indexados por la huella. Cada entrega, venga o no de la caché, se audita. Las corridas del motor se serializan con un candado por proceso, y una petición que el cliente ya canceló no se calcula ni se audita. Así, al mover una palanca se reutiliza la base y al cambiar solo el alcance de la vista no se vuelve a proyectar. Medido en desarrollo con el motor 1.2.0 (UCN, 61 carreras, `servicio.ejecutar` completo con la auditoría en memoria): 10 años y 500 realizaciones, 1,0 s la primera vez, 0,5 s al mover una palanca y 0,04 s al repetir la misma petición; 15 años y 500, 1,4 s la primera vez; con 15 años y 1.000 realizaciones la primera ejecución toma 2,6–2,7 s (dos corridas del motor; el Monte Carlo no escala más allá de unos 8 hilos). La prueba de latencia del servicio mide el caso de la especificación (61 carreras, 10 años, 500 realizaciones, < 2 s). Una corrida en caché ocupa unos 30 MB con 10 años y 500 realizaciones y unos 95 MB con 15 años y 1.000; se guardan a lo más tres.

Todo usuario con acceso al módulo ve y ejecuta los escenarios no archivados y puede duplicarlos; solo el autor o un administrador edita y archiva. Cada ejecución se audita en `boveda.simulador_ejecucion`; si no se puede registrar, la ejecución falla (falla cerrado). La persistencia exige la migración `backend/sql/010_simulador_escenarios.sql` (tablas `simulador_escenario` y `simulador_ejecucion`; `boveda_app` recibe SELECT, INSERT y UPDATE sobre la primera e INSERT sobre la segunda, sin DELETE).

## 8. Validación temporal (backtest)

*Las cifras de esta sección se midieron sobre la versión de datos q202612022159, antes de la corrección de las tasas de egreso (D133); las de la versión q202612031430 están en la sección 10.*

**Método.** Para cada origen (202010, 202110 y 202210), Redes reconstruye con la información disponible en ese momento las tasas (ventana de 5 años previa al origen), el stock inicial, la matriz de traslados y el rezago de titulación. Los ingresos reales de los años siguientes se dan al motor como conocidos, para aislar el motor. El motor proyecta hasta 202610, el último semestre observado (`2 · (2026 − año del origen)` semestres; no usa el semestre extra del horizonte de producción), y se compara con lo observado en matrícula activa, egresos y salidas. Referencias: **persistencia** (stock constante; en flujos, el flujo del año previo al origen) y **tendencia lineal** de los últimos 3 años. Los flujos se comparan solo en años completos (año del origen + 1 a 2025). Se miden WAPE, MAE, sesgo y cobertura del rango 5–95 %.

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
- **Cobertura.** El rango 5–95 % del Monte Carlo cubre 0 en todos los plazos (1 a 6 años): las bandas son demasiado angostas (≈ ±0,6 %) frente a un sesgo residual de ≈ 3 %. Por eso el rango se **ensancha**: donde la cobertura del backtest en el plazo es menor a 0,80, se suma linealmente `1,96 × escala(plazo) × esperado` a ambos lados (extremo inferior en 0), con la escala de error de nivel medida en el backtest, como en D129. La cobertura ensanchada es 1,0 en todos los plazos, pero es **dentro de la muestra**: la escala se calibra con los mismos tres orígenes, así que 1,0 es por construcción. Con tres orígenes la cobertura es además gruesa (pasos de 1/3).
- **Rango por serie.** Cada serie se ensancha con su propia escala y su propia cobertura: la matrícula con las de matrícula, los egresos con las de egresos y cada salida por causa (cambio de programa, eliminación, dejó la UCN) con las de salidas. Ingresos, traslados entrantes y titulados no se validan con años pasados y muestran solo el rango del Monte Carlo. La respuesta dice el rango de cada serie (`rangos`: `ensanchado_backtest`, `monte_carlo` o `solo_monte_carlo`), el CSV lo trae por fila y la página lo explica en «Metodología y validación».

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

La página muestra la cifra oficial (SIES) del alcance como puntos en el gráfico de matrícula (sin unirlos a la proyección) y en su tabla de datos, y bajo el gráfico la proporción de la matrícula del alcance que está en interrupción al corte.

La diferencia grande antes de 2022 se debe a la **truncación por la izquierda**: la población de `snapshot_t3` no incluye las cohortes anteriores a 2015, así que la matrícula previa a 2021 está subestimada. Por eso el backend sirve la historia desde 2022 y el documento trae la serie oficial como referencia. Cifras de la versión de desarrollo `q202612021944` (las de 2016–2026 no cambiaron en las versiones siguientes).

## 10. Lo que no considera y límites conocidos

- **No modela admisión ni demanda** (postulaciones, puntajes, elasticidades), capacidad (secciones, docentes, salas), ni el efecto de una carrera sobre otra. Las finanzas son solo la capa contable de ingresos por arancel (D134, sección 13): sin respuesta de la matrícula al precio. Las vacantes solo usan lo que mide D131.
- **No modela el reingreso.** Una salida es definitiva, como en T3. Cerca del 27 % de las salidas explícitas recientes se reincorporan, y el motor no tiene flujo de reingreso. En producción esos reingresos quedan fuera del stock, así que la proyección probablemente **subestima en torno a 2 %** (≈ 250–300 personas). El backtest no lo ve, porque conserva en el stock a quienes aún no se sabía que saldrían.
- **Ritmo de egreso que cambió después de 2022 (D133).** La tasa de egreso en la banda `j` = duración nominal … nominal + 2 subió de 0,148 en la ventana de 202210 a 0,236 (2023), 0,295 (2024) y 0,304 (2025), y los egresos anuales de la UCN pasaron de 927 (2021) a 1.475, 1.572 y 1.469 (2023–2025). Con la corrección (pesos recientes y, en producción, sin el último periodo) la producción da 1.439 y 1.493 egresos en 2027 y 2028, contra 1.306 y 1.405 antes. **El backtest no puede validar la corrección:** el cambio ocurrió después de sus orígenes, así que las tasas que se pueden estimar en 202010, 202110 y 202210 no lo contienen. Medido en la versión de datos q202612031430, con los pesos en cada origen y la exclusión solo en producción, el WAPE de egresos del origen 202210 pasa de 0,280 a 0,268 (sesgo −421 a −403; el motor gana a la persistencia, 0,267 contra 0,390), el de 202110 de 0,304 a 0,295 y el de 202010 de 0,529 a 0,523: mejora poco, porque la tasa que se puede estimar en esos orígenes no contiene el cambio. La vida media es un supuesto: con 2, 4 y 6 semestres los egresos de 2027 son 1.479, 1.439 y 1.422.
- **No se puede separar egreso más rápido de egreso registrado antes.** Los datos muestran dos cosas a la vez: las cohortes recientes egresan más (el egreso acumulado hasta `j` = 12 de las cohortes de duración nominal 10 sube de 18,5 % en la cohorte 2015 a 39,3 % en la 2020) y el egreso se registra antes respecto de la última matrícula (la proporción con rezago de un semestre baja de 79 % a 7 % entre 2020 y 2025). No hay forma de saber con estos datos cuánto es término real más rápido y cuánto es un cambio en el momento del registro; la corrección trata ambos como ritmo observado y lo extiende al horizonte, supuesto que no se puede probar con años pasados.
- **Egresos subproyectados** en el backtest (sesgo −696, −433 y −421; WAPE 0,28–0,53). Las tasas de egreso de la ventana vienen de las cohortes 2015–2017 que egresaron en 2020–2022, años de pandemia; en 202310 los egresos de los semestres `j ≥ 10` quedan unos 30 % bajo lo observado.
- **Salidas peores que la persistencia en 202210** (0,219 contra 0,119). La caída observada en 2024–2025 coincide con estados `E` que faltan aguas arriba (las eliminaciones son ≈ 0 en 202420 y 202510): es un problema de datos que hay que corregir en origen, no en el motor.
- **Bandas demasiado angostas antes del ensanchado** (cobertura 0 sin ensanchar; 1,0 dentro de la muestra al ensanchar).
- **Truncación por la izquierda:** la historia sirve desde 2022 (brecha con SIES de −58,7 % en 2016 a 0,0 % en 2026).
- **Rezago de una casilla en los entrantes del segundo semestre:** quien entra en `AAAA20` aparece un semestre después en el flujo de entrantes.
- **Salidas del backtest sin neteo de traslados internos:** se suman por programa, igual que lo observado, así que no descuentan los traslados que entran a otra carrera de la UCN.
- **Egresos previos al corte no convertidos en titulados:** los egresos anteriores al corte no se traducen a titulaciones en el motor (titulación subestimada en los primeros años).
- **Flujos de medio año** en el año de corte, que solo tiene proyectado 202620 (ver sección 3).
- **Palancas de tasa apiladas** multiplican factores; no suman pp (ver sección 6).
- **Umbral de titulación medible 0,80:** bajo él solo se muestran egresos.
- **Matrícula de DAI Neural, no la oficial.** Quantum no produce la cifra SIES.
- Se supone que las tasas de los últimos 5 años se mantienen (las de egreso con más peso en los años recientes), que los traslados se reparten como en la ventana, que el rezago egreso → título es el observado y que los postulantes de los años siguientes se parecerán a los de 2026.

## 11. Seguridad y divulgación

Solo agregados: ninguna fila por persona sale del backend y el mart no guarda claves de persona. Los agregados por carrera se muestran sin supresión, con el mismo criterio de D122 y al mismo público autorizado del módulo; Quantum no publica nada más fino que Neural. El stock por (carrera, `j`) no se expone, solo por (carrera, cohorte). Las respuestas son listas permitidas. Sin acceso al módulo, 403; sin base de datos, la petición se niega.

## 12. Operación y pendientes

Cómo construir y cargar el documento y cómo aplicar la migración 010 está en el `README.md` (sección «DAI Simulador»). Variables del backend: `QUANTUM_HILOS` (hilos del Monte Carlo; por defecto `min(8, núcleos)`) y `QUANTUM_SKIP_PERF=1` (omite la prueba de rendimiento en las pruebas).

La migración 010 está aplicada en el esquema `boveda` local de desarrollo (decisión del dueño, 03-12-2026). Pendientes: la verificación en navegador de la pestaña «Escenarios» y, para la fase 2, comparar varios escenarios guardados a la vez.

## 13. Capa de ingresos por arancel (D134, etapa 1 de finanzas)

**Qué hace.** Suma al resultado de cada ejecución un bloque opcional `finanzas`: el ingreso por arancel es la matrícula activa proyectada de cada año (el stock de `AAAA10`, de cada realización) por el monto anual facturado por estudiante, repartido por quién paga. Plan: `docs/superpowers/plans/2026-12-07-quantum-ingresos.md`; diseño: `docs/superpowers/specs/2026-12-07-quantum-ingresos-design.md`; datos: `17_quantum_datos_docentes_finanzas.md`, sección 3.

**Datos.** `evaluation/quantum_finanzas.py` agrega `banner.reportes_deudas` por carrera, año (2017–2024) y condición de gratuidad, y `pipelines/marts/quantum_finanzas.py` lo escribe en `neural_mart.quantum_finanzas` (migración 043, solo inserta versiones). Las celdas con menos de 5 estudiantes se suprimen en SQL y toman el promedio ponderado de su facultad o, si esta no tiene datos, el de la UCN. Los montos se guardan en pesos nominales de cada año; la simulación usa la composición de 2024 en pesos de 2024, sin ajuste por inflación ni por morosidad: es **monto facturado, no recaudado**. Pagadores, en orden fijo: ingreso (`gratuidad`, `cae`, `fscu`, `becas_externas`, `otros_beneficios`, `saldo`) y lo que la UCN deja de percibir (`gratuidad_ucn`, `rebaja_gratuidad`, `becas_internas`, `posicionamiento`, `decil`). `otros_beneficios` es el residuo de `total_beneficios` sobre las 9 columnas de beneficios (P-B).

**Reglas contables** (`backend/app/services/simulador/quantum/finanzas.py`, por año y carrera, en este orden). No cambian `Ajustes`, el stock ni los flujos, y siempre se cumple `arancel = beneficios + saldo` por grupo:

1. **Arancel ± % (rango ±30).** Con gratuidad, el Estado sigue pagando el arancel regulado: la diferencia se suma a `gratuidad_ucn` (no es ingreso). Sin gratuidad, el cambio va al saldo. Una baja que agota el saldo sigue por las tres rebajas propias (proporcionalmente) y luego por los demás pagadores; en quienes tienen gratuidad, una baja se descuenta de `gratuidad_ucn` y después de `gratuidad`. Ningún monto queda bajo 0.
2. **Becas propias ± % (rango ±50).** Solo en quienes no tienen gratuidad: escala las tres rebajas propias y el saldo se mueve en sentido contrario; un aumento se limita al saldo que queda.
3. **Cobertura de gratuidad ± pp (rango ±20).** Mueve la proporción con gratuidad de cada carrera; se limita a [0, 1] y avisa `cobertura_recortada:<cod>`.
4. El monto por estudiante es la mezcla de los dos grupos según esa proporción. Las palancas del mismo tipo que se superponen se suman y la suma debe respetar el rango (422 si no).

**Resultado.** `ResultadoFinanzas`: bandas por año (esperado, p5, p50, p95) del ingreso de la base, del escenario y de su diferencia, calculadas sobre la suma de cada realización en el alcance, no sumando percentiles; es solo el rango del Monte Carlo (`solo_monte_carlo`), sin ensanchar con el backtest; montos esperados por pagador y por año; el monto que se deja de percibir; ingreso del último año por facultad y carrera; y una conciliación de 2024 (`total_fuente_anio_base` contra `total_reconstruido_anio_base`). Los avisos van en la lista de `avisos`: `contable_sin_efecto_matricula` (se usó una palanca contable), `finanzas_sin_datos:<cod>` (la carrera no tiene montos propios) y `cobertura_recortada:<cod>`, solo para las carreras del alcance. El aviso `finanzas_sin_datos:<cod>` solo se emite para las carreras del alcance con matrícula proyectada (esperada, base, en algún año): una carrera cerrada o en extinción no tiene ingreso, así que el promedio de su facultad no cambia nada y no se lista. `ResultadoFinanzas.peso_montos_ajenos` es la parte (0 a 1) del ingreso base esperado del último año proyectado (el mismo de las filas de `unidades`) que viene de las carreras que siguen avisadas; es `null` si no hay ninguna o el total es 0. El tablero lo muestra en el aviso («2 carreras con montos de facultad o UCN · 1,6 % del ingreso») y en su explicación, con el nombre y el código de cada carrera. La huella de la ejecución incluye `version_finanzas` y el CSV agrega las filas `ingreso_arancel`, `ingreso_<pagador>` y `no_percibido_<pagador>`.

**Sin datos de ingresos.** Si `quantum_finanzas` no existe o está vacía, Quantum funciona igual que antes: `finanzas` es `null`, `base` no ofrece las tres palancas (`finanzas_disponible = false`) y un escenario que las usa recibe 422 con «No hay datos de ingresos cargados».

**Motor 1.3.0.** `VERSION_MOTOR` pasa de 1.2.0 a 1.3.0 porque cambian el contrato servido y la huella; las cifras de matrícula de una semilla no cambian. La interfaz muestra la sección «Ingresos» bajo los resultados de la matrícula.

**Límites.** (1) Sin respuesta de la matrícula al precio (etapa 3). (2) Sin morosidad: el saldo se trata como facturado. (3) Solo pregrado; sin postgrado, AFD ni otros ingresos. (4) Solo hasta 2024: `reportes_deudas` no tiene 2025 ni 2026 (P119), así que la composición de 2024 se supone estable en todo el horizonte. (5) Una carrera que abrió después de 2024, o cuya celda se suprimió, usa montos de su facultad o de la UCN. (6) P-A y P-B (`17_quantum_datos_docentes_finanzas.md`, sección 5) están sin responder y cambian la lectura del monto que la UCN deja de percibir y del ingreso sin desglose. (7) El rango de ingresos no se validó con años pasados.

## 14. Radiografía del motor (D135)

**Qué hace.** Suma a cada ejecución un bloque opcional `radiografia` que muestra cómo opera el motor en el alcance elegido, con las tasas reales de la versión de datos, base contra escenario. No reemplaza la metodología escrita. Se calcula en `ejecutar` (hereda caché, auditoría y palancas); no hay ruta nueva. La interfaz lo muestra como «Cómo opera el motor en este alcance», en la fila principal del tablero (sección 15), junto a la radiografía de ingresos.

**Qué calcula** (`backend/app/services/simulador/quantum/radiografia.py`, funciones puras). Todo se evalúa en el **año de referencia**: el último año proyectado del horizonte, con las palancas ya aplicadas (`anio_referencia`).

1. **Tasas por semestre desde el ingreso `j`** (1 a `J`, el mayor `j_max` de las carreras del alcance): las cuatro tasas condicionales de salida, en orden fijo `egreso`, `cambio_programa`, `eliminacion`, `dejo_ucn` (`sigue` = 1 − su suma), de la base y del escenario. En un grupo se promedian con la participación de cada carrera en los **ingresos base** del alcance, nunca con el stock. Las carreras sin ingresos base quedan fuera; si ninguna tiene, el bloque es `null` y la interfaz lo oculta.
2. **Cohorte normalizada:** 100 ingresos base repartidos entre las carreras según esa participación; cada carrera recorre `j = 1..J` con **sus** tasas (valores esperados, medias de la Dirichlet) y se suman. En el escenario, la cohorte de cada carrera es `100 × participación × ingresos del escenario / ingresos base` en el año de referencia, así que matrícula nueva y vacantes se ven en el tamaño y no en las tasas. Por `j` se informa quienes siguen al inicio del semestre (`siguen_*`) y las salidas del semestre por desenlace (`salidas_*`). Quienes siguen matriculados después de `J` (la cola) van en `restan_*`: salidas + restan = tamaño de la cohorte.
3. **Cambios de programa:** salen de esta vista de una sola cohorte (en el motor completo reingresan en la carrera de destino); el aviso `cambio_programa_sale_de_la_vista` lo explica.
4. **Rango:** percentiles 5 y 95 de `siguen_escenario` con los **mismos sorteos de parámetros** que usó la corrida (`sortear_tasas`, vectorizado), solo incertidumbre de las tasas, sin ruido multinomial del proceso (`rango = "solo_incertidumbre_tasas"`). El semestre 1 no tiene rango porque entra toda la cohorte.
5. **Totales** de base y escenario: `egresan`, `salen_ucn` (eliminación + dejó la UCN), `cambian_programa` y `semestres_matriculados` (suma de `siguen` sobre `j`: lo que alimenta el ingreso por arancel).
6. **Palancas por semestre:** en cada `j` se listan las palancas de tasa que lo tocan en el año de referencia (retención de primer año en `j` = 1 y 2, salida posterior en `j ≥ 3`, egreso oportuno en `j ≥ duración nominal − 1` de alguna carrera alcanzada), solo si llegan a una carrera del alcance y su valor no es cero. Matrícula nueva y vacantes actúan sobre el tamaño de la cohorte, no sobre las tasas: van en `palancas_ingreso`. `saturada` marca los `j` donde una palanca de esa familia tocó una carrera con aviso `saturada:<cod>`.
7. `duracion_nominal` solo cuando el alcance es exactamente una carrera.

**Divulgación (D122).** Solo agregados: nada por persona ni por carrera. Cada `j` trae `n_riesgo`, las personas en riesgo del histórico con que se estimaron las tasas (suma sobre las carreras del cálculo; el último semestre propio de cada carrera guarda la cola agrupada y los semestres posteriores a su `j_max` aportan 0), y `pocos_casos` cuando son menos de 10. La versión de datos de `quantum_tasas` ya guarda `n_riesgo` por carrera y `j`; se carga en `DatosMotor` y el motor no lo usa. Sin ese dato (datos armados a mano) el campo es `null` y no se inventa. El campo del semestre se llama `semestre` y no `j` porque una prueba de la API prohíbe cualquier clave `j` junto al stock.

**Avisos del bloque:** `cambio_programa_sale_de_la_vista`, `tasas_de_facultad` (carreras con `fuente = "facultad"`; `carreras_facultad` las cuenta), `palanca_saturada` y `pocos_casos`.

**Motor 1.4.0.** `VERSION_MOTOR` pasa de 1.3.0 a 1.4.0 porque cambian el contrato servido y la huella; las cifras de matrícula de una semilla no cambian (hay una prueba que compara la respuesta con y sin el bloque). El JSON de exportación incluye el bloque; el CSV no.

**Límites.** (1) Una sola cohorte: ni los cambios de programa ni la mezcla de cohortes de entradas de otros años aparecen. (2) Es una foto del último año proyectado; las palancas graduales se ven con su fracción de ese año. (3) La ponderación por ingresos base puede diferir de la composición real del stock del alcance. (4) El rango es solo de las tasas, más estrecho que el de la matrícula. (5) `n_riesgo` de una carrera con tasas de facultad es el propio (pequeño), no el de la facultad que se usó.

### Radiografía de ingresos (D135, ampliación)

**Qué hace.** Dentro de `radiografia` se agrega `ingresos` (`RadiografiaIngresos`), que muestra cómo se forma el ingreso por arancel de la **misma cohorte normalizada de 100 ingresos**, base contra escenario. Es `null` cuando el mart de ingresos no está cargado (`finanzas` es `null`). No hay ruta nueva ni cambio de versión: `VERSION_MOTOR` sigue en 1.4.0 (aún sin publicar) y las cifras de matrícula de una semilla no cambian (hay pruebas que lo comparan).

**Cómo se calcula** (`radiografia.py`, numpy puro). Para cada carrera del alcance con ingresos base, el ingreso del semestre `j` es `siguen_j(carrera) × monto anual facturado por estudiante de la carrera ÷ 2`, por pagador, y se suman las carreras. Los montos son los de `servicio._finanzas` en la **última fila proyectada** (año de referencia): la base usa `montos_por_estudiante` con `AjustesFinanzas` neutro y el escenario el `AjustesFinanzas` resuelto. La base usa la trayectoria de la cohorte base y los montos base; el escenario, la trayectoria del escenario y los montos del escenario; así se ven tanto las palancas de matrícula (por `siguen`) como las de finanzas (por los montos). Las carreras recorren su camino propio (`_siguen_programas`); nada por carrera se devuelve.

**Qué trae.** Por semestre: `ingreso_base` e `ingreso_escenario` por pagador de ingreso (orden de `PAGADORES_INGRESO`), `no_percibido_base` y `no_percibido_escenario` por pagador no percibido (orden de `PAGADORES_NO_PERCIBIDO`: brecha de gratuidad absorbida por la UCN y rebajas propias), `ingreso_escenario_total` y el rango `ingreso_p5` / `ingreso_p95` del total del escenario, con los mismos sorteos de parámetros que la radiografía del motor (solo incertidumbre de las tasas). Totales: `ingreso_total`, `no_percibido_total`, `ingreso_por_semestre_matriculado` (ingreso total ÷ `semestres_matriculados`) y `por_pagador`, cada uno base y escenario.

**Unidades.** Millones de pesos del año base de los montos (`unidad`: «M$ de 2024, facturado»): monto **facturado, no recaudado**, sin ajuste por inflación. Lo que la UCN deja de percibir (gratuidad absorbida y rebajas propias) va aparte, nunca dentro del ingreso. Por semestre, ingreso + no percibido = `siguen` × arancel facturado de la carrera ÷ 2 (hay una prueba).

**Avisos:** `monto_constante_por_semestre` (el monto por estudiante no varía con `j`: **no** se modela la pérdida de gratuidad pasada la duración nominal), `montos_de_facultad` (alguna carrera del alcance usa los montos de su facultad o de la UCN por no tener propios), `cambio_programa_sale_de_la_vista`.

**Límites.** (1) Una sola cohorte, como la radiografía del motor. (2) El monto por estudiante es el del último año proyectado y el mismo en todos los semestres. (3) El rango es solo de las tasas, no de los montos. (4) Es monto facturado: no considera morosidad ni recaudación.

### Tamaño de la cohorte: «Por cada 100» / «Ingresos reales»

Las dos tarjetas de radiografía (motor e ingreso por arancel) tienen un selector compartido de dos botones, **«Por cada 100»** (la cohorte normalizada de 100 ingresos, como antes) e **«Ingresos reales»** (por defecto). El backend agrega a `radiografia` el campo `ingresos_reales_base` = suma de los ingresos base de las carreras del alcance en el año de referencia (las que tienen ingresos base); no cambia ninguna otra cifra y `VERSION_MOTOR` sigue en 1.4.0. Todo lo que cuenta personas o pesos es lineal en el tamaño de la cohorte, así que el frontend lo multiplica por `ingresos_reales_base / tamano_cohorte_base` (`escalarRadiografia`, función pura en `quantumRadiografia.ts`): quienes siguen y su rango, salidas, totales, quienes restan, `tamano_cohorte_*` y todos los M$ del bloque `ingresos`. No se escalan las tasas, el histórico en riesgo (`n_riesgo`, `pocos_casos`), los avisos ni el ingreso por semestre matriculado (un cociente). En «reales» las personas se muestran sin decimales y los textos nombran la «cohorte de N ingresos proyectados para AAAA». **Sigue siendo una sola cohorte** (la que ingresa en el año de referencia), a su tamaño real: no es la matrícula total ni mezcla cohortes de otros años. La tira «Por cada $100 facturados» son proporciones y no cambia.

## 15. Tablero de Escenarios (D136)

**Qué cambió.** Solo la disposición de la pestaña «Escenarios»; ningún cálculo. Antes medía unas 10 pantallas a 1440 × 900: las palancas terminaban en la pantalla 2,4, la tabla por facultad y carrera (76 filas) empujaba los flujos y las cohortes a la pantalla 9,4 y once avisos casi iguales ocupaban media pantalla. El objetivo es verlo todo a simple vista: resumen y las dos radiografías sin bajar y el escenario completo en no más de 3 pantallas con las pestañas de detalle.

**Disposición (de arriba abajo).**

1. **Encabezado:** alcance, horizonte, escenario, nombre y guardar, duplicar, exportar en una sola franja compacta, con **un** aviso plegable que agrupa lo repetido por carrera («11 carreras usan montos de su facultad o de la UCN», «N carreras con la cobertura de gratuidad limitada», «N carreras donde el cambio pedido no se logra por completo»; al abrirlo muestra la explicación y los códigos). Junto a él va un **segundo aviso plegable** («3 notas del método ▾») con las notas que solo informan cómo leer las cifras (matrícula no oficial, rango ensanchado, horizontes validados, supuesto de efecto, reglas contables; `separarNotas`); sigue visible bajo el encabezado todo lo que pide atención (errores, palancas saturadas, aviso de validación, escenario guardado con versión anterior). La introducción es de una línea. Los dos avisos plegables van en la fila del título de la página, a la derecha de «Escenarios de matrícula» (abiertos, su lista ocupa todo el ancho bajo el título; en pantallas angostas bajan bajo él), de modo que la barra de escenario queda en una sola fila.
2. **Riel de palancas** (izquierda, `position: sticky` con su propio desplazamiento: alto máximo = la ventana menos el encabezado): grupos «Matrícula» (matrícula nueva, vacantes), «Tasas» (retención de primer año, salida posterior, egreso oportuno) y «Finanzas» (arancel, cobertura de gratuidad, becas propias). Se conservan rangos, validaciones, avisos de saturación (también agrupados) y etiquetas accesibles. Bajo 1024 px el riel pasa a ser un panel plegable sobre los resultados, con el número de palancas activas en su botón.
3. **Resumen** (siempre arriba de los resultados): matrícula del último año, egresos acumulados, y —solo con datos de ingresos— ingreso por arancel y monto no percibido del último año, cada uno de la base al escenario con su diferencia y porcentaje (`tarjetasKpi`, con cifras que ya trae la respuesta). La línea «Calculando…» tiene su espacio reservado: no mueve el diseño.
4. **Fila principal:** «Cómo opera el motor en este alcance» y «Cómo se forma el ingreso por arancel», lado a lado desde 1280 px y apiladas bajo ese ancho; mismas medidas y misma gramática (una columna por semestre; arriba lo que sigue o se percibe, abajo lo que sale o se deja de percibir; escenario relleno, base punteada, rango 5–95 %). Las columnas se ajustan al ancho disponible. Cada tarjeta mide ≤ ~600 px con un dibujo de unos 250 px de alto (título y leyenda en una línea cuando cabe) y ambas tienen la misma altura; las cuatro cifras van en una sola fila y la leyenda es en línea, en dos filas a lo más (motor: quienes siguen y los cuatro desenlaces / base, rango y semestre de palanca; ingreso: quién paga con «Base y rango 5–95 %» al final / lo no percibido; `leyendaMotor`, `leyendaIngresos`). El pie, la explicación del rango, los avisos y las tablas accesibles van en el desplegable de cada tarjeta. Los títulos de los ejes ya no comparten fila con las marcas ni con los números de semestre (`ubicacionEjes`: el de abajo va en el margen inferior).
5. **Segunda fila:** «Matrícula activa por año» e «Ingreso por pagador», lado a lado con la misma altura de gráfico.
6. **Detalle en pestañas** (lista de pestañas accesible, solo se dibuja la elegida): «Flujos del año» y «Cohortes» (ambas con la **línea de tiempo**, que antes estaba al final de la página y es lo que elige el año de esos dos gráficos), «Por facultad y carrera» (las 10 con más diferencia absoluta frente a la base, con filtro de texto y «Ver todas») y «Datos y avisos» (impacto frente a la base, cifras del ingreso del último año y metodología y validación). Nada se quitó: cada tabla y cada cifra de antes sigue a un clic.

**Lógica pura probada** (`frontend/src/lib/quantumTablero.ts`, `quantumRadiografiaIngresos.ts`): tarjetas del resumen, agrupación de avisos, filtro y orden de la tabla por facultad y carrera, grupos de palancas, geometría y tablas de la radiografía de ingresos. La paleta de pagadores es una sola (`COLOR_PAGADOR`, en `quantumGraficos.ts`) y la comparten «Ingreso por pagador» y la radiografía.

**Compactación de la primera pantalla y cascada de ingresos (solo frontend, sin cambio de cifras).** (1) La barra de alcance y escenario es una sola fila (alcance, horizonte, escenario, nombre, Guardar, Duplicar, Exportar CSV/JSON) con los avisos plegables en la misma fila cuando caben; la línea «Guarde el escenario…» pasó a un `title` y a una descripción accesible de los botones deshabilitados. (2) En cada radiografía, las cuatro tarjetas son una sola línea de cifras («Egresan 49,7 → 49,7 · …») con la diferencia solo donde es distinta de 0, con su signo y un color por signo; los totales también están en una tabla accesible (`lineaCifras`, `tablaTotales`). (3) «Cómo se forma el ingreso por arancel» deja de ser un gráfico de columnas por semestre y es un **flujo** (diagrama de Sankey dibujado a mano en SVG, `quantumFlujo.ts`) de la cohorte de 100 ingresos con todos los semestres sumados: a la izquierda el arancel facturado (ingreso + no percibido) y a la derecha sus destinos, de arriba abajo Gratuidad (Estado), Pago del estudiante y su familia, Otros beneficios sin desglose, FSCU, CAE, Becas externas y un único nodo «No percibido por la UCN» (suma de gratuidad absorbida y rebajas propias; su desglose va a la tabla). Los destinos que valen 0 en la base y en el escenario se ocultan; los menores de 1,5 % del facturado tienen un alto mínimo de 2 px y, si dos etiquetas chocarían, se unen en «Otros (n)» solo en la etiqueta (todos están en la tabla). Las cintas llevan el color del pagador (`COLOR_PAGADOR`) al 35 % y el no percibido un tono cálido aparte; el alto escala al escenario y la base se ve como una marca punteada en cada nodo, con la diferencia en M$ y % cuando es de 0,05 M$ o más. Debajo, la tira **«Por cada $100 facturados»**: una barra de 100 % con el mismo orden y colores (enteros que suman 100 por mayor resto) y, solo si alguna parte difiere 0,5 puntos o más de la base, una segunda barra fina «Base»; si no, la nota «base y escenario: misma composición». La tabla plegada trae el flujo (destino, base, escenario, diferencia, con las cinco partes de lo no percibido por separado) y las tablas por semestre. (3b) **Disposición de las dos radiografías:** el gráfico va directamente bajo el encabezado de la tarjeta (título y leyenda compacta) y la línea de cifras («Egresan 49,7 → 49,7 · …») queda **debajo** del gráfico, visible y fuera del desplegable; así ambos gráficos terminan dentro de la primera pantalla a 1440 × 900 (el del motor mide 250 px; el flujo, hasta 220 px, más la tira). (4) Las palancas del riel son deslizadores (`input type="range"`) con el mismo rango, paso y límites que el campo numérico (que queda al lado como valor editable), marca en el 0, botón «0» para restablecer y, en vacantes, un deslizador sobre el índice de sus tramos; la recalculación sigue con la espera de 400 ms y la cancelación de la petición anterior, así que arrastrar no lanza una petición por píxel. «Aplicación» es una sola línea y solo agrega los años si el modo no es inmediato. El riel mide hasta 20 rem.

**Límites.** (1) La línea de tiempo no configura una palanca: elige el año de los flujos y las cohortes; el modo de aplicación de cada palanca (desde el primer año, desde un año o gradual) ya está junto a su palanca y se despliega al activarla. (2) Medidas de pantalla comprobadas por el responsable en el navegador, no por pruebas automáticas.

## 16. Quantum en Pages: núcleo sin base de datos y paquete JSON (D137)

**Qué se separó.** El cálculo ya no depende de la base de datos. `quantum/nucleo.py` contiene las funciones puras: `base(insumos, tipo, valor)`, `ejecutar(insumos, esc, *, vacantes_d131=None, d131_vigente=False, cancelada=...)`, `validacion(insumos)`, `exportar_json(esc, resultado, vacantes_d131=None)` y `exportar_csv(esc, resultado, hoy=None)`, más sus cachés en proceso (proyecciones, sorteos de parámetros y resultados). Trabajan sobre `Insumos(version_datos, paquete, vacantes, fin, bt)`: la versión, el paquete del mart, los tramos de vacantes D131 por carrera, los montos de ingresos (o `None`) y el backtest. Su cadena de importaciones solo llega a numpy y pydantic (una prueba lo verifica con SQLAlchemy, la configuración, los esquemas de autenticación y el repositorio bloqueados): es el mismo archivo que corre el navegador con Pyodide.

**Qué queda en el servidor.** `quantum/servicio.py` carga los `Insumos` desde la base (`datos.cargar`, `datos.cargar_finanzas`, `repository.simulador_vacantes`, `validacion.cargar_backtest`), llama al núcleo y agrega lo que el navegador no tiene: la auditoría con falla cerrada, la marca `version_vigente` y los escenarios guardados. `quantum/identidad.py` guarda la huella de la corrida (antes en `escenarios.py`, que sigue reexportándola) para que el núcleo no importe SQLAlchemy. `datos.py` importa SQLAlchemy solo al leer la base.

**El paquete.** `quantum/serializacion.py` convierte `Insumos` en JSON estricto (`insumos_a_json`) y de vuelta (`insumos_de_json`), de forma exacta: arreglos de numpy con su `dtype` y forma, decimales de 64 bits exactos, tuplas distintas de listas, claves enteras, y NaN e infinitos escritos como marcas explícitas (JSON no los tiene). Claves de primer nivel: `formato` (versión del diseño, hoy 1), `version_motor`, `version_datos`, `paquete`, `vacantes`, `finanzas` y `backtest`. El lector rechaza un paquete con otro `formato` u otra `version_motor`. No se usa pickle.

**Cómo llega al navegador.** `GET /simulador/quantum/paquete` (mismo acceso que las demás rutas de Quantum; `Cache-Control: private, no-cache` y `ETag` para revalidar con 304) entrega el paquete de la versión vigente. El exportador `scripts/publicar_warehouse_simulador.py` lo guarda en el warehouse junto con Vacantes y wh-api lo sirve con la clave. El paquete trae códigos de carrera y conteos agregados, ninguna persona; la revisión de claves de identidad del exportador se aplica igual que a Vacantes.

**Límites.** Una versión del motor distinta entre el paquete y el código del navegador se rechaza (hay que volver a publicar tras cambiar `VERSION_MOTOR`). Al guardarse como `jsonb` en el warehouse, Postgres puede reordenar las claves de los objetos y no conserva el cero negativo; ninguna cifra del cálculo depende de ello, pero la prueba de igualdad bit a bit contra el backend debe repetirse con el paquete ya servido por wh-api.
