# DAI Neural Histórico visual — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a 2 × 2 chart portada at the top of the Histórico, a graphic bridge (puente) for every SIES cuadre, and redrawn section charts, without changing any count, rule or model.

**Architecture:** Redes adds two additive fields to the precomputed document: `por_cohorte` on the `retencion_1er_anio` cuadres, and `sede` on the time-to-graduation rows. The backend schema declares them. The frontend builds the portada, an SVG puente component and new chart option builders from the document, reusing `EChartsChart`, `MarcoGrafico` and the pure helpers module.

**Tech Stack:** Python 3 + pandas + pytest (Redes); FastAPI + pydantic (backend); Next 16 + React 19 + TypeScript strict + ECharts 5.5.1 + Tailwind (frontend).

**Spec:** `docs/superpowers/specs/2026-11-23-neural-historico-visual-design.md` (builds on `docs/superpowers/specs/2026-11-23-neural-historico-conciliable-design.md`, stage 1, staged and not committed).

## Global Constraints

- **No commits, no staging, no push, no warehouse writes.** The user has not authorized them. Every task ends with its verification, not a commit. Leave changes in the working tree.
- Predictions stay byte-identical. Never retrain models; `cohorte_anio` is never a model feature.
- Aggregates only. Never output RUT, names, emails, birth dates, individual grades, `persona_key`, `docente_key`, NRC or section.
- Credentials only inline per command: `DEV_HOST=localhost DEV_PORT=5432 DEV_DB=postgres DEV_USER=postgres DEV_PASSWORD=1234`. Never write them to files. Never read or write `.env`.
- Redes Python is `Redes/.venv-ml/Scripts/python.exe` (there is no `python` on PATH).
- Every number shown in the portada must be identical to the same number in its section (anti-goal of the spec).
- Every chart has a «Ver los datos» table (via `MarcoGrafico` `datos`), a tooltip, one axis only, a legend when it has ≥ 2 series, and no number on every point.
- Identity is never color alone: direct labels or legend plus the table.
- Colors for the new and redrawn charts come only from `frontend/src/lib/paletaHistorico.ts` (Task 3). Its values were validated with the dataviz validator on the app surface `#1B1C1F`:
  - `CATEGORICO = ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181"]` (blue, orange, aqua, yellow, magenta): dark ALL PASS. On white (print) the light steps pass with a contrast WARN, which is covered by the tables.
  - `TRAMOS_TIEMPO = ["#86b6ef", "#5598e7", "#2a78d6", "#1c5cab"]` (ordinal blue, a tiempo → después): ALL PASS in dark and on white.
- Copy in neutral Spanish, in `HISTORICO_TEXTOS` (`frontend/src/lib/neuralLenguaSimple.ts`). Numbers always carry their numerator and denominator in the copy or the table.
- No horizontal overflow at 375 px. Controls are at least 44 px tall (`min-h-11`).
- The direct link `?vista=&facultad=&programa=` does not change, and the portada adds no URL parameter.
- Planning rulings:
  - **First-entries note.** Today's document has no first-entries rate on the cuadre. The spec shows that note only «cuando el documento la trae», so this plan adds no field and the puente reserves no space for it.
  - **Campus.** The spec's «sede en el nombre» needs data the document lacks. Task 1 adds it from `neural_core.programa.sede`.
- The frontend has no test runner, and adding one is out of scope (stage-1 ruling). Frontend tasks are verified with `npm run typecheck`, `npm run build:pages` and the browser checks named in each task.

## Review Focus

