# DAI Quantum, fase 1 «Quantum Core»: método, supuestos y validación

**Versión:** 0.8 · 10-12-2026 (D139: escenarios históricos y rango observado; motor 1.6.0) · 0.7 · 10-12-2026 (D138: trayectoria de los adicionales de vacantes; motor 1.5.0) · 0.6 · 10-12-2026 (D135: radiografía del motor; motor 1.4.0) · 0.5 · 07-12-2026 (D134: capa de ingresos por arancel; motor 1.3.0) · 0.4 · 03-12-2026 (tasas de egreso con pesos recientes y sin el último periodo de la ventana; motor 1.2.0, versión de datos q202612031430) · 0.3 · 03-12-2026 (el último año proyectado suma sus dos semestres; motor 1.2.0) · 0.2 · 03-12-2026 (correcciones de la revisión final) · 0.1 · 02-12-2026 · Decisión D132 (`00_plan.md`). Diseño: `docs/superpowers/specs/2026-12-02-quantum-core-design.md`. Diagnóstico de la fase 0: `docs/quantum/fase0-diagnostico.md`. Cifras de validación medidas sobre la versión de datos de desarrollo `q202612022159`.

## 1. Qué responde

Si una carrera, una facultad, una sede o la UCN cambia la matrícula nueva, las vacantes, la retención de primer año, la salida en años posteriores o el egreso oportuno, ¿cuántos estudiantes habría cada año (hasta 15 años), cuántos egresarían y titularían por año y por cohorte, y cuánto cambia frente al escenario base? Cada resultado lleva un rango y los supuestos a la vista. Solo agregados: ninguna cifra por estudiante. En la fase 1 la página compara **un** escenario (el que se edita o uno guardado) con el escenario base; comparar varios escenarios guardados a la vez queda para la fase 2.

DAI Quantum es una evolución del módulo DAI Simulador (ruta `/simulador`): la pestaña «Escenarios» va primera y «Vacantes» (D131) segunda. No está en el modo Pages.

## 2. Arquitectura

| Capa | Pieza | Qué hace |
|---|---|---|
| Redes | `evaluation/quantum_tasas.py` | funciones puras: exposición, tasas por programa y semestre desde el ingreso, stock, series, traslados, titulación y entradas del backtest |
| Redes | `evaluation/quantum_origen.py` | los episodios como estaban registrados en la fecha de cada origen del backtest (sección 8) |
| Redes | `evaluation/quantum_documento.py` | arma el documento agregado `artefactos/quantum_tasas.json` desde las tablas `neural_*` (solo lectura) |
| Redes | `pipelines/marts/quantum_tasas.py`, `sql/core/042_quantum_tasas.sql` | escribe una versión nueva en `neural_mart.quantum_tasas`; nunca borra ni actualiza |
| Backend | `services/simulador/quantum/datos.py` | lee el mart y arma objetos inmutables (único lugar con SQL del mart) |
| Backend | `motor.py` | proyección y Monte Carlo con `numpy`, sin E/S |
| Backend | `palancas.py` | validación, precedencia y resolución de factores |
| Backend | `validacion.py` | backtest con el mismo motor sobre las entradas del mart; ensanchado de rangos |
| Backend | `escenarios.py`, `servicio.py` | repositorio de escenarios (esquema `boveda`), ejecución, duplicado, exportación |
| Backend | `routers/simulador.py` | rutas `/simulador/quantum/*` con `require_module("simulador")` |
| Frontend | `SimuladorQuantum*.tsx`, `lib/quantum*.ts` | pestañas «Escenarios», «Campus» y «Finanzas» |

Hay un solo motor: el backtest corre con el mismo código que se sirve, así que no hay dos implementaciones que puedan divergir. El motor no usa modelos de ML: las tasas son empíricas. La dependencia nueva del backend es `numpy`.

## 3. Definiciones

- **Población:** el pregrado de DAI Neural, es decir, las filas de `neural_mart.snapshot_t3` con `k = 0` (la misma de `vista_historica`). Postgrado, planes especiales y continuidad de estudios quedan fuera.
- **Desenlaces:** cinco, mutuamente excluyentes: `egreso`, `cambio_programa`, `eliminacion`, `dejo_ucn` y `sigue`. Las clases de salida son exactamente las de `vista_historica.clasificar` (más la eliminación académica). Un traslado cuenta como cambio de programa solo donde `programa_traslados.cuenta_abandono`. La interrupción no es salida.
- **Semestre desde el ingreso `j`:** semestres regulares desde la admisión; `j = 1` es el semestre de admisión.
- **Matrícula activa anual:** desde D157 (sección 32), las personas matriculadas en `AAAA10`. Antes de D157, y en las versiones de datos sin el bloque `matriculados`, el stock del primer semestre del año (`AAAA10`) medido **después** de que entra la cohorte nueva y de las salidas de ese semestre (egresos, cambios de programa, eliminaciones y salidas de la UCN). Cuenta, por tanto, a quienes siguen al terminar el primer semestre, no a todas las personas que pasan por el año: el gráfico de flujos suma quienes vienen del año anterior más los ingresos y los traslados entrantes («Personas que pasan en el año»), una cifra mayor (D149). Los flujos del año suman sus dos semestres. Con un horizonte de `H` años el motor da `2H + 1` pasos semestrales desde 202620 (hasta el `AAAA20` del último año), así que cada año proyectado tiene sus dos semestres y solo el año de corte es de medio año (solo 202620). La respuesta informa los semestres de cada año en `periodos_por_anio`, el CSV en la columna `periodos` y la página rotula el año de corte («2026 (solo 2.º semestre)»). Es la definición de DAI Neural, **no** la cifra oficial (SIES), que se cuenta de otra forma.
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

En la interfaz las palancas se llaman "variables" (decisión del 10-12-2026); en el código y en la API siguen como `palancas`.

Cada palanca se aplica **igual a cada carrera del grupo** (la misma variación en %, en pp o en pasos de vacantes; no se reparte un total). Puede aplicarse de inmediato, desde un año o gradualmente entre dos años. En un alcance de grupo la interfaz muestra a cuántas carreras llega cada palanca («N carreras · por carrera») y la matrícula nueva parte en %. En personas, el valor se suma a **cada** carrera del grupo con ingresos base (las que no tienen ingresos no cambian) y el backend rechaza con 422 un valor mayor que el 50 % de los ingresos base de la carrera con menos ingresos del alcance; con los datos de desarrollo, en la UCN ese tope es ±1,5 personas por carrera (la carrera con menos ingresos tiene 3).

| Palanca | Unidad | Rango | Cómo actúa | Tipo |
|---|---|---|---|---|
| Matrícula nueva | % o personas | en %: −50 % a +50 %; en personas: ± el 50 % de los ingresos base de la carrera con menos ingresos del alcance (por carrera) | cambia el tamaño de la cohorte que entra | controlable |
| Vacantes | personas, pasos de 5 | solo los tramos que existen en D131 en al menos una carrera del alcance (`pasos_alcance` en la respuesta de `base`) | matrícula esperada del tramo = vacantes − vacantes sin llenar; la curva se supone estable después de 2027. Los adicionales siguen la trayectoria que D131 predice para ellos (sección 17). En un alcance de grupo (UCN, sede, facultad, varias carreras) solo se mueven las carreras que tienen ese tramo: las que no lo tienen se omiten y sus ingresos no cambian; las omitidas que sí tienen ingresos base se avisan con `vacantes_omitida:<cod>` (agrupado en la interfaz, solo carreras de la vista) y las cerradas, sin ingresos base, se omiten sin aviso. Es un 422 solo si ninguna carrera del alcance tiene el tramo. Una carrera sigue sin poder tener vacantes y matrícula nueva en el mismo año | controlable |
| Retención de primer año | pp | −20 a +20 | escala `eliminacion` + `dejo_ucn` en `j = 1, 2` con un factor que se resuelve por carrera (bisección) para lograr el Δ pp sobre su retención base | supuesto de efecto |
| Salida en años posteriores | % | −50 % a +50 % | multiplica `eliminacion` + `dejo_ucn` en `j ≥ 3` | supuesto de efecto |
| Egreso oportuno | pp | −20 a +20 | escala solo `egreso` en `j ≥ duración nominal − 1` para lograr el Δ pp al plazo nominal + 2 semestres | supuesto de efecto |

- El cambio de programa no se escala: no es una pérdida para la UCN. Lo que deja de salir (o de egresar) pasa a «sigue».
- Si un escalamiento haría que la suma de una fila supere 1, se recorta y la palanca se informa `saturada`.
- **Palancas de tasa apiladas:** cuando varias palancas de tasa actúan sobre las mismas filas, los factores se **multiplican**; no se suman en pp.
- «Vacantes» y «matrícula nueva» sobre la misma carrera y el mismo año se rechazan con HTTP 422.
- Los resultados (matrícula, egresos) son endógenos y nunca se fijan. Las palancas de efecto llevan el aviso «el simulador no sabe qué acción logra este cambio»: no son causales.

## 7. Escenarios guardados

Se crean, editan, duplican, archivan (botón «Archivar» con confirmación, visible solo para el autor o un administrador; no hay DELETE) y exportan a CSV y JSON. Cada uno guarda palancas, alcance, horizonte, semilla, realizaciones, `version_datos` del mart, `version_motor` y, si usa la palanca de vacantes, **una copia de los tramos D131 que usó** (cambio de vacantes y vacantes sin llenar por carrera que se mueve, dentro de `parametros`): el mart de D131 se reescribe sin versiones, así que el escenario se ejecuta sobre su copia. Un escenario guardado antes de existir la copia usa los tramos vigentes y lo avisa. Las ejecuciones sin guardar incluyen en la huella (y en la respuesta, `huella_d131`) un hash de los tramos D131 que usaron; el CSV y el JSON exportados lo llevan. Ejecutar dos veces el mismo escenario da el mismo resultado, porque el mart conserva las versiones anteriores y el resultado se recalcula. Al editar un escenario guardado con una versión de datos anterior, la vista previa usa la vigente y la página avisa que al guardar conserva la suya. El escenario base viene incluido: ingresos de 2026 constantes y tasas actuales constantes.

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

### Solo lo que se sabía en cada origen

> Regla vigente en el código. Rige en la aplicación desde la primera versión de datos generada con ella; las anteriores conservan la regla de la Tarea 6b.

**Problema.** `censurar_en` parte de los episodios finales. Ahí no existe la salida de quien figuraba como salida en el origen y después volvió, así que el origen «sabía» quién iba a volver. En producción eso no se sabe. La validación resultaba optimista en egresos y salidas.

**Regla** (`evaluation/quantum_origen.py`). Para cada origen, el evento de cada episodio se resuelve de nuevo con las reglas de T3 y solo con los estados y títulos de periodos hasta el origen:

- Quien figuraba como salida cuenta como salida, aunque después haya vuelto. Sale del stock y entra en las tasas de salida.
- Las proporciones de matrícula (D157) del origen se cuentan con esos mismos episodios.
- La duración nominal de cada carrera es la de los episodios conocidos en el origen. Dos especialidades de Ingeniería Civil (8553 y 8693) bajaron después de 12 a 10 semestres.
- Lo observado, contra lo que se compara, sigue siendo el registro final.

**La proyección no cambia.** Las tasas, el stock y la huella de producción son idénticos, y la base UCN a 10 años sigue en 12.909,6 (`tests/integration/test_quantum_origen_db.py`).

**Error (WAPE, valor esperado, total UCN).** Datos al 23-12-2026. 202310 se midió en memoria: no está en `ORIGENES`.

| Origen | Egresos, antes | Egresos, ahora | Matrícula, antes | Matrícula, ahora | Salidas, antes | Salidas, ahora |
|---|---|---|---|---|---|---|
| 202010 | 41,2 % | 44,4 % | 7,3 % | 6,5 % | 18,9 % | 20,9 % |
| 202110 | 27,8 % | 35,0 % | 4,7 % | 2,6 % | 18,9 % | 20,6 % |
| 202210 | 24,9 % | 31,7 % | 2,2 % | 0,4 % | 21,7 % | 25,2 % |
| 202310 | 22,2 % | 28,7 % | 0,4 % | 2,1 % | 24,0 % | 31,2 % |

El motor proyecta egresos de menos y salidas de más. En matrícula los dos errores se compensan en parte, así que un error bajo ahí no significa que los flujos estén bien. En 202210 el motor sigue ganando a la persistencia en matrícula y egresos, y no hay aviso.

**Rango probable** (UCN, mitad del ancho como porcentaje del valor esperado):

| Serie | Regla | 2027 | 2028 | 2029 | 2030 | 2031 | 2032 a 2036 |
|---|---|---|---|---|---|---|---|
| Matrícula | antes | ±3,5 | ±6,9 | ±11,3 | ±14,5 | ±20,4 | ±29 |
| Matrícula | ahora | ±5,0 | ±5,2 | ±7,6 | ±11,1 | ±16,5 | ±26 |
| Egresos | antes | ±51 | ±63 | ±70 | ±82 | ±100 | ±101 |
| Egresos | ahora | ±61 | ±75 | ±81 | ±91 | ±103 | ±104 |
| Salidas | antes | ±28 | ±40 | ±55 | ±73 | ±77 | ±77 |
| Salidas | ahora | ±30 | ±50 | ±71 | ±93 | ±93 | ±94 |

En egresos y salidas el extremo inferior se corta en 0, así que el rango no es simétrico en los plazos largos.

**Límites.** (1) La fecha de un hecho es su periodo académico: si un estado se registró tarde, el origen lo ve igual. (2) La separación entre eliminación y salida de la UCN usa el último estado final; no afecta la validación, que compara la suma de las salidas. (3) Las vueltas posteriores a 202610 no se conocen.

## 9. Conciliación con el dato oficial (SIES)

> Esta tabla es del stock de estudios abiertos, la definición anterior a D157. La matrícula vigente y su comparación están en la sección 32.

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

La página muestra la cifra oficial (SIES) del alcance como puntos en el gráfico de matrícula (sin unirlos a la proyección) y en su tabla de datos, y bajo el gráfico la proporción de la matrícula del alcance que está en interrupción al corte (desde D155, en «Cómo leer estos gráficos», bajo los dos gráficos del tablero).

La diferencia grande antes de 2022 se debe a la **truncación por la izquierda**: la población de `snapshot_t3` no incluye las cohortes anteriores a 2015, así que la matrícula previa a 2021 está subestimada. Por eso el backend sirve la historia desde 2022 y el documento trae la serie oficial como referencia. Cifras de la versión de desarrollo `q202612021944` (las de 2016–2026 no cambiaron en las versiones siguientes).

## 10. Lo que no considera y límites conocidos

- **No modela admisión ni demanda** (postulaciones, puntajes, elasticidades), capacidad (secciones, docentes, salas), ni el efecto de una carrera sobre otra. Las finanzas son solo la capa contable de ingresos por arancel (D134, sección 13): sin respuesta de la matrícula al precio. Las vacantes solo usan lo que mide D131.
- **No modela el reingreso.** Una salida es definitiva, como en T3. Cerca del 27 % de las salidas explícitas recientes se reincorporan, y el motor no tiene flujo de reingreso. En producción esos reingresos quedan fuera del stock, así que la proyección probablemente **subestima en torno a 2 %** (≈ 250–300 personas). El backtest lo refleja desde que cada origen usa solo lo registrado hasta su fecha (sección 8): quien figuraba como salida y volvió falta en el stock del origen, igual que en producción.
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

