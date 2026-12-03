# DAI Quantum, fase 1 «Quantum Core»: motor de cohortes y laboratorio de escenarios

**Fecha:** 02-12-2026 · **Estado:** borrador para aprobación · **Enfoque elegido por el usuario:** B, «motor de cohortes en el backend» · **Diagnóstico de la fase 0:** [`docs/quantum/fase0-diagnostico.md`](../../quantum/fase0-diagnostico.md)

## 1. Intención

La dirección de la UCN quiere **probar decisiones antes de tomarlas**: abrir más vacantes, mejorar la retención, acortar la duración real. También quiere ver qué le pasaría a la universidad completa durante los próximos 10 años o más. DAI Neural anticipa lo que les ocurrirá a los estudiantes actuales, y el simulador de vacantes (D131) mide el efecto de cambiar las vacantes de una carrera por un año. Ninguno arrastra **la matrícula completa** (las cohortes que ya están más las que vienen) ni permite **guardar, comparar y reproducir** escenarios.

**Decisiones del usuario (02-12-2026):**
1. DAI Quantum es **una evolución del módulo «DAI Simulador»** (`simulador`), no un módulo nuevo. El simulador de vacantes pasa a ser su primera pieza de admisión.
2. El motor es un **motor de cohortes en el backend** (enfoque B). Redes calcula y exporta tasas agregadas, y el backend solo hace aritmética sobre ellas.

**Quién lo usa:** la dirección universitaria y el equipo DAI, en la página `/simulador`. La DAI lo mantiene.

**Éxito:** una autoridad elige la UCN, una sede, una facultad o una carrera, cambia vacantes, retención o egreso, y ve a 10 o 15 años cuántos estudiantes habría, cuántos egresarían por año y por cohorte, y cuánto cambia respecto del escenario base. Todo con un rango honesto, con los supuestos a la vista y con un escenario que puede guardar, duplicar, exportar y volver a ejecutar con el mismo resultado.

## 2. Hechos medidos (base del diseño)

Detalle y rutas en el diagnóstico de la fase 0. Lo esencial:

- **Estados por semestre:** `neural_core.evento_estado` (`cod_estado`, `cod_causal`, `periodo`, `cod_programa`) agrupado en clases por `Redes/pipelines/normalize/states.py`: matrícula, interrupción, salida, reingreso, egreso o titulación, y corrección del sistema. Los episodios están en `neural_core.episodio_programa` y los títulos en `neural_core.titulacion` (desde `banner_titulados`).
- **Definición vigente de salida y egreso (T3):** egreso es el primer estado de egreso o titulación, o una fila enlazada en `titulacion`. Salida es un estado de salida no seguido de matrícula, o la ausencia de 2 periodos cerrados. **La interrupción no es salida** (`rules_t3.py`). Las salidas se separan en cambio de programa (`neural_mart.programa_traslados`), eliminación académica (estado `E` con causal académica) y «dejó la UCN» (`vista_historica.clasificar`).
- **Egreso y titulación no se distinguen** en los códigos de estado (G, Z, K, L y U son la misma clase). La titulación solo se puede reconstruir desde `neural_core.titulacion`.
- **Cobertura:** estados desde 201510 (`COHORTE_MIN = 2015`). Último periodo cerrado: `202610`. **Las eliminaciones `E` están incompletas desde 202420** (`E_COMPLETO_HASTA = "202410"`, consulta pendiente P75).
- **Sede:** existe por programa (`neural_core.programa.sede`), no por estudiante y periodo.
- **No existe** una tabla de tasas por programa × semestre desde el ingreso con denominador en riesgo, ni una serie de matrícula activa por programa × año calendario, ni persistencia de escenarios. Lo más cercano es `metrics_t3.aalen_johansen` (riesgos competitivos sobre semestres enteros) y `neural_mart.cohorte_semestre` (`n_activos`).
- **Error histórico (D129):** escalas en puntos, por plazo, con varianza entre programas. Los cambios de nivel se suman linealmente y el muestreo en cuadratura. El intervalo que considera solo el muestreo (Bernoulli) **no basta**: los totales observados cayeron dentro en 4 de 10, 1 de 24 y 2 de 8 casos.
- **Backend:** lee `neural_*` con una conexión de solo lectura (`NEURAL_DATABASE_URL`). Escribe en `boveda` con el rol de mínimo privilegio `boveda_app`, que hoy no puede hacer UPDATE ni DELETE. No tiene `numpy`.