1. **A filter where SIES has no per-cohort figure** (a faculty under `nivel_oficial = "ucn"`, or a program with a missing cohort). Expected: `por_cohorte` rows carry `oficial: null`, and card 1 draws only the Neural line with the «sin cifra SIES» note. Pinned in Task 1 (`test_por_cohorte_sin_cifra_oficial_lleva_oficial_nulo`) and checked in the Task 7 browser checks.
2. **A program with fewer than 10 entries in a cohort.** Expected: the point is drawn with the «pocos casos» mark, never hidden. Checked in the Task 5 browser checks (Medicina filter).
3. **An old document without `por_cohorte`, `sede` or `por_anio[].pct`.** Expected: each card shows its «sin datos» line at the same size; nothing throws. Pinned in Task 2 (`test_documento_antiguo_sigue_valido`, already present, still passes) and handled in Task 5.
4. **A cuadre whose difference rows include `definicion_distinta`** (they do not close). Expected: the puente still draws SIES → rows → Neural, with no closing check, matching `verificar_conciliacion`. Handled in Task 4 by `pasosPuente`.
5. **Two careers with the same name in the tiempo de egreso chart.** Expected: both show « · Antofagasta» / « · Coquimbo». Pinned in Task 1 (`test_bloque_tiempo_lleva_la_sede`) and in Task 6.

---

### Task 1: Redes — `por_cohorte` on retention cuadres and `sede` on tiempo de egreso rows

**Files:**
- Modify: `Redes/evaluation/vista_historica.py`:
  - `cuadres_trayectoria` (~L558);
  - `_siguieron` (~L597–622);
  - `verificar_conciliacion` (~L644–698);
  - the T3 query (~L796: add `p.sede AS sede`).
- Modify: `Redes/evaluation/vista_egreso.py`: `bloque_tiempo` (~L85–120).
- Test: `Redes/tests/unit/test_vista_historica.py`.

**Interfaces:**
- Produces:
  - `retencion_por_cohorte(d: pd.DataFrame, oficial: Optional[Mapping], filtro: str, con_oficial: bool) -> List[Dict[str, Any]]` in `vista_historica.py`. It returns `[{"cohorte": int, "oficial": {"numerador": int, "denominador": int} | None, "neural": {"numerador": int, "denominador": int}}]`, ordered by cohort. It returns `[]` when `d` has no `matriculado_siguiente` column.
  - The `retencion_1er_anio` cuadre dicts in `trayectoria[f].cuadre` and `siguieron[f].cuadre` gain the key `"por_cohorte"`. No other cuadre gets it.
  - Each `tiempo_egreso[f].filas[]` row gains `"sede": "Antofagasta" | "Coquimbo" | None`.
  - Constant `SEDES = {1: "Antofagasta", 2: "Coquimbo"}` in `vista_egreso.py`. This was verified in dev: sede 1 holds Arquitectura and Geología; sede 2 holds Medicina and Biología Marina.

- [ ] **Step 1: Write the failing tests** in `test_vista_historica.py`. Build a new fixture `_tray_cohortes()`: T3 episodes for cohorts 2015 (12 episodes, 10 with `matriculado_siguiente=True`) and 2016 (8 episodes, 6 True), with the same columns as `_tray()` plus `matriculado_siguiente`. Also build `_ofi("retencion_1er_anio", UCN, {2015: (9, 11), 2016: (7, 9)})`.

```python
def test_por_cohorte_suma_exacto_al_cuadre():
    filas = VH.retencion_por_cohorte(_tray_cohortes(), _ofi("retencion_1er_anio", UCN, {2015: (9, 11), 2016: (7, 9)}), UCN, True)
    assert [f["cohorte"] for f in filas] == [2015, 2016]
    assert filas[0]["neural"] == {"numerador": 10, "denominador": 12}
    assert filas[1]["oficial"] == {"numerador": 7, "denominador": 9}
    assert sum(f["neural"]["denominador"] for f in filas) == 20

def test_por_cohorte_sin_cifra_oficial_lleva_oficial_nulo():
    filas = VH.retencion_por_cohorte(_tray_cohortes(), None, UCN, False)
    assert all(f["oficial"] is None for f in filas) and len(filas) == 2

def test_por_cohorte_sin_columna_es_vacio():
    assert VH.retencion_por_cohorte(_tray_cohortes().drop(columns="matriculado_siguiente"), None, UCN, False) == []

def test_cuadre_de_retencion_trae_por_cohorte_y_titulacion_no():
    ...  # cuadres_trayectoria over _tray_cohortes(): the retention cuadre has por_cohorte with 2 rows; the titulacion cuadre has no "por_cohorte" key

def test_bloque_tiempo_lleva_la_sede():
    ...  # VE.bloque_tiempo over episodes with a sede column (1 and 2): rows carry "Antofagasta" / "Coquimbo"; without the column, "sede" is None
```

  Add a mutator `"por_cohorte"` to the dict in `test_verificar_conciliacion_detecta_cada_regla` (~L722). It adds 1 to `por_cohorte[0].neural.denominador` of the UCN trajectory retention cuadre, and the rule must be reported.