**Límites.** (1) Sin respuesta de la matrícula al precio (etapa 3). (2) Sin morosidad: el saldo se trata como facturado. (3) Solo pregrado: esta capa no trae postgrado, AFD, FBD ni otros ingresos; entran solo en la salud financiera de la UCN (sección 27, D151), con los montos de la planilla. (4) Solo hasta 2024: `reportes_deudas` no tiene 2025 ni 2026 (P119), así que la composición de 2024 se supone estable en todo el horizonte. (5) Una carrera que abrió después de 2024, o cuya celda se suprimió, usa montos de su facultad o de la UCN. (6) P-A y P-B (`17_quantum_datos_docentes_finanzas.md`, sección 5) están sin responder y cambian la lectura del monto que la UCN deja de percibir y del ingreso sin desglose. (7) El rango de ingresos no se validó con años pasados.

## 14. Radiografía del motor (D135)

**Qué hace.** Suma a cada ejecución un bloque opcional `radiografia` que muestra cómo opera el motor en el alcance elegido, con las tasas reales de la versión de datos, base contra escenario. No reemplaza la metodología escrita. Se calcula en `ejecutar` (hereda caché, auditoría y palancas); no hay ruta nueva. La interfaz lo muestra como «Cuántos siguen y cuántos salen en cada semestre» (antes «Cómo opera el motor en este alcance»), en la sección «El recorrido de una generación» (sección 29), junto a la radiografía de ingresos.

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

**Vista «Porcentajes» (10-12-2026; hoy se llama así en el selector).** El antiguo «Por cada 100» de la interfaz se muestra como porcentajes, para evitar confusión: cada cantidad de personas es un porcentaje de los ingresos base del año de referencia (la cohorte normalizada de 100 ingresos se lee 1 a 1: 49,7 es «49,7 %»), cada monto es un porcentaje del arancel facturado de la base (base = 100 %) y las diferencias van en puntos porcentuales («+2,5 pp»). La tira de composición del arancel también va en porcentajes. El contrato del servidor no cambia (solo frontend); el modo «Cantidades» (antes «Ingresos reales») sigue en personas enteras y M$.

### Radiografía de ingresos (D135, ampliación)

**Qué hace.** Dentro de `radiografia` se agrega `ingresos` (`RadiografiaIngresos`), que muestra cómo se forma el ingreso por arancel de la **misma cohorte normalizada de 100 ingresos**, base contra escenario. Es `null` cuando el mart de ingresos no está cargado (`finanzas` es `null`). No hay ruta nueva ni cambio de versión: `VERSION_MOTOR` sigue en 1.4.0 (aún sin publicar) y las cifras de matrícula de una semilla no cambian (hay pruebas que lo comparan).

**Cómo se calcula** (`radiografia.py`, numpy puro). Para cada carrera del alcance con ingresos base, el ingreso del semestre `j` es `siguen_j(carrera) × monto anual facturado por estudiante de la carrera ÷ 2`, por pagador, y se suman las carreras. Los montos son los de `servicio._finanzas` en la **última fila proyectada** (año de referencia): la base usa `montos_por_estudiante` con `AjustesFinanzas` neutro y el escenario el `AjustesFinanzas` resuelto. La base usa la trayectoria de la cohorte base y los montos base; el escenario, la trayectoria del escenario y los montos del escenario; así se ven tanto las palancas de matrícula (por `siguen`) como las de finanzas (por los montos). Las carreras recorren su camino propio (`_siguen_programas`); nada por carrera se devuelve.

**Qué trae.** Por semestre: `ingreso_base` e `ingreso_escenario` por pagador de ingreso (orden de `PAGADORES_INGRESO`), `no_percibido_base` y `no_percibido_escenario` por pagador no percibido (orden de `PAGADORES_NO_PERCIBIDO`: brecha de gratuidad absorbida por la UCN y rebajas propias), `ingreso_escenario_total` y el rango `ingreso_p5` / `ingreso_p95` del total del escenario, con los mismos sorteos de parámetros que la radiografía del motor (solo incertidumbre de las tasas). Totales: `ingreso_total`, `no_percibido_total`, `ingreso_por_semestre_matriculado` (ingreso total ÷ `semestres_matriculados`) y `por_pagador`, cada uno base y escenario.

**Unidades.** Millones de pesos del año base de los montos (`unidad`: «M$ de 2024, facturado»): monto **facturado, no recaudado**, sin ajuste por inflación. Lo que la UCN deja de percibir (gratuidad absorbida y rebajas propias) va aparte, nunca dentro del ingreso. Por semestre, ingreso + no percibido = `siguen` × arancel facturado de la carrera ÷ 2 (hay una prueba).

**Avisos:** `monto_constante_por_semestre` (el monto por estudiante no varía con `j`: **no** se modela la pérdida de gratuidad pasada la duración nominal), `montos_de_facultad` (alguna carrera del alcance usa los montos de su facultad o de la UCN por no tener propios), `cambio_programa_sale_de_la_vista`.

**Límites.** (1) Una sola cohorte, como la radiografía del motor. (2) El monto por estudiante es el del último año proyectado y el mismo en todos los semestres. (3) El rango es solo de las tasas, no de los montos. (4) Es monto facturado: no considera morosidad ni recaudación.

### Cómo se muestran las cifras: «Porcentajes» / «Cantidades»

Las dos tarjetas de radiografía (motor e ingreso por arancel) tienen un selector compartido de dos botones, **«Porcentajes»** (la cohorte normalizada de 100 ingresos, como antes; en D135 se llamaba «Por cada 100») y **«Cantidades»** (por defecto; en D135 se llamaba «Ingresos reales», nombre que se cambió porque «ingresos» se confunde entre estudiantes nuevos y dinero). Desde D154 el selector está en el título de la sección «El recorrido de una generación» y rige las dos tarjetas. El backend agrega a `radiografia` el campo `ingresos_reales_base` = suma de los ingresos base de las carreras del alcance en el año de referencia (las que tienen ingresos base); no cambia ninguna otra cifra y `VERSION_MOTOR` sigue en 1.4.0. Todo lo que cuenta personas o pesos es lineal en el tamaño de la cohorte, así que el frontend lo multiplica por `ingresos_reales_base / tamano_cohorte_base` (`escalarRadiografia`, función pura en `quantumRadiografia.ts`): quienes siguen y su rango, salidas, totales, quienes restan, `tamano_cohorte_*` y todos los M$ del bloque `ingresos`. No se escalan las tasas, el histórico en riesgo (`n_riesgo`, `pocos_casos`), los avisos ni el ingreso por semestre matriculado (un cociente). En «Cantidades» las personas se muestran sin decimales y los textos nombran la «cohorte de N ingresos proyectados para AAAA». **Sigue siendo una sola cohorte** (la que ingresa en el año de referencia), a su tamaño real: no es la matrícula total ni mezcla cohortes de otros años. La tira «Composición del arancel facturado (%)» son proporciones y no cambia.

## 15. Tablero de Escenarios (D136)

**Qué cambió.** Solo la disposición de la pestaña «Escenarios»; ningún cálculo. Antes medía unas 10 pantallas a 1440 × 900: las palancas terminaban en la pantalla 2,4, la tabla por facultad y carrera (76 filas) empujaba los flujos y las cohortes a la pantalla 9,4 y once avisos casi iguales ocupaban media pantalla. El objetivo es verlo todo a simple vista: resumen y las dos radiografías sin bajar y el escenario completo en no más de 3 pantallas con las pestañas de detalle.

**Disposición (de arriba abajo).**

1. **Encabezado:** alcance, horizonte, escenario, nombre y guardar, duplicar, exportar en una sola franja compacta, con **un** aviso plegable que agrupa lo repetido por carrera («11 carreras usan montos de su facultad o de la UCN», «N carreras con la cobertura de gratuidad limitada», «N carreras donde el cambio pedido no se logra por completo»; al abrirlo muestra la explicación y los códigos). Junto a él va un **segundo aviso plegable** («3 notas del método ▾») con las notas que solo informan cómo leer las cifras (matrícula no oficial, rango ensanchado, horizontes validados, supuesto de efecto, reglas contables; `separarNotas`); sigue visible bajo el encabezado todo lo que pide atención (errores, palancas saturadas, aviso de validación, escenario guardado con versión anterior). La introducción es de una línea. Los dos avisos plegables van en la fila del título de la página, a la derecha de «Escenarios de matrícula» (abiertos, su lista ocupa todo el ancho bajo el título; en pantallas angostas bajan bajo él), de modo que la barra de escenario queda en una sola fila.
2. **Riel de palancas** (izquierda, `position: sticky` con su propio desplazamiento: alto máximo = la ventana menos el encabezado): grupos «Matrícula» (matrícula nueva, vacantes), «Tasas» (retención de primer año, salida posterior, egreso oportuno) y «Finanzas» (arancel, cobertura de gratuidad, becas propias). Se conservan rangos, validaciones, avisos de saturación (también agrupados) y etiquetas accesibles. Bajo 1024 px el riel pasa a ser un panel plegable sobre los resultados, con el número de palancas activas en su botón.
3. **Resumen** (siempre arriba de los resultados): matrícula del último año, egresos acumulados, y —solo con datos de ingresos— ingreso por arancel y monto no percibido del último año, cada uno de la base al escenario con su diferencia y porcentaje (`tarjetasKpi`, con cifras que ya trae la respuesta). La línea «Calculando…» tiene su espacio reservado: no mueve el diseño.
4. **Fila principal** (desde D154 va al final de la pestaña, bajo el detalle, como la sección «El recorrido de una generación»; ver la sección 29): «Cuántos siguen y cuántos salen en cada semestre» (antes «Cómo opera el motor en este alcance») y «Cuánto paga esa generación y quién lo paga» (antes «Cómo se forma el ingreso por arancel»), lado a lado desde 1280 px y apiladas bajo ese ancho; mismas medidas y misma gramática (una columna por semestre; arriba lo que sigue o se percibe, abajo lo que sale o se deja de percibir; escenario relleno, base punteada, rango 5–95 %). Las columnas se ajustan al ancho disponible. Cada tarjeta mide ≤ ~600 px con un dibujo de unos 250 px de alto (título y leyenda en una línea cuando cabe) y ambas tienen la misma altura; las cifras van en una sola fila (desde D154 solo las que la frase de lectura no dice) y la leyenda es en línea, en dos filas a lo más (motor: quienes siguen y los cuatro desenlaces / base y, solo si se dibujan, rango, semestre de una variable y semestres con pocos casos; ingreso: quién paga con «Base y rango 5–95 %» al final / lo no percibido; `leyendaMotor`, `leyendaIngresos`). El pie, la explicación del rango, los avisos y las tablas accesibles van en el desplegable de cada tarjeta. Los títulos de los ejes ya no comparten fila con las marcas ni con los números de semestre (`ubicacionEjes`: el de abajo va en el margen inferior).
5. **Segunda fila:** «Matrícula activa por año» e «Ingreso por arancel, según quién paga» (antes «Ingreso por pagador»), lado a lado con la misma altura de gráfico.
6. **Detalle en pestañas** (lista de pestañas accesible, solo se dibuja la elegida): «Flujos del año» y «Cohortes» (ambas con la **línea de tiempo**, que antes estaba al final de la página y es lo que elige el año de esos dos gráficos), «Por facultad y carrera» (las 10 con más diferencia absoluta frente a la base, con filtro de texto y «Ver todas») y «Datos y avisos» (impacto frente a la base, cifras del ingreso del último año y metodología y validación). Nada se quitó: cada tabla y cada cifra de antes sigue a un clic.

**Lógica pura probada** (`frontend/src/lib/quantumTablero.ts`, `quantumRadiografiaIngresos.ts`): tarjetas del resumen, agrupación de avisos, filtro y orden de la tabla por facultad y carrera, grupos de palancas, geometría y tablas de la radiografía de ingresos. La paleta de pagadores es una sola (`COLOR_PAGADOR`, en `quantumGraficos.ts`) y la comparten «Ingreso por pagador» y la radiografía.

**Compactación de la primera pantalla y cascada de ingresos (solo frontend, sin cambio de cifras).** (1) La barra de alcance y escenario es una sola fila (alcance, horizonte, escenario, nombre, Guardar, Duplicar, Exportar CSV/JSON) con los avisos plegables en la misma fila cuando caben; la línea «Guarde el escenario…» pasó a un `title` y a una descripción accesible de los botones deshabilitados. (2) En cada radiografía, las cuatro tarjetas son una sola línea de cifras («Egresan 49,7 → 49,7 · …»; desde D154 la del motor trae solo los semestres matriculados, porque la frase de lectura da el resto) con la diferencia solo donde es distinta de 0, con su signo y un color por signo; los totales también están en una tabla accesible (`lineaCifras`, `tablaTotales`). (3) «Cómo se forma el ingreso por arancel» deja de ser un gráfico de columnas por semestre y es un **flujo** (diagrama de Sankey dibujado a mano en SVG, `quantumFlujo.ts`) de la cohorte de 100 ingresos con todos los semestres sumados: a la izquierda el arancel facturado (ingreso + no percibido) y a la derecha sus destinos, de arriba abajo Gratuidad (Estado), Pago del estudiante y su familia, Otros beneficios sin desglose, FSCU, CAE, Becas externas y un único nodo «No percibido por la UCN» (suma de gratuidad absorbida y rebajas propias; su desglose va a la tabla). Los destinos que valen 0 en la base y en el escenario se ocultan; los menores de 1,5 % del facturado tienen un alto mínimo de 2 px y, si dos etiquetas chocarían, se unían en «Otros (n)» (desde D154 cada destino lleva la suya y el dibujo crece). Las cintas llevan el color del pagador (`COLOR_PAGADOR`) al 35 % y el no percibido un tono cálido aparte; el alto escala al escenario y la base se ve como una marca punteada en cada nodo, con la diferencia en M$ y % cuando es de 0,05 M$ o más. Debajo, la tira **«Composición del arancel facturado (%)»** (en D135 «Por cada $100 facturados»): una barra de 100 % con el mismo orden y colores (enteros que suman 100 por mayor resto) y, solo si alguna parte difiere 0,5 puntos o más de la base, una segunda barra fina «Base»; si no, la nota «base y escenario: misma composición». La tabla plegada trae el flujo (destino, base, escenario, diferencia, con las cinco partes de lo no percibido por separado) y las tablas por semestre. (3b) **Disposición de las dos radiografías:** el gráfico va directamente bajo el encabezado de la tarjeta (título y leyenda compacta) y la línea de cifras («Egresan 49,7 → 49,7 · …») queda **debajo** del gráfico, visible y fuera del desplegable; así ambos gráficos terminan dentro de la primera pantalla a 1440 × 900 (el del motor mide 250 px; el flujo, hasta 220 px, más la tira). (4) Las palancas del riel son deslizadores (`input type="range"`) con el mismo rango, paso y límites que el campo numérico (que queda al lado como valor editable), marca en el 0, botón «0» para restablecer y, en vacantes, un deslizador sobre el índice de sus tramos; la recalculación sigue con la espera de 400 ms y la cancelación de la petición anterior, así que arrastrar no lanza una petición por píxel. «Aplicación» es una sola línea y solo agrega los años si el modo no es inmediato. El riel mide hasta 20 rem.

**Límites.** (1) La línea de tiempo no configura una palanca: elige el año de los flujos y las cohortes; el modo de aplicación de cada palanca (desde el primer año, desde un año o gradual) ya está junto a su palanca y se despliega al activarla. (2) Medidas de pantalla comprobadas por el responsable en el navegador, no por pruebas automáticas.

## 16. Quantum en Pages: núcleo sin base de datos y paquete JSON (D137)

