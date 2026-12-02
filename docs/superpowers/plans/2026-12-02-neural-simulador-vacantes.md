# DAI Neural: simulador de vacantes. Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the UCN direction move admission vacancies by program in steps of 5 and see, per year, the expected change in students still studying, graduates and exits, with D129 ranges.

**Architecture:** A new Redes module `evaluation/simulador_vacantes.py` builds the applicant pool from `neural_core.postulacion_via`, scores it with the kept T3 `k = 0` model (`dt_lr_adm`, D130 adjustment applied), weights by an enrollment rate measured on past waitlists, and writes per-program steps (`tramos`) to `artefactos/simulador_vacantes.json` → `neural_mart.simulador_vacantes`. The backend serves it read-only; the frontend adds the steps the user selects.

**Tech Stack:** Python 3 (pandas, numpy) in `Redes/.venv-ml`; FastAPI + pydantic in `backend/.venv`; Next 16 / React 19 / TypeScript / ECharts in `frontend`.

**Spec:** `docs/superpowers/specs/2026-12-02-neural-simulador-vacantes-design.md` (§3, §6 and §6.1 bind).

## Global Constraints

- Warehouse read-only. DEV credentials inline per command only: `DEV_HOST=localhost DEV_PORT=5432 DEV_DB=postgres DEV_USER=postgres DEV_PASSWORD=1234`. Never read or write `.env`. Writing the new `neural_mart.simulador_vacantes` table on dev is expected.
- Never read 202620. The applicant pool is admission `year_admision` 2026 (`202610`).
- Aggregates only. A step (`tramo`) is 5 people; the profile is cumulative and hidden below 10 people. No per-applicant rows, ranks, IDs or scores leave Redes. `sexo` only for fairness. `cohorte_anio` never a feature.
- No model is trained or changed; the 156 prediction files keep identical hashes. Use `modelos_conservados.cargar_o_ajustar(conn, "t3", 0, "dt_lr_adm", artefactos)` and `predecir_causas`.
- D130: apply only adopted cells, via `vista_proyeccion.cargar_ajustes` and `perspectiva_t3.aplicar_ajuste` (today only T3 `k = 0` salida).
- D129 ranges: `error_historico.Escalas.t3(0, cantidad, u0, u)` at program scope (`r_prog = hypot(r, r_g)`); semiancho = `t_cuantil(m) · r_prog · n_efectivo`; sampling variance = `Σ q(1 − q)`. Steps add shift half-widths linearly and sampling in quadrature (as `error_historico.combinar`).
- Code and comments in English; docs and UI copy in neutral professional Spanish, sentence case.
- Strict TDD. No subagents. Never `grep -r` from the Redes root. Python cannot see `/tmp`. Interpreters: `Redes/.venv-ml/Scripts/python.exe`, `backend/.venv/Scripts/python.exe`.
- **No commit, stage or push.** The controller commits with the user's OK.
- Leave untouched the unrelated uncommitted files: `Redes/evaluation/run_t6.py`, `Redes/evaluation/seleccion_t5_d126.py`, their tests, `Redes/evaluation/candidate_protocol.py`, `Redes/tests/unit/test_candidate_protocol.py`, `Redes/docs/temporal_candidate_audit.md`.

## Review Focus

1. An applicant with several rows for the same program (several routes): counts once, with `max(ponderado)` (Task 1 test).
2. An applicant already enrolled in another UCN program in 2026: kept in the simulated program, flagged, excluded from faculty and UCN totals (Tasks 1 and 5 tests).
3. Selecting −30 in a program with 20 regular enrollees: the result stops at the available steps, never below zero (Task 3 and 5 tests).
4. A year beyond the T3 grid (u > 20) or beyond nominal + 2: no value, not zero (Task 3 test).
5. A program with no D129 scale: `sin_rango` propagates; the combined range in the page is «sin rango validado» if any selected step lacks it (Task 5 test).

---

### Task 1: Applicant pool and model rows

**Files:**
- Create: `Redes/evaluation/simulador_vacantes.py`
- Test: `Redes/tests/unit/test_simulador_vacantes.py`

