# DAI Neural — Histórico con cifras que concilian (etapa 1) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reorganizar la pestaña Histórico en secciones con población declarada y resúmenes que concilian entre sí y con las cifras oficiales SIES, sin selectores (etapa 1).

**Architecture:**
- Redes calcula todo de antemano. Un lector nuevo y de solo lectura del warehouse (`evaluation/vista_oficial.py`) deja las cifras SIES en `artefactos/oficial_sies.json`. `evaluation/vista_historica.py` arma los bloques nuevos (embudo de la trayectoria, eliminados por año y persona, cuadres) y verifica que las sumas cuadren antes de escribir. El exportador regenera `neural_mart.vista_historica`.
- El backend solo amplía `HistoricoVista` de forma aditiva. El endpoint y sus parámetros no cambian.
- El frontend reemplaza «Lo esencial» y los cuatro temas por cinco secciones: cuatro con población y resumen propios, más «Cómo funciona el modelo». Pages se vuelve a publicar con el mismo número de respuestas, con el OK del usuario.

**Tech Stack:**
- Python 3 con pandas y psycopg 3; pytest (Redes con `.venv-ml`, backend con `backend/.venv`).
- FastAPI y Pydantic v2.
- Next.js y TypeScript, sin runner de pruebas: se verifica con `npx tsc --noEmit`, `npm run build:pages` y revisión en el navegador.

**Spec:** `docs/superpowers/specs/2026-11-23-neural-historico-conciliable-design.md`. Este plan cubre solo «Etapa 1». La etapa 2 (selectores) queda fuera. Las formas de datos nuevas están anidadas para que la etapa 2 agregue `por_cohorte` dentro de la misma respuesta sin cambiar las de la etapa 1.

## Global Constraints
- **Modelos:**
  - No se reentrena ningún modelo.
  - Las predicciones quedan idénticas byte a byte: `sha256sum Redes/artefactos/preds/*.npz` debe dar lo mismo antes de la tarea 3 y después de la tarea 5.
  - Solo cambian las vistas que se calculan a partir de las predicciones.
  - «Lo que el modelo esperaba» se muestra solo en cohortes de prueba.
- **Datos personales:**
  - Solo agregados. Nunca se escribe RUT, nombre, correo, fecha de nacimiento, nota individual, `docente_key`, NRC ni sección.
  - No hay filas ni listas por estudiante.
  - `persona_key` y `episodio_id` se usan solo dentro de los frames, para contar, y nunca llegan al documento.
  - Grupos de menos de 10 llevan la marca «pocos casos» (`POCOS_CASOS = 10`) y nunca se suprimen.
- **Warehouse:**
  - Es de solo lectura.
  - La única excepción es la publicación de Neural, que escribe solo `percepcion.neural_respuesta` y `percepcion.neural_publicacion`, solo en la tarea 9 y solo tras el OK explícito del usuario.
  - Las credenciales se pasan en línea en cada comando (`WH_HOST`, `WH_PORT`, `WH_DB`, `WH_USER`, `WH_PASSWORD`, y `NEURAL_WH_DATABASE_URL` para el publicador). Las entrega el controlador al momento de correr.
  - Nunca se escriben en archivos, registros ni en este plan.
  - No se leen archivos `.env`.
- **Consultas largas:** si una consulta larga se detiene, se cancela su backend con `SELECT pg_cancel_backend(<pid>)` (el pid sale de `pg_stat_activity`).
- **Sin commits:** cada tarea termina dejando los archivos en el área de preparación para revisión (`git add …`). Los commits y pushes los hace el controlador al final, con el OK del usuario.
- **Esquema aditivo (decisión 8 del spec):**
  - Se conservan todos los campos actuales de `HistoricoVista`, incluidos los que hoy solo alimentan «Lo esencial»: `semestres.pct_bajas_primer_anio`, `siguieron.pct_siguieron` y `eliminados.clave`.
  - Sus valores pueden cambiar de cálculo, pero no de nombre ni de tipo.
  - Todo campo nuevo es opcional en el backend y en los tipos TypeScript.
- **Copia:**
  - Textos de interfaz en español neutro, en `frontend/src/lib/neuralLenguaSimple.ts`.
  - Numerador y denominador siempre visibles («2.256 de 2.400 (94 %)», nunca solo «94 %»).
  - Cada sección abre con su línea de población.
  - Toda suma que aparece en pantalla cuadra con su total; lo que no se puede clasificar se nombra («sin información: N»).
  - Se mantiene el grep de `.github/workflows/pages.yml` (`curacion|forzar|dev-login|accounts\.google\.com`).
- **Enlace directo:** `?vista=&facultad=&programa=` sigue funcionando igual (`frontend/src/lib/neuralEnlace.ts` no cambia). La etapa 1 no agrega parámetro de sección.
- **Formato:** se conservan los finales de línea de cada archivo; no hay desborde horizontal a 375 px; los controles nuevos tienen `min-h-11`.

## Review Focus
1. **Programa sin ninguna generación con 7 años de seguimiento** (programas abiertos después de 2019). La sección 1 debe decirlo con palabras; las secciones 2 a 4 se muestran igual y no queda una página en blanco. Lo cubren la tarea 3, paso 1 (`test_trayectoria_vacia_es_none`), y la tarea 8, paso 4.
2. **Trayectoria de Plan Común cuyo traslado quedó registrado en el episodio de la especialidad** (`episodio_especialidad_id`). Cuenta como «cambio de programa», no como «dejó la UCN». Lo cubre la tarea 3, paso 1 (`test_traslado_desde_la_especialidad_cuenta_como_cambio`).
3. **Persona eliminada dos veces en el mismo año** (dos episodios o dos programas). Cuenta una vez, y las causales del año siguen sumando el total. Lo cubre la tarea 4, paso 1.
4. **Frontend nuevo que lee un documento antiguo** (Pages antes de volver a publicar, o un programa al que le falta un bloque). Cada resumen muestra su línea «sin datos» y no se cae. Lo cubren la tarea 6, paso 1 (`test_documento_antiguo_sigue_valido`), y la tarea 8, paso 4.
5. **SIES sin cifra para el filtro o el período** (facultad o programa sin desglose o sin mapeo de código, o cohorte que SIES no tiene). La línea de cuadre dice «la cifra oficial existe solo para toda la UCN» o «sin cifra oficial para este período»; nunca muestra 0 ni la oculta en silencio. Lo cubren la tarea 2, paso 1, y la tarea 8, paso 4.

---