**Qué se separó.** El cálculo ya no depende de la base de datos. `quantum/nucleo.py` contiene las funciones puras: `base(insumos, tipo, valor)`, `ejecutar(insumos, esc, *, vacantes_d131=None, d131_vigente=False, cancelada=...)`, `validacion(insumos)`, `exportar_json(esc, resultado, vacantes_d131=None)` y `exportar_csv(esc, resultado, hoy=None)`, más sus cachés en proceso (proyecciones, sorteos de parámetros y resultados). Trabajan sobre `Insumos(version_datos, paquete, vacantes, fin, bt)`: la versión, el paquete del mart, los tramos de vacantes D131 por carrera, los montos de ingresos (o `None`) y el backtest. Su cadena de importaciones solo llega a numpy y pydantic (una prueba lo verifica con SQLAlchemy, la configuración, los esquemas de autenticación y el repositorio bloqueados): es el mismo archivo que corre el navegador con Pyodide.

**Qué queda en el servidor.** `quantum/servicio.py` carga los `Insumos` desde la base (`datos.cargar`, `datos.cargar_finanzas`, `repository.simulador_vacantes`, `validacion.cargar_backtest`), llama al núcleo y agrega lo que el navegador no tiene: la auditoría con falla cerrada, la marca `version_vigente` y los escenarios guardados. `quantum/identidad.py` guarda la huella de la corrida (antes en `escenarios.py`, que sigue reexportándola) para que el núcleo no importe SQLAlchemy. `datos.py` importa SQLAlchemy solo al leer la base.

**El paquete.** `quantum/serializacion.py` convierte `Insumos` en JSON estricto (`insumos_a_json`) y de vuelta (`insumos_de_json`), de forma exacta: arreglos de numpy con su `dtype` y forma, decimales de 64 bits exactos, tuplas distintas de listas, claves enteras, y NaN e infinitos escritos como marcas explícitas (JSON no los tiene). Claves de primer nivel: `formato` (versión del diseño, hoy 1), `version_motor`, `version_datos`, `paquete`, `vacantes`, `finanzas` y `backtest`. El lector rechaza un paquete con otro `formato` u otra `version_motor`. No se usa pickle.

**Cómo llega al navegador.** `GET /simulador/quantum/paquete` (mismo acceso que las demás rutas de Quantum; `Cache-Control: private, no-cache` y `ETag` para revalidar con 304) entrega el paquete de la versión vigente. El exportador `scripts/publicar_warehouse_simulador.py` lo guarda en el warehouse junto con Vacantes y wh-api lo sirve con la clave. El paquete trae códigos de carrera y conteos agregados, ninguna persona; la revisión de claves de identidad del exportador se aplica igual que a Vacantes.

**Límites.** Una versión del motor distinta entre el paquete y el código del navegador se rechaza (hay que volver a publicar tras cambiar `VERSION_MOTOR`). Al guardarse como `jsonb` en el warehouse, Postgres puede reordenar las claves de los objetos y no conserva el cero negativo; ninguna cifra del cálculo depende de ello, pero la prueba de igualdad bit a bit contra el backend debe repetirse con el paquete ya servido por wh-api.

## 17. Trayectoria de los adicionales de vacantes (D138)

**Qué cambia.** Antes, los adicionales de una variable «vacantes» solo sumaban a la cohorte (`vacantes − vacantes sin llenar`) y seguían las tasas promedio de la carrera. Ahora la cohorte mezcla dos trayectorias: los ingresos base con las tasas de la carrera y los adicionales con la curva que D131 predice para su tramo. Es el motor 1.5.0; el diseño y las cifras que lo motivan están en `docs/superpowers/specs/2026-12-10-quantum-vacantes-puntaje-design.md`.

**Método** (`quantum/mezcla.py`, llamado por `palancas.resolver` al final, después de todas las variables de tasa):

1. De cada tramo se toma, por año, `siguen`, `egresados` y `salidas` esperados, divididos por `n` (personas efectivas): la supervivencia `S_d(u)` y los acumulados de egreso y salida, en `u = 2, 4, …` semestres (el año *Y* es `u = 2(Y − 2027) + 2`), hasta el horizonte del tramo. Un tramo de cierre trae cambios negativos: su valor absoluto es la trayectoria de quienes salen.
2. Los semestres impares reparten el riesgo del año en partes iguales (la supervivencia es la media geométrica de sus vecinas).
3. Para la cohorte de un año con `N_b` ingresos base y `Δ` adicionales, la supervivencia objetivo es `S(u) = (N_b·S_q(u) + Δ·S_d(u)) / (N_b + Δ)`; `S_q` sale del propio motor, con las tasas esperadas y las demás variables ya aplicadas. Con varias variables de vacantes sobre la misma cohorte, los `Δ·S_d` se suman.
4. El riesgo objetivo de cada semestre es `1 − S(u)/S(u−1)` contra la trayectoria ya lograda (si un semestre se recorta, el error no se arrastra). Se reparte entre egreso y salidas con la parte de egreso del flujo esperado de la mezcla: los ingresos base conservan el reparto del motor y los adicionales usan el de D131 (egresados frente a salidas del año). El egreso recibe un factor y `cambio_programa`, `eliminacion` y `dejo_ucn` comparten otro, de modo que se conserva el reparto del motor entre las tres salidas.
5. Los factores se multiplican en `Ajustes.mult[s, p, j, k]` solo en las celdas `(entrada + j, j)` de esa cohorte, donde `entrada` es el semestre AAAA10 en que entra. Un factor a menos de 1e-12 de 1 se fija en 1: con `Δ = 0`, o con una curva igual a la del motor, el resultado es idéntico bit a bit al de 1.4.0.

**Orden de composición.** Primero las variables de retención, salida posterior y egreso oportuno (que escriben `mult`), después la mezcla, que multiplica encima. Como `S_q` ya incluye esas variables, el resultado final es la mezcla de la supervivencia con las demás variables aplicadas.

**Límites del cálculo.** Más allá del horizonte de la curva de D131 y en el último `j` del motor (que reúne varias cohortes) no hay multiplicador. Las cohortes de 2028 en adelante reutilizan la curva de 2027. Una celda es de todas las personas de esa carrera en ese `j` y ese semestre, así que quienes llegan por cambio de programa a esa cohorte reciben el mismo multiplicador. El cálculo usa tasas esperadas y es determinista por escenario: todas las realizaciones usan los mismos multiplicadores. Un riesgo objetivo fuera de [0, 1], o un semestre sin eventos que escalar, se recorta y se avisa con `saturada:<cod>`.

**Escenarios guardados y paquete.** El paquete JSON de Pages ya llevaba los tramos completos de D131 (con `anios`), así que su forma y su `formato` (1) no cambian; el paquete anterior se rechaza solo porque `VERSION_MOTOR` pasó a 1.5.0. La copia fija de los tramos de un escenario guardado ahora conserva, además de `delta` y `vacantes_sin_llenar`, `n` y los resultados anuales de cada tramo (`TramoD131`). Un escenario guardado antes de D138 no tiene esa curva: se calcula sin la mezcla y avisa con `vacantes_sin_trayectoria`.

**Radiografía.** La radiografía (D135) lee un multiplicador por `j` del último año; la mezcla pertenece a una cohorte, así que la radiografía se calcula sin ella y muestra de «vacantes» solo el cambio en el número de ingresos.

**Supuesto declarado** en cada corrida con vacantes: «Quienes entran por vacantes adicionales siguen la trayectoria que D131 predice para ellos (postulantes de la lista de espera, admisión 2026); su validación es débil: ninguna carrera llega a 30 personas en ese grupo.» El rango de Monte Carlo no incluye el error de la curva de D131 (semiancho de D129).

**Pages.** Hay que volver a publicar el paquete (`scripts/publicar_warehouse_simulador.py`) y reconstruir Pages (forzar el workflow: `pages.yml` no se activa con cambios en `backend/`). Si se publica el paquete sin reconstruir Pages, el navegador lo rechaza por versión del motor.

## 18. Escenarios históricos y rango observado (D139)

**Qué cambia.** Las variables de efecto (retención de primer año, salida posterior, egreso oportuno) se movían a mano. Ahora el descriptor de cada una trae la **tasa base** del alcance y la **franja** que la UCN recorrió, y las dos primeras aceptan una **referencia** histórica por carrera. Es el motor 1.6.0; el diseño está en `docs/superpowers/specs/2026-12-10-quantum-escenarios-historicos-design.md`.

**Agregado anual (Redes).** `evaluation.quantum_tasas.historia` usa las filas de `exposicion` desde `PRIMER_PERIODO` hasta `CORTE` y las mismas clases que las tasas, sin contracción. Por carrera y por facultad:

- `cohortes`: por año de ingreso (admisiones de AAAA10 y de (AAAA−1)20; una cohorte cuyo primer semestre es anterior a 201510 queda fuera), `n` (personas en riesgo en el primer semestre), `retencion` (1 − salida acumulada de eliminación y salida de la UCN en `j = 1, 2`, con riesgos competitivos como `_curva`; `null` si el segundo semestre aún no se observa) y `egreso_oportuno` (egreso acumulado hasta duración + 2, solo si ese semestre es anterior al último periodo, que queda fuera como en D133).
- `salida`: por año calendario con sus dos semestres observados, `n_riesgo` y `tasa` (riesgo de eliminación o salida de la UCN en `j` de 3 a duración + 2, **estandarizado por `j`** con la mezcla de personas en riesgo de la ventana). Solo cuentan los años en que la cohorte más antigua ya cubre todos esos `j` (el mart parte con la cohorte 2015: los primeros años solo tienen semestres tempranos, con más salidas, y no son comparables); la facultad usa la mayor duración de sus carreras. Corrige un sesgo medido con datos reales (2016 daba +96 %).
- `agrupada`: `n`, `retencion`, `egreso_oportuno`, `salida_posterior` (con los mismos pesos por `j`) y `n_riesgo` sobre la ventana del motor (`VENTANA`), para comparar año con año con la misma fórmula.

Una cohorte o año con menos de 30 personas conserva su conteo pero no publica la tasa. La facultad suma los conteos de sus carreras (retención, salida posterior); su egreso oportuno es el promedio de sus carreras ponderado por ingresos, porque cada carrera tiene su duración. Va como una fila más (`cod_programa = 'historia'`) de la versión en `neural_mart.quantum_tasas`; solo agregados. Para agregarla o reemplazarla en una versión que ya existe, sin recalcular las tasas: `python -m evaluation.quantum_documento --solo-historia <version_datos>` (lee `DEV_*`, escribe una fila con `ON CONFLICT DO UPDATE`).

**Desviación (núcleo, `quantum/historia.py`).** Para cada año: retención y egreso oportuno, `anual − agrupada` en puntos; salida posterior, `(anual / agrupada − 1)·100` en %, la unidad de la variable. Así el motor aplica la desviación sobre su propia base y no choca con la tasa suavizada. Un año con menos de 30 personas no cuenta; una carrera con menos de 3 años válidos usa las desviaciones de su facultad.

**Referencias (solo retención y salida posterior).** `mejor` (retención: la desviación más alta; salida: la más baja), `peor` (lo contrario) y `reciente` (promedio de los últimos 3 años válidos). Los años 2020 y 2021 no entran en las referencias, pero sí en la franja, marcados `pandemia`. La variable acepta `referencia: "mejor" | "peor" | "reciente"`: con ella `valor` se ignora y cada carrera del alcance recibe su propio valor, que se aplica con la mecánica de siempre (`_resolver_f` por carrera en retención; un factor por carrera en salida posterior). Es un error usarla en otra variable o si el paquete no trae historia. Una carrera sin ningún año utilizable no se mueve y avisa con `referencia_sin_historia:<cod>`. La huella (`identidad.huella`) incluye `referencia`; un escenario sin ella conserva su huella y su forma guardada (no se vuelca la clave vacía).

**Descriptor.** Para las tres variables de efecto: `base` (en %, de las tasas del propio motor con `f = 1`, ponderada por ingresos base del alcance; la salida posterior es el riesgo de salida por semestre, ponderado por las personas esperadas en cada semestre entre el tercero y duración + 2) e `historico` (`minimo`, `maximo`, `desde`, `hasta`, `anios` [`anio`, `valor`, `pandemia`], `poco_firme` —verdadero en egreso oportuno— y `referencias` [`mejor`, `peor`, `reciente`; `null` en egreso oportuno]). La desviación del alcance en un año es el promedio de las carreras ponderado por ingresos base. Ambos son `null` si el paquete no trae historia (`base` se calcula igual).

**Aviso.** Un valor manual distinto de 0 fuera de [`minimo`, `maximo`] de la franja del alcance de la variable agrega `fuera_de_lo_observado:<tipo>`. No bloquea.

**Paquete.** `Paquete.historia` (`null` sin ella) viaja en el JSON del paquete; un paquete anterior sin esa clave se carga con `historia = None` y da los mismos resultados. El `formato` sigue en 1; el paquete de 1.5.0 se rechaza por `VERSION_MOTOR`. El módulo nuevo `historia.py` debe estar en la lista de archivos de `frontend/scripts/quantumPy.cjs`.

**Límites.** El egreso oportuno tiene pocas cohortes maduras y sus tasas cambiaron después de 2022 (D133): su franja es la menos firme y no tiene referencias. «Mejor año» se elige por variable, así que retención y salida pueden venir de años distintos: es una cota, no un año que haya ocurrido. El rango de Monte Carlo no mide la incertidumbre de la referencia.

**Pages.** Orden: (1) ejecutar `--solo-historia` sobre la versión vigente; (2) publicar el paquete (`scripts/publicar_warehouse_simulador.py`, `wh-api` no cambia); (3) reconstruir Pages, porque un paquete y un motor de versiones distintas se rechazan.

## 19. Barrido: dónde rinde un cambio (D140, parte B)

**Qué hace.** `nucleo.barrido(insumos, solicitud, *, cancelada, progreso)` responde «¿en qué grupo rinde más este cambio?». Toma una variable sin alcance y la aplica, de a un grupo, sobre la base. Corre igual en el backend y en el navegador (Pyodide). Es una función nueva: no cambia el formato del paquete ni ningún resultado calculado, así que `VERSION_MOTOR` sigue en 1.6.0.

**Petición** (`SolicitudBarrido`): `alcance_vista`, `horizonte_anios`, `palanca` (`tipo`, `valor`, `unidad`, `aplicacion`, `referencia` opcional; un `alcance` enviado se ignora), `agrupar_por` (`facultad` o `carrera`), `realizaciones` (100 por defecto; entre 20 y 500) y `semilla`, y `grupos` opcional (ver abajo).

**Grupos.** Las facultades (o unidades) distintas del alcance de la vista, por nombre, o sus carreras, por facultad y código; hasta `MAX_GRUPOS_BARRIDO` = 100 (las 61 carreras caben). Un grupo de facultad contiene solo las carreras que están dentro de la vista.

**Lotes.** `grupos` (claves de facultad o códigos de carrera, según `agrupar_por`) ejecuta solo esos grupos, en el orden canónico; una clave desconocida es un error con `campo = "grupos"`. Con la misma semilla y realizaciones, los lotes dan exactamente las filas de la llamada completa, así que el navegador puede llamar al barrido de a pocos grupos, mostrar el avance y cancelar entre lotes. La respuesta trae siempre `grupos_todos` (`grupo`, `nombre`, `facultad`, `n_carreras`, en orden canónico), aun con un subconjunto; `grupos = []` no corre nada (ni la base) y solo entrega esa lista. La base queda en la caché entre lotes.

**Cálculo.**

