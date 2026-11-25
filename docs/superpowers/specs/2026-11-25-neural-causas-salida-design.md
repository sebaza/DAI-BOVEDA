# DAI Neural — Why students leave or are at risk: rule-based cause groups for program heads

Date: 2026-11-25. Status: draft for the user's approval. Variable inventory behind it: `2026-11-25-neural-causas-salida-inventario.md` (same folder).

## Intent and why
Program heads (jefes de carrera) need to decide **where to put tutoring or support and what kind**: tutoring for students who struggle on their own, course-level action (teaching assistants, coordination, a conversation with the teaching department) when a course fails more students than its difficulty explains, and financial or social support (scholarships, social assistance) when the exit does not come from academic trouble. Today Neural says *how many* leave or are at risk and *which signals the model weighs overall*; it does not say, for a program, which of those three situations the exits or at-risk students are in.

## Decisions taken by the user (chat, 2026-11-24/25)
1. Audience: program heads; purpose: decide where and how to support (tutoring, scholarships, course-level action).
2. Unit: **groups only**. No per-student list or identification (the module already says the per-student list awaits institutional approval).
3. Approach C: classify each exit, and each current at-risk student, into ONE cause group with rules that can be explained in one line; models are used only for what they already do (who is at risk; what failure each course was expected to have).
4. The meaning of «eliminación» is academic only across the module (in progress, separate work: decision D124 and the alignment of T5 and Cohortes).

## Goals, non-goals, anti-goals
- Goal: per program (and faculty / UCN), the count and share of (a) past exits and (b) current at-risk students in each cause group, each group with its «cómo usarlo» action, and for the course group the courses that drive it.
- Goal: rules simple enough that a program head can check them against what they know.
- Non-goals: per-student reasons or lists; teacher-level views or rankings (the module does not show teachers; the course is the finest unit, and the program head knows who teaches it); causal claims.
- Anti-goals: calling a group «externo» when the data only shows the absence of academic trouble (it must be labelled as what it is: «sin señal académica»); categories that silently overlap (every person counts once, with a fixed precedence); a group shown with fewer than 10 people without the «pocos casos» mark; any rule that reads information after the cut (D26 point-in-time) for the at-risk view.

## Constraints
- Aggregates only; groups under 10 people marked «pocos casos» (existing rule), no student, teacher, NRC or section identifiers in any output. Teacher history may not be used to name or rank teachers.
- `sexo` only for fairness checks; `cohorte_anio` never a feature (rules here are not model features, but the fairness report must show the cause split by sex at UCN level only).
- P58 periods (2019-2, 2020-1) have no recorded failures: rules that count failures must skip them and flag the affected people as «sin dato de reprobación» rather than «sin señal académica».
- Benefits data exist only from 2017 (`neural_stg.banner_beneficios*`, annual), with the leakage findings of D92/D96/D101 (loads after the year closes; year t information is not reliable at a mid-year cut).
- Follows the existing pipeline: Redes builds a view JSON → exporter to `neural_mart` → FastAPI allow-list schema → Next frontend; UI copy in neutral professional Spanish.

## Approaches considered
- A. Split the kept models' risk by variable group (grouped SHAP / permutation) and aggregate. Rejected: T1/T3/T5 have no course or teacher signal (the course group would be a separate panel), benefits exist only in T1 k=1 since 2024, and GRU attributions are approximate and hard to explain.
- B. A separate explanatory model containing all three groups. Rejected: a second model to maintain whose explanation can disagree with the published figures.
- **C. Rule-based cause groups (chosen).** Transparent, checkable, includes the course group without a new model, works backward (exits) and forward (at-risk students). Cost: one group per person (fixed precedence), so mixed causes are reported only as a secondary count.

## The rules
Window per person: the regular semesters observed up to the reference point (the exit for past exits; the cut for at-risk students), P58 skipped.

Inputs (all exist today):
- **Course excess** (`ramo crítico`): for a program × course × window, observed failures minus failures expected by T2 (sum of T2 probabilities), with its interval — the same computation as Histórico «¿En qué ramos y departamentos se reprueba más de lo esperado?» (`Redes/evaluation/vista_ramos.py`, `bloque_esperado` / `preparar_esperado`). A course is critical in a window when its interval is entirely above zero.
- **Student excess**: the person's failures in the window minus the sum, over their evaluated attempts, of the course's historical failure rate in strictly earlier periods (course-only difficulty, point-in-time).
- **Benefit loss**: the person had gratuidad, crédito or a state scholarship in calendar year t−1 and not in year t while still enrolled at the start of year t (annual rows; see limits).
- **Risk** (at-risk view only): the kept model's predicted probability at the cut: T1 (not continuing), T5 (academic elimination), T3 (not graduating within the official duration + 2 semesters).