### Task 1: Verificar `dai_indicadores` en el warehouse (solo lectura)

**Files:**
- Create: `Redes/sql/discovery/dai_indicadores_2026-11-23.sql`, en bloques `-- Rxx | descripción`, solo `SELECT` o `WITH`, como exige `tools/run_readonly_sql.py`.
- Create: `docs/superpowers/specs/2026-11-23-dai-indicadores-hallazgos.md`, el archivo de hallazgos que leen las tareas 2 a 5.

**Interfaces:**
- Produces: el archivo de hallazgos con estas secciones exactas, que las tareas siguientes citan por nombre:
  - `## Vistas`: tabla `indicador | vista | columnas clave | unidad`, para `matricula_1er_anio`, `matricula_pregrado`, `retencion_1er_anio` y `titulacion_oportuna`.
  - `## Definiciones`: corte de la matrícula (¿30 de abril?), unidad (persona o persona-programa), filtro de pregrado y exclusiones (¿programas de menos de 3 años?). Para la titulación oportuna: el plazo en semestres sobre la duración formal y si cuenta titulación o egreso.
  - `## Granularidad`: tabla `indicador | ucn | facultad | programa | años o cohortes disponibles`.
  - `## Mapeo de programas`: la columna de código de carrera en SIES, el porcentaje de los `neural_core.programa.cod_programa` de pregrado (`id_nivel = 1`) que coinciden tal cual, y la regla de traducción si existe una.
  - `## Comprobación`: si la consulta reproduce la retención 1.er año UCN pregrado: 2022 84,58 %, 2023 85,67 %, 2024 85,92 % y 2025 84,41 % (2.096 de 2.483).
  - `## Decisiones para las tareas 2–5`, con tres valores:
    - `NIVEL = {indicador: "programa" | "facultad" | "ucn"}`: el nivel más fino que existe y que se puede mapear a los códigos de Neural.
    - `PLAZO_TITULACION_SEM = <int> | null`.
    - `DENOMINADOR_ELIMINADOS = "sies" | "banner"`: `"sies"` solo si la matrícula de pregrado existe por programa con mapeo.

- [ ] **Step 1:** Escribir los bloques R01–R03.
  - R01 lista las relaciones del esquema: `pg_class` con `relkind IN ('v','m','r')` y `relnamespace = 'dai_indicadores'::regnamespace`.
  - R02 lista sus columnas (`pg_attribute`, `attnum > 0`, `NOT attisdropped`). Las vistas materializadas no aparecen en `information_schema.columns`.
  - R03 obtiene `pg_get_viewdef(oid)` de las vistas de matrícula, titulación y `mv_retencion_*`.
- [ ] **Step 2:** Correr con las credenciales en línea que entrega el controlador.
  - Comando: `cd Redes && WH_HOST=… WH_PORT=… WH_DB=… WH_USER=… WH_PASSWORD=… .venv-ml/Scripts/python.exe tools/run_readonly_sql.py sql/discovery/dai_indicadores_2026-11-23.sql --out <scratchpad>/dai_indicadores_r1.txt`.
  - Esperado: salida sin errores y la lista de vistas.
- [ ] **Step 3:** Con las columnas reales, agregar los bloques R04 en adelante.
  - Retención UCN pregrado por cohorte, con numerador y denominador.
  - Matrícula de 1.er año y matrícula total de pregrado por año.
  - Titulación oportuna.
  - Para cada indicador, `count(DISTINCT <columna de facultad o programa>)`.
  - La lista distinta de códigos y nombres de carrera de pregrado (son agregados, sin personas).
  - Correr de nuevo, igual que en el paso 2.
- [ ] **Step 4:** Comparar los códigos SIES con `SELECT cod_programa, nombre_programa FROM neural_core.programa WHERE id_nivel = 1` en la base local (`DEV_*`). Anotar el porcentaje de coincidencia.
- [ ] **Step 5:** Escribir el archivo de hallazgos con las secciones de arriba.
  - Debe tener una sola fuente por cifra y ningún valor de credencial.
  - Si la comprobación de 2025 no da 84,41 % (2.096 de 2.483), se detiene y se informa al controlador antes de seguir.
- [ ] **Step 6:** Dejar en preparación: `git add Redes/sql/discovery/dai_indicadores_2026-11-23.sql docs/superpowers/specs/2026-11-23-dai-indicadores-hallazgos.md`.

### Task 2: Lector de cifras oficiales SIES

**Files:**
- Create: `Redes/evaluation/vista_oficial.py`.
- Create: `Redes/tests/unit/test_vista_oficial.py`.

**Interfaces:**
- Consumes:
  - La sección `## Decisiones` de `docs/superpowers/specs/2026-11-23-dai-indicadores-hallazgos.md`. Sus valores se copian como constantes `NIVEL`, `PLAZO_TITULACION_SEM` y `DENOMINADOR_ELIMINADOS`, cada una con un comentario que cita el archivo.
  - Las consultas de la tarea 1, como constantes `Q_*`.
  - `pipelines.common.db.warehouse_connection()`, que ya es de solo lectura, y `evaluation.facultades.cargar_programas(conn)`.
- Produces:
  - `INDICADORES = ("matricula_1er_anio", "matricula_pregrado", "retencion_1er_anio", "titulacion_oportuna")`.
  - `leer_oficial(wh) -> list[dict]`: filas `{indicador, periodo: int, nivel: "ucn"|"facultad"|"programa", clave: str, numerador: int|None, denominador: int|None}`. `periodo` es la cohorte o el año, según el indicador.
  - `agregar_por_filtro(filas: list[dict], programas: pd.DataFrame) -> dict`, con la forma `{indicador: {filtro: {periodo(str): {numerador, denominador, pct, nivel}}}}`. Reglas:
    - «Toda la UCN» sale de la fila UCN de SIES, nunca de una suma.
    - Una facultad es la suma de sus programas según el diccionario de Neural, nunca por coincidencia de nombre.
    - Un programa usa su código de Neural.
    - Un código sin mapeo no se asigna a ningún filtro y se cuenta en `sin_mapeo[indicador]`.
    - Un indicador con `NIVEL == "ucn"` solo tiene la clave «Toda la UCN».
  - `cuadre(indicador: str, periodo: str, oficial: dict|None, neural: dict, diferencia: list[dict], nivel_oficial: str|None) -> dict`. Devuelve `{indicador, fuente, periodo, nivel_oficial, oficial: {numerador, denominador, pct}|None, neural: {numerador, denominador, pct}, diferencia: [{concepto, etiqueta, n}]}`.
    - `fuente` es `"SIES (dai_indicadores.<vista>)"`.
    - Cuando hay cifra oficial, agrega a `diferencia` una fila final `{"concepto": "otra_diferencia", "etiqueta": "Otras diferencias de registro", "n": …}` para que `sum(n)` sea exactamente `oficial.denominador − neural.denominador`.
  - `cargar_oficial(artefactos: Path) -> dict|None`: lee `artefactos/oficial_sies.json` (`{generado, niveles, plazo_titulacion_sem, sin_mapeo, indicadores}`), o devuelve `None` si no existe.
  - `main()`: `python -m evaluation.vista_oficial` escribe ese JSON. Necesita `WH_*` y `DEV_*`, e imprime solo conteos.

