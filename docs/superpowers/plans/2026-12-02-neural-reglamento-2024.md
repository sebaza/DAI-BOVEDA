# DAI Neural: reglamento 2024. Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Align DAI Neural with the 2024 UCN regulation: correct causal codes, count T5 by the rules in force (letters a, b, c and the Art. 45 alert), and fit a level shift for T1/T3/T4/T5/T6 that is adopted only if it passes a fixed rule.

**Architecture:** Rules live in `pipelines/snapshots/rules_causal.py` and `rules_variables.py`. The T5 count extends `contar_umbral` / `distancia_umbral` / `bloque_umbral` in `evaluation/vista_proyeccion.py`. A new module `evaluation/ajuste_reglamento.py` fits and judges the shifts and writes `artefactos/ajuste_reglamento_2024.json`; the view layer applies only adopted shifts. Saved predictions are never rewritten.

**Tech Stack:** Python 3 (pandas, numpy, scipy) in `Redes/.venv-ml`; FastAPI + pydantic in `backend/.venv`; Next 16 / React 19 / TypeScript in `frontend`.

**Spec:** `docs/superpowers/specs/2026-12-02-neural-reglamento-2024-design.md` (read §5 and §5.1 first: they are binding).

## Global Constraints

- Warehouse read-only. DEV credentials inline per command only: `DEV_HOST=localhost DEV_PORT=5432 DEV_DB=postgres DEV_USER=postgres DEV_PASSWORD=1234`. Never read or write `.env`. Reloading the dev `neural_mart` with the exporter is expected.
- Never read 202620. `CORTE_ACTUAL = "202610"`.
- Aggregates only; never RUT, names, per-student rows in outputs, logs or reports.
- No model is trained. The 156 prediction files keep identical hashes; record them before and compare after.
- Frozen model features do not change. If any feature turns out to read the causal group `avance`, keep its values identical (map `cuarta` back to the old reading inside that feature only) and say so in the report.
- Estimate with 202520, check with 202610; 202420–202510 is the transition and enters no fit.
- Adoption rule (fixed, §5.1): adopt only if Brier in the check period drops AND the 95 % CI of the paired person bootstrap (1,000 resamples, seed 7) of `brier_despues - brier_antes` lies entirely below 0 AND the check period has at least 20 events in that cell. No separate check period → not adopted. E/O is reported, never decides.
- Code and comments in English; Redes docs and UI copy in neutral professional Spanish, sentence case.
- Strict TDD. No subagents. Never `grep -r` from the Redes root. Python cannot see `/tmp`; use the scratchpad. Interpreters: `Redes/.venv-ml/Scripts/python.exe`, `backend/.venv/Scripts/python.exe`.
- **No commit, stage or push.** Each task ends at "tests green"; the controller commits with the user's OK.
- The working tree has unrelated uncommitted changes (`evaluation/run_t6.py`, `evaluation/seleccion_t5_d126.py`, their tests, `evaluation/candidate_protocol.py`). Do not edit or revert them.

## Review Focus

1. A student with a course failed in the 3rd opportunity and later approved: letter c must not count it (pending means "last decided result is a failure").
2. A cell with zero events in the estimation period: the shift must stay finite (bound ±6) and the cell must be reported as not adopted, not crash.
3. Historical eliminations by year must keep the same totals after `5D` changes group (only the group label moves).
4. The page with no adopted shift (likely for several cells): figures identical to today, plus the disclosure.
5. Art. 45 alert: «primera reprobación en 3.ª oportunidad» means the student's first course ever failed in 3rd opportunity happened in 202610, not any 3rd-opportunity failure in 202610.

---

### Task 1: Causal rules for the 2024 regulation

**Files:**
- Modify: `Redes/pipelines/snapshots/rules_causal.py`
- Modify: `Redes/pipelines/snapshots/rules_variables.py`
- Test: `Redes/tests/unit/test_rules_causal.py`, `Redes/tests/unit/test_rules_variables.py` (create the latter if absent)

**Interfaces:**
- Produces: group `"cuarta"` with label `"4.ª oportunidad"`, first in `GRUPOS_CAUSAL` order and in `GRUPOS_ACADEMICOS`; `RV.TRANSICION_REGLAMENTO = ("202420", "202510")`; `RV.en_transicion(periodo: Optional[str]) -> bool`.

