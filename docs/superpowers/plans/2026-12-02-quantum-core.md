# DAI Quantum, fase 1 «Quantum Core». Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the UCN direction project the whole undergraduate enrollment of a program, sede, faculty or the UCN 1–15 years ahead, change intake, vacancies, retention and timely graduation, and save, compare, reproduce and export scenarios against the base, with Monte Carlo ranges validated by a temporal backtest.

**Architecture:** Redes estimates empirical discrete-time competing-risk transition rates per program × regular semester since entry (`egreso`, `cambio_programa`, `eliminacion`, `dejo_ucn`, `sigue`) from the last 5 closed years, the initial stock at `202610`, historical series, a transfer-destination matrix, graduation lag and backtest inputs, and writes them as one immutable version to `neural_mart.quantum_tasas`. The backend loads a version read-only, runs a pure numpy cohort-component engine (deterministic + seeded Monte Carlo with common random numbers for base vs scenario), validates it with the same engine on the backtest inputs, and persists scenarios in `boveda`. The frontend adds a «Escenarios» tab to `/simulador`.

**Tech Stack:** Python 3 (pandas, numpy) in `Redes/.venv-ml`; FastAPI + pydantic + SQLAlchemy `text()` + numpy in `backend/.venv`; Next 16 / React 19 / TypeScript / ECharts (existing `EChartsChart`) in `frontend`.

**Spec:** `docs/superpowers/specs/2026-12-02-quantum-core-design.md` (§3, §6 and §6.1 bind; §6.1 overrides earlier sections where they differ). Context: `docs/quantum/fase0-diagnostico.md`.

## Global Constraints