- [ ] **Step 1:** Escribir las pruebas que fallan, con filas de ejemplo:
  - `test_programas_se_suman_a_su_facultad_con_el_diccionario_de_neural`.
  - `test_ucn_viene_de_la_fila_ucn_y_no_de_la_suma`: la fila UCN tiene 2.096 de 2.483 y los programas suman 2.000 de 2.400; «Toda la UCN» da 2096/2483 y `pct == approx(0.8441, abs=1e-4)`.
  - `test_codigo_sin_mapeo_queda_en_sin_mapeo_y_en_ningun_filtro`.
  - `test_indicador_solo_ucn_no_tiene_facultades_ni_programas` (Review Focus 5).
  - `test_cuadre_diferencia_suma_la_brecha_de_denominadores`: con oficial 2.096/2.483, neural 2.256/2.400 y `[{"concepto": "salieron_primer_semestre", "n": 60}]`, la suma de `n` es 83 y la última fila es `otra_diferencia` con `n == 23`.
  - `test_cuadre_sin_oficial`: `oficial is None` y la diferencia queda vacía.
  - `test_documento_sin_claves_personales`: ninguna clave de `scripts/_neural_publicacion.revisar_identidad`. Se importa por `sys.path`, como en `backend/tests/test_neural_publicacion.py`.
- [ ] **Step 2:** Correr `cd Redes && .venv-ml/Scripts/python.exe -m pytest tests/unit/test_vista_oficial.py -q`. Esperado: FAIL por import.
- [ ] **Step 3:** Implementar las funciones con las firmas de arriba.
- [ ] **Step 4:** Correr el mismo comando. Esperado: PASS.
- [ ] **Step 5:** Generar el archivo real.
  - Comando: `cd Redes && WH_HOST=… WH_PORT=… WH_DB=… WH_USER=… WH_PASSWORD=… DEV_HOST=… … .venv-ml/Scripts/python.exe -m evaluation.vista_oficial`.
  - Esperado: exit 0. En `artefactos/oficial_sies.json`, la retención UCN de la cohorte 2025 da 2096/2483.
- [ ] **Step 6:** Dejar en preparación los dos archivos.

### Task 3: Sección 1 — trayectoria a 14 semestres (embudo, semestres y tiempo de egreso)

**Files:**
- Modify: `Redes/evaluation/vista_historica.py`:
  - `SEM_MAX` (l.61), que pasa a ser `HORIZONTE_SEM`;
  - `bloque_semestres` (l.98-114);
  - `Q_T3` y `Q_TIEMPO` (l.423-446), que se unen en un solo `Q_T3`;
  - `construir_documento` (l.271-328);
  - `_rango_tiempo` (l.410-415);
  - `construir` y `_entradas_nuevas` (l.495-528).
- Modify: `Redes/evaluation/vista_egreso.py`: `bloque_tiempo` y `REGLA_DURACION`.
- Test: `Redes/tests/unit/test_vista_historica.py` y `Redes/tests/unit/test_vista_egreso.py`. Se actualizan las pruebas que fijan 12 semestres o la regla «duración + 4»: `test_semestres_counts_exits_by_semester_and_first_year_share`, `test_tiempo_*`.

**Interfaces:**
- Produces, en `vista_historica.py`:
  - `HORIZONTE_SEM = 14`, que reemplaza a `SEM_MAX`. Es la decisión 1 del spec: 7 años, el mismo horizonte para todas las carreras.
  - `CLASES = ("egresado", "matriculado", "cambio_programa", "dejo_ucn", "eliminado", "sin_informacion")`.
  - `Q_T3`: una fila por episodio de T3 con `k = 0` (todas las cohortes), con las columnas `episodio_id, cod_programa, programa, cohorte_anio, tiempo, causa, seguimiento_max, duracion_nominal_sem, tiempo_titulacion, eliminado` y `cambio_programa`.
    - `cambio_programa` es `EXISTS (SELECT 1 FROM neural_mart.programa_traslados t WHERE t.origen_episodio_id IN (s.episodio_id, s.episodio_especialidad_id))`. Es la misma tabla que la pestaña Traslados; incluye todos los tipos y también las filas `ambiguo`, porque la ambigüedad es sobre el destino, no sobre si hubo traslado.
    - `eliminado` usa la misma regla de último estado `E` que hoy.
  - `cohortes_elegibles(t3: pd.DataFrame) -> list[int]`: las cohortes cuyo `min(seguimiento_max) >= HORIZONTE_SEM`. Así N es el total de ingresos de cada cohorte incluida; no se filtra episodio por episodio.
  - `clasificar(t3: pd.DataFrame) -> pd.Series`. Aplica estas reglas en este orden:
    1. `causa == 1` y `tiempo <= 14`: `egresado`.
    2. `causa == 2` y `tiempo <= 14`: `cambio_programa` si hay traslado. Si no, `eliminado` si su último estado es E. Si no, `dejo_ucn`. El cambio va antes que eliminado porque quien sigue en la UCN no la dejó.
    3. `tiempo > 14`, o `causa == 0` con `tiempo >= 14`: `matriculado`.
    4. Cualquier otro caso: `sin_informacion`.
  - `bloque_trayectoria(d: pd.DataFrame) -> dict|None`, donde `d` tiene la columna `clase`. Devuelve:
    - `{horizonte_sem: 14, cohortes: [min, max], n, embudo: {egresados, matriculados, cambio_programa, dejaron_ucn, eliminados, sin_informacion}, primer_anio: {dejaron, cambio_programa, dejaron_ucn, eliminados}}`;
    - `primer_anio` son las salidas de esas tres clases con `tiempo <= 2`;
    - `None` si `n == 0`.
    - El embudo va anidado para que la etapa 2 agregue `por_cohorte: [{cohorte, n, embudo}]`.
  - `bloque_semestres(d)`, sobre los mismos episodios:
    - filas para los semestres 1 a 14, cada una con `cambio_programa`, `dejan_ucn`, `eliminados`, `pct_*` sobre `n`, y `dejan` (heredado) igual a `cambio_programa + dejan_ucn`;
    - `bajas` = C + D + X;
    - `bajas_primer_anio` = `primer_anio.dejaron`.
  - Documento:
    - `documento["trayectoria"] = pf(t3e, bloque_trayectoria)`, donde `t3e` son los episodios de las cohortes elegibles con su `clase`.
    - `semestres` y `tiempo_egreso` se calculan sobre `t3e`.
    - `cohortes["trayectoria"] = cohortes["semestres"] = cohortes["tiempo_egreso"] = [min, max]` de las elegibles.
    - `documento["horizonte_sem"] = 14`.
    - `"trayectoria"` se agrega a `BLOQUES_OBSERVADOS`.