- La base se proyecta una vez, con la misma semilla y los mismos sorteos de parámetros que `ejecutar` (comparten caché).
- Por grupo se resuelve **solo esa variable**, aplicada a las carreras del grupo, y se proyecta con los mismos sorteos (números aleatorios comunes). La proyección de cada grupo no se guarda en la caché, para no desplazar a la base.
- Las diferencias se agregan sobre **toda la vista**, no solo sobre el grupo, de modo que cuentan los traslados hacia otras carreras. Son valores esperados.
- Con la misma semilla y las mismas realizaciones, las cifras de un grupo son las de una `ejecutar` con la variable en las carreras del grupo y sin otras variables.
- Las variables contables (arancel, gratuidad, becas) no se admiten: no cambian la matrícula.

**Respuesta** (`ResultadoBarrido`): versiones (`version_datos`, `version_vigente`, `version_motor`), `semilla`, `realizaciones`, `horizonte_anios`, `anios`, `anio_final`, `agrupar_por` y `filas`. Cada fila (`FilaBarrido`):

| Campo | Contenido |
|---|---|
| `grupo`, `nombre`, `facultad`, `n_carreras` | Código de la facultad o de la carrera, su nombre, su facultad y cuántas carreras del alcance tiene |
| `ingresos_base` | Ingresos base del grupo (la última cohorte observada, que el motor repite cada año) |
| `delta_matricula` | Δ matrícula del último año proyectado |
| `delta_egresos` | Δ egresos acumulados en el horizonte |
| `delta_ingreso` | Δ ingreso por arancel del último año; `null` sin datos de ingresos |
| `por100_matricula`, `por100_egresos`, `por100_ingreso` | Lo mismo por cada 100 ingresos base del grupo; `null` si el grupo no tiene ingresos base |
| `motivo` | `null`, o por qué no aplica: `sin_tramo_vacantes`, `sin_ingresos_base`, `fuera_de_tope`, `referencia_sin_historia` (en esos casos las cifras son `null`) |
| `avisos` | Avisos del grupo (`saturada:<cod>`, `vacantes_omitida:<cod>`, `referencia_sin_historia:<cod>`, `fuera_de_lo_observado:<tipo>`) |

Una variable de tasa en un grupo sin ingresos base sí tiene cifras (el grupo conserva matrícula), pero no tiene cifras por cada 100.

**Errores.** Una petición inválida falla antes de calcular, con `ErrorPalanca` (422 en la ruta), con los mismos mensajes que `ejecutar`: valor fuera de rango, unidad, aplicación, `referencia` sin historia en el paquete o en otra variable, alcance inexistente, realizaciones fuera de 20–500, variable contable o más de 100 grupos. `cancelada()` se consulta antes de cada grupo (`EjecucionCancelada`, 499) y `progreso(hechos, total)` se llama después de cada uno, para la barra de avance del navegador.

**Ruta.** `POST /simulador/quantum/barrido` (mismo acceso que `ejecutar`). Se audita una fila por entrega, con una huella de la petición (`identidad.huella_barrido`), y si la auditoría falla no se entrega.

**Costo.** Es lineal en los grupos. Medido con un paquete sintético de 61 carreras, 8 facultades y 14 tramos, con horizonte de 10 años, sin ingresos y en un solo hilo: 0,40 s por grupo con 100 realizaciones (24,6 s por carrera, 3,5 s por facultad) y 0,81 s con 200. Con los hilos por defecto del motor (32 núcleos): 0,12 s por grupo.

**Pages.** El worker de Pyodide recibe un mensaje nuevo que llama a `nucleo.barrido`; no hay cambio de paquete ni de `wh-api`, y no hace falta volver a publicar datos. Basta reconstruir el frontend.

## 20. Titulación y salidas por tipo (D141)

**Versión del motor:** 1.7.0 (antes 1.6.0). El paquete no gana datos (`prop_titulo` y la separación de salidas ya viajan en él), pero sube de versión: hay que volver a publicarlo y reconstruir Pages.

**Titulación.** `tipo = "titulacion"`, unidad `pp`, `valor` entre −20 y +20. `resolver` no toca `mult`: entrega `Ajustes.titulacion[s, p]`, los puntos que se suman a `prop_titulo[p]` para los egresos del semestre `s` (según el año del egreso y la aplicación de la variable). `_titulados` usa `clip(prop_titulo + titulacion/100, 0, 1)` por semestre de egreso, de modo que la matrícula, los egresos, los ingresos y la radiografía no cambian. Con ajuste 0 el resultado es idéntico bit a bit. Las variables repetidas o con alcances que se cruzan en una carrera suman sus puntos antes de limitar.

- **Saturación:** si la suma lleva la proporción bajo 0 o sobre 100 % en alguna carrera se emite `saturada:<cod>` (el aviso que ya existe).
- **Medible:** sin titulados medibles en la vista (proporción ponderada por egresos menor que 80 %), `ejecutar` deja fuera la variable solo en esa vista, con el aviso `titulacion_omitida`, y calcula las demás (hasta el 28-12-2026 rechazaba el escenario completo: con la titulación puesta para toda la UCN no se podía mirar Derecho). `barrido`, que compara esa sola variable, la sigue rechazando con `ErrorPalanca` («Los titulados no se pueden medir en este alcance…»). El descriptor lo informa en `medible`. El motor sigue en 1.10.0: ninguna cifra que ya se entregaba cambia. **Para Pages:** basta fusionar a `main`, porque el navegador ejecuta este mismo núcleo; no hay que publicar datos ni desplegar `wh-api`.
- **Descriptor:** `base` es el porcentaje de egresados que se titula en el alcance (ponderado por los egresos base esperados a 5 años); no tiene historia ni referencias.
- **Barrido:** `FilaBarrido.delta_titulados` suma los titulados de los años proyectados contra la base; solo se llena con esta variable (`null` en las demás).

**Salidas por tipo.** `Palanca.afecta` (`ambas` | `eliminacion` | `abandono`) solo vale en `retencion_primer_anio` y `salida_posterior`; en otra variable, o junto con `referencia`, se rechaza. Eventos que mueve: `ambas` → (2, 3) eliminación y abandono; `eliminacion` → (2,); `abandono` → (3,). `_tope_factor`, `_curva`, `_resolver_f` y `_aplicar_factor` reciben los eventos. La meta de retención sigue medida en la salida total (eliminación + abandono); el factor se resuelve solo sobre la salida elegida, y si no alcanza (por ejemplo, +5 puntos solo con eliminación) se aplica el máximo posible con `saturada:<cod>`. El valor de salida posterior es un porcentaje sobre la salida elegida. Con `ambas` el resultado y la huella son los de antes (el campo no se guarda).

- **Descriptor:** `parte_eliminacion` (0–1) es la parte de las salidas que es eliminación en el alcance, sobre los tramos de cada variable (1–2 para retención, desde el 3 para salida posterior), ponderada por la matrícula en riesgo: `Σ stock·eliminación / Σ stock·(eliminación + abandono)` con las tasas medias del motor.
- **Fuera de lo observado:** con `afecta` distinto de `ambas` no se calcula la franja observada (la historia guarda las dos salidas juntas).
- **Barrido:** la plantilla acepta `afecta`.


## 21. Margen de docencia (D142, etapa 2)

**Versión del motor:** 1.8.0 (antes 1.7.0). Sin datos de costos el resultado es el de antes (salvo la versión y la huella que depende de ella). Hay que volver a publicar el paquete y reconstruir Pages, pero **el costo no viaja en el paquete por defecto**: `serializacion.insumos_a_json` lo omite salvo `con_costos=True`, y una prueba comprueba que el paquete por defecto no contiene la palabra `costos` ni sus montos. Desde D145 la DAI autoriza mostrarlo en Pages: el publicador lo incluye con `--con-costos`.

**Qué hace.** Si `quantum_costos` está cargada (etapa 1, migración 044), `ResultadoFinanzas.margen` trae el costo directo y el margen de docencia: ingreso por arancel menos costo directo de las unidades académicas. Sin costos `margen` es `null` y nada más cambia.

**Fórmula** (`quantum/costos.py`, por carrera `p`, año `a` y realización). Con `base` la matrícula de la ejecución base de la MISMA realización y `matrícula` la de la ejecución que se costea:

```
planta[p,a]       = (planta[p] + planta_por_est[p] × base[p,a]) × (1 + planta_pct[a,p]/100)
otros[p,a]        =  otros[p]  + otros_por_est[p]  × base[p,a]
honorarios[p,a]   =  honorarios_por_est[p] × matrícula[p,a] × (1 + honorarios_pct[a,p]/100)
investigacion[p,a] = (investigacion[p] + investigacion_por_est[p] × base[p,a]) × (1 + planta_pct[a,p]/100)
margen = ingreso − (planta + otros + honorarios)     # dentro de cada realización
```

Solo los honorarios siguen a la matrícula del escenario. La planta y los otros gastos propios son fijos; los que una carrera sin datos toma de la tasa de su facultad o de la UCN siguen la matrícula de la base, así una variable de ingreso no los mueve. La investigación es una parte de la planta («de los cuales»): se mueve con la variable de planta y nunca se suma de nuevo. El «margen sin investigación» es ingreso − (costo − investigación) y lo calcula la interfaz; no es un campo.

**Variables nuevas** (contables, como las de ingresos: no tocan `Ajustes`, el stock ni los flujos, y el barrido las rechaza).

| Variable | Rango | Qué mueve |
|---|---|---|
| `planta_academica` | −20 a +20 % | La planta y su investigación |
| `honorarios_hora` | −50 a +50 % | Los honorarios por hora |

- **Alcance:** UCN, sede o facultad. Con `carreras` se rechaza con `ErrorPalanca` («un académico atiende a varias carreras»); el descriptor tampoco las ofrece en una vista de carreras.
- **Calendario y suma:** el mismo de las otras variables contables (`finanzas.acumular`: alcance, `inmediata`/`desde`/`gradual`, suma de las que se cruzan y el mismo error de rango). El año de corte queda siempre en 0.
- **Datos:** una variable de costo exige los dos documentos. Sin ingresos: «No hay datos de ingresos cargados.»; sin costos: «No hay datos de costos cargados.». Se valida en `ejecutar` y al guardar o editar un escenario (`servicio.guardar` y `actualizar`), así no se guarda una variable que no podría correr.
- **Descriptor:** `base` ofrece las dos variables solo con ingresos y costos, y agrega `costos_disponible`.

**Resultado** (`ResultadoMargen`, bandas por año de la suma de cada realización en el alcance de la vista; nunca una resta de percentiles):

| Campo | Contenido |
|---|---|
| `version_costos`, `anio_costos`, `nota` | Versión, año de los montos y la nota «Costo directo de {año} repartido según los ramos que toma cada carrera. No incluye rectoría ni vicerrectorías.» |
| `costo_*`, `margen_*` | Bandas de la base, del escenario y de su diferencia |
| `componentes` | Planta, honorarios y otros esperados por año, base y escenario |
| `investigacion_*` | Esperado por año, dentro de la planta; `null` si el documento no la informa |
| `unidades` | Una fila por facultad y por carrera, en el mismo orden y con los mismos códigos que `ResultadoFinanzas.unidades`: costo, margen e investigación del último año |
| `carreras_sin_datos`, `peso_costos_ajenos` | Carreras de la vista que usan una tasa ajena y tienen alumnos, y su parte (0–1) del costo base esperado del último año |
| `no_asignado` | Solo en la vista UCN: comunes, sin repartir y fuera del modelo (planta + honorarios + otros, sin la investigación) |

`FilaBarrido.delta_margen` es Δ ingreso menos Δ costo del último año sobre la vista (`null` sin ingresos o sin costos). El CSV agrega `costo_directo` y `margen_docencia` por año (como `ingreso_arancel`) y `investigacion` (solo el esperado) cuando se conoce.

**Límites.** (1) En Pages lo ve quien tenga el PIN compartido (D145). (2) No es la rentabilidad de una carrera ni sirve para decidir cierres: cerrar una carrera no elimina su parte de planta. (3) Las cifras por carrera son débiles: con los pesos de otros años, 20 de 49 carreras cambian más de 10 %; las cifras por facultad son más estables. (4) El margen no incluye rectoría, vicerrectorías, postgrado, AFD ni fondo basal; la salud financiera de la UCN (sección 27, D151) los suma desde la planilla «Análisis de Ingresos y Costos» y muestra el resultado de toda la universidad. (5) Montos en pesos del año de costos, sin inflación. Para verlo en Pages basta publicar el paquete con `--con-costos`: el frontend lo muestra cuando el paquete lo trae.

## 22. Vista «Campus» (D143)

**Qué hace.** Muestra los estudiantes y el ingreso por arancel de cada unidad académica sobre el modelo 3D de su sede, año a año. Una columna sobre el edificio de la unidad lleva el valor del escenario y un anillo marca el de la base. La lista de unidades, la ficha y la tabla entregan las mismas cifras sin el mapa. Es una pestaña propia de DAI Simulador, junto a «Escenarios»: las dos comparten variables, escenario y año, y cambiar de pestaña no recalcula.

**Sedes.** La vista abre con «Las dos sedes»: Antofagasta y Coquimbo (campus Guayacán), cada una en su recuadro con su nombre y su total, con la cámara a la misma distancia, así un alto significa lo mismo en los dos mapas. También se puede ver una sola. En pantallas angostas los mapas van uno sobre otro y las etiquetas llevan solo el nombre de la unidad.

**Datos.** `ResultadoEjecucion.campus` (`ResultadoCampus`) trae una fila por sede y facultad, y dentro una por carrera, con cuatro series por año: matrícula e ingreso, base y escenario.

- **Clave:** sede y facultad juntas. «Facultad de Ciencias Jurídicas» existe en las dos sedes y son dos unidades. `finanzas.unidades` agrupa solo por nombre de facultad, así que ahí siguen sumadas.
- **Cobertura:** siempre toda la UCN, aunque el alcance de la vista sea otro.
- **Valores:** la esperanza, sin rango, como `finanzas.unidades`. Sin datos de ingresos, esas series son `null`.
- **Motor:** las cifras existentes no cambian y los insumos del paquete tampoco: esta vista no sube `VERSION_MOTOR` (la versión 1.8.0 es del margen de docencia).

**Lectura.**

| Elemento | Regla |
|---|---|
| Alto de la columna | Proporcional al valor, con una sola escala por medida para las dos sedes, todos los años, base y escenario |
| Color | Azul si sube, naranja si baja, gris si cambia menos de 0,5 %; se satura en 15 % |
| Edificios | Conservan su tamaño: el simulador no modela infraestructura |
| Ingreso | Monto facturado en pesos del año base, no recaudado |
| Ingreso y costo | Dos columnas por unidad con la misma escala: azul para el ingreso y cobre para el costo. La etiqueta lleva el margen, y los edificios van en naranja si es negativo |

**Medida inicial.** La vista abre en «Ingreso y costo», o en «Ingreso por arancel» si no hay costos. «Estudiantes» queda como segunda opción (D148).

**Cambio del margen (D148).** El total de las dos sedes, el de cada sede, las etiquetas del mapa, la lista, la ficha y la tabla dicen cuánto cambia el margen frente a la base del mismo año, en M$ y en porcentaje.

- **Porcentaje:** (margen del escenario − margen de la base) ÷ margen de la base.
- **Cuándo no se muestra:** si alguno de los dos márgenes es negativo o si el de la base es menor que 5 % del ingreso (`MARGEN_MINIMO_PCT`). En esos casos el porcentaje engaña y queda solo el monto.
- **Lectura sin color:** cada cambio lleva flecha y signo.

**Costo y margen por unidad.** Usan el documento de costos de D142 (`quantum_costos`). Sin ese documento, la medida es solo «Ingreso por arancel» y en local un aviso dice que los costos no están cargados.