- [ ] **Step 1: Write the failing tests**

```python
def test_art46_c_is_fourth_opportunity():
    assert RC.grupo_causal("5D") == "cuarta"
    assert RC.GRUPOS_CAUSAL["cuarta"] == "4.ª oportunidad"
    assert RC.es_academica("5D")
    assert RC.grupo_causal("5E") == "varias" and RC.grupo_causal("5F") == "varias"
    assert RC.grupo_causal("5I") == "no_inscribe" and not RC.es_academica("5I")
    assert not hasattr(RC, "ART46_C_SIN_CONFIRMAR")

def test_construir_tabla_reads_art46_c_as_fourth():
    assert RC.construir_tabla({"5D": "Afecto Art. 46 C"})["5D"] == "cuarta"

def test_transition_periods():
    assert RV.en_transicion("202420") and RV.en_transicion("202510")
    assert not RV.en_transicion("202410") and not RV.en_transicion("202520") and not RV.en_transicion(None)
```

Also update the existing tests that assert `"5D" -> "avance"` or the «sin confirmar» flag.

- [ ] **Step 2: Run and see them fail**

Run: `cd Redes && .venv-ml/Scripts/python.exe -m pytest tests/unit/test_rules_causal.py tests/unit/test_rules_variables.py -q`
Expected: FAIL on `cuarta` and `en_transicion`.

- [ ] **Step 3: Implement**

In `rules_causal.py`: `LETRAS[46]["C"]` reads «4.ª oportunidad» (group `cuarta`); `TABLA_CAUSAL` `"5D": "cuarta"`, `5E`/`5F` stay `varias` without the «unconfirmed» comments; remove `ART46_C_SIN_CONFIRMAR` and `CODIGOS_ART46_C` and every reference to them (search the repo from `pipelines/`, `evaluation/`, `tests/` separately, not from the Redes root); update the module docstring. In `rules_variables.py`: the two names above; `REGLAMENTO_NUEVO_DESDE` stays `"202520"`.

- [ ] **Step 4: Run the full Redes suite**

Run: `cd Redes && .venv-ml/Scripts/python.exe -m pytest tests/unit -q`
Expected: all pass (baseline after D129: 1,764 passed, plus the new tests).

- [ ] **Step 5: Check that history totals are unchanged**

Rebuild the marts that publish elimination by cause (`pipelines/marts/resumen_tareas.py` and whatever `pipelines/marts/sql.py` feeds) on dev and compare, per year, the total academic eliminations before and after. Expected: identical totals; only 202520 and 202610 rows move from `avance` to `cuarta`. Put the before/after table in the report.

### Task 2: T5 count by the rules in force

**Files:**
- Modify: `Redes/evaluation/vista_proyeccion.py` (`COLUMNAS_CUENTAS`, `contar_umbral`, `distancia_umbral`, `bloque_umbral`, `VERSION_CACHE`, `resumen`, module docstring)
- Test: `Redes/tests/unit/test_vista_proyeccion.py`
- Modify: `backend/app/services/neural/schemas.py` (umbral block model near line 1332), `backend/tests/test_neural_api.py`

**Interfaces:**
- Consumes: Task 1 constants.
- Produces: per-student columns `pend_3ra: int` (courses whose last decided result is a failed 3rd opportunity), `alerta_art45: bool`, `letra_cercana: str in {"a","b","c"}`; `bloque_umbral` adds `"alerta_art45": int` and `"letra_cercana": {"a": int, "b": int, "c": int}` (counts over all students, ties go to the first letter in a, b, c order). `VERSION_CACHE = 4`.

- [ ] **Step 1: Write the failing tests**