- Produces, en `vista_egreso.py`, `bloque_tiempo(d)`, donde `d` son los mismos episodios con su `clase`.
  - Devuelve `{regla_duracion, horizonte_sem, n, egresados, sin_duracion: {n, egresados}, filas}`. Cada fila es `{cod_programa, programa, n, duracion_nominal_sem, egresados, a_tiempo, mas_1, mas_2, despues, fuera_horizonte: list[str], pct_a_tiempo, pct_mas_1, pct_mas_2}`.
  - Los tramos, para cada egresado con duración `dur`, son: `a_tiempo` hasta `dur`, `mas_1` hasta `dur+2`, `mas_2` hasta `dur+4`.
  - Un tramo se muestra solo si `max(dur de la fila) + extra <= 14`. Si no cabe, su conteo y su `pct_*` van en `None` y su nombre entra en `fuera_horizonte`.
  - `despues = egresados − suma de los tramos mostrados`.
  - Los `pct_*` heredados siguen siendo acumulados sobre el `n` de la fila.
  - Los episodios sin `duracion_nominal_sem` no van en las filas; van en `sin_duracion`.
  - `REGLA_DURACION` pasa a decir «dentro de los 7 años desde el ingreso; los tramos que no caben quedan fuera del horizonte».

- [ ] **Step 0:** Registrar la línea base: `sha256sum Redes/artefactos/preds/*.npz > <scratchpad>/preds_antes.txt`.
- [ ] **Step 1:** Escribir las pruebas que fallan:
  - `test_cohortes_elegibles_exigen_14_semestres_a_todos_sus_episodios`: la cohorte 2019 con mínimo 14 entra; la 2020 con un episodio de 13 no entra.
  - `test_embudo_suma_n_y_respeta_el_orden_de_clases`: casos con egreso en el semestre 15 (matriculado), cambio y E a la vez (cambio), `causa 0` con `tiempo 10` (sin información). Cumple `sum(embudo.values()) == n`.
  - `test_traslado_desde_la_especialidad_cuenta_como_cambio` (Review Focus 2): la fila con `cambio_programa=True` viene del episodio de la especialidad, y la consulta usa `IN (s.episodio_id, s.episodio_especialidad_id)`. Se prueba con `clasificar` y con un `assert "episodio_especialidad_id" in VH.Q_T3`.
  - `test_primer_anio_esta_dentro_de_las_salidas`: `primer_anio.dejaron <= cambio + dejaron_ucn + eliminados`, contando solo `tiempo <= 2`.
  - `test_semestres_suman_las_bajas_del_embudo`: 14 filas; la suma de `cambio_programa + dejan_ucn + eliminados` sobre las filas es igual a `bajas`, y `dejan == cambio_programa + dejan_ucn` en cada fila.
  - `test_trayectoria_vacia_es_none` (Review Focus 1).
  - `test_tiempo_suma_egresados_y_sin_duracion`: `sum(fila.n) + sin_duracion.n == n` y `sum(fila.egresados) + sin_duracion.egresados == egresados`.
  - `test_tiempo_fuera_de_horizonte`: con `dur = 12`, `mas_2 is None`, `"mas_2" in fuera_horizonte` y `a_tiempo + mas_1 + despues == egresados`.
- [ ] **Step 2:** Correr `cd Redes && .venv-ml/Scripts/python.exe -m pytest tests/unit/test_vista_historica.py tests/unit/test_vista_egreso.py -q`. Esperado: FAIL en las pruebas nuevas.
- [ ] **Step 3:** Implementar lo de Interfaces y actualizar las pruebas antiguas que fijaban 12 semestres o «duración + 4».
- [ ] **Step 4:** Correr el mismo comando, y además `.venv-ml/Scripts/python.exe -m pytest tests/unit -q`. Esperado: PASS, sin fallas nuevas.
- [ ] **Step 5:** Dejar en preparación los cuatro archivos.

### Task 4: Sección 3 — eliminados por año y persona, con su matrícula

**Files:**
- Modify: `Redes/evaluation/vista_historica.py`:
  - `Q_CAUSAS` agrega `ep.persona_key`, solo para contar;
  - nuevo `Q_MATRICULA`;
  - `bloque_totales`, `bloque_eliminados`, `_eliminados`, `construir`.
- Modify: `Redes/evaluation/vista_egreso.py`: nueva función `una_por_persona_anio` y `bloque_causales_programa`.
- Test: `Redes/tests/unit/test_vista_historica.py` y `Redes/tests/unit/test_vista_egreso.py`.