- **Margen:** ingreso por arancel facturado − costo directo de docencia. No incluye rectoría ni vicerrectorías.
- **Qué costo es:** el de las carreras de la unidad, repartido según los ramos que toman sus estudiantes. No es el gasto propio de la unidad: lo que dicta para otras carreras aparece en ellas.
- **Fórmula:** la de la sección 21, con los valores esperados.
- **Carreras sin costo propio:** sus montos en cero significan «desconocido», no gratis. Usan el costo por estudiante de su facultad o, si no hay, el de la UCN. Su parte fija sigue a la matrícula base en las dos corridas, así una variable no la mueve. La vista las nombra.
- **Por carrera:** el margen queda detrás de «Ver costo y margen por carrera», porque el reparto es menos confiable en carreras con pocos estudiantes.
- **Investigación:** es parte de la planta, no se suma otra vez. Por defecto va dentro del costo; «Ver investigación aparte» divide la columna de costo en dos tramos y muestra el «Margen sin investigación» = ingreso − (costo − investigación). Si el documento de costos no trae el campo `investigacion`, se trata como desconocido y la opción no aparece.
- **Publicación:** `insumos_a_json` omite los costos salvo que se pida `con_costos=True`, y el publicador lo pide solo con `--con-costos` (D145). Una prueba falla si el paquete por defecto trae la palabra «costo». La exportación JSON de un escenario en local sí los incluye.
- **Estado:** el 15-12-2026 se auditó con los costos reales en local: los totales de Campus coinciden con los de Finanzas y con las cifras de control de D142.
- **Igual que Finanzas:** `_campus` aplica al escenario las variables de planta académica y honorarios con las mismas funciones que `_margen` (sección 21). El costo, el margen y la investigación de todas las unidades suman lo mismo que `ResultadoFinanzas.margen` en la vista UCN; una prueba lo comprueba.
- **Una sola casilla:** «Ver investigación aparte» vale para las dos pestañas.

**Edificio de cada unidad.** La tabla está en `frontend/src/lib/campusUnidades.ts` y sale de los nombres de los edificios en OpenStreetMap, no de un registro de uso de espacios. Dos unidades llevan la marca «Ubicación referencial» y la DAI debe confirmarlas:

- **Facultad de Ciencias (Antofagasta):** no hay un edificio con su nombre; se usan los departamentos de Matemáticas y Física.
- **Escuela de Educación Coquimbo:** ningún edificio identificado; la columna está junto a las salas de clases.

Los dos institutos de Ciencias Religiosas no tienen columna (0 y 1 estudiantes al corte) y aparecen solo en la tabla.

**Modelos.** `frontend/public/campus/{antofagasta,coquimbo}.glb` vienen del visor «Sedes 3D» de la Torre de Control. `frontend/scripts/campus/preparar-modelos.mjs` quita las capas que no se dibujan, la textura del suelo y las notas internas; solo deja la capa, el id de OpenStreetMap y el nombre de cada edificio. Si la Torre actualiza el modelo, hay que volver a correrlo. El crédito a OpenStreetMap (ODbL), Copernicus DEM, Google Open Buildings y 3D-GloBFP (CC BY 4.0) es obligatorio y está al pie de la sección.

### Facultades y unidades (D146)

El motor entrega facultades con sus carreras. `lib/campusNiveles.ts` reagrupa esas mismas carreras por la unidad que las administra y, si se pide, deja una sola facultad. Cada unidad es la suma de sus carreras, así que los totales de la sede no cambian. Si a una carrera le falta una serie, la unidad queda sin esa cifra, no en cero.

- **Asignación carrera → unidad.** Se dedujo de los totales de matrícula 2026 por unidad del catálogo institucional (`common.programa_d` → `common.unidad_d`). La DAI debe confirmarla; la menos evidente es Ingeniería Civil Electrónica (8953), puesta en Sistemas y Computación. Una carrera que no esté en la tabla queda como «otras carreras» de su facultad, sin columna en el mapa.
- **Medicina** administra sus carreras directamente: aparece como facultad en los dos niveles. Plan Común va como una unidad de su facultad.
- **Edificio compartido.** Muchos departamentos no tienen un edificio con su nombre en el modelo y usan el de su facultad, marcado como «ubicación referencial». `lib/campusReparto.ts` pone en fila las columnas del mismo edificio y separa lo justo las filas que chocan. La escena dibuja una plataforma bajo cada fila y una tarjeta con una línea por unidad, en el orden de las columnas.
- **Etiquetas.** Si una tarjeta no cabe, se oculta hasta que se elige o se señala su columna; la lista siempre trae todas.
- **Costo por unidad.** Es menos confiable que por facultad, porque varias unidades tienen una sola carrera (límite 3 de la sección 21). La pantalla lo avisa.
- **Pages.** No hay datos nuevos ni cambia `VERSION_MOTOR`: basta subir el frontend.

### La variable Titulación casi no tiene margen hacia arriba

En las carreras con historia se titula entre 93 % y 100 % de los egresados (Derecho: 22 % y 30 %), porque el egreso (`rules_t3.py`) se registra con un estado de egreso o con la fila del título. Con el motor 1.9.0, a 10 años y en toda la UCN, +20 puntos suman 260 titulados y −20 restan 3.045. La variable funciona según D141: no mueve matrícula, ingresos ni costos, y la pantalla lo dice.

## 23. Escenario desde texto (D144)

El usuario describe un escenario y una IA propone variables; el motor no cambia. Diseño: `docs/superpowers/specs/2026-12-15-quantum-escenario-desde-texto-design.md`.

| Pieza | Responsabilidad |
|---|---|
| `quantum/sugerencias.py` | Sin base de datos. Contexto, instrucciones, esquema de salida y `resolver_propuesta`, que convierte y valida lo que dijo la IA |
| `simulador/asistente_llm.py` | Única llamada a la API de Anthropic. Los errores llevan un mensaje fijo; nunca registra el texto ni la clave |
| `GET` y `POST /simulador/quantum/asistente` | Si hay clave configurada, y la propuesta validada. No guarda nada |
| `Escenario.origen_texto` | Textos, sugerencias aplicadas y lo que quedó sin variable. Fuera de la huella y del cálculo; no se escribe cuando no existe |

- **Cambio relativo:** en las variables medidas en puntos, «−30 %» se convierte con la base del alcance de esa sugerencia: puntos = base × −30 / 100, con un decimal. La base de gratuidad pondera por los estudiantes del año base.
- **Validación:** cada sugerencia pasa sola por `palancas.validar` y `finanzas.validar_finanzas`; después pasan todas juntas. Un choque entre ellas vuelve en `conflicto`.
- **Historia para los supuestos:** franjas de la sección 18, variación anual de los ingresos, y variación del arancel por estudiante (nominal) y de la cobertura de gratuidad entre los años del documento de finanzas. Solo porcentajes y puntos.
- **Configuración:** `ANTHROPIC_API_KEY`, la misma del resumen del Termómetro, y `QUANTUM_ASISTENTE_MODELO`, opcional (por defecto `claude-opus-5-5`). Sin clave, el cuadro de texto no aparece.
- **En Pages:** `documento_contexto` publica el bloque fijo del mensaje (con las variables de planta y honorarios solo si el paquete lleva costos; nunca montos), `mensaje_usuario` arma en el navegador la parte variable y `resolver_propuesta` valida allí la respuesta. `wh-api` solo agrega la clave y llama a la IA. Detalle en `docs/github-pages.md`.
- **Límite:** el efecto de un hecho como un cambio de gobierno no sale de los datos de la UCN. Es una hipótesis para explorar, no un pronóstico.

## 24. Carreras sin datos hasta su plazo de egreso (D147)

**Versión del motor:** 1.9.0 (antes 1.8.0). Los datos de Redes no cambian. Hay que volver a publicar el paquete y subir el frontend.

**Problema.** Redes calcula tasas propias hasta el último semestre con 30 personas en riesgo (`j_max`) y el motor repite esa fila desde ahí. En 13 de las 49 carreras con tasas propias, `j_max` es menor que la duración nominal: la fila repetida dice que casi nadie egresa y el stock crece sin freno. Además, `proporcion_enlazada = 0` por falta de títulos registrados se leía como «nadie se titula».

**Corrección** (`datos.py`, `_prestar_tasas` y `_prestar_titulacion`, dentro de `armar_motor`):

- **A quién.** Carreras con tasas propias y `j_max` menor que su duración nominal. Las demás no cambian, bit a bit.
- **Desde dónde.** Desde la fila `j_max`, incluida, porque esa fila agrupa a pocas personas de semestres posteriores.
- **De quién.** De las carreras maduras (`j_max` mayor que la duración nominal) de su facultad. Si no hay, de las de igual duración en la UCN. Si tampoco hay, queda como antes.
- **Cómo.** Los semestres se alinean por su distancia al plazo de egreso. Cada carrera de referencia pesa según sus personas en riesgo en ese semestre. La tasa prestada vale 30 pseudo-personas, igual que la contracción de Redes, así que su rango es ancho. `n_riesgo` sigue mostrando a las personas observadas.
- **Títulos.** Una carrera sin títulos registrados toma el promedio de proporción y rezago de su facultad o, si no hay, de la UCN.

**Validación con años pasados.** Error (WAPE) del valor esperado antes y después, con el mismo motor y los ingresos reales:

| Origen | Matrícula UCN | Matrícula, carreras corregidas | Egresos UCN | Egresos, carreras corregidas |
|---|---|---|---|---|
| 202010 | 6,3 → 2,8 % | 26,6 → 14,0 % | 73,8 → 71,5 % | 80,0 → 75,0 % |
| 202110 | 6,1 → 6,1 % | 21,6 → 14,9 % | 47,4 → 45,8 % | 78,3 → 74,5 % |
| 202210 | 4,2 → 3,7 % | 14,6 → 15,5 % | 34,2 → 32,5 % | 73,9 → 63,7 % |

La única medida que empeora es la matrícula de las carreras corregidas en 202210; su sesgo, en cambio, baja de +12,9 a +5,6 %. El motor sigue superando a la persistencia en la puerta de validación.

**Efecto en la base UCN a 10 años:** la matrícula 2036 pasa de 13.431,5 a 12.918,4 (−3,8 %), y los egresos 2036, de 1.508 a 1.625. La proporción de egresados que se titula pasa de 89,4 a 93,7 %.

**Límites.** (1) Una carrera nueva puede comportarse distinto de las de su facultad: es un supuesto, no un dato. (2) El egreso sigue bajo lo observado en los tres orígenes. (3) Carreras con datos justo hasta su plazo, como Tecnologías de Información (8266), conservan su tasa propia aunque tenga poca historia. (4) Los escenarios guardados con el motor 1.8.0 no son comparables con los nuevos; la pantalla ya lo avisa.

## 25. Referencia con crecimiento de ingresos y total oficial (D149)

**Versión del motor:** 1.9.0, sin cambio. Las cifras, la huella y los escenarios guardados no se mueven: se agrega una salida opcional (como en D143) y un dato opcional en la fila `meta` de los datos. Los resultados y paquetes anteriores no la traen y la página los muestra igual que antes.

**Problema.** La base repite para siempre los ingresos de la última cohorte (2.686 en 2026), así que la matrícula se aplana: 12.918,4 en 2036 y 12.923,2 en 2041. La base no proyecta crecimiento de vacantes ni de ingresos, y eso se leía como un pronóstico. Además, el gráfico de flujos mostraba 14.270 en 2039 en el nodo central porque suma a todas las personas que pasan por el año (quienes vienen del año anterior, los ingresos y los traslados), mientras que la matrícula activa se mide después de las salidas del primer semestre (12.923). Eran cifras distintas con el mismo nombre.

**Método** (`nucleo.py`, `_referencia_crecimiento`; modelo `ReferenciaCrecimiento` en `schemas.py`; campo opcional `referencia_crecimiento` del resultado).

- Los ingresos de cada año proyectado `y` se multiplican por `1 + 8 % · (y − corte) / (2041 − corte)`: crecen en línea recta desde el primer año proyectado hasta 8 % más en 2041 y quedan planos después. No depende del horizonte (2036 vale lo mismo a 10 y a 15 años).
- Es la fila esperada de la variable «matrícula nueva» +8 % aplicada de forma gradual de 2027 a 2041 (una prueba lo comprueba a 1e-6), pero fija: no incluye ninguna variable del escenario, solo la base con los ingresos multiplicados. Se corre con 0 realizaciones (determinista), con el mismo candado del motor, y no ocupa un lugar de la caché de proyecciones.
- Se entrega la matrícula activa y los ingresos esperados del alcance de la vista, alineados con `anios`, sin rango. Es `null` si el alcance no tiene ingresos base. No se agrega al CSV (sus filas comparan base y escenario con su rango); el JSON la incluye.

**Por qué 8 %.** Los ingresos fueron 2.523, 2.584, 2.663 y 2.686 en 2023–2026. Mantener el ritmo reciente daría cerca de +30 % en 2041 y 16.136 estudiantes; con +8 % la matrícula es 13.431 en 2036 y 13.780 en 2041. Es una cifra prudente fijada por la DAI el 16-12-2026, no un pronóstico.

**Límites.** (1) No considera demografía ni egresados de la enseñanza media. (2) No considera la capacidad (vacantes, salas, docentes). (3) La retención y las demás tasas siguen constantes. (4) Es una ilustración: el escenario y la base no cambian.

**En la página.** Gráfico de matrícula: la base se rotula «Base» (en D149 «Base (ingresos constantes)») y la referencia es una línea punteada «Con más matrícula nueva» (en D149 «Con crecimiento de ingresos») desde el primer año proyectado, con una frase debajo con las cifras del último año. Gráfico de flujos: el nodo central se llama «Personas que pasan en el año» y una frase dice cuántas de ellas siguen activas al terminar el primer semestre (la matrícula activa del otro gráfico).

**Total oficial (SIES).** Antes el punto oficial de la UCN sumaba solo las carreras con cifra SIES propia (45 de 61): 10.900 en 2026 en vez de los 12.139 documentados. Ahora `quantum_documento.construir_con` agrega a la fila `meta` la clave `oficial_ucn` (`[{anio, matricula_oficial}]`, 2016 a 2026, desde `oficial_sies.json`) y el núcleo la usa para el alcance UCN completo (años desde 2022, `completo = true`; `programas` sigue contando las carreras con cifra propia). Sin ese dato, o en una sede, facultad o lista de carreras, se suman las carreras del alcance con cifra propia y el punto sale con `completo = false` si alguna con matrícula activa ese año no la tiene; la página avisa entonces que los rombos no son el total.

**Comando para versiones ya publicadas.** `python -m evaluation.quantum_documento --solo-oficial q202612031430` agrega o reemplaza solo `oficial_ucn` en la fila `meta` de esa versión de `neural_mart.quantum_tasas`, desde `artefactos/oficial_sies.json` (se genera con `python -m evaluation.vista_oficial`). No recalcula nada ni toca las tasas, los programas ni la huella; falla con un mensaje claro si la versión no existe o falta el archivo oficial. El backend local guarda en memoria cada versión (`datos.cargar`), así que hay que **reiniciarlo** después, como con `--solo-historia`. Para Pages hay que volver a publicar el paquete del Simulador.

## 26. Por qué cambia: aporte de cada variable (D150)

**Versión del motor:** 1.9.0, sin cambio. Se agrega una salida opcional (como en D143 y D149): las cifras, la huella y los escenarios guardados no se mueven, y los resultados y paquetes anteriores no la traen (la página los muestra sin la tabla ni los pasos).