**Interfaces:**
- Produces:
  - `ANIO_POOL = "2026"`, `TRAMO = 5`, `MAX_TRAMOS = 6`, `VIAS_REGULARES = ("LS", "LE")`.
  - `pool_postulantes(via: pd.DataFrame, matriculas: pd.DataFrame, anio: str = ANIO_POOL) -> pd.DataFrame`. One row per (`cod_programa`, `persona_key`) not enrolled in that program in `anio`, regular routes only, ordered by `ponderado` desc. Columns: `cod_programa`, `persona_key`, `ponderado`, `rango` (1 = best), `otra_carrera_ucn: bool` (enrolled in another UCN program in `anio`), `tipo_colegio`.
  - `retirables(matriculas: pd.DataFrame, anio: str = ANIO_POOL) -> pd.DataFrame`: regular-route 2026 enrollees per program ordered by `ponderado` asc (first = first removed), with `episodio_id`.
  - `filas_modelo(pool: pd.DataFrame, via: pd.DataFrame, snap_k0: pd.DataFrame) -> pd.DataFrame`: rows in the shape the `dt_lr_adm` model reads (`t3_data.ADM_NUM`, `ADM_CAT`). Applicant columns come from `features.features_admision` / `normalizar_min_max` (the `mm_*` scores). Program-level columns (`duracion_nominal`, `creditos_malla_total`, `malla_conocida`, `trayectoria_plan_comun`, `especialidad_conocida_al_corte`, `sede`) come from the mode of the 2026 `k = 0` snapshot rows of that program. `via_clase` and `cod_admision` are those of the regular route (`LS`).

- [ ] **Step 1: Failing tests**

```python
def test_pool_counts_applicant_once_with_max_score(): ...     # two rows, ponderado 600 and 650 -> one row, 650
def test_pool_excludes_enrolled_in_same_program(): ...
def test_pool_flags_enrolled_in_other_ucn_program(): ...       # otra_carrera_ucn True, still in pool
def test_pool_only_regular_routes(): ...                      # a PACE-only applicant is not in the pool
def test_retirables_lowest_score_first(): ...
def test_model_rows_match_snapshot_for_enrolled():
    # for 2026 regular enrollees, filas_modelo built from postulacion_via equals snapshot_t3 k=0 on ADM_NUM + ADM_CAT
    ...
```

The last test runs on a small synthetic frame; the real parity check is Step 4.

- [ ] **Step 2: Run, see them fail.** `cd Redes && .venv-ml/Scripts/python.exe -m pytest tests/unit/test_simulador_vacantes.py -q`
- [ ] **Step 3: Implement** the three functions and the constants.
- [ ] **Step 4: Parity on dev.** For all 2026 regular enrollees, build `filas_modelo` from `postulacion_via` and compare with `neural_mart.snapshot_t3` (`k = 0`): share of rows with identical inputs, and the max absolute difference of `predecir_causas` F1/F2/S. Expected: ≥ 99 % identical and max difference < 1e-9 on the identical rows. Report mismatching columns. If parity is below 99 %, stop and report (BLOCKED).

### Task 2: Enrollment rate by depth

**Files:** `Redes/evaluation/simulador_vacantes.py`, its test.

**Interfaces:**
- Produces:
  - `ANIOS_TASA = ("2023", "2024", "2025", "2026")`, `BANDA = 10`, `MIN_CONVOCADOS = 30`.
  - `tasas_matricula(via: pd.DataFrame, programas: pd.DataFrame, anios=ANIOS_TASA) -> pd.DataFrame` with columns `nivel` (`programa`/`facultad`/`ucn`), `clave`, `banda` (0, 1, 2, ...), `convocados`, `matriculados`, `tasa`.
  - `tasa_para(tasas: pd.DataFrame, cod_programa: str, facultad: str, posicion: int) -> Tuple[float, bool]` returning `(tasa, extrapolado)`.

**Definition (fixed).** Per program and year, the *called region* is the set of applicants not enrolled through `LS` whose `ponderado` is ≥ that of the lowest `LE` enrollee. `posicion` is the 1-based rank inside that region by `ponderado` desc. `banda = (posicion − 1) // BANDA`. Tasa = enrolled / applicants in the band, pooled over `anios`. A band with fewer than `MIN_CONVOCADOS` applicants uses the faculty's band, then the UCN's. Beyond the deepest band observed at the chosen level, use that band's rate with `extrapolado = True`. In the 2026 pool, an applicant's `posicion` is `rango` + the number of 2026 `LE` enrollees of the program.