## 3. Objetivos de la fase 1

1. **Tasas base por programa (en Redes).** Para cada programa y cada semestre regular desde el ingreso `j = 1..J`, se calculan las **probabilidades condicionales** (riesgo discreto) de cada desenlace entre quienes siguen en riesgo al inicio de `j`:
   - `egreso`, `cambio_programa`, `eliminacion` y `dejo_ucn`, mutuamente excluyentes; seguir es el complemento.
   - Se usan las mismas definiciones de T3 y de `vista_historica.clasificar`. El denominador es la población en riesgo, como en `aalen_johansen`, con censura al corte.
   - Se agrega `J` como el último semestre con al menos 30 personas en riesgo en la carrera. A partir de ahí la tasa de cola es constante e igual a la del tramo final agrupado.
2. **Ventana de estimación:** las tasas base se estiman con la exposición de los **últimos 5 años cerrados** (periodos 202120–202610), no con cohortes completas. Así representan las «condiciones actuales» y no las de 2015.
   - La salida **total** usa toda la ventana.
   - El **reparto entre eliminación y «dejó la UCN»** usa solo periodos hasta 202410, porque `E` está incompleto después. Se aplica la proporción medida a la salida total.
3. **Contracción de carreras pequeñas.** Cada tasa se estima como Beta-binomial y se contrae hacia la tasa de su facultad en el mismo `j`, con fuerza `m = 30` (pseudo-personas). Se guardan los parámetros Beta, que sirven para la incertidumbre.
4. **Stock inicial:** episodios vigentes en `202610` (sin egreso ni salida al corte, incluidos los que están en interrupción) por programa × `j`. La proporción en interrupción se informa como característica, no como estado.
5. **Serie histórica** de matrícula activa, ingresos, salidas por causa y egresos por programa × año calendario (2016–2026), con las mismas definiciones. Se concilia con `dai_indicadores.mv_matricula_carrera` y la diferencia se informa: Quantum **no** produce la cifra oficial.
6. **Ingresos base:** ingresos regulares por programa en 2026 (episodios cuyo ingreso **no** es un traslado interno). Los traslados entrantes los genera el motor (objetivo 8), así que se excluyen aquí para no contarlos dos veces.
7. **Motor de cohortes (en el backend, sin I/O).** Paso semestral desde 202620 hasta el horizonte (1, 3, 5, 10 o 15 años; se muestra por año). En cada semestre:
   1. entra la cohorte nueva en `j = 1` (solo en semestres `10`);
   2. a cada `S[p, j]` se le aplican las tasas: los eventos de cada desenlace son `S × h_k`;
   3. los que siguen pasan a `j + 1`;
   4. los cambios de programa se reparten entre carreras de destino según la matriz histórica de destinos (`programa_traslados`, ventana de 5 años) y entran en `j = 1` del destino;
   5. se acumulan egresos, titulaciones (objetivo 9), salidas por causa y matrícula activa.
8. **Conservación (verificada en cada paso y en las pruebas):**
   - Por carrera: activos(t+1) = activos(t) + ingresos + traslados entrantes − egresos − salidas por causa − traslados salientes.
   - En la UCN, los traslados internos suman cero.
   - Ninguna cantidad es negativa, las tasas están en [0, 1] y su suma en cada `j` es ≤ 1.
   - La titulación no vuelve a descontar.
9. **Titulación.** Redes mide, por programa, la proporción de egresos con fila en `titulacion` y la distribución del rezago egreso → título en semestres. El motor convierte los egresos en titulados por año calendario y por cohorte **sin restarlos del stock**. Si la proporción con título enlazado es inferior al 80 %, la página muestra solo egresos, con el aviso «titulación no medible con los datos actuales».
10. **Palancas del escenario** (por carrera, conjunto de carreras, facultad, sede o UCN; con aplicación inmediata, desde un año o gradual entre dos años):