**Qué hace.** Cuando el escenario tiene variables, `ResultadoEjecucion.contribuciones` trae una entrada por **tipo** de variable (todas las variables de ese tipo juntas, en el orden de `TipoPalanca`): cuánto cambia cada cifra contra la base si actuara solo ese tipo. Sin variables es `null`. Cada `ContribucionVariable` lleva, alineados con `anios` y en valores esperados (sin rango): `matricula`, `ingresos` (personas que entran), `egresos`, `salidas` (eliminación + salida de la UCN), `titulados` (`null` si no se pueden medir), y, con datos de ingresos, `ingreso`, `no_percibido` y, con costos, `margen` (pesos; `null` si no hay el dato).

**Método** (`nucleo.py`, `_contribuciones`, llamado desde `_calcular`).

- Para cada tipo se arma un sub-escenario con solo sus variables y se resuelve con los mismos tramos de vacantes de la corrida. Se proyecta solo la esperanza (0 realizaciones, determinista y barata) bajo el mismo candado del motor, se revisa la cancelación y no se guarda en la caché de proyecciones.
- Las reglas contables (arancel, cobertura de gratuidad, becas propias, planta académica y honorarios por hora) no cambian el stock: reutilizan la corrida base y no ejecutan el motor. Con un solo tipo se reutiliza la corrida del escenario, así que sus cifras son exactamente las de la diferencia del resultado.
- Los montos son los del sub-escenario por la matrícula esperada de su corrida; el costo sigue la fórmula del margen (la matrícula de esa corrida para los honorarios, la de la base para lo fijo, y las variables de costo de ese tipo) y el margen es ingreso − costo. Todo se agrega sobre el alcance de la vista.
- **Efecto de combinarlas.** Las variables se influyen entre sí (por ejemplo, más ingresos por matrícula nueva también suben el efecto de una retención mayor), así que la suma de las partes no es el total. La página muestra el total del resultado (escenario − base, el de las tarjetas) y, si alguna cifra redondeada no cuadra, una fila «Efecto de combinarlas» = total − suma de las partes.

**En la página** (`QuantumPorQue`, justo bajo el resumen y en las dos pestañas). Una frase con el cambio total del último año; con 2 o más tipos, la tabla de aportes; un bloque por variable con 1 a 4 pasos con cifras y una línea «Qué supone» (abierto el de la última variable que movió la persona); y «Cómo calcula el modelo», siempre disponible. Desde D155 es compacto (frase y lista «variable · efecto» a la vista; el resto, en «Ver el paso a paso», cerrado; sección 30). Las cifras y los nombres salen solo del resultado, nunca de los controles, y no se muestra el valor de la variable. La redacción vive en `quantumTextos.ts` (`porQue`) y la lógica, pura y probada, en `quantumPorQue.ts`.

**Límites.** (1) Es el efecto esperado: no lleva rango. (2) Cada paso supone que quienes se agregan o se retienen se comportan como los estudiantes actuales; las variables de efecto (retención, salida posterior, egreso oportuno, titulación) siguen siendo supuestos del escenario (sección 6). (3) El modelo no mide la respuesta de la matrícula al precio ni a la dotación. (4) Cada tipo cuesta una corrida adicional de la esperanza (sin Monte Carlo); con dos o más tipos de variable el cálculo es algo más lento.

**Para Pages.** Solo hay que reconstruir y subir el frontend: el navegador ejecuta el mismo núcleo (sin módulos nuevos), así que no hay que volver a publicar el paquete ni desplegar `wh-api`.

## 27. Salud financiera de la UCN (D151)

**Versión del motor:** 1.9.0, sin cambio. Todo es opcional: un paquete o una base sin los datos nuevos se comporta exactamente como antes (el panel se oculta y las dos variables nuevas no se ofrecen). Viaja solo donde viajan los costos (el paquete publicado con `--con-costos`).

**Qué responde.** Cuál sería el resultado de toda la UCN (ingresos totales menos costos totales) cada año, con el escenario y con la base, y qué parte depende del Estado. El margen de docencia (sección 21) mide solo el arancel de pregrado contra el costo directo de las carreras; este panel suma lo que ese margen deja fuera: postgrado y otros ingresos, el Aporte Fiscal Directo (AFD), el Fondo Basal por Desempeño (FBD) y los costos centrales y sin repartir.

**Datos.** El bloque R101 de la planilla «Análisis de Ingresos y Costos» (el mismo de la sección 21) se suma sobre todas las unidades y cada año: `evaluation.quantum_costos.leer_institucional` entrega por año los aranceles de pregrado y de postgrado, el AFD, el FBD, los otros ingresos (el total de ingresos menos esos cuatro), los ingresos, los costos y los honorarios. Se guarda en la fila `meta` de `neural_mart.quantum_costos` como `institucional = {"anios": [...]}`. Son totales de la universidad (sin personas). El núcleo los alinea en `Costos.institucional` (un dato malformado cuenta como ausente).

**Método** (`quantum/salud.py`; la salida opcional es `ResultadoEjecucion.salud`). El modelo proyecta solo el arancel de pregrado y el costo directo de las carreras, así que se ancla a la planilla en un **año de referencia** `R`. Con `y` el índice de `anios` (0 es el año de corte), `I` el arancel esperado de todas las carreras (solo pagadores de ingreso, como en la vista «Campus»), `G` su parte de gratuidad, `C` el costo directo (el del margen: el escenario con sus variables de costo y la matrícula de la base en lo fijo), `H` su parte de honorarios y `N` la matrícula de la UCN del año `R` (el total oficial de `meta.oficial_ucn` o, si falta, la suma de la matrícula activa de las series de ese año):

```
escala       = (aranceles_pregrado[R] / Ib[0]) * (Mb[0] / N[R])       # el arancel por estudiante de la planilla, llevado al modelo
arancel[y]   = I[y] * escala                                          # base y escenario
afd[y]       = afd[R] * (1 + afd_pct[y] / 100)                        # igual el FBD
costo_ref    = Cb[0] - Hb[0] * (1 - N[R] / Mb[0])                     # costo directo del modelo con la matrícula de R
costos[y]    = costos[R] + (C[y] - costo_ref)
ingresos[y]  = arancel[y] + aranceles_postgrado[R] + otros_ingresos[R] + afd[y] + fbd[y]
resultado[y] = ingresos[y] - costos[y]
estado[y]    = G[y] * escala + afd[y] + fbd[y]                        # lo que depende del Estado
```

Con `b` la base y `0` el año de corte. Es independiente del alcance de la vista (como `campus`): siempre es toda la UCN, así que una variable acotada a una facultad mueve el resultado de la UCN aunque se esté viendo otra. El AFD, el FBD, el postgrado y los costos centrales no responden a la matrícula del modelo. Si el modelo corriera con la matrícula y la mezcla de `R`, el ingreso y el costo serían los de la planilla (una prueba lo comprueba).

**Rango.** Es el ancho de la banda de la matrícula de toda la UCN, ensanchada con el error histórico como la muestra la página (`_ensanchadas` con las medidas del alcance UCN), multiplicado por el arancel: `resultado_p5 = resultado − arancel·(1 − p5/esperado)` y `resultado_p95 = resultado + arancel·(p95/esperado − 1)`. **Cubre solo el error de la matrícula**: no incluye error en los montos, en los costos ni en los aportes del Estado. Una referencia sin ingreso base, sin matrícula o con una banda de esperado no positivo se omite; sin ninguna referencia válida `salud` es `null` y un escenario con AFD o FBD se rechaza con el mismo mensaje que sin totales.

**Por qué dos años de referencia.** La planilla cambia de un año a otro (el arancel por estudiante, el AFD y el costo central no se mueven parejo), y el nivel del resultado depende de qué año se tome. Se usan los dos últimos años de la planilla con matrícula de la UCN; la página muestra el resultado con cada uno y, siempre, una frase que lo dice. Cuando los signos difieren o el rango cruza el cero, avisa que el signo no es un pronóstico: lo confiable es la diferencia entre escenarios. Cada año se entrega en `referencias` (orden ascendente) con la planilla completa en `historia`.

**Variables nuevas** (`afd` y `fbd`; contables como las de ingresos y costos: no tocan `Ajustes`, el stock ni los flujos, y el barrido las rechaza). Rango de −50 a +50 %, unidad porcentaje, mismo calendario y suma que las demás (`finanzas.acumular`). **Alcance: solo toda la UCN** (son montos de toda la universidad); con otro alcance, `ErrorPalanca`. Exigen datos de ingresos, de costos y los totales de la planilla («No hay datos de aportes del Estado cargados.»); el descriptor las ofrece solo con esos datos y con la vista UCN, y el asistente de texto solo las propone cuando el núcleo las ofrece. Un ajuste ya hecho queda activo y visible como ficha al cambiar a una facultad, igual que las demás.

**«Por qué cambia».** `ContribucionVariable.resultado` es el cambio del resultado de toda la UCN (con el último año de referencia) cuando solo actúa ese tipo; es `null` sin `salud`. La página agrega la columna «Resultado UCN», los pasos de AFD y FBD («Cambia un aporte del Estado para toda la UCN; no cambia la matrícula ni el ingreso por arancel.») y, cuando solo se mueven esas variables, la frase «En {año} la matrícula no cambia, pero el resultado de la UCN sube/baja X M$». Los bloques de planta, honorarios y arancel agregan el resultado de la UCN como último paso. Una nota dice el año de referencia que usan; desde D152 es el elegido en «Finanzas» (`resultado_por_referencia`, sección 28).

**Resto del resultado.** Se agrega una frase a los supuestos cuando hay `salud`; el CSV no cambia y el JSON la incluye.

**En la página.** Panel «Salud financiera de la UCN» en la pestaña «Finanzas» (desde D152; en D151 estaba en Escenarios), bajo la cadena del ingreso al resultado y la tabla por facultad (sección 28): frase principal con superávit o déficit y el rango según la matrícula, cuatro tarjetas (resultado, ingresos, costos y «Depende del Estado»), el gráfico del resultado por año (planilla, base, escenario con su banda y el cero marcado) con su tabla y «Cómo leerlo». Los montos van en millones de pesos sin decimales y las diferencias, con una; la diferencia del resultado va sin porcentaje, porque es un saldo que puede ser negativo (y ninguna diferencia en M$ de Quantum muestra porcentaje sobre una base en cero o negativa). En el riel, AFD y FBD llevan el rótulo «toda la UCN». La banda del gráfico se apila con `stackStrategy: "all"`: por omisión ECharts solo apila valores del mismo signo y un rango que parte bajo cero quedaría dibujado sobre el cero. El selector «Año de referencia» y la frase de sensibilidad (con su advertencia) ya no están en el panel: se ven una sola vez, arriba de la pestaña «Finanzas», y el año elegido es compartido con la cadena y con la tarjeta «Resultado UCN» (sección 28). La lógica pura vive en `quantumSalud.ts`; la redacción, en `quantumTextos.ts` (`salud`).

**Límites.** (1) Los montos son de la planilla del año de referencia, en pesos de ese año y sin inflación; el nivel del resultado cambia con el año elegido. (2) El AFD y el FBD se tratan como montos fijos: el modelo no calcula cómo se asignan ni si responden a la matrícula o a los indicadores. (3) Los costos centrales y el postgrado se mantienen constantes mientras no se muevan. (4) No incluye inversiones, deuda ni otros fondos que no estén en la planilla. (5) El rango no cubre error en los montos, los costos ni los aportes del Estado. (6) La referencia usa la matrícula de la UCN del año de la planilla, que no es la matrícula activa del modelo (otra definición).

**Datos y Pages.** Para una versión de costos ya cargada: `python -m evaluation.quantum_costos --solo-institucional [versión]` (en `Redes/`, sin versión toma la última) lee solo la planilla (`--fuente`) y agrega o reemplaza la clave `institucional` de la fila `meta`; imprime la versión y los años, no los montos. Hay que **reiniciar el backend local** después (guarda en memoria cada versión). Para Pages, en este orden: integrar la rama en `main`, actualizar la carpeta local, ejecutar `--solo-institucional`, reiniciar el backend y volver a publicar el paquete del Simulador con `--con-costos`; después, subir el frontend. No hay que desplegar `wh-api`.

## 28. Finanzas: del ingreso por arancel al resultado de la UCN (D152)

**Versión del motor:** 1.9.0, sin cambio. No hay datos nuevos, ni ruta nueva, ni cambio en el paquete: la pestaña reordena y conecta lo que ya trae la respuesta (`campus` y `salud`), y el núcleo agrega solo una salida opcional (`resultado_por_referencia`).

**Qué responde.** Cómo se pasa del ingreso por arancel de las carreras al resultado de toda la universidad, con el mismo escenario y las mismas variables de «Escenarios»: cuánto queda después del costo directo (el margen de docencia), cuánto suman el Aporte Fiscal Directo (AFD), el Fondo Basal por Desempeño (FBD) y el postgrado, cuánto restan los costos que no son de una carrera y dónde termina la UCN. Antes esas tres cifras (ingreso, margen y resultado) estaban en lugares separados; la pestaña es la tercera de DAI Simulador, junto a «Escenarios» y «Campus». El simulador se monta una sola vez: cambiar de pestaña no recalcula.

**La cadena** (`quantumCadena.ts`, `cadena(r, ref, i, aparte)`). Con `I` y `C` la suma, sobre **todas** las unidades de `r.campus` (sea cual sea el alcance de la vista; también las de sede vacía), del ingreso por arancel facturado y del costo directo; `s` el lado (base o escenario) del año de referencia elegido de `r.salud`, e `i` la posición del año:

```
ingreso                       = I
costo directo de las carreras = -C
margen de docencia            = I - C                              (subtotal)
ajuste del arancel            = s.arancel[i] - I                   (concilia el modelo con la planilla)
AFD, FBD                      = s.afd[i], s.fbd[i]
postgrado y otros             = referencia.postgrado_otros
costos fuera de las carreras  = -(s.costos[i] - C)
resultado de la UCN           = s.resultado[i]                     (total)
```

Cierra por construcción: `I - C + (arancel - I) + afd + fbd + postgrado - (costos - C) = ingresos - costos = resultado`; una prueba lo comprueba para la base y el escenario, con los dos años de referencia y varios años. Con «Ver investigación aparte» (la misma casilla del resumen) y la investigación conocida en todas las unidades con costo, el costo pasa a ser el costo sin investigación, el subtotal es el «Margen sin investigación» y un paso «Investigación» (resta) le sigue; los costos fuera de las carreras no cambian. Así el margen de la cadena es siempre el que muestra la tarjeta de margen en la vista UCN. Si falta algo (sin `salud`, sin costos, una unidad sin costo o un año que la referencia no trae) la cadena es `null` y la pestaña muestra un aviso neutro: nunca una cadena parcial.

**El gráfico.** (Desde D156, una sola barra por paso: la base y, pegado a ella, el cambio; ver la sección 31. Lo que sigue describe el dibujo anterior.) Cascada horizontal (los pasos en el eje vertical, de arriba abajo, y los M$ en el horizontal) para que se lea también a 390 px de ancho. Dos barras por paso, base en gris y escenario en azul; si en todos los pasos son iguales a una decimal de M$, solo la base. Las barras pueden quedar bajo el cero o cruzarlo: ECharts por omisión solo apila valores del mismo signo, así que cada barra se parte con `partirBarra` (`quantumGraficos.ts`): una barra que cruza el cero se dibuja como su parte positiva y su parte negativa, sin piso, y las demás llevan un piso transparente con signo (el extremo más cercano al cero). Los totales van con color pleno y los pasos que suman o restan, más tenues; el cero lleva una línea. El eje horizontal no lleva rótulos, porque en pantallas angostas se pisarían. El monto de cada paso va a la derecha del extremo de la barra principal (el escenario, o la base si son iguales); el otro lado está en la información emergente (paso, base, escenario y diferencia) y en la tabla de datos. Encima, una frase con las cifras del escenario (y, si una variable mueve algo, una segunda con cuánto cambian el margen y el resultado frente a la base) y, debajo, «Qué es cada paso».