**Interfaces:**
- Consumes: `vista_oficial.cargar_oficial`, `vista_oficial.cuadre` y `DENOMINADOR_ELIMINADOS` (tarea 2).
- Produces:
  - `Q_MATRICULA`: una fila `(anio, cod_programa, persona_key)` por persona, programa y año. Es el estado de clase `matricula` (`neural_meta.dic_estado`) en el período `<año>10`, para los años 2016 a 2025.
    - Usa los mismos filtros que `Q_CAUSAS`: `p.id_nivel = 1`, `ep.cod_admision NOT IN ('IN','PE','IE')` y `NOT es_correccion_sistema`.
    - Es «Banner al mismo corte»: el 1.er semestre del año.
  - `VE.una_por_persona_anio(causas) -> pd.DataFrame`: dentro de la ventana `PERIODO_CAUSAL_DESDE`..`PERIODO_TOTALES_HASTA`, deja una eliminación por `(persona_key, año)`, la última del año. Se calcula una sola vez sobre todo el pregrado y luego se filtra. Así las filas de programa suman el total de su facultad, y las de facultad el de la UCN.
  - `bloque_eliminados_anio(elim: pd.DataFrame, matricula: pd.DataFrame, oficial: dict|None, filtro: str) -> list[dict]` devuelve `[{anio, eliminados, matriculados, pct, fuente_matriculados: "sies"|"banner", causales: [{grupo, etiqueta, n}], cuadre: dict|None}]`.
    - `matriculados` son las personas distintas del filtro. Viene de SIES solo si `DENOMINADOR_ELIMINADOS == "sies"`; en ese caso se usa SIES en todos los niveles.
    - `cuadre` va solo en «Toda la UCN» y solo cuando el denominador es Banner: es `cuadre("matricula_pregrado", …)` contra SIES, con `diferencia` `[{"concepto": "doble_programa", …}]` cuando SIES cuenta persona-programa.
    - La suma de `causales.n` es igual a `eliminados`.
  - `HistEliminados` agrega `por_anio` (la lista anterior) y `anio_resumen`, el último año en `por_anio` que sea a lo más el año de `PERIODO_TOTALES_HASTA` (2025).
    - `totales` (heredado) usa la misma unidad: personas por año, igual a `por_anio[*].eliminados`.
    - `clave` sale del último de `totales`.
    - `causales` (heredado, toda la ventana y una por episodio) queda como está.
  - `bloque_causales_programa` agrega `anios: [{anio, total, filas}]`, calculado desde `una_por_persona_anio`. El `total` de cada año es igual a `por_anio[anio].eliminados` del mismo filtro. `filas` y `desde`/`hasta` (heredados) quedan como están.

- [ ] **Step 1:** Escribir las pruebas que fallan:
  - `test_persona_eliminada_dos_veces_el_mismo_anio_cuenta_una_vez` (Review Focus 3).
  - `test_causales_del_anio_suman_el_total_del_anio`.
  - `test_filas_de_programa_suman_el_total_de_la_facultad_en_cada_anio`.
  - `test_totales_heredados_igualan_por_anio`.
  - `test_matriculados_son_personas_distintas_del_filtro`.
  - `test_anio_resumen_es_2025_aunque_haya_filas_de_202610`.
  - `test_cuadre_de_matricula_solo_en_ucn`.
  - Ampliar `test_document_has_no_person_level_keys` para que tampoco aparezca `persona_key`.
- [ ] **Step 2:** Correr el comando de la tarea 3, paso 2. Esperado: FAIL en las pruebas nuevas.
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** Correr `.venv-ml/Scripts/python.exe -m pytest tests/unit -q`. Esperado: PASS.
- [ ] **Step 5:** Dejar en preparación.

### Task 5: Cuadres de las secciones 1 y 2, verificación de sumas y regeneración del mart

**Files:**
- Modify: `Redes/evaluation/vista_historica.py` y `Redes/evaluation/vista_permanencia.py` (`bloque_primer_semestre`).
- Modify: `Redes/pipelines/marts/vista_historica.py`: `"trayectoria"` se agrega a `BLOQUES`, y `"horizonte_sem"` y `"oficial"` a `META`.
- Modify: `Redes/docs/00_plan.md`: una fila de decisión D123 que resume las reglas de esta etapa.
- Test: `Redes/tests/unit/test_vista_historica.py` y `Redes/tests/unit/test_vista_permanencia.py`.

**Interfaces:**
- Consumes: tareas 2, 3 y 4.
- Produces:
  - `trayectoria[f]["cuadre"]`: una lista de hasta tres cuadres, con `periodo` igual a «cohortes {a} a {b}».
    1. `matricula_1er_anio`: el oficial es la suma SIES de esas cohortes y el de Neural es `n`.
    2. `retencion_1er_anio`: Neural es `n − (dejaron_ucn + eliminados con tiempo <= 2)`, porque SIES cuenta el cambio de carrera como retenido, sobre `n`.
    3. `titulacion_oportuna`: Neural es el número de episodios con duración y `tiempo_titulacion <= dur + PLAZO_TITULACION_SEM`. Si el plazo es `null`, `neural.numerador` es `None` y `diferencia = [{"concepto": "definicion_distinta", "etiqueta": "SIES cuenta titulación; Neural mide egreso", "n": 0}]`, sin la fila de cierre.
  - `siguieron[f]` agrega:
    - `sin_facultad`: los estudiantes de «Sin facultad»; solo es distinto de 0 en «Toda la UCN», y hace que `por_facultad` más `sin_facultad` sumen `n`;
    - `cuadre`: una lista con `retencion_1er_anio` para las cohortes de prueba (`cohortes.siguieron`), con `diferencia` igual a `[{"concepto": "salieron_primer_semestre", …}]`. Ese valor es la cantidad de episodios de T3 con `k = 0` de esas cohortes, con `causa == 2`, `tiempo == 1` y sin traslado.
  - `primer_semestre[f]` agrega `n_total` (todos los de T1) y `sin_ramos = n_total − n`.
  - `verificar_conciliacion(doc) -> list[str]`: devuelve una lista de mensajes sin valores, uno por cada regla que no se cumpla en algún filtro:
    - la suma del embudo es igual a `n`;
    - la suma de las filas de semestres es igual a `bajas`;
    - `trayectoria.n` es igual a `semestres.n`, y es igual a `tiempo_egreso.n` (la suma de `fila.n` más `sin_duracion.n`);
    - las causales de cada año suman `eliminados`;
    - el `total` de cada año en `causales_programa.anios` es igual a `por_anio` del mismo año;
    - en cada cuadre con oficial, la suma de `diferencia` es igual a `oficial.denominador − neural.denominador`.

    `main()` la llama y devuelve exit 1 sin escribir el JSON si la lista no está vacía.

- [ ] **Step 1:** Escribir las pruebas que fallan:
  - `test_retencion_de_trayectoria_cuenta_el_cambio_como_retenido`.
  - `test_cuadre_titulacion_sin_plazo_dice_definicion_distinta`.
  - `test_por_facultad_mas_sin_facultad_suma_n`.
  - `test_primer_semestre_declara_sin_ramos`: `n_total − n == sin_ramos`.
  - `test_verificar_conciliacion_detecta_un_embudo_que_no_suma` y `test_documento_real_de_ejemplo_concilia`, sobre los frames sintéticos que ya usan las pruebas.
  - `test_exporter_rows_one_per_block_and_filter`, actualizada: `trayectoria` está entre las filas.