```python
def test_letter_c_pending_third_puts_student_at_1():
    c = pd.DataFrame({"episodio_id": [1], "reg_rep2_total": [0], "reg_rep3_cursos": [1], "pend_1ra": [0], "pend_2da": [0], "pend_3ra": [1]})
    u = distancia_umbral(c)
    assert u.loc[0, "distancia"] == 1 and u.loc[0, "letra_cercana"] == "c"

def test_letter_c_pending_second_puts_student_at_2():
    c = pd.DataFrame({"episodio_id": [1], "reg_rep2_total": [0], "reg_rep3_cursos": [0], "pend_1ra": [0], "pend_2da": [1], "pend_3ra": [0]})
    assert distancia_umbral(c).loc[0, "distancia"] == 2

def test_third_failure_later_approved_is_not_pending():
    # attempts: course X opo 1 fail, 2 fail, 3 fail, 4 approved -> pend_3ra == 0, reg_rep3_cursos == 1
    ...

def test_art45_alert_two_second_failures_in_cut():
    # two courses failed in 2nd opportunity in 202610 -> alerta_art45 True; one only -> False
    ...

def test_art45_alert_first_third_failure_only():
    # a 3rd-opportunity failure in 202610 with an earlier one in 202520 -> False; with none earlier -> True
    ...

def test_bloque_umbral_reports_alert_and_letter():
    b = bloque_umbral(u_with_known_counts)
    assert b["alerta_art45"] == 2 and b["letra_cercana"] == {"a": 1, "b": 0, "c": 3}
```

Build the attempt fixtures in the shape `contar_umbral` already reads (`episodio_id`, `codigo_asignatura`, `periodo`, `opo`, grade columns used by `FV.marcar_fallas`); reuse the existing fixtures in `test_vista_proyeccion.py`.

- [ ] **Step 2: Run and see them fail**

Run: `cd Redes && .venv-ml/Scripts/python.exe -m pytest tests/unit/test_vista_proyeccion.py -q`

- [ ] **Step 3: Implement**

`distancia_umbral`: `d4 = where(pend_3ra > 0, 1, where(pend_2da > 0, 2, where(pend_1ra > 0, 3, 4)))`; `distancia = max(0, min(d2, d3, d4))`; `letra_cercana` = argmin over (d2, d3, d4) labelled a, b, c. `contar_umbral` counts `pend_3ra` as `pend.loc[pend["opo"] == 3]` and `alerta_art45` from the 202610 attempts per the Review Focus 5 definition. Bump `VERSION_CACHE`. Update the docstrings (they currently say a course failed in 3rd «is not a candidate any more»: no longer true).

- [ ] **Step 4: Backend allow-list**

Add `alerta_art45: int | None = None` and `letra_cercana: dict[str, int] | None = None` to the umbral model; add a test in `backend/tests/test_neural_api.py` that the fields pass through and that no unknown field does.

Run: `cd backend && DEV_HOST=localhost DEV_PORT=5432 DEV_DB=postgres DEV_USER=postgres DEV_PASSWORD=1234 .venv/Scripts/python.exe -m pytest -q`
Expected: pass (baseline 1,007 passed, 62 skipped; `test_sincronizacion_almacen` is flaky, rerun alone).

- [ ] **Step 5: Rebuild the view on dev and sanity-check**

Rebuild `artefactos/vista_proyeccion.json` and reload `neural_mart`. Report UCN and program 8616 `umbral` before/after (n, en_umbral, a_1, a_2, lejos, alerta_art45, letra_cercana). Expected: `en_umbral + a_1` grows (letter c adds candidates), `n` unchanged, projection blocks byte-identical.

### Task 3: Fit and judge the level shifts

**Files:**
- Create: `Redes/evaluation/ajuste_reglamento.py`
- Test: `Redes/tests/unit/test_ajuste_reglamento.py`
- Output: `Redes/artefactos/ajuste_reglamento_2024.json`