**La tabla por facultad.** Una fila por facultad (la misma de las dos sedes se suma) con ingreso, costo directo y margen del escenario del año elegido, y el cambio del margen frente a la base, de mayor a menor margen; la fila «Total» es la de la cadena. Una facultad cuyo ingreso y costo redondean a 0 M$ no se lista. Una facultad con costo desconocido muestra «—» y no hay total: tampoco hay cadena. Cada facultad que el mapa de «Campus» puede mostrar lleva «Ver en Campus», que abre esa pestaña con la facultad elegida en su filtro (un número de petición creciente hace que pedir la misma facultad otra vez, después de cambiar el filtro, vuelva a aplicarse).

**Por qué los costos centrales y los aportes del Estado no se reparten.** El AFD, el FBD y los costos fuera de las carreras (administración central, servicios comunes) pertenecen a toda la universidad y no hay una regla oficial que diga cuánto de ellos le corresponde a cada facultad. Repartirlos con una regla propia (por matrícula, por ingreso) daría a cada facultad un «resultado» que parecería oficial y no lo es. Por eso la tabla termina en el margen de docencia y los pasos de la cadena que están fuera de las carreras se muestran solo para toda la UCN.

**Lo que se movió de lugar.** El panel «Salud financiera de la UCN» (sección 27) vive ahora en esta pestaña, bajo la cadena y la tabla (desde D155 va antes de la cadena; sección 30). El año de referencia es un estado compartido que tiene `SimuladorQuantum`: se elige una sola vez, arriba de la pestaña (con la frase de sensibilidad y su advertencia), y lo usan la cadena, el panel y la tarjeta «Resultado UCN {año}» del resumen, que ahora se ve en las tres pestañas con la nota «toda la UCN, montos de {año de referencia}». El año del escenario es el `anio` compartido y la misma línea de tiempo que usa «Campus». «Por qué cambia» agrega el botón «Ver el paso a paso en Finanzas»; sus aportes al resultado de la UCN también siguen el año de referencia elegido: el núcleo los entrega para cada uno en la salida opcional `resultado_por_referencia` (en el orden de `salud.referencias`; el último es `resultado`). «Ver en Campus» y ese botón llevan a la persona al contenido de la pestaña, no al inicio de la página.

**Qué cambia con el escenario (D153).** Una tarjeta antes de la cascada (desde D155 va después de ella; sección 30), que sigue mostrando los montos completos. La cascada va de 0 a decenas de miles de M$ y un cambio de 500 a 5.000 M$ no se ve; la tarjeta muestra solo la diferencia escenario − base, en dos gráficos (`quantumVariacion.ts` para la lógica y `opcionVariacion` y `opcionAportes` en `quantumGraficos.ts`, solo frontend):

- **«Cambio por año»** (`variacionAnual(r, ref, anios, aparte)`). Llama a `cadena` para cada año y, si alguno devuelve `null`, devuelve `null`: nunca un cambio parcial. Las series son el paso «Ingreso por arancel» y cada paso de tipo «cambio»; el valor es escenario − base en pesos (un costo mayor da un valor negativo). Las series iguales en todos los años (a una decimal de M$) no se incluyen, y el cambio neto es el del resultado de la UCN: las series suman el neto cada año (una prueba lo comprueba, también con la investigación aparte). Se dibuja como barras apiladas por signo, con el color fijo de cada paso (`COLOR_PASO`), el neto como línea con marcadores, el cero a la vista y el año elegido con el punto más grande. La frase dice en qué año parte la diferencia y a dónde llega, sin decir que crece si se achica o cambia de signo.
- **«Qué variable mueve el resultado»** (`aportesResultado(r, ref, i)`). El efecto de cada tipo de variable sobre el resultado de toda la UCN en el año elegido, con el MISMO año de referencia que la cascada: `resultado_por_referencia[j]`, con `j` la posición de esa referencia en `salud.referencias`; si la respuesta no lo trae, `resultado` solo vale cuando la referencia elegida es la última; si no, devuelve `null` (no se mezclan años de referencia). «Efecto de combinarlas» es el total menos la suma de las partes y solo se muestra si no redondea a cero a una decimal de M$; el total es el mismo neto del gráfico anterior. Las variables se ordenan por efecto absoluto y las que redondean a cero se nombran en una nota. Se dibuja como barras horizontales (suma en azul, resta en naranja, total con color pleno) con el monto firmado siempre a la derecha de la barra (en las negativas, junto al cero), para que no choque con los nombres en 390 px.

Sin ningún cambio, la tarjeta solo pide mover una variable en «Escenarios». Si el año elegido no cambia pero otros sí, el primer gráfico se mantiene y el segundo se reemplaza por una frase. Cada gráfico tiene su tabla de datos. La frase «Frente a la base…» de la cascada solo se mantiene cuando agrega la cifra del margen.

**Límites.** (1) Es una forma de ver las mismas cifras: hereda los límites de las secciones 21 y 27 (montos de la planilla de cada año de referencia, en pesos de ese año; el rango cubre solo el error de la matrícula). (2) El «ajuste del arancel» no es un efecto del escenario: es la diferencia entre el arancel que factura el modelo y el de la planilla, y se mueve con el escenario porque el arancel de la planilla se escala con la matrícula. (3) Sin una regla oficial de reparto, la tabla no llega al resultado por facultad. (4) Con una sola unidad sin costo la cadena entera se oculta: no se suma «lo que hay». (5) La pestaña muestra siempre toda la UCN; con otro alcance lo dice.

**Para Pages.** Solo hay que reconstruir y subir el frontend: no hay ruta ni dato nuevo (tampoco para D153: no hay datos que publicar ni `wh-api` que desplegar). Los costos y los totales de la planilla ya viajan con el paquete publicado con `--con-costos`; sin ellos la pestaña muestra su aviso neutro.

## 29. Lectura para quien lo ve por primera vez (D154)

**Versión del motor:** 1.9.0, sin cambio. Solo frontend: no hay datos nuevos, ni rutas, ni cambios en el paquete.

**Problema.** Quien abría DAI Quantum por primera vez no entendía qué mostraba cada gráfico. Además, las dos radiografías de «Escenarios» siguen a UNA generación (las personas que entrarían en el año de referencia) durante toda su carrera, y se leían como los totales de un año: sus egresados y su arancel facturado no coinciden con los de las tarjetas de arriba, y la explicación estaba dentro de los desplegables cerrados.

**Parte 1: toda la pantalla.**

- **Orden de «Escenarios».** Resumen; matrícula e ingreso por año; «Por qué cambia» (un solo montaje para las tres pestañas, tras el contenido principal; desde D155 va justo bajo el resumen); detalle en pestañas; y al final «El recorrido de una generación».
- **Tarjetas del resumen** (`tarjetasKpi`): el valor del escenario en grande con su rótulo, la base debajo con el suyo, la diferencia dicha con palabras («frente a la base»), el valor del año de corte («En 2026: x») y, en «Resultado UCN», el valor con las otras referencias («Con montos de 2024: x M$»). Sin cambio hay una sola cifra rotulada «Base» y «Sin cambio».
- **Leyendas por ancho** (`QuantumGraficoAncho`): las filas de la leyenda dependen del ancho medido y el alto del gráfico crece con ellas, de modo que el área de dibujo no se achica.
- **Una frase de lectura sobre cada gráfico** (`quantumLectura.ts`, textos en `QUANTUM_TEXTOS.lectura`): dice en palabras lo que el gráfico muestra con las cifras del resultado. Nunca inventa una cifra: si el resultado no trae un dato (la base de un año, un pagador), la parte de la frase que lo usaría no se escribe.
- **Matriz de cohortes.** «Cuántos quedan de cada generación»: ejes con nombre, escala de color arriba, cómo leerla con un ejemplo en personas enteras y una nota: cada generación incluye a quienes llegaron ese año por un cambio de programa (`cohorte_llegada` en `motor.py`), así que puede superar a los estudiantes nuevos del año.
- **Rótulos.** «Base», «Con más matrícula nueva», «Rango probable» y «Oficial (SIES)»: «ingresos» es ambiguo (estudiantes nuevos o dinero), por eso la base se explica como «cada año ingresan tantos estudiantes nuevos como en el año de corte».
- **Rango que se angosta** (`notaBandaAngosta`): desde el sexto año, si el medio ancho relativo baja un 20 % o más de un año al siguiente, una nota dice que no es que el futuro lejano sea más seguro: para plazos de seis años o más solo un caso pasado respalda la medición del error, y `ensanchar` (`validacion.py`) usa para un plazo no medido el más cercano que sí se midió.
- **Planilla y estimación.** En «Salud financiera de la UCN», hasta el último año de la planilla son cifras de la planilla y desde el corte una estimación con los montos de la referencia y la matrícula proyectada; por eso las líneas no se unen (una nota lo dice).
- **Tabla por unidad.** La tabla de ingreso y margen por unidad se muestra por facultades y, con el selector «Mostrar» («Facultades» / «Carreras»), por carreras; antes era una casilla («Mostrar carreras (aproximado)»).
- **Nombres de quién paga.** Una sola fuente, `QUANTUM_TEXTOS.ingresos.pagadores` y `noPercibidoTotal`: «Estado (gratuidad)», «Estudiante y familia», «CAE», «FSCU», «Becas externas», «Otros beneficios» y «No percibido por la UCN». Los usan el gráfico, su tabla, la leyenda, el flujo y la tira.
- **Campus y Finanzas.** La leyenda de «Campus» va antes de los mapas y la cascada de «Finanzas» muestra también los montos de la base (desde D156, la suma «base, cambio = escenario»; sección 31).

**Parte 2: «El recorrido de una generación».**

- **Sección** (`QuantumRecorrido.tsx`): un título visible, una frase visible y las dos tarjetas. La frase (`introRecorrido`): «Estos dos gráficos siguen a una sola generación, las N personas que entrarían en AAAA, durante toda su carrera. No son los totales de un año: por eso sus cifras no coinciden con las tarjetas de arriba.» N es `tamano_cohorte_base` y AAAA `anio_referencia`; si el escenario cambia el tamaño agrega «(M con su escenario)». En «Porcentajes» la generación vale 100 % y la frase lo dice.
- **Selector.** Pasa al título de la sección, porque rige las dos tarjetas; sus opciones son «Cantidades» y «Porcentajes».
- **Títulos y frase de lectura.** «Cuántos siguen y cuántos salen en cada semestre» (`fraseMotor`): «De las 2.000 personas que entran, 1.000 egresan (50 %), 700 salen de la UCN (eliminación incluida) y 200 cambian de programa», con las que siguen matriculadas tras el último semestre y, si el escenario mueve las cifras, «Frente a la base: egresan 57 más, …». «Salen de la UCN» es `salen_ucn`: suma la eliminación y las salidas de la UCN (columnas 2 y 3 de las salidas del motor); no incluye a quienes cambian de programa, que van aparte. «Cuánto paga esa generación y quién lo paga» (`fraseIngresos`): «En toda su carrera se le facturan X M$. La UCN registra como ingreso Y M$ y deja de percibir Z M$», con la base solo si algo cambia; el monto es facturado, no recaudado. (Las cifras de estos ejemplos son ilustrativas.)
- **Ejes y leyenda.** «Siguen estudiando (personas)» arriba, «Salen (personas)» abajo (en «Porcentajes», «(%)») y «Semestre desde el ingreso» bajo los números de semestre. La leyenda nombra la base como «Base (línea punteada)» y muestra el semestre donde actúa una variable, el rango y los semestres con pocos casos solo si se dibujan.
- **Línea de cifras.** Bajo el dibujo queda solo lo que la frase no dice: en el motor, los semestres matriculados de toda la carrera (los que alimentan el ingreso por arancel); en el ingreso, quién paga y el ingreso por semestre matriculado. La diferencia va sin paréntesis repetidos («+30 (+5,0 %)») y la cifra de quién paga lleva su sujeto («Paga el Estado (gratuidad) 48,7 %»).
- **Dibujo.** El rótulo de la base del origen del flujo se parte en dos líneas («base» y su monto) y ningún texto empieza fuera del dibujo para montos de hasta 999.999,9 M$ (`lineasOrigen`). Desde 290 px de ancho no hay desplazamiento lateral: en el motor las columnas bajan hasta 12 unidades y se escribe un número de semestre de cada dos (`rotuloSemestre`); en el flujo, bajo 440 px los lados son más angostos, los nombres se parten en líneas, la variación va en su propia línea cuando no cabe junto al monto y la unidad pasa a texto bajo el dibujo; la tira parte su título en dos líneas. Cada destino lleva su propia etiqueta, con una muestra de su color y la variación solo en porcentaje (el monto de la diferencia está en la tabla): las etiquetas ya no se agrupan y, si no caben, el dibujo crece. El texto sigue en 13 px.
- **Nombres del flujo.** El flujo y la leyenda usan los nombres completos; dentro de un segmento chico de la tira se usa una forma corta («Estado», «Familia») y la leyenda deja a la vista de qué color es cada pagador. Lo que no cabe en un segmento va en texto corrido bajo la tira, con el nombre completo.
- **«Ver los datos».** En el desplegable queda solo lo que no se ve arriba (pie con la versión de datos y la unidad, duración nominal, tamaño del escenario, quienes siguen tras el último semestre, avisos y tablas); la presentación de la cohorte y la nota de que la escala de abajo es otra pasaron a la vista.

**Lógica pura probada** (`frontend/src/lib/quantumRadiografia.ts`, `quantumRadiografiaIngresos.ts`, `quantumFlujo.ts` y sus pruebas): `introRecorrido`, `fraseMotor`, `lineaMotor`, `fraseIngresos`, `lineaIngresos`, `tituloEje`, `ubicacionEjes`, `anchoColumna`, `rotuloSemestre`, `leyendaMotor`, `ladosFlujo`, `lineasOrigen` y `tituloTira`.

**Límites.** (1) La medida de los textos se estima por caracteres (7 px por carácter de 13 px), sin medirlos en el navegador; se revisó en pantalla a 390 y 1440 px el 17-12-2026. (2) Bajo 290 px el dibujo vuelve a desplazarse de lado.

**Para Pages.** Solo hay que reconstruir y subir el frontend: no hay ruta ni dato nuevo, ni `wh-api` que desplegar. Verificación en Pages en `docs/github-pages.md`.


## 30. Orden del tablero: de las cifras completas a lo que cambia (D155)

**Versión del motor:** 1.9.0, sin cambio. Solo frontend: no hay datos nuevos, ni rutas, ni cambios en el paquete. Todo sale del resultado `r` que ya llegaba.

**Problema.** El tablero se sentía desordenado. Los gráficos de matrícula e ingreso por año quedaban separados por un hueco vacío; «Por qué cambia» aparecía muy abajo; y «Finanzas» parecía mostrar solo lo que cambia con el escenario, no las cifras completas. Una persona que lo ve por primera vez debe ver primero las cifras completas y después los cambios.

**Orden por pestaña** (desde D155; corrige D153 y D154).

- **Todas las pestañas.** Resumen y, justo debajo, «Por qué cambia» (un solo montaje en `SimuladorQuantum.tsx`). Después, el contenido de la pestaña.
- **«Escenarios».** Las dos tarjetas (matrícula e ingreso por pagador), las notas de lectura a todo el ancho, el detalle en pestañas y «El recorrido de una generación».
- **«Finanzas».** (1) Año de referencia y línea de tiempo; (2) «Salud financiera de la UCN»: frase, cuatro tarjetas y dos gráficos lado a lado; (3) la cascada «Del ingreso por arancel al resultado de la UCN»; (4) «Qué cambia con el escenario» (sección 28), con sus dos gráficos lado a lado desde `xl` (`altoAportesPar`: el de las variables no queda más bajo que el de los años); (5) la tabla por facultad. «Salud financiera» se ve aunque la cascada no se pueda armar.
- **«Campus».** Sin cambio.