- [ ] **Step 1: Failing tests**: the band rate on a synthetic year; fallback to faculty when the program has 12 called; extrapolation beyond the deepest band; a program with no `LE` enrollee in any year falls back to faculty/UCN.
- [ ] **Step 2: Run, fail.**  **Step 3: Implement.**  **Step 4: Run, pass.**
- [ ] **Step 5: On dev**, report the UCN rate per band and the number of programs that use their own rate, faculty's or UCN's.

### Task 3: Steps per program

**Files:** `Redes/evaluation/simulador_vacantes.py`, its test.

**Interfaces:**
- Consumes: Tasks 1–2; `Escalas` (`error_historico.cargar_historia`); `cargar_ajustes`, `PT.aplicar_ajuste`.
- Produces: `tramos_programa(...) -> List[dict]`, `construir(conn, artefactos: Path) -> dict` and CLI `python -m evaluation.simulador_vacantes --artefactos artefactos` writing `artefactos/simulador_vacantes.json`:

```text
{"version": 1, "pool": "2026", "tramo": 5,
 "programas": [{"cod_programa", "nombre", "facultad", "duracion_nominal_sem", "base_matriculados",
   "nota": null | "sin_postulantes",
   "tramos": [{"delta": -30..30 (step 5, no 0), "n": int, "n_traslado": int, "extrapolado": bool,
     "anios": [{"anio": 2027.., "siguen": C, "egresados": C, "salidas": C}],
     "perfil": null | {"ponderado_medio": float, "tipo_colegio": {code: share}}}]}],
 "supuestos": [str]}
C = {"esperado": float, "var_muestreo": float, "semiancho": float|null, "sin_rango": bool, "rango_extrapolado": bool}
```

**Rules (fixed).**
- Positive step `+5j` adds the applicants of ranks `5(j−1)+1 .. 5j` of the pool. Each applicant's weight is `w = tasa_para(...)`.
- Negative step `−5j` removes `retirables` ranks `5(j−1)+1 .. 5j`, with weight 1 and a negative sign. Their probabilities are their own 2026 `k = 0` predictions (`vista_proyeccion._puntuar` on the T3 `k = 0` population).
- A step with fewer than 5 people is dropped.
- Cohort enters in 202710. For calendar year Y, `u = 2(Y − 2027) + 2`. Years run from 2027 while `u ≤ min(duracion_nominal_sem + 4, 20)`.
- Quantities for each person: `egresados = F1[u−1]`, `salidas = F2[u−1]`, `siguen = S[u−1]`. D130 is applied before this step.
- `esperado = ±Σ w·p`. `var_muestreo = Σ w·p(1 − w·p)`. `semiancho = t_cuantil(m)·r_prog·Σw` from `Escalas.t3(0, cantidad, 0, u)`, where `cantidad` is egreso / salida / siguen. If the scale is `None`, then `semiancho = null` and `sin_rango = true`.
- `n_traslado` counts the step's applicants with `otra_carrera_ucn`.
- `perfil` is cumulative over steps `+5 .. this step` (or `−5 .. this step`), and is null when fewer than 10 people.
- `nota = "sin_postulantes"` when the pool has fewer than 5 applicants.

- [ ] **Step 1: Failing tests**:
  - the sign and the weights of a positive and a negative step;
  - `u` for 2027 and 2030;
  - no year past `min(nominal + 4, 20)`;
  - a 4-person last step is dropped;
  - `sin_rango` when the scale is None;
  - the profile is hidden for 5 people and shown for 10;
  - with an adopted D130 salida shift, `egresados + salidas + siguen = n_efectivo` per year within 1e-9.
- [ ] **Step 2: Run, fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run, pass.**
- [ ] **Step 5: Run on dev**, then report the UCN sum of `+5` over all programs, and program 8616 `+10` and `−10`.

### Task 4: Validation on marginal admits

**Files:** `Redes/evaluation/simulador_vacantes.py`, its test, `Redes/docs/15_simulador_vacantes.md` (new).