**Interfaces:**
- Consumes: `recalibracion_t3.ajustar(h1, h2, u, causa, "V1")`, `recalibracion_t3.aplicar_riesgos`, `modelos_conservados.cargar_o_ajustar`, `RV.en_transicion`.
- Produces:
  - `desplazamiento_logit(p: np.ndarray, y: np.ndarray, cota: float = 6.0) -> float` — MLE of `a` in `sigmoid(logit(p) + a)`.
  - `aplicar_desplazamiento(p: np.ndarray, a: float) -> np.ndarray`.
  - `juzgar(p_cmp: np.ndarray, y_cmp: np.ndarray, persona_cmp: np.ndarray, a: float, n_boot: int = 1000, seed: int = 7) -> dict` with keys `n`, `eventos`, `brier_antes`, `brier_despues`, `ic_delta` (`[delta, lo, hi]`), `eo_antes`, `eo_despues`, `adoptado: bool`, `motivo: str`.
  - `MIN_EVENTOS_COMPROBACION = 20`.
  - Document shape: `{"version": 1, "estimacion": "202520", "comprobacion": "202610", "celdas": [{"tarea": "t1"|"t3"|"t4"|"t5"|"t6", "k": int, "causa": None|"egreso"|"salida", "modelo": str, "a": float|None, "n_est": int, "eventos_est": int, **juzgar(...)}], "supuesto": str}`. When adopted, `a` is re-estimated on 202520 + 202610 and stored as `a_publicado`.
  - `motivo` values: `"adoptado"`, `"sin_periodo_comprobacion"`, `"pocos_eventos"`, `"no_mejora"`.

- [ ] **Step 1: Write the failing tests**

```python
def test_shift_recovers_known_offset():
    rng = np.random.default_rng(0); p = rng.uniform(.05, .4, 20000)
    y = rng.random(20000) < aplicar_desplazamiento(p, -1.0)
    assert abs(desplazamiento_logit(p, y) + 1.0) < 0.05

def test_shift_bounded_when_no_events():
    assert desplazamiento_logit(np.full(100, .2), np.zeros(100, bool)) == -6.0

def test_juzgar_requires_twenty_events():
    r = juzgar(p, y_with_19_events, persona, a=-1.0)
    assert not r["adoptado"] and r["motivo"] == "pocos_eventos"

def test_juzgar_adopts_only_when_ci_below_zero():
    # strong true offset, many events -> adoptado; a = 0 -> motivo "no_mejora"
    ...

def test_bootstrap_is_paired_by_person():
    # duplicating every row of one person must not narrow the CI as if independent
    ...
```

- [ ] **Step 2: Run and see them fail**

Run: `cd Redes && .venv-ml/Scripts/python.exe -m pytest tests/unit/test_ajuste_reglamento.py -q`

- [ ] **Step 3: Implement the pure functions**

Paired bootstrap: resample persons with replacement, recompute both Brier scores on the same resample, take the 2.5/97.5 percentiles of the difference.

- [ ] **Step 4: Implement the builder and CLI (`python -m evaluation.ajuste_reglamento --artefactos artefactos`)**

For each kept model cell (T1 `k` 1–2; T3 `k` 0/2/4 per cause with V1 on per-semester hazards, Brier on the per-person-semester event; T4 `k` 2/4; T5 `k` 2/4; T6), select rows whose outcome is decided in 202520 (estimation) and in 202610 (check), score them with the kept models (no retraining), fit on estimation, judge on check. A cell with outcomes in only one of the two periods gets `motivo = "sin_periodo_comprobacion"` and `a = None`. Write the document and print a one-line summary per cell. `supuesto` text: «El mismo ajuste se aplica a todos los horizontes; se estimó con uno o dos semestres del reglamento nuevo.»

- [ ] **Step 5: Run on dev and report the table** (cell, n_est, eventos_est, n, eventos, brier antes/después, IC, E/O antes/después, adoptado, motivo). Do not change the rule after seeing it.

### Task 4: Apply adopted shifts in the view

**Files:**
- Modify: `Redes/evaluation/vista_proyeccion.py`, `Redes/evaluation/perspectiva_t3.py`, `Redes/pipelines/marts/vista_proyeccion.py`
- Test: `Redes/tests/unit/test_vista_proyeccion.py`
- Modify: `backend/app/services/neural/schemas.py`, `backend/tests/test_neural_api.py`

**Interfaces:**
- Consumes: Task 3 document.
- Produces: `cargar_ajustes(ruta: Path) -> Dict[Tuple[str, int, Optional[str]], float]` (only adopted cells, value `a_publicado`; empty dict if the file is missing); document field `"ajuste_reglamento": {"celdas_adoptadas": [{"tarea","k","causa"}], "celdas_evaluadas": int, "supuesto": str}`.