- [ ] **Step 2:** Correr `cd Redes && .venv-ml/Scripts/python.exe -m pytest tests/unit -q`. Esperado: FAIL en las pruebas nuevas.
- [ ] **Step 3:** Implementar. Agregar D123 a `00_plan.md` con estas reglas:
  - el horizonte de 14 semestres;
  - el orden de clases;
  - el traslado según `programa_traslados`;
  - el conteo por persona y año;
  - la fuente del denominador;
  - la referencia al archivo de hallazgos.
- [ ] **Step 4:** Correr el mismo comando. Esperado: PASS.
- [ ] **Step 5:** Regenerar en la base local.
  - Comando: `cd Redes && DEV_…=… .venv-ml/Scripts/python.exe -m evaluation.vista_historica`. Esperado: exit 0.
  - En `artefactos/vista_historica.json`, `cohortes.trayectoria[1] == 2019`, y el resumen impreso no trae mensajes de conciliación.
  - Luego: `.venv-ml/Scripts/python.exe tools/exportar_resumen_modelos.py`. Esperado: `vista_historica` con más filas que antes (los bloques `trayectoria`). Las demás tablas se reescriben con el mismo contenido.
- [ ] **Step 6:** Correr `sha256sum Redes/artefactos/preds/*.npz | diff - <scratchpad>/preds_antes.txt`. Esperado: sin diferencias.
- [ ] **Step 7:** Dejar en preparación. `artefactos/` está en `.gitignore` y no se agrega.

### Task 6: Backend — `HistoricoVista` aditivo

**Files:**
- Modify: `backend/app/services/neural/schemas.py`, en los modelos `Hist*` (l.569-870).
- Modify: `backend/app/routers/neural.py`, en `_BLOQUES_HISTORICO` (l.416) y en la respuesta de `historico` (l.433-456).
- Create: `backend/tests/test_neural_historico_esquema.py`, que no usa base de datos.
- Modify: `backend/tests/test_neural_api.py`: siembra `trayectoria` y los campos nuevos en `_cargar_historico` (~l.338).

**Interfaces:**
- Produces, todos los campos con valor por defecto `None` o `[]`:
  - `HistCifraCuadre {numerador: int|None, denominador: int|None, pct: float|None}`.
  - `HistDiferencia {concepto: str, etiqueta: str, n: int}`.
  - `HistCuadre {indicador: str, fuente: str, periodo: str, nivel_oficial: str|None, oficial: HistCifraCuadre|None, neural: HistCifraCuadre, diferencia: list[HistDiferencia]}`.
  - `HistEmbudo {egresados, matriculados, cambio_programa, dejaron_ucn, eliminados, sin_informacion: int}`.
  - `HistPrimerAnio {dejaron, cambio_programa, dejaron_ucn, eliminados: int}`.
  - `HistTrayectoria(ConModelo, ConPocosCasos) {horizonte_sem: int, cohortes: list[int], n: int, embudo: HistEmbudo, primer_anio: HistPrimerAnio, cuadre: list[HistCuadre] = []}`.
  - `HistSemestre`: se agregan `cambio_programa` y `dejan_ucn` (`int|None`).
  - `HistSiguieron`: se agregan `sin_facultad: int|None` y `cuadre: list[HistCuadre] = []`.
  - `HistPrimerSemestre`: se agregan `n_total: int|None` y `sin_ramos: int|None`.
  - `HistEliminadoAnio(ConPocosCasos)`, con `_clave_n = "eliminados"`: `{anio, eliminados, matriculados: int|None, pct: float|None, fuente_matriculados: str|None, causales: list[HistCausalPrograma], cuadre: HistCuadre|None}`.
  - `HistEliminados`: se agregan `por_anio: list[HistEliminadoAnio] = []` y `anio_resumen: int|None`.
  - `HistCausalesAnio {anio: int, total: int, filas: list[HistProgramaCausales]}`. `HistCausalesPrograma` agrega `anios: list[HistCausalesAnio] = []`.
  - `HistTiempoFila`: se agregan `egresados, a_tiempo, mas_1, mas_2, despues: int|None` y `fuera_horizonte: list[str] = []`.
  - `HistTiempo`: se agregan `horizonte_sem: int|None`, `n: int|None`, `egresados: int|None` y `sin_duracion: dict[str, int]|None`.
  - `HistoricoVista`: se agregan `trayectoria: HistTrayectoria|None = None` y `horizonte_sem: int|None = None`.
  - Router: `"trayectoria"` se agrega a `_BLOQUES_HISTORICO`, y la respuesta incluye `"horizonte_sem": meta.get("horizonte_sem")`. No se agrega ninguna otra ruta ni parámetro.

- [ ] **Step 1:** Escribir las pruebas que fallan en `test_neural_historico_esquema.py`:
  - `test_documento_antiguo_sigue_valido` (Review Focus 4): el documento de hoy, sin campos nuevos, valida. `trayectoria is None`, `eliminados.por_anio == []` y `siguieron.cuadre == []`.
  - `test_campos_nuevos_pasan_y_los_desconocidos_no`: un `"rut"` dentro de `embudo` y otro dentro de un `cuadre` desaparecen de `model_dump()`.
  - `test_pocos_casos_en_trayectoria_y_en_anio`: `n = 8` da True, y un año con `eliminados = 7` da True.
- [ ] **Step 2:** Correr `cd backend && .venv/Scripts/python.exe -m pytest tests/test_neural_historico_esquema.py -q`. Esperado: FAIL.
- [ ] **Step 3:** Implementar los modelos y el cambio del router.
- [ ] **Step 4:** Correr el mismo comando. Esperado: PASS.
- [ ] **Step 5:** En `test_neural_api.py`:
  - Sembrar `("trayectoria", "Toda la UCN", …)` con `n = 14880` y un embudo que sume 14880.
  - Agregar `test_historico_sirve_la_trayectoria_y_conserva_los_campos_de_lo_esencial`: la suma del embudo es igual a `n`, y siguen presentes `semestres.pct_bajas_primer_anio`, `siguieron.pct_siguieron` y `eliminados.clave`.
  - Correr con `DEV_*` en línea: `.venv/Scripts/python.exe -m pytest tests/test_neural_api.py -k historico -q`. Esperado: PASS.
  - Correr la suite completa: `.venv/Scripts/python.exe -m pytest -q`. Esperado: sin fallas nuevas.
- [ ] **Step 6:** Dejar en preparación.

