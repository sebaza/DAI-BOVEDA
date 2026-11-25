# DAI Neural — Basic-science course performance as model signals, and weight tuning

Date: 2026-11-24. Status: approved by the user in conversation («Yes, retrain»; «mientras lo haces ve si puedes mejorar los pesos, verifica bien todo»). This lifts, for this work only, the standing rule «never retrain; predictions byte-identical».

## Why
Today the models see academic performance only in aggregate (accumulated failures, grades, credits). The user expects performance in Mathematics, Physics and Chemistry courses to anticipate grades, course failure, dropout, elimination and graduation, and later to explain predicted exits by reason (e.g. «asociado a reprobar Termodinámica»).

## Goals, non-goals, anti-goals
- Goal: add subject-family signals and keep them only where they beat the kept model under the existing selection rule (D114).
- Goal: try better weights/hyperparameters for the kept model families, under the same rule.
- Non-goal: per-student reasons or lists (aggregates only, as everywhere in Neural).
- Anti-goals: any leakage past the cut; adopting a model because it wins on test (test and posterior only confirm); a model whose expected counts are badly calibrated (projections sum probabilities); silently changing published figures without a before/after record.

## Families (data verified 2026-11-24)
Course department = most frequent `neural_stg.ban_historia_notas.cod_depto` per course (same rule as `pipelines/snapshots/t2.py`).
- `mat` = DAMA (Depto. de Matemáticas, 479 courses)
- `fis` = DAFI (Departamento de Física, 235 courses)
- `qui` = DAQU (Depto. de Química, 284 courses)
- Excluded on purpose: DAIQ (Ing. Química, engineering) and HAEF (Educación Física).

## Signals
Per family f and cut (D26 point-in-time; summer/winter periods count at the next cut; P58 periods 201920/202010 excluded from failure counts and flagged):
`f_n_eval`, `f_n_rep`, `f_tasa_rep` (NaN when `f_n_eval` = 0), `f_prom` (mean evaluated grade), `f_sin_intentos` (indicator). T2 (unit = student × course × period): the family of the target course (one-hot) and the student's prior performance in that same family (strictly earlier periods), next to the existing department variables.

Tasks: T1 k=1,2; T2; T3 k=2,4 (k=0 has no courses); T4 and T5 k=2,4; T6 (whole undergraduate history up to graduation). New columns go to side tables via a new migration (pattern of migration 031 / `pipelines.snapshots.variables_nuevas`), never by editing old migrations.

## Selection (unchanged rule D114)
Candidate = kept model's family and configuration + the family block. It replaces the kept model only if the paired bootstrap CI of the difference in validation AP (T3: C-index at 12 with IBS not worse) excludes 0 in its favour; tie → simpler model. Test and posterior are reported as confirmation, plus the «sin P58» check.

## Weights and hyperparameters
- CatBoost kept models: small validation grid (depth {4, 6, 8}, learning rate {0.03, 0.05, 0.08}, l2 {3, 5, 10}, early stopping as today). GRU: hidden {32, 48, 64}, dropout {0.1, 0.2, 0.3}. Logistic: existing C grid.
- Class weights: only if the weighted model, after calibration fitted on train data only, has validation ECE not worse than the kept model; otherwise rejected (projections need calibrated probabilities).
- Same D114 gate for any configuration; every configuration tried is recorded (no silent multiple testing): the report lists all of them with their validation and test numbers.

## Adoption and regeneration
Winners update `evaluation/modelos_conservados.py` and the files listed in it; then, in order: `modelos_conservados --verificar-todo`, `vista_proyeccion`, `vista_modelo`, `vista_historica`, `grupos_facultad`, `grupos_todos`, `resumen_tareas`/`resumen_modelos`, exporter. A before/after table of every published model metric and of the main published figures goes to `Redes/docs` (new section in the task benchmark docs). Publication to the warehouse and push stay behind the user's OK.

## Verification
Leakage tests (changing or deleting facts after the cut never changes a signal), P58 test, family mapping test, D114 helper tests, full Redes and backend suites, `--verificar-todo`, histórico conciliation passing, frontend typecheck and Pages build.

## Decisions taken by Claude
1. DAIQ and HAEF are excluded from the families.
2. T3 k=0 gets no family signals (no courses yet).
3. Class weights must pass a calibration gate.
4. Tuning grids are small and fixed in advance, all results reported.
5. Coquimbo teaches the basic sciences in DCCB (mixed) and some first-year mathematics in SSED: those two departments map by the course's most frequent title (accent- and case-insensitive): mat `CALCULO|ALGEBRA|MATEMATICA|ECUACIONES DIFERENCIALES`, fis `FISICA|MECANICA|ELECTROMAGNETISMO`, qui `QUIMICA`, otherwise no family; DAMA / DAFI / DAQU stay whole-department and every other department stays out.
6. Confirmation rule (added after the tuning grids): a validation win is adopted only if neither confirmation split (test, posterior) shows a significant loss (CI excluding 0) on the primary metric. It rejected the tuning wins of T3 k=0 (`dt_lr_adm` C=10) and T3 k=4 (`nn_gru` hidden 64, dropout 0.3).