- [ ] **Step 2: Run them and confirm they fail**

  Run: `cd Redes && .venv-ml/Scripts/python.exe -m pytest tests/unit/test_vista_historica.py -q -k "por_cohorte or sede or verificar"`

  Expected: FAIL (`retencion_por_cohorte` is not defined; `sede` is missing).

- [ ] **Step 3: Implement**
  - `retencion_por_cohorte`: `d.groupby("cohorte_anio")`, where `neural = {numerador: int(g["matriculado_siguiente"].sum()), denominador: len(g)}`. `oficial` is `oficial["indicadores"]["retencion_1er_anio"][filtro][str(c)]` reduced to `{numerador, denominador}` when `con_oficial` is true and that cohort exists; otherwise `None`.
  - In `cuadres_trayectoria`, set `por_cohorte` on the retention cuadre with `con_oficial = cuadre["oficial"] is not None`.
  - In `_siguieron`, set `b["cuadre"][0]["por_cohorte"]` from the frame `e`.
  - `verificar_conciliacion` gets a new rule inside the trajectory and siguieron loops, named `por_cohorte`:
    - when the list is non-empty, the Neural rows must sum exactly to the cuadre's `neural.numerador` and `neural.denominador`;
    - when the cuadre has `oficial`, the official rows must be non-null and sum exactly to `oficial.numerador` and `oficial.denominador`.
  - Add `p.sede AS sede` to the T3 query.
  - In `bloque_tiempo`, set `fila["sede"] = SEDES.get(int(g["sede"].iloc[0]))` when the column exists and is not null; otherwise `None`.

- [ ] **Step 4: Run the tests and confirm they pass**

  Run: `cd Redes && .venv-ml/Scripts/python.exe -m pytest tests/unit -q`

  Expected: all pass (the stage-1 baseline was 1,359 passed, plus the new tests).

- [ ] **Step 5: Regenerate the local document and the mart, and check the predictions**
  1. Before regenerating, record the hashes: `sha256sum Redes/artefactos/**/*pred*` (save the output in the task report).
  2. Run: `cd Redes && DEV_HOST=localhost DEV_PORT=5432 DEV_DB=postgres DEV_USER=postgres DEV_PASSWORD=1234 .venv-ml/Scripts/python.exe -m evaluation.vista_historica`. Expected: exit 0 and no «la conciliación falla».
  3. Then run `.venv-ml/Scripts/python.exe tools/exportar_resumen_modelos.py` with the same DEV_* variables. It writes the local `neural_mart` only.
  4. Re-hash and compare: the hashes must be identical.
  5. Record from `artefactos/vista_historica.json` the UCN `por_cohorte` rows of both cuadres, and the `sede` of the two «INGENIERÍA COMERCIAL» rows.

### Task 2: Backend schema — declare `por_cohorte` and `sede`

**Files:**
- Modify: `backend/app/services/neural/schemas.py` (before `HistCuadre` at ~L585; `HistTiempoFila` at ~L888).
- Test: `backend/tests/test_neural_historico_esquema.py`.

**Interfaces:**
- Consumes: the Task 1 document shape.
- Produces:
  - `class HistNumDen(BaseModel): numerador: int; denominador: int`.
  - `class HistCuadreCohorte(BaseModel): cohorte: int; oficial: HistNumDen | None = None; neural: HistNumDen`.
  - `HistCuadre.por_cohorte: list[HistCuadreCohorte] = []`.
  - `HistTiempoFila.sede: str | None = None`.