Groups, with precedence (first match wins):
1. **Ramo** — at least half of the person's failures in the window were in critical courses of their program, and they have at least 2 failures.
2. **Rendimiento propio** — student excess ≥ 1.0 failure, or at least 2 failures outside critical courses.
3. **Pérdida de beneficio** — benefit loss in the window and no group above.
4. **Sin señal académica** — none of the above (at most 1 failure, or a student excess below 1.0): possible external causes, not confirmed by data.
5. **Sin dato** — the window has no evaluated attempt outside P58.
Every person lands in exactly one group (rule 4 catches everything rules 1-3 miss; rule 5 is checked first). Secondary counts (shown, not exclusive): people who meet more than one of rules 1-3.

### Rule details (Claude's calls, after the builder check)
- **Critical courses** are computed per program × course × calendar year (two regular semesters, P58 skipped), not per person: a fixed table recomputed with every build. A person's failure counts as «in a critical course» when that course was critical for their program in the year of the attempt.
- **Expected failures** come from T2 out-of-sample predictions where they exist (valid, test, posterior periods). Earlier periods use the course-only expectation (the course's failure rate in strictly earlier periods, all programs) — no cross-fitting job. The view says which source each year used.
- **Benefit loss** reads only CLOSED calendar years before the reference point: benefit present in year y−2 and absent in y−1, where y is the year of the reference point; the person must have been enrolled in y−1. People whose y−2 is before 2017, or who entered in y−1 or later (first-year students), cannot meet rule 3 and are counted as such in a note (not «sin dato»: they go through rules 1, 2, 4). This avoids the year-t leakage of D92/D96/D101 in both views.
- **Per-person data stay in memory** inside the Redes build (as the other Neural views do with per-episode rows); only aggregates reach the JSON, the mart and the API. The sensitivity and fairness reports are produced in the same build.
- **Small groups** are marked «pocos casos» (fewer than 10 people) and never hidden, the module's current rule (D122); secondary counts follow the same rule.

## Two views
- **Por qué se fueron** (Histórico / Cohortes, past exits). Population per program × generation: every episode that ends without graduation, with the classes of Cohortes after the academic-only alignment — academic elimination, left the UCN (includes administrative closures, D124), change of program or campus. One population, one row per person; the exit type is shown as a breakdown inside each cause group (a change of program asks for a different action than an elimination). Reference point: the last regular semester with an enrollment state. Generations: all closed generations (2015-2019 and earlier) plus exits already observed in open ones, with the expected-failure source noted per year.
- **Por qué están en riesgo** (Proyecciones, current students at cut 202610). One block per task, mirroring the existing Proyecciones blocks: «no continuar» (T1, its eligible first-year population), «eliminación académica» (T5, its eligible population), «no egresar dentro de la duración oficial más 2 semestres» (T3). At risk = predicted risk in the top 20 % of the task's eligible UCN population. Shares are over each task's at-risk students; a student can appear in more than one block, and the UI says so. Each group carries its action line, and the course group its top critical courses (course name and department, no section).
Sketch (Proyecciones, one program):
```
Por qué están en riesgo · INGENIERÍA CIVIL INDUSTRIAL (Antofagasta) · 1.er año
  Ramos que reprueban más de lo esperado   18  Cálculo I, Física I      → ayudantías, revisar el ramo con el departamento
  Rendimiento propio                        15                          → tutorías, seguimiento
  Pérdida de beneficio                       4  pocos casos            → asistencia social, becas
  Sin señal académica                        7  pocos casos            → contacto temprano
```

## Validation (before publishing)
- Past exits: the share of exits in each group must be stable across adjacent generations of the same program (no group swings > 15 points without a data reason) and the course group must concentrate in programs × windows that have critical courses.
- At-risk: rule 3 cannot be used for k=1 cuts before 2024 and must be marked so.
- Fairness: cause split by sex at UCN level; report, do not publish per program.
- Sensitivity: the 50 % share of rule 1, the 1.0 excess of rule 2 and the top-20 % risk threshold, each moved by ±1 step; report how many people change group.

## Left to the builder
Where each block sits in the existing tabs and its exact copy; whether the window for past exits is the last 2 regular semesters or the whole trajectory (choose and justify with the validation); table and schema names; tests and the decision row in `Redes/docs/00_plan.md`. Depends on the academic-only alignment of T5 and Cohortes being finished first.

## Limits stated in the UI
Associations, not causes; a group says what accompanied the exit or the risk, not why each person left. Benefit data are annual and partly loaded after the year closes. Teacher quality is not measured directly: a critical course can reflect teaching, assessment, or the cohort.