| Palanca | Unidad | Cómo actúa | Rango permitido |
|---|---|---|---|
| Matrícula nueva | absoluto o % | cambia el tamaño de la cohorte que entra | −50 % a +50 % y ≥ 0 |
| Vacantes | ± personas, en pasos de 5 | usa el tramo de D131: matrícula esperada = vacantes − vacantes sin llenar | solo los tramos que existen en D131 |
| Retención de primer año | ± pp | escala las tasas de salida en `j = 1, 2` con un factor `f` que se resuelve numéricamente para lograr el Δ pp en el escenario base | el resultado debe quedar en [0, 99 %] |
| Salida en años posteriores | −x % | multiplica las tasas de salida en `j ≥ 3` | −50 % a +50 % |
| Egreso oportuno | ± pp | escala las tasas de egreso en `j ≥ duración nominal − 1` para lograr el Δ pp en el egreso al plazo nominal + 2 semestres | igual que retención |

   **Precedencia:** «vacantes» y «matrícula nueva» no pueden aplicarse a la misma carrera en el mismo año; la API lo rechaza con 422. Los resultados (matrícula total, egresos) son endógenos: nunca se pueden fijar. Cada palanca declara si es **controlable** (vacantes, matrícula nueva) o un **supuesto de efecto** (retención, salida, egreso), y el supuesto lleva el aviso «el simulador no sabe qué acción logra este cambio».
11. **Incertidumbre:**
   - El valor central es determinista (valor esperado).
   - El rango sale de **Monte Carlo** con semilla: en cada realización se sortean las tasas desde sus Beta (incertidumbre del parámetro) y luego los eventos como multinomiales sobre el stock (variación del proceso). Por defecto 500 realizaciones, máximo 2.000. Se informan los percentiles 5, 50 y 95.
   - El backtest (objetivo 13) mide la **cobertura** de ese rango. Si en algún plazo cae bajo 80 %, se ensancha con una escala de error de nivel medida en el backtest, como en D129: se suma linealmente, por plazo. La página dice cuál de los dos rangos muestra.
12. **Escenarios guardados:**
    - Se crean, editan, duplican, archivan y comparan.
    - Cada uno guarda las palancas, el alcance, el horizonte, la semilla, el número de realizaciones, la `version_datos` del mart y la `version_motor`.
    - **Ejecutar dos veces el mismo escenario da el mismo resultado**. Para eso el mart conserva las versiones anteriores.
    - El resultado no se guarda: se recalcula. Una caché en memoria indexa por la huella del escenario.
    - El **escenario base** viene incluido, sin palancas: ingresos de 2026 constantes y tasas actuales constantes.
13. **Validación temporal (backtest) antes de publicar:**
    - Orígenes: 202010, 202110 y 202210.
    - Para cada origen, Redes reconstruye **con la información disponible en ese momento** las tasas (ventana de 5 años previa al origen), el stock inicial y la matriz de traslados. Los ingresos reales de los años siguientes se dan como conocidos, para aislar el motor.
    - El motor proyecta hasta 202610 y se compara con lo observado: matrícula activa por año, egresos por año calendario y salidas, para la UCN, cada facultad y cada carrera con al menos 30 activos.
    - Métricas: WAPE, MAE, sesgo y cobertura de los percentiles 5–95.
    - Referencias: **persistencia** (stock constante) y **tendencia lineal** de los últimos 3 años.
    - **Puerta:** en la UCN y a 2 o más años, el motor debe ganarle a la persistencia en matrícula activa y en egresos. Si no lo logra, la página lo declara en un aviso destacado.
    - Los resultados se ven en la sección «Metodología y validación».
14. **Página** (dentro de `/simulador`; detalle en la sección 7): escenario base frente a uno o más escenarios, matrícula activa por año (histórico, base y escenario, con rango), flujos del año elegido (Sankey), matriz de cohortes, egresados y titulados por año y por cohorte, diferencias absolutas, porcentuales y acumuladas, supuestos y avisos junto a las cifras, y exportación a CSV y JSON.

## 4. No objetivos y antiobjetivos

- **No** modela admisión ni demanda (postulaciones, puntajes, elasticidades): es la fase 2. Las vacantes solo usan lo que D131 ya mide.
- **No** usa los modelos de ML en vivo ni puntúa estudiantes en el backend: es la fase 3. Las tasas son empíricas. La fase 3 podrá reemplazarlas por tasas que vengan de T1, T3 y T5.
- **No** incluye finanzas, capacidad, optimización ni asistente con IA (fases 4 a 6). Tampoco incluye el mapa geográfico de la Torre, porque su repositorio no está disponible.
- **No** distingue cohortes por vía de admisión ni por perfil dentro de una carrera: el estado es (carrera, `j`).
- **No** modela el reingreso tras una salida: una salida es definitiva, como en T3. El reingreso posterior queda dentro de la tasa observada.
- **No** está en el modo Pages (GitHub Pages con PIN). El motor necesita el backend, y la regla del proyecto prohíbe publicar ahí agregados institucionales sensibles.
- **No** decide nada sobre personas ni excluye a nadie. Solo trabaja con agregados.
- **Antiobjetivos:**
  - que una palanca de efecto («+3 pp de retención») se lea como si el simulador supiera cómo lograrlo;
  - que la matrícula de Quantum se confunda con la cifra oficial (SIES);
  - que se muestre un rango más estrecho que el error medido en el backtest.