- [ ] **Step 1: Failing tests**: with an empty adjustment dict the document is identical to today's (compare to a fixture built before the change); with one adopted T5 cell only that cell's `esperados` changes and its range is recomputed from the shifted probabilities; T3 adopted shifts keep `egreso + salida + siguen = 1` per row.
- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement**: apply `aplicar_desplazamiento` (T1/T4/T5/T6) or `recalibracion_t3.aplicar_riesgos` with V1 params (T3) before aggregating; D129 ranges are computed on the shifted probabilities with the same historical scales.
- [ ] **Step 4: Backend**: allow-list the `ajuste_reglamento` field with a test; run backend suite (command in Task 2).
- [ ] **Step 5: Rebuild on dev**; report UCN before/after for every block and confirm unadopted cells are byte-identical.

### Task 5: Page texts

**Files:**
- Modify: `frontend/src/lib/neuralLenguaSimple.ts` (`AVISO_REGISTRO_ELIMINACION` ~566, umbral texts ~1000), `frontend/src/lib/neuralAnioParcial.ts:28`, `frontend/src/lib/neural.ts:624`, `frontend/src/components/NeuralLoQueViene.tsx`, and the three Histórico components that call `registroEliminacionIncompleto`
- Test: `frontend/src/lib/__pruebas__/neuralAnioParcial.test.ts` and the umbral tests

**Interfaces:**
- Consumes: Task 2 fields, Task 4 field.
- Produces: `cambioReglamentoEliminacion(anio: number): "transicion" | "nuevo" | null` replacing `registroEliminacionIncompleto` (2024 → `"transicion"`, 2025 and 2026 → `"nuevo"`, ≤ 2023 → `null`).

- [ ] **Step 1: Failing tests** for `cambioReglamentoEliminacion` and for the umbral text helpers (letter c and alert lines render only when the fields are present).
- [ ] **Step 2: Run** `cd frontend && npm run test:lib` and see them fail.
- [ ] **Step 3: Implement.** Copy (exact):
  - transición: «Desde junio de 2024 rige un nuevo reglamento de pregrado (Decreto 64/2024). Entre 2024-2 y 2025-1 casi no se registraron eliminaciones académicas mientras se aplicaba el cambio; la cifra no es comparable con años anteriores.»
  - nuevo: «Desde 2025-2 las eliminaciones siguen el reglamento de 2024, que da hasta una cuarta oportunidad y una alerta previa. Son menos que antes por el cambio de reglas, no por falta de registro.»
  - umbral, letra c: «Incluye la letra c del Art. 46: reprobar una asignatura en cuarta oportunidad.»
  - alerta: «{n} están en alerta académica (Art. 45) por lo ocurrido en 2026-1; esta cifra se superpone con las anteriores.»
  - adjustment disclosure (only if `celdas_adoptadas` is non-empty): «Algunas estimaciones se ajustaron al reglamento nuevo con lo observado en 2025-2 y comprobado en 2026-1.» followed by `supuesto`.
- [ ] **Step 4: Run** `npm run typecheck` and `npm run test:lib`. Expected: pass (baseline 113).
- [ ] **Step 5: Browser check** of Lo que viene (umbral block) and Histórico 2024/2025/2026 notices on the dev server; screenshots in the report.

### Task 6: Documentation

**Files:**
- Modify: `Redes/docs/00_plan.md` (D130 row, version 0.35 · 02-12-2026), `Redes/docs/preguntas_abiertas.md` (P75 reframed as regulation change, P128 answered: letter C = 4.ª oportunidad, source Decreto 64/2024 Art. 46), the T1, T3, T4/T5 and T6 benchmark docs (one short section each with that task's rows of the Task 3 table), `reports/Expediente de los modelos DAI Neural.md` (new section with the same facts)

- [ ] **Step 1:** Write D130 with: the regulation facts (spec §2), the rule fixed in advance, the Task 3 table, which cells were adopted and why, the long-horizon assumption, and the Task 1 history check.
- [ ] **Step 2:** Final verification: Redes `pytest tests/unit -q`; backend suite; frontend typecheck + test:lib; prediction hashes equal to the recorded ones.
- [ ] **Step 3:** Stop. No commit; report to the controller.
