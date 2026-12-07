# Quantum ingresos por arancel (etapa 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an accounting revenue layer to Quantum Escenarios. Revenue is the projected stock times the tuition amount per student per payer. Three accounting levers act on it: arancel, cobertura de gratuidad and becas propias.

**Architecture:**
- **Redes** builds a program × year aggregate from `banner.reportes_deudas` and writes it to a new append-only mart, `neural_mart.quantum_finanzas` (DDL 043).
- **Backend** loads the latest version. It applies the levers to the per-student composition of the base year (2024), with no effect on the cohort-flow engine. It multiplies by each draw's `matricula_activa` and returns bands and per-payer series as an optional `finanzas` block of `ResultadoEjecucion`.
- **Frontend** adds an «Ingresos» section to the Quantum results.

**Tech Stack:**
- Python 3 with pandas/numpy and psycopg (Redes);
- FastAPI, pydantic and SQLAlchemy `text` (backend);
- Next 16, React 19 and ECharts option objects (frontend).

**Spec:** `docs/superpowers/specs/2026-12-07-quantum-ingresos-design.md`

## Global Constraints

- **Aggregates only.** No query or output may contain a RUT, name or person-level row. Cells with fewer than 5 students are suppressed in SQL (`HAVING count(*) >= 5`) and filled by the fallback (see Task 1).
- **Amounts.**
  - Nominal pesos per year in the mart.
  - The simulation uses the composition of `ANIO_BASE = 2024`, in 2024 pesos, without deflation.
  - The UI says «Monto facturado, no recaudado. Pesos de 2024 sin ajuste por inflación.»
- **Payer keys and order (fixed):**
  - `PAGADORES_INGRESO = ("gratuidad", "cae", "fscu", "becas_externas", "otros_beneficios", "saldo")`.
  - `PAGADORES_NO_PERCIBIDO = ("gratuidad_ucn", "rebaja_gratuidad", "becas_internas", "posicionamiento", "decil")`.
  - `otros_beneficios = total_beneficios − (sum of the 9 benefit columns)`, computed in SQL.
- **Levers.** `becas_propias` scales only `becas_internas`, `posicionamiento` and `decil`.
  - `arancel`, unit `porcentaje`, range ±30.
  - `cobertura_gratuidad`, unit `pp`, range ±20.
  - `becas_propias`, unit `porcentaje`, range ±50.
- **No behavioral effect.** The three new levers never change `Ajustes` or the stock. Add the notice `contable_sin_efecto_matricula` when any is used.
- **Version.** Bump `VERSION_MOTOR` to `"1.3.0"`. The run result carries `version_finanzas` (or `null`).
- **Graceful absence.** If `quantum_finanzas` is missing or empty, Quantum works exactly as today:
  - `finanzas` is `null`;
  - the three levers are not offered in `base`;
  - a scenario that uses them gets a 422 with «No hay datos de ingresos cargados».