## T2 selection amendment (decided by the user in chat, 2026-11-24)
For T2 the D114 selection metric is the validation AP WITHOUT the P58 periods (201920, 202010: no failures recorded), because course-history signals read zero failures in those periods by construction. The amendment was taken after seeing the results, so it is recorded as such: `c_nuevas+ramos_basicos+tipo_ramo` had full-validation ΔAP −0.0002 (CI spans 0), validation-without-P58 +0.0081 [0.0062, 0.0099], test +0.0093 [0.0077, 0.0108], posterior +0.0055 [0.0036, 0.0070], ECE better on test and posterior. It applies to every future T2 comparison; the full-validation number is still reported.

## Course-type groups (added 2026-11-24; approved by the user in chat)
Generalises the basic-science families to EVERY course, for the model candidates and for the Cohortes view. Code: `Redes/pipelines/snapshots/features_tipo_ramo.py` (pure rule and signals), `tipo_ramo.py` (builder), migration `038_tipo_ramo.sql` (side tables `snapshot_tipo_ramo_*`, never the 037 tables).

### Rule (per program and course)
The teaching department of a course is the one the grade history reports most often for it (`departamento_por_curso`). Then, per (program, course):
- `excluido`: department ACNV (convalidations), `0000` (not assigned) or none. Not counted anywhere.
- `basicas`: departments DAMA, DAFI, DAQU, DCCB, and the SSED courses whose title is a mathematics / physics / chemistry family (decision 5 above). EXCEPT in a program whose `area_conocimiento` is «CIENCIAS BÁSICAS» (accent- and case-insensitive; 24 programs): there they are `profesional`.
- `general`: units DATE, DCTE, UNFV, UNFG, UNFI, UNFE, UNFB, UNFC, DDOC, EAIN and the other SSED courses. EXCEPT when the unit accounts for at least 15 % of the program's course enrolments: then `profesional` (Theology in Pedagogía en Filosofía y Religión: 96 %; the English School in the Pedagogía en Inglés programs: 34-67 %).
- UNFP (elective professional formation): `profesional`.
- Any other department: `profesional` from 5 % of the program's course enrolments, `otras` below.
The share is the enrolments of the program's students in the department over ALL the enrolments of the program's students (null and excluded departments count in the denominator), over the whole history and per `cod_carrera` of the attempt. It is static course metadata, like the department map itself (a course's department is also computed over the whole history): it is not a per-student fact, so it carries no point-in-time risk. The thresholds (15 % and 5 %) were verified on the data and fixed in advance; they are constants in `features_tipo_ramo`.

### Global result (all attempts since 2015)
Shares are over all attempts; failure is over evaluated attempts outside the P58 periods.
| group | share (rule as stated) | failure | share (without the area exception) |
|---|---|---|---|
| profesional | 66.7 % | 12.8 % | 64.6 % |
| basicas | 13.9 % | 37.0 % | 16.0 % |
| general | 15.4 % | 8.2 % | 15.4 % |
| otras | 3.6 % | 16.0 % | 3.6 % |
| excluido | 0.4 % | - | 0.4 % |
Without the area exception the figures reproduce the earlier exploration (profesional 64.6 % / 12.3 %, basicas 16.0 % / 35.9 %, general 15.4 % / 8.2 %, otras 3.6 % / 16.0 %). Ciencias Básicas programs move ~2.1 points of attempts from `basicas` to `profesional`.

### Signals and candidates
Per cut and group `g` in `prof`, `bas`, `gen`, `otr`: `g_n_eval`, `g_n_rep`, `g_tasa_rep`, `g_prom`, `g_sin_intentos` and `tr_n_p58`, computed exactly like the basic-science families (slots <= k, P58 excluded and flagged, summer / winter at the next cut, NaN plus indicator). T2: one-hot `tipo_{prof,bas,gen,otr}` of the target course's group (all zero when excluded) and the student's record in that group in strictly earlier periods (`tipo_*_prev`). Candidates, each under the same D114 rule: T1 `pre_entry+academico+tipo_ramo` (k = 1, 2); T2 `c_nuevas+tipo_ramo` and `c_nuevas+ramos_basicos+tipo_ramo`; block `tipo_ramo` for T3-T6.

### View
`generaciones[].ramos_por_tipo_primer_anio` carries the four groups `{reprobados, evaluados}` (same first-year window, P58 rule and attempt count as `reprobacion_primer_anio`) and `departamentos` (group, department code, plain-Spanish name, counts; departments under 10 evaluated attempts fold into one «Otros departamentos» line per group). The Cohortes panel «Reprobación del primer año por tipo de ramo» replaces the basic-science panel and keeps the mathematics / physics / chemistry split under Ciencias básicas.

Department names shown to users come from `nom_depto` of the grade history (most frequent name per code). The database text is correct UTF-8 («Depto. De Matemáticas»); the damaged characters seen earlier were only the console's display encoding. `features_tipo_ramo.nombre_departamento` expands the abbreviations and fixes the capitals («Departamento de Matemáticas», «Departamento de Teología Antofagasta») and `reparar_texto` undoes a latin-1 / UTF-8 mix-up should one ever reach the pipeline.