### Task 7: Frontend — tipos, textos y ayudantes puros

**Files:**
- Modify: `frontend/src/lib/neural.ts`, para reflejar la tarea 6 (l.371-445). Todo campo nuevo es opcional (`?:`).
- Create: `frontend/src/lib/neuralHistoricoResumen.ts`, sin React.
- Modify: `frontend/src/lib/neuralLenguaSimple.ts`, en `HISTORICO_TEXTOS` (l.510-655):
  - se quitan `esencial`, `tema` y `temas`;
  - se agrega `secciones`.

**Interfaces:**
- Produces, en `neuralHistoricoResumen.ts`:
  - `export type SeccionHistorico = "trayectoria" | "reciente" | "anio" | "asignaturas" | "modelo"` y `export const SECCIONES: readonly SeccionHistorico[]`, en ese orden.
  - `export function partesEmbudo(t: HistTrayectoria): { clave: keyof HistEmbudo; n: number; pct: number }[]`. Devuelve las seis partes en el orden del embudo y omite `sin_informacion` cuando es 0. La suma de `n` es igual a `t.n`.
  - `export function resumenAnio(e: HistEliminados | null | undefined): HistEliminadoAnio | null`: la fila de `por_anio` con `anio === anio_resumen`, o `null`.
  - `export function lineasCuadre(c: HistCuadre, esUcn: boolean): string[]`. Usa los textos de `secciones.cuadre` y `entero`/`pct` de `NeuralUI` (o equivalentes puros si importarlos arrastra React).
    - Con `oficial` devuelve tres líneas: la oficial, «Aquí: …» y la diferencia.
    - Sin `oficial` devuelve `sinOficial`.
    - Si `nivel_oficial === "ucn"` y `!esUcn`, devuelve `soloUcn`.
- Produces: estos textos en `HISTORICO_TEXTOS.secciones` (reglas del spec; el constructor puede pulir la redacción sin quitar numerador, denominador ni población):
  - `titulos`: `trayectoria: "Trayectoria de una generación"`, `reciente: "Generación reciente y modelo"`, `anio: "Por año calendario"`, `asignaturas: "Rendimiento en asignaturas"`, `modelo: "Cómo funciona el modelo"`.
  - `trayectoria.poblacion`: «Ingresos a una carrera de las generaciones {cohortes}, seguidos {anios} años desde el ingreso: {n} ingresos. Quien se cambió de carrera aparece una vez por cada carrera.»
  - `trayectoria.resumen`: «De {n} ingresos: {egresados} egresaron, {matriculados} siguen matriculados, {cambio} se cambiaron a otra carrera o sede de la UCN, {dejaron} dejaron la UCN y {eliminados} fueron eliminados.»
  - `trayectoria.sinInformacion`: «Sin información: {k}.»
  - `trayectoria.primerAnio`: «En el 1.er año dejaron la carrera {a} de {n} ({pct}).»
  - `trayectoria.sinGeneraciones`: «Esta población no tiene generaciones con 7 años de seguimiento.»
  - `reciente.poblacion`: «Estudiantes de las generaciones {cohortes} que terminaron el 1.er semestre: {n}.»
  - `reciente.resumen`: «De {n} que terminaron el 1.er semestre, {s} siguieron un año después ({pct}); el modelo esperaba {e} ({pctE}). No siguieron: {no}.»
  - `reciente.revisionT5`: «Revisión del modelo de eliminación: estudiantes en su 2.º año (generación + 1), años {anios}. No entra en el resumen.»
  - `reciente.sinRamos`: «Sin ramos registrados: {k}.»
  - `reciente.sinFacultad`: «Sin facultad registrada: {k}.»
  - `anio.poblacion`: «Todo el pregrado, por año calendario. Cada persona eliminada cuenta una vez en el año en que ocurrió.»
  - `anio.resumen`: «En {anio} fueron eliminados {x}, de {m} matriculados en pregrado ese año ({pct}).»
  - `anio.fuenteBanner`: «Matriculados según Banner al 1.er semestre del año.»
  - `asignaturas.poblacion`: «Inscripciones en asignaturas de pregrado entre {desde} y {hasta}. La unidad es la inscripción, no la persona.»
  - `tiempo.sinDuracion`: «Sin duración registrada: {k}.»
  - `tiempo.fuera`: «Fuera del horizonte».
  - `cuadre.oficial`: «{fuente}: {indicador}, {periodo}: {num} de {den} ({pct}).»
  - `cuadre.aqui`: «Aquí: {num} de {den} ({pct}).»
  - `cuadre.diferencia`: «Diferencia de {d}: {detalle}.»
  - `cuadre.soloUcn`: «La cifra oficial existe solo para toda la UCN.»
  - `cuadre.sinOficial`: «Sin cifra oficial para este período.»
  - `cuadre.indicadores`: «retención de 1.er año», «matrícula de 1.er año», «titulación oportuna», «matrícula de pregrado».
  - `cuadre.conceptos`: `salieron_primer_semestre` → «estudiantes que salieron en el 1.er semestre», `doble_programa` → «personas matriculadas en dos programas», `definicion_distinta` → «SIES cuenta titulación; aquí se mide egreso», `otra_diferencia` → «otras diferencias de registro».

- [ ] **Step 1:** Actualizar los tipos de `neural.ts`.
- [ ] **Step 2:** Escribir `neuralHistoricoResumen.ts` con las tres funciones.
- [ ] **Step 3:** Agregar los textos. Quitar `esencial`, `tema` y `temas` deja errores de tipo en `NeuralLoQuePaso.tsx`; se esperan y los resuelve la tarea 8.
- [ ] **Step 4:** Correr `cd frontend && npx tsc --noEmit`. Esperado: solo errores en `NeuralLoQuePaso.tsx` que nombran `esencial`, `tema` o `temas`. Ninguno en los archivos de esta tarea.
- [ ] **Step 5:** Dejar en preparación.

### Task 8: Frontend — las secciones del Histórico

**Files:**
- Create: `frontend/src/components/NeuralHistoricoSecciones.tsx`.
- Modify: `frontend/src/components/NeuralLoQuePaso.tsx`:
  - se quitan `LoEsencial`, `cifrasEsenciales`, `cifraContinuidad`, `cifraBajas`, `ir`/`destino`, la segunda carga de toda la UCN y `TemaHistorico`;
  - `BloqueEliminados` se divide en dos.