- **Language.** Code and comments in English; UI and docs in neutral Spanish, sentence case.
- **Repo rules.**
  - No commits, staging or pushes (the controller commits with the user's OK).
  - Never read `.env`.
  - Never `grep -r` from the repo root or the Redes root.
  - Leave these untouched: `Redes/evaluation/run_t6.py`, `Redes/evaluation/seleccion_t5_d126.py`, `Redes/evaluation/candidate_protocol.py`, their tests, and `Redes/docs/temporal_candidate_audit.md`.
- **Warehouse.** The writer never connects to the warehouse. The controller runs the extraction (Task 2's CLI).
- **Test commands.**
  - Redes: `cd Redes && .venv-ml/Scripts/python.exe -m pytest tests/unit -q`
  - Backend: `cd backend && .venv/Scripts/python.exe -m pytest -q`
  - Frontend: `cd frontend && npm run test:lib && npm run typecheck`

## Review Focus

1. **A Quantum program missing from `quantum_finanzas`** (opened after 2024, or a suppressed cell). It gets the faculty mean (or the UCN mean) and a notice `finanzas_sin_datos:<cod>`, never silent zero revenue.
2. **Arancel −30 % where saldo is small.** No amount goes negative, and `arancel = beneficios + saldo` still holds per group after the lever.
3. **Cobertura that would push the share outside [0, 1].** It is clipped, with the notice `cobertura_recortada:<cod>`.
4. **Table missing in the DB.** `/quantum/base` and `/quantum/ejecutar` still work, and a finance lever gets a 422.
5. **Scope and draws.**
   - With R = 0, all band values are equal.
   - The scope total equals the sum of its programs.
   - The scenario minus the base is zero when there are no finance levers and no stock change.

---

### Task 1: Redes finance aggregate (pure functions)

**Files:**
- Create: `Redes/evaluation/quantum_finanzas.py`
- Test: `Redes/tests/unit/test_quantum_finanzas.py`

**Interfaces:**
- Produces:
  - `sql_agregado() -> str`. A single SELECT on `banner.reportes_deudas`, grouped by `codcarrera, year, con_gratuidad` (`coalesce(gratuidad,0) > 0`), with `HAVING count(*) >= 5`. It selects `n`, `sum(...)` of every payer key in both tuples (mapped from the source columns `gratuidad`, `rebaja_cae`, `rebaja_fscu`, `rebaja_becas_externas`, the residual, `saldo_por_pagar`, `gratuidad_ucn`, `rebaja_gratuidad`, `rebaja_becas_internas`, `rebaja_posicionamiento`, `rebaja_decil`), `sum(total_deuda_aranceles) AS arancel`, `n_cae` and `n_fscu` (counts > 0). Identity columns never appear.
  - `armar_documento(filas: list[dict], facultad_por_programa: dict[str,str], programas_quantum: list[str], ahora: datetime) -> dict`. It returns `{"meta": {...}, "programas": [...]}`.
    - **`meta`:**
      - `version_datos` (same format as `quantum_documento.version_datos`);
      - `anio_base`: 2024;
      - `pagadores_ingreso` and `pagadores_no_percibido`;
      - `totales`: per year, the source totals per payer plus `n` and `arancel`;
      - `supuestos`: P-A and P-B from the spec, as text.
    - **Each program:** `{cod_programa, facultad, anios: [{anio, n, prop_gratuidad, prop_cae, prop_fscu, con_gratuidad: {pagador: media}, sin_gratuidad: {pagador: media}, arancel_con, arancel_sin, fuente_con, fuente_sin}]}`, where each `fuente_*` is `"programa" | "facultad" | "ucn"`.
  - `conciliar(doc) -> dict[int, dict]`. Per year, `n × mean` reconstructed from the program cells marked `fuente == "programa"`, next to `meta.totales`.

- [ ] **Step 1: Write the failing tests.**
  - `test_sql_never_selects_identity_columns`: no `rut`, `nombres`, `primer_apellido` or `segundo_apellido` outside `FROM`. Reuse `pipelines.extract.sources.is_forbidden_column` if it fits.
  - `test_sql_suppresses_small_cells`: `HAVING count(*) >= 5` is present.
  - `test_means_are_sums_over_n`: one program with a gratuidad cell of n = 10 → each mean equals sum / 10.
  - `test_identity_holds_per_group`: `arancel_con == sum(con_gratuidad.values())` within 1 peso.
  - `test_missing_group_falls_back_to_faculty_then_ucn`: a program without a sin-gratuidad cell takes the n-weighted mean of its faculty's cells (`fuente_sin == "facultad"`). A faculty with no cells takes the UCN mean (`"ucn"`).
  - `test_program_without_rows_is_included_with_fallback`: a code in `programas_quantum` that is absent from `filas` gets `n = 0`, `prop_gratuidad` = the faculty share, and both groups from the fallback.
  - `test_meta_lists_payers_in_fixed_order`.
- [ ] **Step 2: Run** `cd Redes && .venv-ml/Scripts/python.exe -m pytest tests/unit/test_quantum_finanzas.py -q` → expect FAIL (module missing).
- [ ] **Step 3: Implement the functions.**
  - Group programs by year.
  - If `n_con + n_sin == 0`, use the faculty-weighted share for `prop_gratuidad`.
  - `prop_cae` = n_cae / n, and the same for FSCU.
- [ ] **Step 4: Run** the same command → expect PASS.

### Task 2: Mart table, writer and CLI

**Files:**
- Create: `Redes/sql/core/043_quantum_finanzas.sql`
- Create: `Redes/pipelines/marts/quantum_finanzas.py`
- Modify: `Redes/evaluation/quantum_finanzas.py`, adding `main()`
- Test: `Redes/tests/unit/test_quantum_finanzas.py`, extended

**Interfaces:**
- Consumes: `armar_documento` from Task 1.
- Produces:
  - **Table.** `neural_mart.quantum_finanzas(version_datos text, cod_programa text, facultad text, contenido jsonb NOT NULL, creado timestamptz DEFAULT now(), PRIMARY KEY (version_datos, cod_programa))`. The `meta` row uses `cod_programa = 'meta'`. This is the same pattern as `042_quantum_tasas.sql`.
  - **Writer.** `filas(doc)` and `escribir(conn, doc, mart_schema="neural_mart")`. They mirror `pipelines/marts/quantum_tasas.py`: INSERT only, `ValueError` on an existing version, the allowed-schema check, and refusal of person keys.
  - **CLI.** `python -m evaluation.quantum_finanzas --out artefactos/quantum_finanzas.json [--escribir]`.
    - It reads the warehouse with `pipelines.common.db.warehouse_connection(statement_timeout_ms=300000)`.
    - It reads `facultad_por_programa` and `programas_quantum` from the latest `neural_mart.quantum_tasas` version on dev, excluding `meta` and `backtest`.
    - It writes the JSON and prints `conciliar`.
    - With `--escribir`, it calls `escribir` on dev.

- [ ] **Step 1: Write the failing tests.**
  - `test_ddl_043_passes_validate_sql`, the same check as `test_quantum_mart.py`.
  - `test_filas_meta_first_then_sorted_programs`.
  - `test_escribir_refuses_existing_version`, with a fake connection as in `test_quantum_mart.py`.
  - `test_escribir_refuses_person_keys`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** the DDL, the writer and `main()`. Do not run `main()` against the warehouse.
- [ ] **Step 4: Run** the full Redes unit suite → PASS. Report the count.

### Task 3: Backend finance core (alignment and accounting rules)

**Files:**
- Create: `backend/app/services/simulador/quantum/finanzas.py`
- Test: `backend/tests/test_quantum_finanzas.py`

**Interfaces:**
- Produces:
  - **`Finanzas`**, a frozen dataclass: `version: str`, `anio_base: int`, `pagadores: tuple[str, ...]` (income first, then forgone), `n_ingreso: int` (count of income payers), `prop_gratuidad: ndarray (P,)`, `con: ndarray (P,K)`, `sin: ndarray (P,K)`, `avisos: tuple[str, ...]`, `totales_fuente: dict`.
    - Rows are aligned to `DatosMotor.programas`.
    - A program absent from the document gets the faculty mean of `con` and `sin` (over the present programs, weighted by `n`), else the UCN mean, plus the notice `finanzas_sin_datos:<cod>`.
  - `alinear(doc_programas: list[dict], meta: dict, datos: DatosMotor) -> Finanzas`. It uses the `anio_base` entry of each program.
  - **`AjustesFinanzas`**, a dataclass of three (A,P) float arrays: `arancel_pct`, `cobertura_pp`, `becas_pct`.
  - `montos_por_estudiante(fin: Finanzas, aj: AjustesFinanzas) -> tuple[ndarray (A,P,K), list[str]]`. It applies the rules and returns the blended mean per payer and the notices.
  - `ingresos(matricula: ndarray (R+1,A,P), montos: ndarray (A,P,K)) -> ndarray (R+1,A,P,K)`.
- **Rules** (in this order, per year a and program p):
  1. **Arancel `x = arancel_pct/100`.**
     - In `con`: add `arancel × x` to `gratuidad_ucn`. Gratuidad pays the regulated fee, so the extra amount is income the UCN does not receive.
     - In `sin`: add `arancel × x` to `saldo`. If the saldo would go negative, set it to 0 and take the rest off `becas_internas`, `posicionamiento` and `decil` proportionally, each floored at 0.
  2. **Becas `y = becas_pct/100`.** In `sin` only, scale the three UCN rebates by (1+y) and subtract the change from `saldo`. When `y > 0`, cap the increase at the current saldo.
  3. **Cobertura.** `prop = clip(prop_gratuidad + cobertura_pp/100, 0, 1)`; when it is clipped, add the notice `cobertura_recortada:<cod>`.
  4. **Blend.** `prop × con + (1 − prop) × sin`.
- **Defaults.** With all zero adjustments, the result equals the base blend.

- [ ] **Step 1: Write the failing tests.**
  - `test_full_gratuidad_arancel_change_leaves_income_unchanged`: `prop = 1`, +10 % → the income payers are unchanged and `gratuidad_ucn` rises by `0.1 × arancel`.
  - `test_no_gratuidad_arancel_raises_saldo`: `prop = 0`, +10 % → `saldo` rises by `0.1 × arancel`.
  - `test_large_cut_never_negative_and_identity_holds`: −30 % with saldo 5 % of arancel → every amount ≥ 0, and the sum of all payers equals `0.7 × arancel` within 1e-6.
  - `test_becas_shift_from_saldo`: +50 % becas → the sum of the three rebates rises by Δ and `saldo` falls by Δ.
  - `test_coverage_clipped_with_notice`.
  - `test_zero_levers_equal_base_blend`.
  - `test_missing_program_gets_faculty_mean_and_notice`.
  - `test_ingresos_shape_and_linearity`: R = 0 and R = 3, checking the shape (R+1, A, P, K) and that doubling the stock doubles the result.
- [ ] **Step 2: Run** `cd backend && .venv/Scripts/python.exe -m pytest tests/test_quantum_finanzas.py -q` → FAIL.
- [ ] **Step 3: Implement** with numpy, vectorized over (A, P).
- [ ] **Step 4: Run** → PASS.

### Task 4: Levers, loading, service and API

**Files:**
- Modify: `backend/app/services/simulador/quantum/palancas.py`
  - Add the three types to `TipoPalanca`, `RANGOS` and `_UNIDADES`.
  - Exclude them from `resolver`'s effect on `Ajustes`.
- Modify: `backend/app/services/simulador/quantum/finanzas.py`
  - Add `resolver_finanzas(esc: Escenario, datos: DatosMotor) -> AjustesFinanzas`, reusing `_indices` and `_fracciones`.
- Modify: `backend/app/services/simulador/quantum/datos.py`
  - Add `cargar_finanzas(conn, datos: DatosMotor) -> Finanzas | None`.
  - It reads the latest `quantum_finanzas` version (meta row by `creado`).
  - It returns `None` when the table does not exist (catch the undefined-table error) or is empty.
  - It is cached by version.
- Modify: `backend/app/services/simulador/quantum/motor.py`: `VERSION_MOTOR = "1.3.0"`.
- Modify: `backend/app/services/simulador/quantum/schemas.py`
  - New allow-list models:
    - `IngresoPagador{pagador, etiqueta, tipo: Literal["ingreso","no_percibido"], base: list[float], escenario: list[float]}`, holding expected values per year;
    - `FilaIngresoUnidad{tipo: Literal["facultad","carrera"], codigo, nombre, facultad, base: float, escenario: float}`, holding the last year's expected income;
    - `ResultadoFinanzas{version_finanzas, anio_base, nota, ingreso_base: Banda, ingreso_escenario: Banda, ingreso_diferencia: Banda, no_percibido_base: list[float], no_percibido_escenario: list[float], por_pagador: list[IngresoPagador], unidades: list[FilaIngresoUnidad], conciliacion: dict[str, float]}`.
  - Add `finanzas: ResultadoFinanzas | None = None` to `ResultadoEjecucion`.
  - Add `finanzas_disponible: bool` to `BaseQuantum`.
- Modify: `backend/app/services/simulador/quantum/servicio.py`
  - In `_calcular`:
    - When finance data exists, compute `ingresos` for base (zero adjustments) and scenario over the view scope.
    - Build bands from the per-draw totals of the income payers using `_bandas` (no backtest widening; the range is `solo_monte_carlo`).
    - `conciliacion` holds `total_fuente_anio_base` and `total_reconstruido_anio_base`, the latter being `meta.totales` against the n × mean sum.
  - Include `version_finanzas` in the `_RESULTADOS` cache key and in `huella` (`escenarios.py`).
  - Add the income rows to `exportar_csv`.
  - In `base()`, offer the three lever descriptors only when the data exists.
  - In `validar` (or `resolver_finanzas`), a finance lever without data raises `ErrorPalanca("palancas", "No hay datos de ingresos cargados")`.
- Test: `backend/tests/test_quantum_api.py` and `backend/tests/test_quantum_servicio.py`, extended. Update `test_quantum_motor.py:67` to `"1.3.0"`.

- [ ] **Step 1: Write the failing tests.**
  - `test_ejecutar_without_finanzas_returns_null_block`.
  - `test_finance_lever_without_data_is_422`.
  - `test_base_offers_finance_levers_only_with_data`.
  - `test_arancel_lever_changes_income_not_stock`: `matricula_activa` series identical, `ingreso_diferencia.esperado` ≠ 0.
  - `test_scope_total_equals_sum_of_programs`.
  - `test_finanzas_block_has_no_leak_canaries`: plant `NO-DEBE-SALIR` in the finance meta and the program rows, and assert it is absent from the JSON response.
  - `test_notice_contable_sin_efecto_matricula`.
  - `test_huella_changes_with_version_finanzas`.
- [ ] **Step 2: Run** the backend suite → FAIL on the new tests.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full backend suite → PASS. Report the count.

### Task 5: Frontend «Ingresos» section

**Files:**
- Modify:
  - `frontend/src/lib/quantum.ts`: mirror the types of Task 4.
  - `frontend/src/lib/quantumPalancas.ts`: add the three levers to `ORDEN_PALANCAS`, `estadosIniciales` and `limitesValor`, shown only when `finanzas_disponible`.
  - `frontend/src/lib/quantumTextos.ts`: labels and the payer names (`gratuidad` «Gratuidad (Estado)», `cae` «CAE», `fscu` «FSCU», `becas_externas` «Becas externas», `otros_beneficios` «Otros beneficios sin desglose», `saldo` «Pago del estudiante», `gratuidad_ucn` «Brecha de gratuidad absorbida por la UCN», `rebaja_gratuidad` «Rebaja asociada a gratuidad», `becas_internas` «Becas internas», `posicionamiento` «Rebaja por posicionamiento», `decil` «Rebaja por decil»).
  - `frontend/src/lib/quantumGraficos.ts`: add `opcionIngresos(fin: ResultadoFinanzas, anios: number[], vista: "base" | "escenario") -> EChartsOption`, a stacked area of the income payers in fixed order with a legend and a hover tooltip, in millions of pesos.
  - `frontend/src/components/SimuladorQuantum.tsx`: render the new section after `QuantumResultados` when `resultado.finanzas`.
- Create: `frontend/src/components/QuantumIngresos.tsx`, containing:
  - the `Metrica` tiles (income in the last year, base against scenario, with the band);
  - the chart with a `Segmentado` base/escenario toggle;
  - the forgone amount as a separate line of text;
  - the faculty and program table;
  - the note from `nota`.
- Test: `frontend/src/lib/__pruebas__/quantumGraficos.test.ts` and `quantumPalancas.test.ts`, extended.

- [ ] **Step 1: Write the failing tests.**
  - `opcionIngresos` keeps the payer order and builds one series per income payer.
  - Finance levers are absent when `finanzas_disponible` is false.
  - `construirEscenario` serializes `cobertura_gratuidad` with unit `pp`.
- [ ] **Step 2: Run** `cd frontend && npm run test:lib` → FAIL.
- [ ] **Step 3: Implement.** Follow the existing Quantum charts and `NeuralUI` components; give text the text tokens, never the series color.
- [ ] **Step 4: Run** `npm run test:lib && npm run typecheck` → PASS.

### Task 6: Docs

**Files:**
- Modify: `Redes/docs/17_quantum_datos_docentes_finanzas.md`.
  - Add a §3 subsection «Reparto por pagador (2024)» with the payer table from the spec.
  - Add questions 7 (P-A) and 8 (P-B) to §5.
- Modify: `Redes/docs/16_quantum_core.md`, adding a D134 section.
  - The section describes the revenue layer, the rules, the motor at 1.3.0 and the limits.
- Modify: `Redes/docs/00_plan.md`, adding a changelog line for D134.
- Modify: `docs/quantum/plan-docentes-finanzas.md`, marking stage 1 as implemented, with a pointer to D134.

- [ ] **Step 1: Write the docs** in neutral Spanish.
- [ ] **Step 2: Structural readback.** Every link and path cited exists.

## Controller steps after the writer (not for the writer)

1. Run the Task 2 CLI with the warehouse credentials inline. Check `conciliar` against the spec: 2024 must total $57.199 M billed, $49.537 M income and $7.663 M forgone.
2. Run it with `--escribir` against dev.
3. Run the three test suites, then open `/simulador` in the dev server and try an arancel +10 % scenario.