## 5. Enfoques

| Enfoque | Qué hace | Costo | Decisión |
|---|---|---|---|
| A. Curvas precalculadas que se suman (como D131) | Redes precalcula curvas por carrera y la página las suma | Los efectos no son lineales: un cambio de retención se compone con los años y entre palancas. No permite guardar escenarios arbitrarios | Descartado |
| **B. Motor de cohortes en el backend** | Redes exporta tasas agregadas; el backend proyecta y aplica las palancas | Hay que construir tasas y series que hoy no existen, y una base para escenarios | **Elegido** |
| C. Microsimulación por estudiante con los modelos en vivo | El backend puntúa estudiantes reales y sintéticos con T1, T3 y T5 | Lleva modelos y predicciones individuales al servidor (lo prohíbe D27), es lento y se descartó en D131 | Descartado para la fase 1; posible en la fase 3, offline en Redes |

## 6. Arquitectura

```
Warehouse (solo lectura)
   │ extract (existente)
   ▼
Redes: neural_core / neural_mart ──► evaluation/quantum_tasas.py  ──► artefactos/quantum_tasas.json
                                      (tasas, stock, series, traslados, titulación, entradas del backtest)
                                         │ pipelines/marts/quantum_tasas.py (agrega una versión; no borra)
                                         ▼
                              neural_mart.quantum_tasas (version_datos, cod_programa, contenido jsonb)
                                         │ solo lectura (NEURAL_DATABASE_URL)
                                         ▼
Backend: services/simulador/quantum/
   datos.py      lee el mart → objetos inmutables (sin SQL fuera de aquí)
   motor.py      proyección + Monte Carlo (numpy, sin I/O, función pura)
   palancas.py   validación, precedencia y resolución de factores
   validacion.py backtest con el MISMO motor sobre las entradas del mart
   escenarios.py repositorio de escenarios (BOVEDA_DATABASE_URL, rol boveda_app)
routers/simulador.py (rutas nuevas /simulador/quantum/*; require_module("simulador"))
   │
   ▼
Frontend: /simulador → pestañas «Escenarios» (Quantum) y «Vacantes» (D131)
```

- **Un solo motor:** el backtest corre en el backend con el mismo código que se sirve, sobre entradas agregadas que exporta Redes. Así no hay dos implementaciones que puedan divergir.
- **Dependencia nueva:** `numpy` en `backend/requirements.txt`. Con Python puro, el Monte Carlo (≈80 carreras × 20 semestres × 30 pasos × 500 realizaciones) tarda varios segundos. Con `numpy` tarda menos de uno. Es una biblioteca, no infraestructura.
- **API** (todas con `require_module("simulador")`; los esquemas de respuesta son listas permitidas, como en D131):

| Método y ruta | Rol | Qué hace |
|---|---|---|
| `GET /simulador/quantum/base` | lector | catálogo de alcances (UCN, sedes, facultades, carreras), palancas con rango y unidad, `version_datos`, horizonte máximo y serie histórica |
| `POST /simulador/quantum/ejecutar` | lector | ejecuta un escenario sin guardarlo (cuerpo: alcance, palancas, horizonte, semilla, realizaciones) y devuelve la base, el escenario y sus diferencias |
| `GET/POST /simulador/quantum/escenarios` | lector | lista los escenarios del módulo y crea uno |
| `GET/PUT /simulador/quantum/escenarios/{id}` | lector, solo el autor (o un administrador) edita | lee y edita |
| `POST /simulador/quantum/escenarios/{id}/duplicar` y `/archivar` | lector, solo el autor (o un administrador) archiva | duplica y archiva (no hay DELETE) |
| `GET /simulador/quantum/escenarios/{id}/exportar?formato=csv\|json` | lector | CSV de resultados o JSON reproducible (parámetros, versiones, semilla y resultados) |
| `GET /simulador/quantum/validacion` | lector | resultados del backtest de la `version_datos` vigente (con caché) |