- [ ] **Step 1: Write the failing tests:**
  - `test_por_cohorte_y_sede_pasan` validates a document whose cuadre carries two `por_cohorte` rows (one with `oficial: None`) and whose tiempo row carries `sede: "Coquimbo"`, and asserts they survive `model_dump()`.
  - Extend `test_campos_nuevos_pasan_y_los_desconocidos_no`: a `rut` key inside a `por_cohorte` row is dropped.
- [ ] **Step 2: Run them and confirm they fail.** Run: `cd backend && python -m pytest tests/test_neural_historico_esquema.py -q`. Use the backend's own interpreter, as in stage 1. Expected: FAIL.
- [ ] **Step 3: Add the models and fields** as in Interfaces.
- [ ] **Step 4: Run the tests and confirm they pass.** Run the same command, then `cd backend && DEV_HOST=localhost DEV_PORT=5432 DEV_DB=postgres DEV_USER=postgres DEV_PASSWORD=1234 python -m pytest -q`. Expected: all pass (the stage-1 baseline was 988 passed, 62 skipped, plus the new tests).

### Task 3: Frontend foundations — types, palette, pure helpers, copy

**Files:**
- Modify: `frontend/src/lib/neural.ts` (types ~L373–457).
- Create: `frontend/src/lib/paletaHistorico.ts`.
- Modify: `frontend/src/lib/neuralHistoricoResumen.ts`.
- Modify: `frontend/src/lib/neuralLenguaSimple.ts` (`HISTORICO_TEXTOS.secciones`).

**Interfaces:**
- Produces, in `neural.ts`:
  - `HistNumDen = { numerador: number; denominador: number }`;
  - `HistCuadreCohorte = { cohorte: number; oficial?: HistNumDen | null; neural: HistNumDen }`;
  - `HistCuadre.por_cohorte?: HistCuadreCohorte[]`;
  - `HistTiempoFila.sede?: string | null`.
- Produces, in `paletaHistorico.ts`:
  - `CATEGORICO` and `TRAMOS_TIEMPO` (exact hexes in Global Constraints);
  - `COLOR_NEURAL = CATEGORICO[0]`, `COLOR_SIES = CATEGORICO[1]`;
  - `COLORES_EMBUDO: Record<keyof HistEmbudo, string>`: egresados → CATEGORICO[0], matriculados → [2], cambio_programa → [3], dejaron_ucn → [4], eliminados → [1], sin_informacion → `PALETA.neutro`;
  - `COLORES_SEMESTRES`: cambio → CATEGORICO[3], deja la UCN → [4], eliminado → [1].
  - The embudo order of slots in the bar (egresados, matriculados, cambio, dejaron, eliminados) puts pairs side by side that the 5-slot run did not test. Re-run the validator on the hexes in bar order and paste the output in the report; if a pair FAILs, swap slots until it passes.
- Produces, in `neuralHistoricoResumen.ts`:
  - `type PasoPuente = { clave: string; etiqueta: string; n: number; tipo: "inicio" | "tramo" | "fin" }`.
  - `pasosPuente(c: HistCuadre): PasoPuente[] | null`: `null` without `oficial`. Otherwise:
    - start with `oficial.denominador`;
    - then one tramo per `diferencia` row with `n !== 0`, in document order, with `n` sign-inverted (`-row.n`, so positive = «Neural cuenta más»);
    - end with `neural.denominador`.
  - `pasosPuenteModelo(p: NonNullable<HistSiguieron["puente"]>): PasoPuente[]`: entradas → −salieron_primer_semestre → −sin_t1_otro (skipped when 0) → base_modelo.
  - `type TramoCohortes = { desde: number; hasta: number; puntos: HistCuadreCohorte[] }`.
  - `retencionPorTramo(t?: HistTrayectoria | null, s?: HistSiguieron | null): TramoCohortes[]`: the `por_cohorte` of the `retencion_1er_anio` cuadre of each block, the older one first, skipping empty ones. The headline is the last tramo.
  - `pctDe(n: HistNumDen): number`.
  - `nombresConSede(filas: readonly HistTiempoFila[]): Map<string, string>`, from cod_programa to the label: `programa` plus « · {sede}» only when another row shares the same `programa`.