**Interfaces:**
- Produces: `validar_marginales(conn, artefactos) -> dict`, saved as `artefactos/simulador_vacantes_validacion.json`, and the flag `aviso_validacion: bool` in the main document.

**Rule (fixed).**
- Groups are cohorts 2018–2020 at `k = 0`, in two sets:
  - enrollees through `LE`;
  - the 10 % of regular enrollees with the lowest `ponderado` in each program.
- For each set, by program with at least 30 people and in total, compare the expected and observed graduates and exits at `u = 8, 12, 16`. Use only real follow-up (`seguimiento`, as `error_historico` does).
- `aviso_validacion = true` if, for the `LE` set, the observed value falls outside the D129 range in more than half of the evaluated program-horizon cells.

- [ ] **Step 1: Failing tests:**
  - the flag on a synthetic case;
  - follow-up censoring.
- [ ] **Steps 2–4:** run the tests and see them fail, implement, then run them and see them pass.
- [ ] **Step 5: On dev**, write the results table into `15_simulador_vacantes.md`. The doc covers the method, the assumptions (spec §4 and §6.1) and the validation.

### Task 5: Mart, backend and page (new module «DAI Simulador»)

**Module decision (user, 02-12-2026):** this is a **new Bóveda module**, not a tab of DAI Neural. Module id `simulador`, name «DAI Simulador», description «Simulación de decisiones institucionales (vacantes de admisión)». Follow the Neural module's wiring, not its tabs:
- `backend/sql/009_simulador_modulo.sql`, same pattern as `005_neural_modulo.sql`. It grants access to nobody and is idempotent. Apply it only to the local dev database if the dev access store needs it; never anywhere else, and never run `boveda_accesos.py dar-acceso`. If the dev-mode login uses the in-memory access repository (`services/accesos/memoria.py`), register the module there for dev instead.
- `backend/app/routers/simulador.py`: `router = APIRouter(prefix="/simulador", dependencies=[Depends(require_module("simulador"))])`. It requires module access only, with **no** confidentiality acceptance (aggregates only). It is included in `backend/app/main.py`. Data is read with the same Neural mart connection (`get_neural_conn`). The schemas live in `backend/app/services/simulador/schemas.py` and the reader in `backend/app/services/simulador/repository.py`. Tests go in `backend/tests/test_simulador_api.py`, including 401 without a session and 403 without module access.
- Frontend: `frontend/src/app/simulador/page.tsx` (same structure as `app/neural/page.tsx`, header `modulo="DAI Simulador"`, `PaginaPages` handling if `NEXT_PUBLIC_MODO === "pages"`), plus a card in the recibidor (`app/page.tsx` / wherever modules are listed) and in `PaginaPages.tsx`. Components and lib go under `NeuralSimulador*` → rename to `Simulador*` (`components/SimuladorVacantes.tsx`, `lib/simulador.ts`, `lib/__pruebas__/simulador.test.ts`). Do **not** modify `NeuralPanel.tsx`.

The file list below is superseded where it conflicts with this block; keep its mart and logic items.

**Files:**
- Create: `Redes/pipelines/marts/simulador_vacantes.py` (`filas(doc)`, `escribir(conn, doc, mart_schema="neural_mart")`, same pattern as `pipelines/marts/vista_proyeccion.py`). Create the table `neural_mart.simulador_vacantes(cod_programa text, facultad text, contenido jsonb)` the same way the projection table is created.
- Modify: `Redes/tools/exportar_resumen_modelos.py` to export the new document.
- Modify: `backend/app/routers/neural.py`, adding `GET /simulador-vacantes` with `response_model=schemas.SimuladorVacantes`.
- Modify: `backend/app/services/neural/schemas.py` (`SimCantidad`, `SimAnio`, `SimPerfil`, `SimTramo`, `SimPrograma`, `SimuladorVacantes`) and `repository.py` (`simulador_vacantes(conn)`).
- Test: `backend/tests/test_neural_api.py`.
- Create: `frontend/src/lib/neuralSimulador.ts`, `frontend/src/lib/__pruebas__/neuralSimulador.test.ts` and `frontend/src/components/NeuralSimuladorVacantes.tsx`.
- Modify: `frontend/src/lib/neural.ts` (types and `simuladorVacantes(signal)`) and `frontend/src/components/NeuralPanel.tsx` (new tab «Simulador de vacantes» in the `VIENE` group).