**«Por qué cambia» compacto.** A la vista: el título, la frase y una lista «variable · efecto». Todo lo demás (la tabla de aportes por separado, el paso a paso de cada variable, la nota del resultado, el botón «Ver el paso a paso en Finanzas» y «Cómo calcula el modelo») va en un solo «Ver el paso a paso», cerrado; dentro, el bloque de la última variable movida sigue abierto. El desplegable externo no se cierra solo al recalcular ni al mover otra variable. Sin variables, «Cómo calcula el modelo» es su propio desplegable. En «Finanzas» no se ofrece el botón que lleva a esa misma pestaña.

**Las dos tarjetas de «Escenarios».** Misma altura (`flex h-full flex-col`, con el dibujo en un contenedor `mt-auto`), el mismo alto de dibujo (`ALTO_PLOT_TABLERO`, 230 px) y los ejes alineados abajo. El selector «Base | Escenario» está en la fila del título, a la derecha, y baja debajo del título si no cabe. Las notas de lectura (`QuantumNotasGraficos`) van a todo el ancho bajo las dos tarjetas: la definición de la base, siempre a la vista, y «Cómo leer estos gráficos» con la referencia con más matrícula nueva, el angostamiento del rango y la interrupción de estudios, las que existan. Antes eran cuatro párrafos bajo el gráfico de matrícula (secciones 16 y 29).

**Gráfico nuevo: «Ingresos y costos por año (M$)».** Vive en «Salud financiera de la UCN», a la izquierda del gráfico «Resultado por año» (apilados bajo `xl`; mismo alto de dibujo y ejes alineados abajo). Función pura `opcionIngresosCostos(historia, ref, anios, ancho)` en `quantumGraficos.ts`: dos líneas, ingresos (azul) y costos (cobre), con los años de la planilla y los proyectados en un solo eje. La planilla y el escenario son series distintas del mismo color y no se unen. La base va punteada, más fina y del mismo tono, solo si difiere del escenario en algún año (a una decimal de M$, `hayDiferenciaIngresosCostos`). Líneas sin suavizar, un solo eje `scale: true`. El tooltip da ingresos, costos y resultado del año, y la base cuando difiere. La frase sobre el gráfico (`fraseIngresosCostos`) compara el primer y el último año proyectado («En la base» si nada cambia); la tabla de datos (`tablaIngresosCostos`) trae año, ingresos y costos de base y de escenario y el resultado del escenario (los años de la planilla, solo en las columnas del escenario). La nota de planilla y estimación queda visible una vez bajo los dos gráficos; las notas de la banda, de la tabla y del rango que se angosta pasaron a «Cómo leerlo».

**Tabla por facultad.** Se titula «Ingreso, costo y margen por facultad». Si algo cambia (`hayCambioFacultades`: alguna fila o el total difiere a más de una decimal de M$), muestra base y escenario de ingreso, costo directo y margen, bajo un encabezado de dos niveles, luego «Cambio del margen» y el botón de «Campus». Si nada cambia, una sola columna por medida y sin la del cambio. Sigue con desplazamiento horizontal en pantallas angostas y la primera columna fija.

**«Describir un escenario»** (sección 23) empieza cerrado; se abre con su botón y se pliega al aceptar, como antes.

**Lógica pura probada** (`frontend/src/lib/__pruebas__/quantumSalud.test.ts`, `quantumCadena.test.ts`; cifras inventadas): `opcionIngresosCostos`, `hayDiferenciaIngresosCostos`, `fraseIngresosCostos`, `tablaIngresosCostos` y `hayCambioFacultades`.

**Límites.** (1) La igualdad de altura de las tarjetas y la alineación de los ejes dependen de CSS y se verificaron en pantalla (390, 1280 y 1440 px) el 17-12-2026, no en pruebas. (2) El gráfico de ingresos y costos usa los montos de un solo año de referencia, el elegido arriba; no cubre error en los montos ni los aportes del Estado.

**Para Pages.** Solo hay que reconstruir y subir el frontend: no hay ruta ni dato nuevo, ni `wh-api` que desplegar. Verificación en Pages en `docs/github-pages.md`.

## 31. Cascada con una sola barra por paso (D156)

**Versión del motor:** 1.9.0, sin cambio. Solo frontend: no hay datos, rutas ni paquete nuevos.

**Problema.** La cascada «Del ingreso por arancel al resultado de la UCN» dibujaba dos barras por paso (base y escenario). Como los pasos flotan sobre el nivel que dejó el anterior, las dos barras de un mismo paso quedaban corridas aunque su monto no cambiara (por ejemplo, los costos centrales), y había que comparar posiciones para saber cuánto cambiaba cada variable.

**El dibujo** (`opcionCadena` en `quantumGraficos.ts`, series `custom` de ECharts). Una barra gris por paso con la base. El escenario no tiene barra propia: solo se dibuja lo que cambia, pegado al extremo de la barra de su paso (`tramosCambio`).

- **Lleno:** se agrega a la barra (más ingreso, o más costo).
- **Con borde punteado:** es una parte de la base que se pierde (menos ingreso, o menos costo).
- **Azul:** el cambio mejora el resultado de la UCN. **Naranja:** lo empeora. Un costo que sube va en naranja.
- Si un paso cambia de signo, se quita la barra completa y se agrega al otro lado del cero.

**Los montos.** Junto a cada barra va la suma: base, cambio y escenario («1.600 +120 = 1.720», cifras inventadas). El cambio es la diferencia de los dos montos redondeados, para que la suma cierre; si no llega a 1 M$, lleva una decimal. Puede diferir en 1 M$ del valor con decimal que muestran la frase y la información emergente. Un paso que no cambia lleva solo su monto. Bajo 560 px de ancho van en dos líneas: el escenario y, debajo, el cambio. Sin ningún cambio, el gráfico muestra solo la base.

**Información emergente.** El paso se lee del dato señalado y el recuadro no tiene animación, para que siempre corresponda a la franja marcada.

**Límite.** Cada cambio se ve contra su propia barra de base, no encadenado con los demás: el nivel del escenario no se dibuja paso a paso. El efecto total es el cambio de «Resultado UCN».

**Lógica pura probada** (`quantumCadena.test.ts`, cifras inventadas): `tramosCambio`, `tramosCadena`, `altoCadena` y `opcionCadena`.

**Para Pages.** Solo hay que subir el frontend.

## 32. La matrícula activa es la matrícula registrada (D157)

**Versión del motor:** 1.10.0 (antes 1.9.0). Cambian la matrícula, los ingresos y los costos; no cambian las tasas, los egresos, las salidas ni los flujos.

**Problema.** La matrícula activa era el stock: los estudios abiertos después de las salidas de `AAAA10`. El total de 2026 (12.143) coincidía con SIES (12.139) y con la cuenta de la DAI (12.159), pero por compensación. Medido en `202610`:

| | Personas |
|---|---|
| Stock (estudios abiertos) | 12.143 |
| − En interrupción, sin matrícula | −591 |
| + Egresaron (malla completa) y siguen matriculados; 322 son de Derecho | +357 |
| + Salen durante el semestre, matriculados al 30 de abril | +157 |
| + Matriculados fuera de la población (67 ingresaron antes de 2015) | +93 |
| **Matrícula registrada** | **12.159** |

Por carrera el error era grande: Derecho 552 y 580 contra 712 y 761, y Plan Común de Ingeniería Civil 164 contra 58. De esas 164 personas, 52 estaban matriculadas en Plan Común, 96 en su especialidad (D47 une ambos episodios bajo el código de Plan Común) y 16 en interrupción.

**Método** (`evaluation/quantum_matricula.py`, `motor.Matriculados`). El stock y los flujos no se tocan. La matrícula se lee de ellos en cada `AAAA10`:

```
matrícula[d] = Σ_g stock[d, g] · en_carrera[d, g]  +  Σ_{o≠d} stock[o, g] · en_otra[o→d, g]
             + Σ_l egresos[d, l semestres antes] · permanencia[d, l]  +  fuera[d] · 0,6^años
```

- `g` son los semestres cumplidos: 1–2, 3–4 y 5 o más. `en_carrera` incluye a quienes salen durante el semestre. `en_otra` solo existe para Plan Común.
- Las proporciones se miden con los tres últimos cortes y se contraen con 30 pseudo-personas (hacia la UCN, y la permanencia tras el egreso hacia la facultad). En Derecho sigue matriculado el 89 % en el semestre del egreso, cerca del 70 % dos años después y el 33 % a los cuatro; en el resto, casi nadie.
- El año de corte no se estima: es la matrícula registrada por carrera. También lo son la historia y lo observado en la validación.
- Quien se traslada durante `AAAA10` cuenta en su carrera de origen ese año y en la de destino desde el siguiente. Por eso «Cuántos quedan de cada generación» ahora suma la matrícula: antes faltaban unas 125 personas desde 2027.

**Validación con años pasados** (cada origen usa solo cortes hasta su fecha; error absoluto medio relativo, WAPE, contra la definición de cada columna):

| Origen | Total, antes | Total, ahora | Por carrera, antes | Por carrera, ahora |
|---|---|---|---|---|
| 202010 | 3,0 % | 4,4 % | 14,5 % | 14,5 % |
| 202110 | 6,2 % | 3,8 % | 12,4 % | 11,5 % |
| 202210 | 3,7 % | 2,1 % | 9,2 % | 8,4 % |

Desde 202210 el motor le gana a la persistencia (3,6 %) y ahora también a la tendencia lineal (4,0 %). Desde 202010 y 202110 la persistencia le gana (1,7 % y 2,0 %): a esas poblaciones les faltan las cohortes anteriores a 2015.

**Rango probable.** El ensanchado del rango ya no puede bajar con el plazo (`ensanchar`): si la cobertura falla en un plazo, los más largos también se ensanchan, con el mayor error medido hasta ahí. Para seis años solo hay un origen (202010) y su error bajó a 1 %, así que sin esta regla el rango de 2032 en adelante quedaba en ±1 %, más angosto que el de 2027. Ahora es cercano a ±11 % en todo el horizonte, y la nota «el rango se angosta» (sección 29) deja de aparecer en la UCN.

**Interrupción en porcentaje.** El documento guarda la proporción en interrupción como fracción y la página la mostraba como porcentaje («0,0 %»). `datos.py` la convierte al leerla: 4,9 % en la UCN.

**Efecto.** La base UCN a 10 años llega a 12.909,6 (antes 12.918,4). Cambia la composición: el ingreso de Derecho, que estaba cerca de 23 % bajo, queda con su matrícula completa.

**Límites.** (1) Las proporciones se suponen constantes y no responden a las variables: subir la retención no baja la proporción en interrupción. (2) El motor sigue proyectando de más, entre 1,5 % y 2,6 % desde 2022. En Derecho proyecta de menos: hasta 6 % desde 2022 y hasta 30 % desde 2020, porque su matrícula subió en 2024; por eso su rango es muy ancho. (3) La matrícula sigue sin ser la cifra SIES, que pasa por la revisión del Ministerio (20 personas de diferencia en 2026). (4) El gráfico de flujos sigue contando estudios abiertos, así que su total no es la matrícula; la página lo explica.

**Cargar los datos** (en `Redes/`, con `DEV_*`): `python -m evaluation.quantum_matricula` mide y escribe `artefactos/quantum_matricula.json` (solo lectura, agregados); `python -m evaluation.quantum_matricula --cargar VERSION` crea una versión nueva a partir de `VERSION`, que no se modifica. Una ejecución completa de `quantum_documento` ya lo incluye. Una versión sin el bloque `matriculados` funciona como antes.

**Para Pages.** Orden en `docs/github-pages.md` (D157).

## 33. Estudiantes por profesor de planta (D158)

**Versión del motor:** 1.10.0, sin cambios. Es un indicador y todo es opcional: un paquete o un documento de costos sin planta da exactamente los resultados de siempre.

**Qué muestra.** En la pestaña «Campus» de DAI Simulador, bajo la ficha de la unidad y sobre la tabla de cifras: una frase de lectura, tres cifras (UCN, Antofagasta, Coquimbo) y una tabla por facultad con estudiantes, JCE de planta, la razón en el año de corte, en la base, en el escenario y su diferencia. Compara el año elegido con el corte y con la base. Las columnas de base, escenario y diferencia aparecen solo si alguna facultad cambia frente a la base; si no, la tabla lleva una sola columna del año elegido. No tiene efecto sobre nada.

**Definición.** Estudiantes (la misma matrícula esperada de las unidades) divididos por las JCE de planta. Planta es contrato indefinido o a plazo fijo; la JCE es horas semanales entre 44. Los profesores por hora (honorarios) y las filas sin contrato (becarios) quedan fuera y se informan aparte.

**Fuente.** El listado de académicos del SIES (hoja `academicos_f`). Es una nómina de un año; el archivo no se guarda en el repositorio.

**Reparto.** Cada unidad del SIES se cruza con una unidad y sección de costos (tabla `UNIDADES` de `quantum_docentes.py`) y se reparte entre las carreras con `repartir` de la capa de costos y los créditos del último año completo (2025). Una facultad es la suma de sus carreras. Una sede es su planta física (carreras más institutos y centros sin carreras); la UCN, la suma de las sedes. Una unidad con planta que no esté en la tabla es un error que la nombra. Se escribe solo si lo repartido más lo no asignado suma la fuente y al menos 80 % de las JCE llega a carreras.

**Variable.** «Planta académica» multiplica la planta del escenario: un 10 % más de gasto se toma como un 10 % más de JCE. Lo no asignado de una sede solo se mueve en los años en que todas sus carreras tienen el mismo porcentaje. Sin variable, la planta es fija en todos los años.

**Límites.** (1) Menos estudiantes por profesor no es por sí solo mejor calidad. (2) Un departamento que dicta ramos a otras carreras cuenta donde enseña, no donde está su sede administrativa. (3) La planta es la del año de la nómina, no una proyección. (4) Las JCE de institutos y centros cuentan en la UCN y en las sedes, no en las facultades.

**Cargar los datos** (en `Redes/`, con `DEV_*`): `python -m evaluation.quantum_docentes --extraer RUTA.xlsx` escribe `artefactos/quantum_docentes.json` (ignorado por git; solo totales). `python -m evaluation.quantum_docentes --cargar [VERSION]` crea una versión nueva de `quantum_costos` con la planta por carrera y `meta.docentes`, sin tocar la anterior. Después, reinicie el backend local.

**Para Pages.** Orden en `docs/github-pages.md` (D158).

**En el mapa (D159).** El mismo indicador es la tercera opción de «Qué muestran las columnas» en la vista «Campus»: una columna por facultad con su razón, el anillo de la base y el color del cambio frente a ella, como las otras medidas. La razón no se suma ni se promedia: el total de una sede o de las dos es la fila de la sede o de la UCN (incluye la planta sin asignar a carreras, igual que el panel), y con una facultad elegida es la suma de sus estudiantes dividida por la suma de sus JCE. La escala de alturas usa la mayor razón de las dos sedes, de todos los años, en la base y el escenario. La planta se reparte entre las carreras según los ramos que toman sus estudiantes, no según el departamento que contrata: una cifra por departamento no sería la de su propia planta y engañaría. Por eso, con esta medida la vista queda por facultades (se oculta «Ver por») y la ficha no trae carreras. Es solo frontend: el motor y el paquete no cambian.