- **Persistencia:** migración `backend/sql/010_simulador_escenarios.sql` (idempotente) con:
  - `boveda.simulador_escenario`: `id uuid`, `nombre`, `descripcion`, `autor_correo`, `creado`, `modificado`, `archivado bool`, `parametros jsonb`, `version_datos`, `version_motor`, `semilla`, `realizaciones`, `origen_id` (para los duplicados);
  - `boveda.simulador_ejecucion`: auditoría de quién ejecutó qué huella y cuándo;
  - permisos para `boveda_app`: SELECT, INSERT y UPDATE sobre la primera, e INSERT sobre la segunda.
  
  Si no se puede registrar la auditoría, la ejecución falla (falla cerrado, igual que `auditoria_texto`).
- **Mart:** migración `Redes/sql/core/042_quantum_tasas.sql`, tabla `neural_mart.quantum_tasas(version_datos text, cod_programa text, facultad text, contenido jsonb, PRIMARY KEY (version_datos, cod_programa))`. Hay una fila `meta` por versión (fecha, corte, ventana, definiciones y huella de los datos de origen) y la fila `backtest` con las entradas de cada origen. La exportación **agrega** una versión y nunca borra las anteriores.

### 6.1 Precisiones (respuestas a la revisión del constructor; decisiones del controlador)

| Tema | Decisión |
|---|---|
| Palancas sobre un grupo | Una palanca sobre una facultad, una sede, un conjunto de carreras o la UCN se aplica **igual a cada carrera del grupo**: el mismo %, los mismos pp o el mismo paso de vacantes. No se reparte un total. La interfaz muestra a cuántas carreras afecta |
| Qué tasas escalan las palancas | Retención y salida posterior escalan solo **`eliminacion` + `dejo_ucn`**. `cambio_programa` no cambia, porque no es una pérdida para la UCN. Egreso oportuno escala solo `egreso`. Lo que deja de salir (o de egresar) pasa a «sigue». Si un escalamiento haría que la suma supere 1, se recorta y la palanca se marca `saturada`. El objetivo en pp se resuelve **por carrera**, sobre la retención base de cada una |
| Vacantes después de 2027 | La curva de D131 (matrícula esperada por tramo) se supone estable para los años siguientes: el pool de postulantes de cada año se parece al de 2026. Así se declara en los supuestos. La palanca solo ofrece los tramos que existen en D131 (pasos de 5, hasta donde alcance el pool), así que no hay valores fuera de rango. En las carreras sin tramos de D131 la palanca de vacantes no está disponible y se usa «matrícula nueva» |
| Definición de matrícula activa por año | Episodios vigentes en el **primer semestre** del año (`AAAA10`), después de que entra la cohorte nueva. Es el punto más cercano al corte oficial de abril. El motor avanza por semestre, pero el valor anual se reporta en `AAAA10`; los flujos del año suman sus dos semestres |
| Población | La misma población de pregrado de DAI Neural (la de `snapshot_t3` y `vista_historica`). Postgrado, planes especiales y continuidad de estudios quedan fuera. La conciliación con `mv_matricula_carrera` se hace sobre los programas comunes y la diferencia se informa |
| Visibilidad de escenarios | Todo usuario con acceso al módulo **ve y ejecuta** los escenarios guardados no archivados (es una herramienta de planificación compartida) y puede duplicarlos. Solo el autor o un administrador edita y archiva. Los archivados solo los ven su autor y los administradores. La auditoría de ejecuciones queda en la base, sin endpoint |
| Latencia | `/ejecutar` es **síncrono**. Meta: menos de 2 s para la UCN con 500 realizaciones. Con alcance UCN el máximo es 1.000 realizaciones, y con una carrera o facultad, 2.000. La caché en memoria es por proceso; no se agrega infraestructura compartida |
| Celdas pequeñas | Se sigue el criterio vigente de DAI Neural (D122): los agregados por carrera se muestran **sin supresión** al mismo público autorizado del módulo, y Quantum no publica nada más fino que Neural. Ninguna salida permite deducir el pronóstico de una persona, porque no hay filas por persona. El stock inicial por (carrera, `j`) no se expone, solo por (carrera, cohorte), como en `cohorte_semestre`. Esto **reemplaza** la regla de 5 de la sección 8 |
| Backtest con poca historia | En el origen 202010, la ventana es 201510–202010 (más corta), y así se declara. Las carreras con menos de 30 personas en riesgo al origen usan las tasas de su facultad, igual que el motor. Las carreras abiertas después de un origen entran solo por los ingresos reales que se le dan al motor. Las cerradas siguen en la comparación con su stock. La puntuación por carrera solo incluye carreras con al menos 30 activos durante todo el periodo; la de la UCN y la de cada facultad incluyen todo |
| ¿La puerta bloquea? | No. Si el motor no gana a la persistencia, o si la cobertura sigue bajo 80 % después de ensanchar, la página sale con un aviso destacado (como `aviso_validacion` en D131). Publicar o dar accesos es decisión del usuario |