- Warehouse read-only. DEV credentials inline per command only: `DEV_HOST=localhost DEV_PORT=5432 DEV_DB=postgres DEV_USER=postgres DEV_PASSWORD=<contraseña-local>`. Never read or write `.env`. Writing the new `neural_mart.quantum_tasas` table on dev is expected; applying `backend/sql/010` anywhere but a throwaway test schema is the user's decision.
- Never read 202620. Cut `CORTE = "202610"`. Rate window `VENTANA = ("202120", "202610")` (last 10 closed regular periods = 5 years). Cause split window ends `CAUSA_HASTA = "202410"` (`E` incomplete after it).
- Population: the undergraduate population of DAI Neural, i.e. `neural_mart.snapshot_t3` rows with `k = 0` (same as `vista_historica.Q_T3`). Exit classes exactly as `vista_historica.clasificar` (+ `con_eliminado_academico`); transfers only where `programa_traslados.cuenta_abandono`.
- Rates: Dirichlet over the 5 outcomes (the competing-risk generalisation of the spec's Beta), posterior `alfa = conteos + m · p_facultad(j)` with `M_CONTRACCION = 30`; `MIN_RIESGO = 30` people at risk for a slot to be its own; tail slot `J` = last slot with ≥ 30 at risk, constant after it; a program with < 30 at risk in slot 1 uses its faculty rates (`fuente = "facultad"`).
- Annual stock = stock at `AAAA10` after the new cohort enters; yearly flows sum both semesters. New cohorts enter only in `AAAA10`, at `j = 1`.
- Levers apply equally to each program of a group. Retention and later-exit levers scale only `eliminacion` + `dejo_ucn`; timely-graduation scales only `egreso`; the freed mass goes to `sigue`; a scaled row that would exceed 1 is clipped and the lever is reported `saturada`. pp targets are solved per program on its base rate. `vacantes` and `matricula_nueva` on the same program and year → HTTP 422.
- Monte Carlo: default `REALIZACIONES = 500`; max 1,000 for UCN scope, 2,000 otherwise; percentiles 5/50/95; base and scenario share the same random draws (common random numbers) so differences are paired.
- Disclosure (§6.1): aggregates only; no stock by (program, `j`) and no per-person rows ever leave the backend; program-level aggregates without suppression (D122). Quantum is NOT in Pages mode (`NEXT_PUBLIC_MODO=pages` keeps only «Vacantes»).
- Release gate does not block: failing it sets `aviso_validacion = true`.
- New backend dependency: `numpy` only. No new infrastructure, no background jobs; `/ejecutar` is synchronous (target < 2 s for UCN with 500 realizations).
- Code and comments in English; docs and UI copy in neutral professional Spanish, sentence case, decimal comma in the UI.
- Strict TDD. Never `grep -r` from the Redes root. Python cannot see `/tmp`. Interpreters: `Redes/.venv-ml/Scripts/python.exe`, `backend/.venv/Scripts/python.exe`.
- **No commit, stage or push.** The controller commits with the user's OK (the "Commit" steps below are checkpoints for the controller).
- Leave untouched the unrelated uncommitted files: `Redes/evaluation/run_t6.py`, `Redes/evaluation/seleccion_t5_d126.py`, their tests, `Redes/evaluation/candidate_protocol.py`, `Redes/tests/unit/test_candidate_protocol.py`, `Redes/docs/temporal_candidate_audit.md`, `Redes/evidencia/`, `reports/`, `research_notes/`, `.atl/`.

## Review Focus

1. A transfer to a program outside the population (postgrado, not in `snapshot_t3`): leaves the program and the UCN stock as `cambio_programa`, is not re-entered, and conservation still holds (Task 4 test `test_transfer_to_out_of_scope_program_is_not_reentered`).
2. A faculty scope where students move between two of its own programs: the faculty shows neither the outflow nor the inflow (Task 4 test `test_scope_nets_internal_transfers`).
3. A retention lever whose solved factor would push a row above 1 (a program with very high exit rates and +20 pp): clipped, `saturada = true`, no negative `sigue` (Task 5 test `test_retention_lever_saturates_instead_of_exceeding_one`).
4. A scenario saved on an older `version_datos`: runs on that version and the response says `version_vigente = false` (Task 7 test `test_saved_scenario_runs_on_its_own_data_version`).
5. A horizon beyond the last backtest horizon (e.g. 15 years when the backtest measures up to 6): band widened with the nearest measured scale and `extrapolado = true` on those years (Task 6 test `test_widening_beyond_measured_horizon_is_flagged`).

---

### Task 1: Exposure and transition rates (Redes)

**Files:**
- Create: `Redes/evaluation/quantum_tasas.py`
- Test: `Redes/tests/unit/test_quantum_tasas.py`

**Interfaces:**
- Consumes: `vista_historica.Q_T3`, `clasificar`, `con_eliminado_academico`; `pipelines.marts.rules.regular_ordinal`.
- Produces:
  - Constants `CORTE = "202610"`, `VENTANA = ("202120", "202610")`, `CAUSA_HASTA = "202410"`, `M_CONTRACCION = 30`, `MIN_RIESGO = 30`, `EVENTOS = ("egreso", "cambio_programa", "eliminacion", "dejo_ucn", "sigue")`.
  - `periodo_de_slot(periodo_admision: str, j: int) -> str`: the regular period of slot `j` (slot 1 = admission period).
  - `exposicion(t3: pd.DataFrame, desde: str, hasta: str) -> pd.DataFrame`: one row per (episode, slot) whose period lies in `[desde, hasta]` and at which the episode was at risk. Columns `cod_programa`, `facultad`, `j`, `periodo`, `evento` (one of `EVENTOS`). The event of the slot `j == tiempo` is the class from `clasificar` mapped `egresado→egreso`, `eliminado→eliminacion`, `cambio_programa`, `dejo_ucn`; every earlier slot, and a censored last slot, is `sigue`. Censored episodes contribute no row after `tiempo`.
  - `tasas(expo: pd.DataFrame, expo_causa: pd.DataFrame, m: int = M_CONTRACCION, min_riesgo: int = MIN_RIESGO) -> Dict[str, Dict[str, Any]]`: keyed by `cod_programa`: `{"j_max": int, "alfa": List[List[float]] (j_max rows × 5, in EVENTOS order), "n_riesgo": List[int], "fuente": "propia" | "facultad"}`. The total exit (`eliminacion + dejo_ucn`) counts come from `expo`. The split between them is the program's share in `expo_causa` (window ending `CAUSA_HASTA`), shrunk toward the faculty share with `m`.

- [ ] **Step 1: Failing tests**

```python
def test_slot_period_advances_regular_semesters():
    assert periodo_de_slot("202110", 1) == "202110" and periodo_de_slot("202110", 2) == "202120" and periodo_de_slot("202110", 3) == "202210"

def test_exposure_marks_event_only_at_its_slot():          # tiempo=3, causa=2, dejo_ucn -> slots 1,2 'sigue', slot 3 'dejo_ucn'
def test_exposure_censored_episode_has_no_event():         # causa=0, tiempo=4 -> 4 rows, all 'sigue'
def test_exposure_respects_calendar_window():               # admission 201910: only slots whose period is in [202120, 202610]
def test_exposure_transfer_takes_precedence_over_elimination():  # cambio_programa & eliminado -> 'cambio_programa' (same as clasificar)
def test_rates_rows_sum_to_one_and_are_nonnegative():
    t = tasas(expo, expo)["P1"]; a = np.array(t["alfa"]); p = a / a.sum(1, keepdims=True)
    assert np.allclose(p.sum(1), 1) and (p >= 0).all()
def test_rates_shrink_small_program_toward_faculty():       # 3 at risk, 3 exits vs faculty 10 % exit -> posterior mean well below 1
def test_rates_tail_slot_is_last_with_min_risk():           # n_riesgo [100, 80, 40, 29, 5] -> j_max == 3
def test_program_with_few_at_risk_uses_faculty_rates():     # slot-1 risk 12 -> fuente == "facultad"
def test_cause_split_uses_its_own_window():                 # expo_causa with only 'eliminacion' -> split goes to eliminacion, totals from expo
```

- [ ] **Step 2: Run and see them fail**

Run: `cd Redes; .venv-ml/Scripts/python.exe -m pytest tests/unit/test_quantum_tasas.py -q`
Expected: FAIL (`ModuleNotFoundError: evaluation.quantum_tasas`)

- [ ] **Step 3: Implement the constants and the three functions in `Redes/evaluation/quantum_tasas.py`**

Use `regular_ordinal` for slot arithmetic. Faculty prior per slot = pooled faculty proportions at that `j`. Programs pooled beyond `j_max` into the tail row.

- [ ] **Step 4: Run and see them pass**

Run: `cd Redes; .venv-ml/Scripts/python.exe -m pytest tests/unit/test_quantum_tasas.py -q`
Expected: all PASS

- [ ] **Step 5: Commit checkpoint** (controller, with the user's OK): `feat(quantum): tasas de transición por carrera y semestre`

### Task 2: Stock, entrants, series, transfers, graduation and backtest inputs (Redes)

**Files:**
- Modify: `Redes/evaluation/quantum_tasas.py`
- Test: `Redes/tests/unit/test_quantum_tasas.py`

**Interfaces:**
- Consumes: Task 1; `neural_mart.programa_traslados`; `neural_core.titulacion`; `vista_historica.Q_MATRICULA`; `vista_oficial.cargar_oficial(artefactos)` for SIES enrollment.
- Produces:
  - `stock_inicial(t3: pd.DataFrame, corte: str = CORTE) -> Dict[str, List[Dict[str, int]]]`: per program `[{"j": int, "n": int}]` of episodes with no event at the cut (includes interruptions); `j` = slot of `corte`.
  - `interrupcion(t3: pd.DataFrame, corte: str = CORTE) -> Dict[str, float]`: share of the stock not enrolled at the cut (`not matriculado_actual`).
  - `ingresos(t3: pd.DataFrame, traslados: pd.DataFrame, anio: int) -> Dict[str, int]`: regular entrants of `anio` per program, excluding episodes that are the destination of a `cuenta_abandono` transfer.
  - `destinos(traslados: pd.DataFrame, desde: str, hasta: str) -> Dict[str, Dict[str, float]]`: per origin program, share of `cuenta_abandono` transfers per destination program in the window; shares to programs outside the population are kept under the key `"fuera_alcance"`.
  - `titulacion(t3: pd.DataFrame, titulos: pd.DataFrame) -> Dict[str, Dict[str, Any]]`: per program `{"proporcion_enlazada": float, "rezago_sem": List[float]}` (lag distribution in semesters from egress to title, sums to 1).
  - `serie(t3: pd.DataFrame, matricula: pd.DataFrame, traslados: pd.DataFrame, desde_anio: int = 2016, hasta_anio: int = 2026) -> Dict[str, List[Dict[str, Any]]]`: per program, per year `{"anio", "matricula_activa", "ingresos", "egresos", "cambio_programa", "eliminacion", "dejo_ucn"}`; `matricula_activa` is the `AAAA10` stock under this definition.
  - `entradas_backtest(t3, traslados, titulos, matricula, origen: str) -> Dict[str, Any]`: for `origen` in `ORIGENES = ("202010", "202110", "202210")`: rates (window = 10 regular periods ending at `origen`, cause window ending `min(origen, CAUSA_HASTA)`), stock at `origen`, destinations, real entrants per program for each later year up to 2026, and observed yearly `matricula_activa`, `egresos` and exits up to 2026. Only information with period ≤ `origen` enters the rates, stock and destinations.

- [ ] **Step 1: Failing tests**

```python
def test_initial_stock_counts_open_episodes_at_their_slot():    # admission 202410, open at 202610 -> j == 5
def test_initial_stock_excludes_exited_and_graduated():
def test_entrants_exclude_internal_transfer_destinations():
def test_destination_shares_sum_to_one_including_out_of_scope():
def test_graduation_lag_distribution_sums_to_one():
def test_series_active_stock_is_aaaa10_snapshot():
def test_backtest_inputs_use_no_period_after_origin():
    e = entradas_backtest(t3, tr, tit, mat, "202110")
    assert max(r["periodo"] for r in e["_auditoria_periodos"]) <= "202110"   # helper list kept only in tests via a debug flag
def test_backtest_window_shrinks_at_first_origin():             # origen 202010 -> window starts 201510, flagged ventana_corta
```

- [ ] **Step 2: Run and see them fail** — same command as Task 1. Expected: FAIL (`AttributeError`).

- [ ] **Step 3: Implement the six functions** (the `_auditoria_periodos` debug list is only built when `entradas_backtest(..., auditar=True)`).

- [ ] **Step 4: Run and see them pass** — same command. Expected: all PASS.

- [ ] **Step 5: Commit checkpoint**: `feat(quantum): stock inicial, series y entradas del backtest`

### Task 3: Document, mart and export (Redes)

**Files:**
- Modify: `Redes/evaluation/quantum_tasas.py` (add `construir`, `main`)
- Create: `Redes/pipelines/marts/quantum_tasas.py`, `Redes/sql/core/042_quantum_tasas.sql`
- Modify: `Redes/tools/exportar_resumen_modelos.py`
- Test: `Redes/tests/unit/test_quantum_mart.py`

**Interfaces:**
- Produces:
  - `construir(conn, artefactos: Path) -> Dict[str, Any]` → `artefactos/quantum_tasas.json` with `{"meta": {...}, "programas": [...], "backtest": {"origenes": [...]}}`.
    - `meta`: `version_datos` (`"q" + UTC timestamp YYYYMMDDHHMM`), `corte`, `ventana`, `causa_hasta`, `m`, `min_riesgo`, `huella` (sha256 of the canonical JSON of `programas`), `definiciones` (list of Spanish strings), `supuestos` (list).
    - Each program: `cod_programa`, `nombre` (with sede suffix as `_con_sede`), `facultad`, `sede`, `duracion_nominal_sem`, `tasas` (Task 1 shape), `stock_inicial`, `interrupcion_pct`, `ingresos_base` (= `ingresos(..., 2026)`), `destinos`, `titulacion`, `serie`, `oficial` (`[{"anio", "matricula_oficial"}]` or `[]`).
    - Each origin: `{"origen", "ventana_corta": bool, "programas": {cod: {tasas, stock_inicial, destinos, titulacion, facultad, duracion_nominal_sem}}, "ingresos_reales": {cod: {anio: n}}, "observado": {cod: [{"anio", "matricula_activa", "egresos", "salidas"}]}}`.
  - `pipelines.marts.quantum_tasas.filas(doc) -> List[Tuple[str, str, str, str]]` = `(version_datos, cod_programa, facultad, contenido_json)` with special keys `"meta"` and `"backtest"`.
  - `escribir(conn, doc, mart_schema="neural_mart") -> Dict[str, int]`: INSERT only in one transaction; refuses (ValueError) if the version already exists; validates the schema against `migrate.ALLOWED_SCHEMAS`.
  - SQL 042: `CREATE TABLE IF NOT EXISTS neural_mart.quantum_tasas (version_datos text NOT NULL, cod_programa text NOT NULL, facultad text, contenido jsonb NOT NULL, creado timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (version_datos, cod_programa));`

- [ ] **Step 1: Failing tests**

```python
def test_rows_include_meta_and_backtest_keys():
def test_write_never_deletes_previous_versions():      # two docs with different version_datos -> both present (fake conn records SQL)
def test_write_refuses_existing_version():
def test_write_rejects_schema_outside_allowlist():
def test_document_has_no_person_level_keys():          # recursive scan: no 'persona_key', 'episodio_id', 'rut', 'nombre_persona'
def test_hash_is_stable_for_same_content():
```

- [ ] **Step 2: Run and see them fail**

Run: `cd Redes; .venv-ml/Scripts/python.exe -m pytest tests/unit/test_quantum_mart.py -q`
Expected: FAIL

- [ ] **Step 3: Implement** `construir`, `filas`, `escribir`, migration 042, and the optional load in `exportar_resumen_modelos.py` (same pattern as `simulador_vacantes`: load the JSON if present, call `escribir`).

- [ ] **Step 4: Run all Redes unit tests**

Run: `cd Redes; .venv-ml/Scripts/python.exe -m pytest -q -m "not integration"`
Expected: all PASS (unrelated pre-existing failures, if any, listed by name in the report)

- [ ] **Step 5: Run on dev and sanity-check**

Run: `cd Redes; DEV_HOST=localhost DEV_PORT=5432 DEV_DB=postgres DEV_USER=postgres DEV_PASSWORD=<contraseña-local> .venv-ml/Scripts/python.exe -m evaluation.quantum_tasas` then the migration and `python -m tools.exportar_resumen_modelos` with the same inline variables.
Expected: JSON written; the report prints UCN `matricula_activa` 2016–2026 from `serie` next to `oficial` (gap in % per year), number of programs with `fuente = "facultad"`, and `proporcion_enlazada` at UCN level. Paste these numbers into the task report.

- [ ] **Step 6: Commit checkpoint**: `feat(quantum): mart versionado quantum_tasas (042)`

### Task 4: Cohort engine (backend)

**Files:**
- Modify: `backend/requirements.txt` (add `numpy==2.2.6` or the version already in `Redes/.venv-ml`, whichever installs on Python 3.11)
- Create: `backend/app/services/simulador/quantum/__init__.py`, `backend/app/services/simulador/quantum/motor.py`
- Test: `backend/tests/test_quantum_motor.py`

**Interfaces:**
- Produces (all in `motor.py`, no I/O, no SQL):
  - `VERSION_MOTOR = "1.0.0"`, `EVENTOS = ("egreso", "cambio_programa", "eliminacion", "dejo_ucn", "sigue")`.
  - `@dataclass(frozen=True) class DatosMotor`: `programas: tuple[str, ...]`, `facultad: tuple[str, ...]`, `sede: tuple[str, ...]`, `duracion_nominal: np.ndarray (P,)`, `alfa: np.ndarray (P, J, 5)` (rows past a program's `j_max` repeat its tail row), `stock: np.ndarray (P, J)`, `destinos: np.ndarray (P, P+1)` (last column = out of scope), `rezago: np.ndarray (P, L)`, `prop_titulo: np.ndarray (P,)`, `corte: str`.
  - `@dataclass(frozen=True) class Ajustes`: `ingresos: np.ndarray (A, P)` (entrants per projected year), `mult: np.ndarray (S, P, J, 5)` (per projected semester multipliers on the 4 events; `sigue` column ignored and recomputed).
  - `proyectar(datos: DatosMotor, ajustes: Ajustes, semestres: int, realizaciones: int, semilla: int) -> Proyeccion`: runs the deterministic expectation and `realizaciones` Monte Carlo paths. Per realization: draw `p ~ Dirichlet(alfa)` per (program, j) via normalized gamma draws; apply `mult`, clip each row so events sum ≤ 1 and recompute `sigue`; move integer stocks with `rng.multinomial`; transfers re-enter at `j = 1` of destinations (out-of-scope share leaves); fractional entrants are rounded stochastically.
  - `@dataclass class Proyeccion`: `anios: list[int]`; arrays `(R+1, A, P)` for `matricula_activa`, `ingresos`, `traslados_entrantes`, `egresos`, `titulados`, `cambio_programa`, `eliminacion`, `dejo_ucn` (index 0 = deterministic expectation); `flujo_traslados: (R+1, A, P, P+1)`; `cohortes: (R+1, A_entrada, A)` activos por año de ingreso; `saturada: np.ndarray (P,) bool`.
  - `agregar(proy: Proyeccion, idx: Sequence[int]) -> dict[str, np.ndarray]`: sums a scope, netting transfers whose origin and destination are both in `idx`.
  - `semilla_para(huella: str) -> int` is NOT here: the caller passes `semilla`.

- [ ] **Step 1: Failing tests**

```python
def test_conservation_every_semester_and_program():          # stock(t+1) == stock(t) + in + tr_in - eg - salidas - tr_out, deterministic and each realization
def test_transfers_net_zero_at_ucn():
def test_transfer_to_out_of_scope_program_is_not_reentered():
def test_scope_nets_internal_transfers():
def test_graduation_does_not_reduce_stock_again():           # titulados > 0, stock identical with prop_titulo 0 vs 1
def test_no_negative_quantities_with_extreme_multipliers():  # mult = 10 on exits -> clipped, saturada True, all >= 0
def test_same_seed_same_result_bitwise():
def test_expectation_matches_hand_computed_two_slot_example():
    # one program, J=2, alfa means p1=[.1,0,.2,0,.7] (j=1), p2=[.5,0,.1,0,.4] (j=2, also the tail), stock [100, 0], no entrants, out-of-scope destinations:
    # semester 1: egreso 10.0, dejo_ucn 20.0, stock -> [0, 70.0]
    # semester 2: egreso 35.0, dejo_ucn 7.0,  stock -> [0, 28.0]   (tail slot keeps its rate)
    # assert np.allclose on those six numbers in the deterministic path (index 0)
def test_new_cohort_enters_only_in_first_semester_of_year():
def test_ucn_500_realizations_under_two_seconds():           # 80 programs, J=20, 30 semesters (mark slow, skip if CI var set)
```

- [ ] **Step 2: Run and see them fail**

Run: `backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt` then `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_quantum_motor.py -q`
Expected: FAIL (`ModuleNotFoundError`)

- [ ] **Step 3: Implement `motor.py`** — vectorize over realizations × programs × slots; the deterministic path uses the Dirichlet means and real-valued stocks; draws use `np.random.default_rng(semilla)` once per call, in a fixed order, so base and scenario run with the same `semilla` consume identical draws (common random numbers).

- [ ] **Step 4: Run and see them pass** — same command. Expected: all PASS.

- [ ] **Step 5: Commit checkpoint**: `feat(quantum): motor de cohortes con Monte Carlo`

### Task 5: Scenario schema and levers (backend)

**Files:**
- Create: `backend/app/services/simulador/quantum/palancas.py`
- Test: `backend/tests/test_quantum_palancas.py`

**Interfaces:**
- Consumes: `DatosMotor`, `Ajustes`, `proyectar` (Task 4); vacancy steps from `neural_mart.simulador_vacantes` (`tramos[].delta`, `tramos[].n`).
- Produces:
  - pydantic models: `Alcance(tipo: Literal["ucn","sede","facultad","carreras"], valores: list[str] = [])`; `Aplicacion(modo: Literal["inmediata","desde","gradual"], desde: int | None, hasta: int | None)`; `Palanca(tipo: Literal["matricula_nueva","vacantes","retencion_primer_anio","salida_posterior","egreso_oportuno"], alcance: Alcance, valor: float, unidad: Literal["absoluto","porcentaje","pp","personas"], aplicacion: Aplicacion)`; `Escenario(nombre: str, alcance_vista: Alcance, horizonte_anios: Literal[1,3,5,10,15], palancas: list[Palanca], semilla: int, realizaciones: int)`.
  - `RANGOS`: `matricula_nueva` −50..+50 %, `salida_posterior` −50..+50 %, `retencion_primer_anio` and `egreso_oportuno` −20..+20 pp, `vacantes` only deltas present in D131 for that program.
  - `validar(esc: Escenario, datos: DatosMotor, vacantes: dict[str, list[dict]]) -> None`: raises `ErrorPalanca(campo, mensaje)` (→ 422) for out-of-range values, unknown programs, `vacantes` on a program without D131 steps, `vacantes` + `matricula_nueva` on the same program and year, and realizations above the scope cap.
  - `resolver(esc: Escenario, datos: DatosMotor, vacantes: dict[str, list[dict]], ingresos_base: np.ndarray) -> tuple[Ajustes, list[str]]`: returns the adjustments and the list of `avisos` codes (`supuesto_efecto`, `saturada:<cod>`). Gradual = linear ramp from 0 at `desde` to full at `hasta`. pp levers: bisection on factor `f ∈ [0, 20]` per program so the fresh-cohort first-year UCN retention (1 − cumulative `eliminacion`+`dejo_ucn` over j = 1, 2) or the cumulative `egreso` at `j = duracion_nominal + 2` moves by the target on the base rates; `vacantes` adds `n` of the chosen D131 step to that year's entrants.

- [ ] **Step 1: Failing tests**

```python
def test_group_lever_applies_same_value_to_each_program():
def test_vacancies_and_new_intake_same_program_year_rejected():   # ErrorPalanca, campo 'palancas'
def test_vacancies_only_existing_d131_steps():                    # +7 rejected; +10 accepted when D131 has 10
def test_vacancies_unavailable_without_d131_steps():
def test_retention_lever_hits_target_pp():                        # +3 pp -> fresh-cohort retention within 0.01 pp of base + 3
def test_retention_lever_does_not_touch_transfers():
def test_retention_lever_saturates_instead_of_exceeding_one():
def test_gradual_ramp_is_linear_between_years():
def test_realizations_cap_depends_on_scope():                     # ucn 1001 rejected, carrera 2000 accepted
def test_effect_levers_add_assumption_warning():                  # 'supuesto_efecto' in avisos
```

- [ ] **Step 2: Run and see them fail** — `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_quantum_palancas.py -q`. Expected: FAIL.

- [ ] **Step 3: Implement `palancas.py`.**

- [ ] **Step 4: Run and see them pass.** Expected: all PASS.

- [ ] **Step 5: Commit checkpoint**: `feat(quantum): palancas y validación de escenarios`

### Task 6: Data loading and backtest (backend)

**Files:**
- Create: `backend/app/services/simulador/quantum/datos.py`, `backend/app/services/simulador/quantum/validacion.py`
- Test: `backend/tests/test_quantum_validacion.py`

**Interfaces:**
- Consumes: `get_neural_conn` (read-only), Task 3 document shape, Task 4, Task 5.
- Produces:
  - `datos.version_vigente(conn) -> str` (latest `creado` among `meta` rows); `datos.cargar(conn, version: str) -> Paquete` with `Paquete(meta: dict, motor: DatosMotor, catalogo: list[dict], ingresos_base: np.ndarray, serie: dict[str, list[dict]], oficial: dict[str, list[dict]], interrupcion: dict[str, float], backtest: dict)`; `functools.lru_cache(maxsize=4)` keyed by version. Unknown version → `VersionNoEncontrada`.
  - `validacion.backtest(paquete: Paquete, realizaciones: int = 300, semilla: int = 20261202) -> dict`: for each origin builds a `DatosMotor` from the origin inputs, feeds real entrants, projects to 2026, compares per year for UCN, each faculty, and each program with ≥ 30 active in every year: `wape`, `mae`, `sesgo`, `cobertura_90` for `matricula_activa`, `egresos`, `salidas`; same metrics for `persistencia` and `tendencia` (linear fit on the 3 years before the origin); `gana_a_persistencia` at UCN for horizons ≥ 2; `escala_relativa[ambito][h]` = RMS of (obs − p50)/obs.
  - `validacion.ensanchar(bandas: dict, escala: dict[int, float], esperado: np.ndarray) -> dict`: when UCN coverage < 0.80 at a horizon, adds `1.96 · escala[h] · esperado` linearly to both sides; horizons beyond the measured ones use the nearest measured `h` and set `extrapolado = True`; returns `rango = "ensanchado_backtest"` or `"monte_carlo"`.
  - `aviso_validacion(resultado_backtest) -> bool`: true when the engine does not beat persistence at UCN for horizons ≥ 2 or coverage stays < 0.80 after widening.

- [ ] **Step 1: Failing tests** (synthetic `Paquete` built in the test, no database)

```python
def test_backtest_uses_only_origin_inputs():             # mutate post-origin series -> projections unchanged
def test_backtest_reports_baselines_and_gate():
def test_perfect_engine_beats_persistence():              # synthetic data generated by the engine itself
def test_widening_applies_only_when_coverage_below_80():
def test_widening_beyond_measured_horizon_is_flagged():
def test_load_rejects_unknown_version():                  # fake connection returns no rows
```

- [ ] **Step 2: Run and see them fail.** `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_quantum_validacion.py -q`

- [ ] **Step 3: Implement `datos.py` and `validacion.py`.**

- [ ] **Step 4: Run and see them pass.**

- [ ] **Step 5: Commit checkpoint**: `feat(quantum): carga versionada y backtest con el mismo motor`

### Task 7: Saved scenarios and audit (backend)

**Files:**
- Create: `backend/sql/010_simulador_escenarios.sql`, `backend/app/services/simulador/quantum/escenarios.py`
- Test: `backend/tests/test_quantum_escenarios.py`

**Interfaces:**
- Produces:
  - SQL 010 (idempotent): `boveda.simulador_escenario(id uuid PK DEFAULT gen_random_uuid(), nombre text NOT NULL, descripcion text, autor_correo text NOT NULL, creado timestamptz NOT NULL DEFAULT now(), modificado timestamptz NOT NULL DEFAULT now(), archivado boolean NOT NULL DEFAULT false, parametros jsonb NOT NULL, version_datos text NOT NULL, version_motor text NOT NULL, semilla bigint NOT NULL, realizaciones int NOT NULL, origen_id uuid REFERENCES boveda.simulador_escenario(id))`; `boveda.simulador_ejecucion(id bigserial PK, correo text NOT NULL, huella text NOT NULL, version_datos text NOT NULL, escenario_id uuid, cuando timestamptz NOT NULL DEFAULT now())`; grants to `boveda_app`: SELECT, INSERT, UPDATE on `simulador_escenario`, INSERT on `simulador_ejecucion`, USAGE on its sequence; no DELETE. Same header style as `007_neural_aceptacion_grants.sql`.
  - Port `EscenarioRepository` (Protocol) with `listar(correo: str, es_admin: bool) -> list[EscenarioGuardado]`, `obtener(id: UUID, correo: str, es_admin: bool) -> EscenarioGuardado | None`, `crear(e: Escenario, correo: str, version_datos: str, version_motor: str, origen_id: UUID | None = None) -> EscenarioGuardado`, `actualizar(id, e, correo, es_admin) -> EscenarioGuardado`, `archivar(id, correo, es_admin) -> None`, `auditar(correo: str, huella: str, version_datos: str, escenario_id: UUID | None) -> None`.
  - Adapters `EscenariosEnMemoria` and `EscenariosPostgres.from_url(url)` (raw `text()` SQL, same engine options as `accesos.postgres`); `configure(repo)`, `reset()`, `get_repository()` mirroring `services/accesos/__init__.py`; default built from `boveda_database_url`, and a deny-all adapter when it is empty.
  - Errors: `NoAutorizado` (edit/archive by non-author non-admin → 403), `NoEncontrado` (→ 404), `AuditoriaFallida` (→ 503; the run is not delivered).
  - Visibility: non-archived visible to every caller; archived only to author and admins.
  - `huella(esc: Escenario, version_datos: str) -> str`: sha256 of the canonical JSON (sorted keys) of the scenario plus `version_datos` and `VERSION_MOTOR`.

- [ ] **Step 1: Failing tests** (in-memory adapter; one opt-in Postgres test on a throwaway schema built from 010, skipped without DEV_* — same pattern as `test_simulador_api.py`)

```python
def test_only_author_or_admin_edits_and_archives():
def test_archived_hidden_from_other_users():
def test_duplicate_keeps_origin_and_new_author():
def test_audit_failure_raises():
def test_fingerprint_changes_with_any_parameter_or_version():
def test_postgres_adapter_roundtrip_on_throwaway_schema():   # opt-in
def test_migration_grants_no_delete():                       # parse 010: no 'DELETE' in GRANT lines
```

- [ ] **Step 2: Run and see them fail.** `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_quantum_escenarios.py -q`

- [ ] **Step 3: Implement 010 and `escenarios.py`.**

- [ ] **Step 4: Run and see them pass.**

- [ ] **Step 5: Commit checkpoint**: `feat(quantum): escenarios guardados y auditoría (010)`

### Task 8: API (backend)

**Files:**
- Create: `backend/app/services/simulador/quantum/schemas.py`, `backend/app/services/simulador/quantum/servicio.py`
- Modify: `backend/app/routers/simulador.py`
- Test: `backend/tests/test_quantum_api.py`

**Interfaces:**
- Consumes: Tasks 4–7; `require_module("simulador")`; `get_neural_conn`; the existing `simulador_vacantes` repository reader.
- Produces:
  - `servicio.ejecutar(esc: Escenario, version: str | None, usuario: AuthUser, conn) -> ResultadoEjecucion`: loads the package (scenario version or current), validates, resolves, runs base and scenario with the same seed, aggregates the view scope, applies widening, audits (fail-closed) and returns.
  - Response models (field allow-lists): `Banda(esperado: float, p5: float, p50: float, p95: float, extrapolado: bool)`; `Serie(matricula_activa, ingresos, traslados_entrantes, egresos, titulados: list[Banda] | None, cambio_programa, eliminacion, dejo_ucn: list[Banda])`; `Flujo(anio, ingresos, traslados_entrantes, egresos, cambio_programa, eliminacion, dejo_ucn, siguen: float)`; `FilaCohorte(cohorte: int, activos: list[float | None])`; `ResultadoEjecucion(version_datos, version_vigente: bool, version_motor, semilla, realizaciones, horizonte_anios, anios: list[int], base: Serie, escenario: Serie, diferencia: Serie, diferencia_pct: list[float | None], acumulado: dict[str, float], flujos: list[Flujo], cohortes: list[FilaCohorte], rango: Literal["monte_carlo","ensanchado_backtest"], titulacion_medible: bool, avisos: list[str], supuestos: list[str], aviso_validacion: bool)`; `BaseQuantum(version_datos, catalogo, palancas: list[dict], historico: list[dict], oficial: list[dict], interrupcion_pct: float | None, horizontes: list[int])`.
  - Routes on the existing router: `GET /quantum/base?tipo=&valor=`, `POST /quantum/ejecutar`, `GET/POST /quantum/escenarios`, `GET/PUT /quantum/escenarios/{id}`, `POST /quantum/escenarios/{id}/duplicar`, `POST /quantum/escenarios/{id}/archivar`, `GET /quantum/escenarios/{id}/ejecutar`, `GET /quantum/escenarios/{id}/exportar?formato=csv|json`, `GET /quantum/validacion`. Errors: `ErrorPalanca` → 422 with `{campo, mensaje}`; `NoAutorizado` → 403; `NoEncontrado`/`VersionNoEncontrada` → 404; DB or audit failure → 503 (extend `_RutaSimulador`).
  - CSV: one row per (serie, año) with `anio, indicador, base_esperado, base_p5, base_p95, escenario_esperado, escenario_p5, escenario_p95, diferencia`, header comment lines with scenario name, versions, seed and execution date. JSON: `{"escenario": ..., "versiones": ..., "semilla": ..., "resultado": ResultadoEjecucion}`.
  - `titulacion_medible` = weighted `prop_titulo` of the scope ≥ 0.80; when false, `titulados` is `None`.

- [ ] **Step 1: Failing tests** (fake package + in-memory repos; access via `InMemoryAccessRepository` as in `test_simulador_api.py`)

```python
def test_requires_module_access():                           # other module only -> 403; no session -> 401
def test_run_returns_base_scenario_and_difference():
def test_base_scenario_with_no_levers_has_zero_difference():
def test_conflicting_levers_return_422_with_field():
def test_saved_scenario_runs_on_its_own_data_version():
def test_reproducible_json_export_is_bytewise_identical():
def test_csv_export_has_header_with_versions_and_seed():
def test_no_stock_by_program_and_slot_in_any_response():     # recursive scan of every route's JSON: no key 'j', 'stock', 'alfa'
def test_response_fields_are_allowlisted():                  # extra keys in the package never reach the JSON
def test_audit_failure_returns_503_and_no_result():
def test_titulados_null_when_not_measurable():
```

- [ ] **Step 2: Run and see them fail.** `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_quantum_api.py -q`

- [ ] **Step 3: Implement schemas, service and routes.**

- [ ] **Step 4: Run the whole backend suite**

Run: `backend\.venv\Scripts\python.exe -m pytest backend/tests -q`
Expected: all PASS (DB-backed tests skipped without env vars)

- [ ] **Step 5: Commit checkpoint**: `feat(quantum): API de escenarios en /simulador/quantum`

### Task 9: Frontend logic (pure lib)

**Files:**
- Create: `frontend/src/lib/quantum.ts`, `frontend/src/lib/quantumApi.ts`, `frontend/src/lib/quantumGraficos.ts`, `frontend/src/lib/quantumTextos.ts`
- Test: `frontend/src/lib/__pruebas__/quantum.test.ts`, `frontend/src/lib/__pruebas__/quantumGraficos.test.ts`

**Interfaces:**
- Consumes: Task 8 JSON shapes (mirror them as TS types in `quantum.ts`); `getJson` from `lib/neural.ts` (add sibling `enviarJson<T>(path, metodo: "POST" | "PUT", cuerpo: unknown): Promise<T>` in `quantumApi.ts` using the same header/token logic).
- Produces:
  - `quantum.ts`: types; `escenarioBase(alcance: Alcance, horizonte: number): Escenario`; `formatoCifra(n: number): string` (decimal comma, thousands dot); `formatoDiferencia(abs: number, pct: number | null): string` (e.g. `"+412 (+3,1 %)"`); `textoAviso(codigo: string): string`.
  - `quantumApi.ts`: `base(tipo, valor)`, `ejecutar(esc, version?)`, `listar()`, `guardar(esc)`, `actualizar(id, esc)`, `duplicar(id)`, `archivar(id)`, `exportarUrl(id, formato)`, `validacion()`.
  - `quantumGraficos.ts`: `opcionMatricula(historico, base: Serie, esc: Serie, anios: number[]): EChartsOption` (historical solid, base dashed, scenario accent, 5–95 bands as stacked areas); `opcionSankey(flujo: Flujo): EChartsOption` (reuse the series config of `neuralGraficosTraslados.ts`); `opcionCohortes(filas: FilaCohorte[], anios: number[]): EChartsOption` (heatmap).
  - `quantumTextos.ts`: Spanish copy for avisos (`supuesto_efecto`: «El simulador no sabe qué acción logra este cambio: es un supuesto.»; `matricula_no_oficial`: «Matrícula según las definiciones de DAI Neural; no es la cifra oficial (SIES).»; `ensanchado_backtest`; `titulacion_no_medible`; `extrapolado`; `aviso_validacion`; `saturada`).

- [ ] **Step 1: Failing tests**

```ts
test("formatoDiferencia uses decimal comma and sign", () => assert.equal(formatoDiferencia(412, 3.1), "+412 (+3,1 %)"));
test("base scenario has no levers");
test("matricula option draws history solid, base dashed, scenario with band");
test("sankey nodes conserve: inflow equals sum of outflows");
test("cohort heatmap leaves null cells empty, never zero");
test("every aviso code has copy");
```

- [ ] **Step 2: Run and see them fail.** `cd frontend; npm run test:lib`

- [ ] **Step 3: Implement the four modules.**

- [ ] **Step 4: Run tests and typecheck.** `cd frontend; npm run test:lib; npm run typecheck` — Expected: PASS, 0 type errors.

- [ ] **Step 5: Commit checkpoint**: `feat(quantum): lógica de la página de escenarios`

### Task 10: «Escenarios» page (frontend)

**Files:**
- Create: `frontend/src/components/SimuladorQuantum.tsx` (container), `frontend/src/components/QuantumPalancas.tsx`, `frontend/src/components/QuantumResultados.tsx`, `frontend/src/components/QuantumLineaTiempo.tsx`, `frontend/src/components/QuantumEscenarios.tsx`, `frontend/src/components/QuantumMetodologia.tsx`
- Modify: `frontend/src/app/simulador/page.tsx` (tabs «Escenarios» first, «Vacantes» second, only in the protected branch; Pages branch unchanged)

**Interfaces:**
- Consumes: Task 9 only; shared UI from `NeuralUI`, `EChartsChart`, `paleta.ts`, `--portal-*` tokens.
- Produces: the layout of spec §7: filter bar (alcance, horizonte, escenarios a comparar, guardar/duplicar/exportar), lever panel with unit and range per lever and a ⚠ marker on effect levers, main chart, impact panel (difference, %, cumulative, with band), Sankey + cohort matrix for the timeline year, timeline with ◀ ▶ ⏯ and speed (only moves across computed years), avisos next to the figures, «Metodología y validación» section from `/quantum/validacion`. Keyboard: levers and timeline operable with Tab/arrow keys; every chart has `ariaLabel` and an accessible data table below.

- [ ] **Step 1: Typecheck the empty components wired into the page** — `cd frontend; npm run typecheck` — Expected: PASS.

- [ ] **Step 2: Implement the components.** Recompute on lever change with a 400 ms debounce; show a real loading state only while the request is in flight.

- [ ] **Step 3: Verify in the browser** — start the app per `.claude/launch.json` (backend + frontend) with a dev session that has access to `simulador`; open `/simulador`.
Expected: base scenario loads; +10 % intake in one program shows a positive difference from 2027 growing over years; a conflicting lever shows the 422 message next to the lever; saving, duplicating, reloading and re-running gives identical numbers; CSV and JSON download; no console errors; screenshot attached to the report. `NEXT_PUBLIC_MODO=pages` build still shows only «Vacantes».

- [ ] **Step 4: Commit checkpoint**: `feat(quantum): pestaña Escenarios en DAI Simulador`

### Task 11: Documentation and decision D132

**Files:**
- Create: `Redes/docs/16_quantum_core.md`
- Modify: `Redes/docs/00_plan.md` (version 0.37 in the header line, D132 row), `README.md` (DAI Simulador section: Quantum, migration 010, `numpy`), `docs/quantum/fase0-diagnostico.md` (status of phase 1)

- [ ] **Step 1: Write `16_quantum_core.md`**: definitions, windows, shrinkage, engine identity, levers, uncertainty, backtest results from Task 3 Step 5 and Task 6 on dev data (WAPE/coverage/gate per scope), reconciliation gap with SIES, what it does not consider.
- [ ] **Step 2: Add D132** to `00_plan.md` in the format of D131 (purpose, approach, fixed rules, validation numbers, implementation files), status «Verificado» only if the numbers are filled.
- [ ] **Step 3: Update README** (how to apply 010 and run `evaluation.quantum_tasas` + export).
- [ ] **Step 4: Full test run** — Redes unit, backend, `npm run test:lib`, `npm run typecheck`. Expected: all PASS.
- [ ] **Step 5: Commit checkpoint**: `docs(quantum): método, validación y D132`