**Interfaces:**
- `combinarTramos(datos: SimuladorVacantes, seleccion: Record<string, number>) -> ResultadoSimulacion`.
  - For each selected program and delta, it takes every step from ±5 up to the delta (the steps the program actually has).
  - Per year and quantity, `esperado = Σ`, `semiancho = Σ` (null if any is null), `muestreo = √Σ var`, `lo/hi = esperado ∓ √(semiancho² + (1.96·muestreo)²)`. Values are not clipped below the negative of the base.
  - `totales` has three levels: by program; by faculty and UCN, excluding `n_traslado`'s share (scaled by `n_traslado/n` of each step); and the base count.
  - It also returns `extrapolado`, `sin_rango`, `aviso_validacion` and the selected programs' notes.
- Backend: an allow-list schema; the endpoint reads the mart only.

- [ ] **Step 1: Failing tests.**
  - Backend: field pass-through, and unknown fields rejected.
  - Frontend:
    - +10 adds the two first steps;
    - two programs add up;
    - a delta larger than the available steps stops at what exists;
    - a selected step with `semiancho: null` gives «sin rango validado»;
    - `n_traslado` is excluded from the UCN total but not from the program.
- [ ] **Step 2: Run, fail.**
  - `cd backend && DEV_HOST=localhost DEV_PORT=5432 DEV_DB=postgres DEV_USER=postgres DEV_PASSWORD=1234 .venv/Scripts/python.exe -m pytest -q`
  - `cd frontend && npm run test:lib`
- [ ] **Step 3: Implement.** Page layout:
  - one control per program (− / + in steps of 5, from −30 to +30, limited to the available steps);
  - a list of the selected programs;
  - a table per year with siguen / egresados / salidas and their range;
  - one ECharts line chart of «siguen» with the range band;
  - the cumulative profile.

  Copy (exact):
  - title «Simulador de vacantes»;
  - intro «Elija carreras y cambie sus vacantes de la admisión 2027. Las cifras muestran la diferencia respecto de mantener las vacantes de 2026.»;
  - who: «Los estudiantes adicionales son los siguientes postulantes de 2026 que no se matricularon en esa carrera, por puntaje; al reducir vacantes salen los matriculados regulares de menor puntaje.»;
  - limits (always visible next to the result): «No considera la capacidad de la carrera (secciones, docentes, salas) ni el efecto en otras carreras. El modelo se entrenó con estudiantes que se matricularon; para quienes no lo hicieron es una aproximación.»;
  - traslados: «{n} de los adicionales ya estaban matriculados en otra carrera de la UCN: suman en esta carrera, pero no en el total de la universidad.»;
  - extrapolado: «Parte de la simulación supone más llamados de los que la carrera ha hecho antes; esa parte es menos segura.»;
  - aviso_validacion: «En generaciones pasadas, el modelo se equivocó más de lo esperado con los admitidos por lista de espera. Use estas cifras como orientación.»;
  - sin_postulantes: «Sin postulantes suficientes para simular más vacantes.»
- [ ] **Step 4: Run the suites:**
  - Redes `pytest tests/unit -q`;
  - backend `pytest -q` (`test_sincronizacion_almacen` is flaky, so rerun it alone);
  - frontend `npm run typecheck` and `npm run test:lib`.
- [ ] **Step 5: Export to dev and check in the browser** (dev server, dev-mode button only, never log in or out):
  - +10 in one program;
  - −5 in another;
  - the traslados line and the limits are visible.

  Report the DOM text read and take a screenshot.

### Task 6: Documentation

- [ ] Add D131 to `Redes/docs/00_plan.md` (version 0.36 · 02-12-2026). It covers the purpose, the approach, the fixed rules of Tasks 2–3, the validation result and what is not considered.
- [ ] Final verification:
  - all three suites pass;
  - the prediction hashes are unchanged;
  - `vista_proyeccion.json` is byte-identical to before.
- [ ] Stop. No commit. Report.