- Copy: add `secciones.portada` with:
  - `titulo`;
  - for each card: `pregunta`, `cifra`, `nota`, `enlace` (placeholders in `{}`, filled by `llenar`), plus `sinDatos`;
  - `sinCalculo: "2020–2021 sin cálculo"`, `sinOficial`, `soloUcn`, `reglamento: "reglamento nuevo"`, `registro: "Desde 2024 el sistema registra menos eliminaciones; la DAI lo está revisando."`, `pocosCasos`.

  Add `secciones.cuadre.puente` with `neuralMas: "Neural cuenta {n} más: {etiqueta}"`, `siesMas: "SIES cuenta {n} más: {etiqueta}"`, `inicio: "SIES (oficial)"`, `fin: "Neural"`, `tasas: "SIES {oficial} · Neural {neural}"` and `detalle: "Cómo se calcula"`.

- [ ] **Step 1: Add the types, palette, helpers and copy** as in Interfaces.
- [ ] **Step 2: Verify.** Run: `cd frontend && npm run typecheck`. Expected: exit 0. Paste the validator run for the embudo order in the report.

### Task 4: The puente component

**Files:**
- Create: `frontend/src/components/NeuralPuente.tsx`.
- Modify: `frontend/src/components/NeuralHistoricoSecciones.tsx`:
  - `Cuadres` (~L36) renders `<PuenteCuadre>` per cuadre;
  - `ResumenReciente` (~L153–171) renders `<Puente pasos={pasosPuenteModelo(...)} />` instead of the puente sentence.

**Interfaces:**
- Consumes: `PasoPuente`, `pasosPuente` and `pasosPuenteModelo` from Task 3.
- Produces:
  - `Puente({ pasos, titulo, unidad }: { pasos: PasoPuente[]; titulo: string; unidad: string })`: an own SVG (not ECharts). It renders one row per step: a label at the left, a bar from the running total, a dashed connector to the next row, and the signed value as text in text color.
    - The start and end bars are full (start `COLOR_SIES`, end `COLOR_NEURAL`). Tramos are `PALETA.neutro`.
    - `viewBox`-scaled with `width="100%"`, so it never overflows at 375 px.
    - `role="img"` with an `aria-label` that states start → end.
    - It is wrapped in `MarcoGrafico` with `datos` = columns «Paso», «Estudiantes» and one row per step.
  - `PuenteCuadre({ c, esUcn }: { c: HistCuadre; esUcn: boolean })`:
    - when `pasosPuente(c)` is null, it keeps today's text line (`lineasCuadre`);
    - otherwise it renders `Puente`, then the rates line (`cuadre.puente.tasas`, omitted for `matricula_pregrado`), then a `<details>` («Cómo se calcula») with today's `lineasCuadre` lines and `c.fuente`.

- [ ] **Step 1: Implement** as in Interfaces.
- [ ] **Step 2: Verify.**
  1. `cd frontend && npm run typecheck`: exit 0.
  2. Start the `neural-backend` and frontend previews (`.claude/launch.json`).
  3. Open Histórico → Trayectoria under «Toda la UCN». Expected: the retention puente reads SIES 10.258 → «Neural cuenta 2.185 más: …» → … → Neural 12.653, and the steps sum exactly.
  4. Open Por año calendario: the 2025 matrícula puente ends at Neural's denominator.
  5. Generación reciente: the model puente reads 5.143 → … → 4.934.
  6. Faculty filter FCIC: the rows still close.
  7. At 375 px: no horizontal scroll.

### Task 5: The portada

**Files:**
- Create: `frontend/src/components/NeuralHistoricoPortada.tsx`.
- Modify: `frontend/src/lib/neuralGraficosHistorico.ts` (new builders).
- Modify: `frontend/src/components/NeuralLoQuePaso.tsx` (render the portada between L47 and the `SelectorSeccion` at L52).