- Modify: `frontend/src/components/NeuralLoQuePasoTemas.tsx`: `BloquePrimerSemestre` (l.212), `BloqueCausalesPrograma` (l.462) y `BloqueTiempo` (l.555).

**Interfaces:**
- Consumes: la tarea 7 (`SECCIONES`, `partesEmbudo`, `resumenAnio`, `lineasCuadre`, `HISTORICO_TEXTOS.secciones`) y los bloques existentes de `NeuralLoQuePasoTemas.tsx`.
- Produces, en `NeuralHistoricoSecciones.tsx`:
  - `LineaPoblacion({ texto })`.
  - `Cuadres({ cuadres, esUcn })`: una lista `text-xs`, solo texto, sin colores de mejor o peor. `esUcn` es `d.filtro === UCN && !d.programa`.
  - `ResumenTrayectoria({ t })`: el embudo con números absolutos y porcentajes (barra apilada accesible o tabla, a elección), la frase del 1.er año y los cuadres.
  - `ResumenReciente({ s })`.
  - `ResumenAnio({ e })`.

  Cada uno muestra su línea «sin datos» (`trayectoria.sinGeneraciones` o `TX.noDisponible`) cuando su bloque es `null` o `undefined`.

- [ ] **Step 1:** En `NeuralLoQuePaso`:
  - `Segmentado` cambia a `SECCIONES`, con `useState<SeccionHistorico>("trayectoria")` y una etiqueta «Sección».
  - Cada sección abre con su `LineaPoblacion` y su resumen, y luego sus bloques:
    - **trayectoria:** `ResumenTrayectoria`, `BloqueSemestres` y `BloqueTiempo`.
    - **reciente:** `ResumenReciente` con su cuadre; `BloqueSiguieron` (comparación por facultad, más la línea `sinFacultad` si es mayor que 0); `BloqueAlcance`, `BloquePerfil` y `BloquePrimerSemestre`; y la revisión T5 como bloque aparte (`eliminados.anios`), con su línea `revisionT5`.
    - **anio:** `ResumenAnio` con su cuadre; totales por año (`por_anio`, o `totales` si falta); causales del año `anio_resumen` (suman `eliminados`); y `BloqueCausalesPrograma` del mismo año.
    - **asignaturas:** su línea de población y los cuatro bloques de ramos sin cambios.
    - **modelo:** `BloqueSenales` y `BloqueEsperar` sin cambios.
  - Las secciones se pintan con `PoblacionContext` como hoy.
- [ ] **Step 2:** En `NeuralLoQuePasoTemas.tsx`:
  - `BloqueTiempo` muestra los conteos (`a_tiempo` de `n`…), «Fuera del horizonte» para cada tramo en `fuera_horizonte` y la línea `sinDuracion`. Sin los campos nuevos, se ve como hoy.
  - `BloquePrimerSemestre` declara su N y `sinRamos` cuando `sin_ramos > 0`.
  - `BloqueCausalesPrograma` acepta un `anio?: number` opcional y usa `anios` cuando existe; si no, `filas`.
- [ ] **Step 3:** Correr `cd frontend && npx tsc --noEmit`. Esperado: exit 0. Luego `npm run build:pages`, que debe dar exit 0, y `grep -rlE "curacion|forzar|dev-login|accounts\.google\.com" out/`, que no debe imprimir nada.
- [ ] **Step 4:** Anotar para el controlador estos casos, a revisar en el navegador con el backend local y el mart de la tarea 5:
  - **Toda la UCN, sección 1:** las seis partes del embudo suman N en pantalla. El cuadre muestra numerador y denominador SIES y la diferencia.
  - **Un programa abierto después de 2019:** la sección 1 dice `sinGeneraciones` y las otras secciones se ven (Review Focus 1).
  - **Una facultad, en las secciones 1 y 2:** la línea de cuadre dice `soloUcn` o `sinOficial` según los hallazgos (Review Focus 5).
  - **Sección 3:** las causales de 2025 suman el total de 2025 que dice el resumen.
  - **Enlaces directos:** `?vista=historico&programa=<código real>` y `?facultad=<nombre>` llegan a su población, y `?vista=xyz` abre el Histórico.
  - **375 px:** sin desborde horizontal.
  - **Documento antiguo** (Review Focus 4): con el mart anterior a la tarea 5, o un programa sin `trayectoria` en el mart, la página no se cae y cada resumen muestra su línea «sin datos».
- [ ] **Step 5:** Dejar en preparación.

### Task 9: Publicar en el warehouse para Pages (requiere el OK del usuario)

**Files:** ninguno. Solo se escriben `percepcion.neural_respuesta` y `percepcion.neural_publicacion`.

**Interfaces:**
- Consumes: el mart regenerado (tarea 5) y el backend (tarea 6), por medio de `scripts/publicar_warehouse_neural.py`, sin cambios.

- [ ] **Step 1:** Detenerse y pedir al usuario el OK explícito para publicar. Sin un «sí» claro en el chat, esta tarea no sigue.
- [ ] **Step 2:** Correr `NEURAL_DATABASE_URL=… backend/.venv/Scripts/python.exe -I scripts/publicar_warehouse_neural.py --dry-run`. Esperado:
  - exit 0;
  - ninguna ruta rechazada por `revisar_identidad`;
  - la misma cantidad de respuestas que la columna `respuestas` de `percepcion.neural_publicacion`. Esa columna se lee con un `SELECT` de solo lectura y las credenciales `WH_*` en línea.
- [ ] **Step 3:** Publicar con `NEURAL_DATABASE_URL=… NEURAL_WH_DATABASE_URL=… backend/.venv/Scripts/python.exe -I scripts/publicar_warehouse_neural.py`. Esperado: exit 0, y la misma cantidad de respuestas que en el paso 2.
- [ ] **Step 4:** Abrir el sitio de Pages. El frontend anterior sigue funcionando con los datos nuevos (cambio aditivo). Cuando se despliegue el frontend nuevo, repetir los casos de la tarea 8, paso 4.

### Final check (controller)
- `sha256sum` de las predicciones sin cambios (tarea 5, paso 6).
- Suites:
  - `cd Redes && .venv-ml/Scripts/python.exe -m pytest -q`;
  - `cd backend && .venv/Scripts/python.exe -m pytest -q`, y con `DEV_*` también `tests/test_neural_api.py`;
  - `cd frontend && npx tsc --noEmit`.
- Los casos de navegador de la tarea 8, paso 4.
- `git status` muestra los cambios en preparación y ningún commit. Los commits y el push se hacen solo con el OK del usuario.