## 7. Interfaz

Dentro de `/simulador`, la pestaña nueva «Escenarios» va primera y «Vacantes» (D131) segunda. Sigue el tema oscuro sobrio de la Bóveda (`paleta.ts`, `--portal-*`), con ECharts por el cargador existente (`EChartsChart`) y el Sankey ya usado en Traslados.

```
┌ Alcance: [UCN ▾] [Sede ▾] [Facultad ▾] [Carrera ▾]   Horizonte: [10 años ▾]   Escenario: [Base + «Mi escenario» ▾] [Guardar] [Duplicar] [Exportar ▾] ┐
├──────────── Palancas ────────────┬──────────── Matrícula activa por año ─────────────────────────────────────────┤
│ Matrícula nueva   [+10 %] 2027   │  ── histórico (línea continua)  ┄┄ base  ━━ escenario  ░ rango 5–95 %        │
│ Vacantes          [+10]  2027    │                                                                               │
│ Retención 1.er año [+3 pp] 2028→30│                                                                              │
│ Salida posterior  [0 %]          │                                                                               │
│ Egreso oportuno   [0 pp]         ├──────── Impacto frente a la base ─────────────────────────────────────────────┤
│ (supuesto de efecto ⚠)           │ Matrícula 2036: +412 (+3,1 %) [+250 … +580] · Egresados acumulados: +190 …    │
├──────────────────────────────────┴───────────────────────────────────────────────────────────────────────────────┤
│ Flujos de [2030 ▾]: Sankey ingresan → siguen / egresan / cambian / salen   |   Matriz de cohortes (cohorte × año)  │
├──────────────────────────────────────────────────────────────────────────────────────────────────────────────────┤
│ ◀ ▶ ⏯  2026 ━━━━━━●━━━━━━━━━ 2036   velocidad [1×]                                                                 │
├──────────────────────────────────────────────────────────────────────────────────────────────────────────────────┤
│ Supuestos · Avisos · Metodología y validación (backtest, cobertura, fuentes, versiones)                            │
└──────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

- **Tres registros visuales distintos:** histórico (observado, continuo), proyección (base, punteada) y escenario hipotético (color de acento), siempre con la banda de incertidumbre.
- **La línea de tiempo** mueve el año del Sankey y de la matriz. El modo reproducción solo avanza años ya calculados: no hay animaciones que finjan cálculo.
- **Los avisos van junto a la cifra:** «matrícula según definiciones de DAI Neural, no la cifra oficial», «supuesto de efecto», «rango ensanchado por el backtest» y «titulación no medible», cuando aplique.
- **Accesibilidad:** navegación por teclado en las palancas y la línea de tiempo, `ariaLabel` en cada gráfico y la tabla de datos accesible bajo cada gráfico.
- **Textos de la interfaz** en español neutro y en oración. Las cifras usan coma decimal.

## 8. Restricciones

- Almacén de solo lectura. Las credenciales de desarrollo solo se pasan en línea por comando. Nunca se lee 202620.
- Solo agregados en el mart, la API y el navegador, con el criterio de divulgación de la sección 6.1.
- `cohorte_anio` nunca es una variable. Sin decisiones automáticas sobre personas.
- Código y comentarios en inglés. Documentos y textos de la interfaz en español neutro.
- TDD. Sin commit sin el OK del usuario. Se registra una decisión D132 en `Redes/docs/00_plan.md`.

## 9. Lo que queda al constructor

- Cómo identificar en los datos los ingresos por traslado interno (objetivo 6): la ruta probable es la fila destino de `programa_traslados`.
- Si `tiempo` de T3 cuenta semestres regulares desde la admisión (el `j` de `snapshot_t3_semestre`). Si no, construir `j` con `regular_ordinal`.
- La forma exacta del contenido jsonb del mart y de los esquemas de respuesta, siguiendo los patrones de `simulador_vacantes` y `vista_proyeccion`.
- El método numérico para resolver los factores de las palancas en pp (bisección sobre `f`).
- La organización interna de los componentes del frontend, siguiendo `SimuladorVacantes.tsx` y `NeuralTraslados.tsx`.