**Interfaces:**
- Consumes: Task 3 helpers and palette; `partesEmbudo`, `resumenAnio`; `HistAlcance`, `HistSiguieron`.
- Produces:
  - `opcionRetencionCohortes(tramos: TramoCohortes[], conOficial: boolean): { option: Record<string, unknown>; alto: number }`:
    - The x categories are the cohorts of the older tramo, one gap category labeled `sinCalculo`, then the cohorts of the newer tramo. Both series hold `null` at the gap and use `connectNulls: false`.
    - Neural is solid `COLOR_NEURAL`; SIES is dashed `COLOR_SIES` and only drawn when `conOficial`.
    - Points with `neural.denominador < 10` use `marcaPocos`.
    - Percent axis with one decimal; tooltip with numerator and denominator.
  - `opcionTasaEliminacion(filas: readonly HistEliminadoAnio[], anioReglamento: number | null, completo: boolean): { option; alto }`:
    - A line of `pct` by `anio`, with years without `pct` dropped.
    - A `markLine` at `anioReglamento` labeled `reglamento` that does not cover the line (label at the top end).
    - A label on the last point only; `completo` false = card size.
    - The tooltip shows «eliminados de matriculados».
  - `BarraEmbudo({ t }: { t: HistTrayectoria })` (exported from `NeuralHistoricoPortada.tsx`):
    - an SVG 100 % bar of `partesEmbudo(t)` with `COLORES_EMBUDO` and 2 px surface gaps;
    - direct % labels only on segments ≥ 8 % of the width, plus a legend;
    - `MarcoGrafico` data = today's embudo table rows.
  - `PortadaHistorico({ d, esUcn, onIr }: { d: HistoricoVista; esUcn: boolean; onIr: (s: SeccionHistorico) => void })`: a `grid grid-cols-1 md:grid-cols-2 gap-3` of four cards. Each card has a question, a headline, a chart, and a link button (`min-h-11`) that calls `onIr`. The cards:
    1. `retencionPorTramo(d.trayectoria?.[filtro], d.siguieron?.[filtro])`. The headline is the newer tramo as `pctDe(neural)` and its SIES pair; the older tramo goes in secondary text. Without oficial, show the `sinOficial` or `soloUcn` note (by `nivel_oficial`). Link → `"trayectoria"`.
    2. The headline is «X de cada 100 egresaron» from `partesEmbudo` (egresados pct) with `BarraEmbudo`. Link → `"trayectoria"`.
    3. The headline is `resumenAnio(e).pct`, «{anio} · {eliminados} de {matriculados} matriculados», plus the `registro` line when `anio >= 2024`. Chart: `opcionTasaEliminacion(..., false)`. Link → `"anio"`.
    4. The headline is `alcance.pct_alcanzado`. Two bars, «Con el modelo» and «Al azar» (`fraccion_apoyo`), drawn as a small SVG with `MarcoGrafico` data. Below: «el modelo erró el total por {p} puntos», where p = |pct_siguieron − pct_esperado| × 100 with one decimal. Link → `"reciente"`.

    Any card whose block is missing shows `portada.sinDatos` at the same card size.
  - In `NeuralLoQuePaso`, `onIr = (s) => { setSeccion(s); requestAnimationFrame(() => { const h = document.getElementById(`neural-hist-sec-${s}`); h?.scrollIntoView({ block: "start" }); h?.focus(); }) }`. The section `h2` gets `tabIndex={-1}` in `TarjetaSeccion` so it can take focus.

- [ ] **Step 1: Implement** as in Interfaces.
- [ ] **Step 2: Verify.**
  1. `npm run typecheck`: exit 0.
  2. In the browser under «Toda la UCN»:
     - card 1 headline is 84,7 % beside SIES 85,2 %, the secondary text gives 83,8 % / 81,1 %, and there is a visible gap labeled «2020–2021 sin cálculo»;
     - card 2's egresados share equals the Trayectoria embudo share;
     - card 3's year and numbers equal the Por año summary;
     - card 4's reach equals the Generación reciente alcance.
  3. Every link switches the section and moves focus to its heading.
  4. Filter Medicina: «pocos casos» marks show where they apply, and no card collapses.
  5. Filter a faculty without SIES per cohort: Neural line only, with the note.
  6. At 375 px: one column, no horizontal scroll.

### Task 6: Section charts

**Files:**
- Modify: `frontend/src/components/NeuralHistoricoSecciones.tsx`: `ContenidoTrayectoria` (embudo table ~L112–140).
- Modify: `frontend/src/components/NeuralLoQuePaso.tsx`: `ContenidoSemestres` (~L139, legend `Cuadro` ~L182) and `ContenidoEliminadosAnio` (~L262).
- Modify: `frontend/src/lib/neuralGraficosHistorico.ts`: `opcionSemestres` (~L25) and `opcionTiempo` (~L512).
- Modify: `frontend/src/components/NeuralLoQuePasoTemas.tsx`: `BloqueTiempo` (~L575).

**Interfaces:**
- Consumes: `BarraEmbudo`, `opcionTasaEliminacion`, `COLORES_SEMESTRES`, `TRAMOS_TIEMPO`, `nombresConSede`.
- Produces:
  - **Trayectoria.** `BarraEmbudo` replaces the visible embudo table. The table moves into the bar's «Ver los datos», with today's columns and total row.
  - **Semestres.** `opcionSemestres` uses `COLORES_SEMESTRES` (cambio, deja la UCN, eliminado), and the `Cuadro` legend uses the same constants.
  - **Tiempo de egreso.** `opcionTiempo(filas, ancho, nombres: Map<string, string>)` draws one horizontal stacked bar per career:
    - segments `a_tiempo`, `mas_1`, `mas_2` and `despues` as counts over `egresados`, with `TRAMOS_TIEMPO` in that order;
    - names from `nombres`, ordered by `pct_a_tiempo` descending;
    - bands listed in `fuera_horizonte` are drawn as one segment labeled «fuera del horizonte» in `PALETA.neutro` with the texture pattern (ECharts `decal`), never as 0;
    - a legend with 4–5 entries and a tooltip with counts.

    `BloqueTiempo` passes `nombresConSede(filas)`.
  - **Por año.** The main chart of `ContenidoEliminadosAnio` becomes `opcionTasaEliminacion(b.por_anio, b.anio_reglamento, true)`. Counts stay in the tooltip and in «Ver los datos». `opcionTotales` is no longer rendered there; delete it only if nothing else imports it.

- [ ] **Step 1: Implement** as in Interfaces.
- [ ] **Step 2: Verify.**
  1. `npm run typecheck`: exit 0.
  2. In the browser:
     - the embudo bar's percentages equal the «Ver los datos» table;
     - semestres shows three distinct colors that match the legend;
     - tiempo de egreso shows «INGENIERÍA COMERCIAL · Antofagasta» and «· Coquimbo»;
     - the por año chart shows the rate, the 2025 marker does not hide the line, and the axis title is not clipped.
  3. At 375 px: no overflow.

### Task 7: Whole-feature verification

**Files:** none (verification only).

- [ ] **Step 1: Run the suites.**
  - Redes: `cd Redes && .venv-ml/Scripts/python.exe -m pytest tests/unit -q`
  - Backend with the DEV_* variables: `python -m pytest -q`
  - Frontend: `npm run typecheck && npm run build:pages`

  Expected: all pass, and the build exits 0.
- [ ] **Step 2: Check the Pages output.** Grep `frontend/out/` for personal keys, using the same grep as stage 1 (`rut|persona_key|docente_key|nombre_estud`). Expected: no matches.
- [ ] **Step 3: Run the browser matrix** with the backend restarted (it has no reload). Filters: «Toda la UCN», FCIC, Medicina, one program without generations. Widths: 375 px and desktop. Expected:
  - every portada number equals its section;
  - no console errors;
  - print emulation (`emulateMedia print` or the print preview) shows the portada and the visible section, and the ECharts charts are present.

  Take one desktop screenshot and one at 375 px as proof.
- [ ] **Step 4: Report.** List the numbers checked and any deviation, then stop. No commit.
