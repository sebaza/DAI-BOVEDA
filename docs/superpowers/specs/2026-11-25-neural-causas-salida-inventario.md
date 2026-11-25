# Inventory of variables by exit-cause group (read-only, 2026-11-25)

Scope: DAI Neural, `Redes/` (pandas/SQL pipeline + models). Evidence: `models/data.py`, `models/t2_data.py`, `models/t3_data.py`, `models/t45_data.py`, `models/t6_data.py`, `models/vars_nuevas_data.py`, `evaluation/familias_variables.py`, `evaluation/modelos_conservados.py`, `pipelines/snapshots/features*.py`, `docs/00_plan.md`, `evidencia/viabilidad_variables_2026-11-18.md`, plus aggregate counts on `neural_mart.*`, `neural_core.*`, `neural_stg.*` (information_schema + `count(col)`; no row-level data read, DB read-only).

## 0. Reading guide

**Kept models (D114, `modelos_conservados.CLAVES`):** `T1a` = T1 `cb_acad` (k=1) and `lr_acad` (k=2), inputs `D.GRUPOS["pre_entry+academico"]`; `T1b` = T1 `cb_ben_pit` (k=1, cohorts with cut year >= 2024), same inputs + benefit block; `T2` = `cb_c_nuevas`; `T3a` = `dt_lr_adm` (k=0, admission block only); `T3g` = `nn_gru` (k=2, 4; `adm+agg` + semester sequence); `T5a` = `gru_adm` (k=2; `adm` + sequence); `T5g` = `gru_agg` (k=4; `adm+agg` + sequence). T4 and T6 have no kept model of interest here (T6 exploratory).

**Coverage notation** = share non-null in the snapshot rows (all rows, observed + censored), as `k1/k2/k4` for T1, `k0/k2/k4` for T3, `k2/k4` for T4-T5. Table sizes: T1 44,116 / 28,871 / 23,614 rows; T3 30,651 / 25,206 / 18,322; T4-T5 24,992 / 18,152; T2 1,060,111 attempts; T6 7,148 graduates.

**Cuts (point-in-time):** T1 k=1 (July of entry year), k=2 (end of year 1), k=4; T2 per attempt (before the semester, strict past); T3 k=0, 2, 4 (+ extension 8, 10); T4/T5 k=2, 4; T6 at graduation.

**Column `n`** = number of distinct columns in the row. **`kept`** = which kept models actually take the column as input (`-` = none). `side` = side table (not part of the official snapshot).

Column-name facts worth knowing: (a) `pct_*` columns are still in every snapshot but are no longer features since D81 (replaced by `mm_*`). (b) `sexo_equidad` travels in snapshots for fairness tables only (M1). (c) `docente_key` is not stored in any snapshot.

---

## 1. Estudiante · académico (own academic performance and progress)

| id | variables (pattern) | n | tasks / cuts | kept | coverage | ambiguity / note |
|---|---|---|---|---|---|---|
| A1 | `creditos_aprobados` | 1 | T1 k1,2,4; T3 k0,2,4; T4/T5; T6 | T1a, T1b, T3g, T5g | 100 all | none |
| A2 | `intentos_evaluados`, `aprobados`, `reprobados`, `n_notas_promedio` | 4 | T1, T3-T6 snapshots | T1a, T1b only | 100 all | Out of T3/T5 inputs on purpose (P58: periods 201920 and 202010 have no recorded failures, so counts differ by cohort for artefactual reasons). |
| A3 | `tasa_aprobacion`, `promedio_evaluado` | 2 | T1, T3 (k>=2), T4/T5, T6 | T1a, T1b, T3g, T5g | T1 94/98/100; T3 0/97/100; T45 97/100 | NULL at k=0 by construction (no attempts yet). |
| A4 | `intentos_ult_semestre`, `tasa_ult_semestre`, `promedio_ult_semestre` | 3 | T1, T3-T6 snapshots | T1a, T1b only | trio rate/mean: T1 94/84/86; T3 0/84/85; T6 25 | Last semester can be a gap semester (no attempts -> NULL). Out of T3/T5 inputs (P58). |
| A5 | `convalidaciones`, `cursos_verano_invierno` | 2 | all | T1a, T1b, T3g, T5g | 100 | Convalidation is administrative as much as academic. |
| A6 | `n_interrupcion`, `semestres_matriculados`, `cambios_catalogo` | 3 | all | T1a, T1b, T3g, T5g | 100 | `n_interrupcion` (past stop-outs) is student behaviour but may hide external causes (health, work, money). `cambios_catalogo` is administrative. Debatable between Estudiante and Contexto. |
| A7 | `creditos_esperados`, `avance_malla`, `fraccion_malla` | 3 | T1 (side block `malla`), T3-T6 | T3g, T5g (NOT in T1 kept) | T1 98/100/100; T3 0/100/100 (fraccion 100 at k0) | Progress against the plan; also depends on program design (Contexto). |
| A8 | `n_sem_sin_reprobacion` (T3-T6 name) / `n_sem_sin_reprob` (T1 name) | 2 | T1, T3-T6 | - | 100 | In snapshots, never an input of a kept model. |
| A9 | Sequence channels `seq:{matriculado, interrupcion, intentos_evaluados, aprobados, reprobados, convalidaciones, creditos_aprobados, cursos_verano_invierno, tasa, tiene_tasa, promedio, tiene_promedio, creditos_acumulados}` (one vector per semester `1..k`) | 13 | T3, T4/T5 (GRU); T1 GRU not kept | T3g, T5a, T5g | 100 (from `snapshot_*_semestre`) | Echo of A1-A6 in sequence form; the family map (`FAMILIA`) already ties them to the static columns. |
| A10 | T1 new block `rendimiento`: `creditos_aprob_ult_sem`, `delta_promedio_sem`, `delta_promedio_acum` | 3 | T1 k1,2,4 (D117) | - (evaluated, not kept) | 100 / 0,82,85 / 0,82,85 (deltas NULL at k=1) | |
| A11 | T1 new block `oportunidades`: `repro_oport2`, `repro_oport3`, `ramos_repetidos` | 3 | T1 | - (not kept) | 100 | |
| A12 | T1 new block `carga`: `ramos_ins_ult`, `delta_ramos_ins`, `creditos_ins_ult`, `delta_creditos_ins` | 4 | T1 | - (not kept) | 100; deltas 0/100/100 | Load chosen by the student (and sometimes forced by prerequisites). |
| A13 | T1 new block `retiros`: `n_retiro_temporal`, `n_anulacion`, `sem_desde_ultimo_retiro`, `dias_desde_ultimo_retiro` | 4 | T1 (inscription table only 202510+) | - (not kept) | counts 100; recency 2/5/6 | Withdrawals before 2025 were not recorded (P12, P53); a withdrawal may have an external cause. |
| A14 | T2 student block: `prom_acum`, `n_notas_acum`, `creditos_aprob_acum`, `tasa_aprob_acum`, `n_reprob_acum`, `n_intentos_acum`, `sem_matriculados`, `prom_sem_prev`, `tasa_sem_prev` | 9 | T2 (strict past) | T2 | prom_acum 84, tasa_aprob_acum 84, prom/tasa_sem_prev 84, others 100 | `n_interrupcion` is shared with A6. |
| A15 | T2 student-in-department: `prom_depto`, `n_depto`, `dif_prom_depto` | 3 | T2 | T2 | 77 / 100 / 77 | The student's record in a department's courses: student ability, but also department difficulty. Ambiguous Estudiante / Ramo. |
| A16 | T2 student x course history: `oportunidad`, `n_prev_curso`, `mejor_nota_prev_curso`, `aprobo_antes_curso` | 4 | T2 | T2 | 100,100,10,100 | Own history in this very course. Debatable (retaking a course says as much about the course as about the student). |
| A17 | New T3-T6 block `cred`/`tit` (student part): `creditos_restantes`, `velocidad_aprobacion`, `velocidad_relativa`, `cap_inscrito`, `cap_aprobado`, `prac_inscrita`, `prac_aprobada` | 7 | T3-T6 side table `snapshot_variables_nuevas` (migration 031) | - (D119: not adopted) | k0 0; k2/k4: 100 (velocidad 98/100) | |
| A18 | New T3-T6 block `reg` (regulatory distance to elimination): `reg_rep2_total`, `reg_rep2_cb`, `reg_rep2_cp`, `reg_rep3_cursos`, `reg_cursos_riesgo_3ra`, `reg_pendientes_reprobados`, `reg_ciclo_cb_actual`, `reg_sem_en_cb`, `reg_dist_2da_antiguo`, `reg_dist_3ra_antiguo`, `reg_dist_2da_nuevo`, `reg_dist_3ra_nuevo`, `reg_n_sem_avance_lt50`, `reg_consec_avance_lt50`, `reg_dist_avance_antiguo` | 15 | T4/T5 mostly | - (D120: candidates not adopted; GRU kept) | k0 0; k2/k4 ~98-100 | The student's own record read through the regulation (an institutional rule). Mixed Estudiante / Contexto-reglamento. |
| A19 | New block `alc` (reach rule): `alc_sem_pendiente_antiguo`, `alc_rezago`, `alc_pendiente_gt4`, `alc_n_bloqueados` | 4 | T3-T6 | - (not adopted) | 56 / 56 / 100 / 100 | |
| A20 | New block `t4`: `n_propios_eval`, `tasa_propios`, `prom_propios`, `n_generales_eval`, `tasa_generales`, `prom_generales`, `brecha_propios_generales`, `n_episodios_previos`, `n_cc_previos` | 9 | T4 (T3-T6 side table) | - (not adopted) | tasas/prom 97-100 own, 70/81 general; counts 100 | Own vs general formation: student x course type. |
| A21 | Basic-science family record `{mat,fis,qui}_{n_eval,n_rep,tasa_rep,prom,sin_intentos}` + `rb_n_p58` (side tables 037 `snapshot_ramos_basicos[_t1,_t6]`; T2 form `fam_*`) | 16 | T1 k1,2,4; T3-T6 | - (candidate; ablations under `artefactos/ablacion_ramos_basicos_*.json`, no adopting decision row in the plan) | `*_tasa_rep` mat 60-66, fis 35-42, qui 8-32 (T1); T3 k2/k4 mat 66, fis 38/41, qui 27/32 | The student's record in a course family. Ambiguous Estudiante / Ramo (basic sciences are the classic "filter" courses). |
| A22 | Course-type record `{prof,bas,gen,otr}_{n_eval,n_rep,tasa_rep,prom,sin_intentos}` + `tr_n_p58` (side tables 038 `snapshot_tipo_ramo[_t1,_t6]`; T2 form `tipo_*`) | 21 | T1, T3-T6 | - (candidate, same status as A21) | `prof_tasa_rep` 70/83/96 (T1), `bas` 55-61, `gen` 51/78/86, `otr` 21-29 | Same ambiguity as A21. |
| A23 | T6 only: `semestres_a_egreso`, `exceso_duracion`, `razon_duracion`, `titulado_al_corte`, `ranking_prom_egreso`, `nota_titulo`, `nota_practica` | 7 | T6 (at graduation) | - (T6 exploratory) | 100 / 100 / 100 / 100 / 97 / 50 / 57 | Out of scope for T1/T3/T5 attribution. |

Counts per group: see section 12.

---

## 2. Estudiante · perfil de ingreso (admission profile)

| id | variables | n | tasks / cuts | kept | coverage | ambiguity / note |
|---|---|---|---|---|---|---|
| P1 | `mm_{leng,mat,ciencias,historia,nem,ranking,notas_em,ponderado}` (min-max by test, year and field; P47) | 8 | T1-T6, all cuts | all (T1a, T1b, T2, T3a, T3g, T5a, T5g) | T1 k1/k2: leng 87/88, mat 87/88, ciencias 67/69, historia 45/48, nem 86/87, ranking 68/88, notas_em 87/89, ponderado 51/74. T3 k0: 91,91,71,49,90,91,92,77. T2: 87/87/68/45/87/80/88/57 | Coverage depends on the admission route and year (historia and ciencias are optional tests; `ponderado` only from some years: 64,366 of 111,733 admission rows). Model imputes the train median + a missing indicator. |
| P2 | `prueba_admision` (categorical: which test regime) | 1 | all | all | T1 89/91/88; T3 93/93/92; T2 90; T6 87 | |
| P3 | `via_clase`, `cod_admision` (admission route and type; categorical) | 2 | all | all | 100 | Route is also administrative (Contexto); keep in perfil because it describes how the student entered. |
| P4 | `preferencia`, `con_postulacion` (application preference rank; whether an application record exists) | 2 | all | all | `preferencia` T1 86/88/86, T3 91/91/90, T2 88; `con_postulacion` 100 | `con_postulacion` = 0 flags students without application data (transfers, special routes), partly a missing-data flag. |
| P5 | `pct_{leng,mat,ciencias,historia,nem,ranking,notas_em,ponderado}` (rank percentiles) | 8 | snapshots T1-T6 | NO (D81: mixed scales; kept for audit only) | T1 87/89/86 for most; `pct_ponderado` 51/74/65 | Unused by design. |
| P6 | `merito_ingreso`, `merito_e1` (merit benefit by admission position; 0/70/75/85; separate category) | 2 | T1 k1,2,4; T3 | T1b only (k=1, >=2024) | T1 56/82/80; T3 42/86 | Derived from the admission position, so it is admission profile that arrives through the benefits file. Also listed in section 5. |
| P7 | `banda_decil` (`<=6` if gratuidad; `7` or `8-9` by "Rebaja Arancel Decil"; `desconocida`) | 1 | T1, T3 | T1b only | T1 56/82/80; T3 42/86 (`banda_decil_eq` 82/91) | The only socioeconomic proxy in the system; it is a by-product of benefits (so partly Externo-financiero). Debatable. |

---

## 3. Estudiante · territorio / procedencia (school-based, not residence)

| id | variables | n | tasks / cuts | kept | coverage | ambiguity / note |
|---|---|---|---|---|---|---|
| G1 | `tipo_colegio` (HC/TP stream, 8 values) | 1 | all | all | T1 87/89/86; T3 92/92/91; T2 88; T6 86 | School type is a socioeconomic proxy as much as a territorial one. |
| G2 | `depend_colegio` (school administration type) | 1 | all | all | same as G1 | Socioeconomic proxy. |
| G3 | `region_colegio` (region of the school; 17 values, two regions hold ~74 % of admission rows) | 1 | all | all | same as G1 (source 93.4 % non-empty, 6.6 % empty string) | Region of the SCHOOL, not of the home; approved by M2 (D14) as "contexto descriptivo" yet used as a model input in every kept model. See concerns. |

Not used (section 6): `comuna_colegio`, `cod_comuna`.

---

## 4. Ramo / docente (course or teacher)

| id | variables | n | tasks / cuts | kept | coverage | ambiguity / note |
|---|---|---|---|---|---|---|
| R1 | Course static: `creditos`, `sem_malla`, `en_malla`, `desfase` | 4 | T2 only | T2 | 100, 99, 100, 99 | `desfase` = student's semester minus the course's plan semester: student x course. |
| R2 | Course difficulty history (expanding, strict past): `tasa_hist_curso`, `n_hist_curso`, `prom_hist_curso`, `tasa_hist_curso_suav`, `tasa_hist_curso_prog`, `n_hist_curso_prog` | 6 | T2 only | T2 | tasa/prom 87; suav, prog and n 100 | The strongest T2 signal (AP 0.433 -> 0.535 with course statistics, D37). It is a mix of intrinsic difficulty and the type of students who take it. |
| R3 | Load difficulty: `tasa_hist_media_carga` (mean historical failure rate of the courses in the student's load), `n_cursos_carga`, `creditos_carga`, `n_repetidos_carga` | 4 | T2 | T2 | 100 | Load is chosen by the student (Estudiante) and its difficulty is the courses'. Ambiguous. |
| R4 | Course categoricals: `formacion`, `depto` | 2 | T2 | T2 | `formacion` only 23 %, `depto` 100 | `formacion` is mostly missing: the teaching-type signal is weak. |
| R5 | Prerequisite graph: `malla_conocida`, `info_prereq`, `n_prereq`, `n_prereq_aprob`, `n_prereq_conva`, `n_prereq_pend_reprob`, `n_prereq_en_carga`, `min_nota_prereq`, `mean_nota_prereq` | 9 | T2 | T2 | 99-100; min/mean prereq grade 52 | Student x course; only 30.5 % of plan courses have any prerequisite edge (viabilidad doc). |
| R6 | Teacher / section history: `tiene_docente`, `doc_tasa_suav`, `doc_n`, `doc_curso_tasa_suav`, `doc_curso_n` | 5 | T2 (ablation set `d`, 2016+) | NO (set `d` is an ablation; gain +0.002 AP in test with corrected variables, D37/D88; raw +0.028 AP cited in P111) | `doc_*` 81 overall; by year: 2015 0, 2016 93, 2017 72, 2018 83, 2019 95, 2020 97, 2021 98, 2022 84, 2023 75, 2024 96, 2025 98 | `docente_key` is not stored; assignment date of the teacher is unknown (P111), so point-in-time use is unproven. Multi-teacher sections have no attribution rule (RA24, 9,341 sections). Backend router states no teacher-level data is exposed. |
| R7 | Course-family / type of the attempted course (T2 forms of A21/A22): `fam_{mat,fis,qui}`, `fam_*_prev`, `fam_n_p58_prev`, `tipo_{prof,bas,gen,otr}`, `tipo_*_prev`, `tipo_n_p58_prev` | 22 | T2 side tables `snapshot_ramos_basicos_t2`, `snapshot_tipo_ramo_t2` | NO (candidate sets `c_nuevas+ramos_basicos[+tipo_ramo]`) | `fam_*` flags 100, `fam_*_prev` 10-15; `tipo_*` 100, `tipo_tasa_rep_prev`/`tipo_prom_prev` 81 | |

Note: T1, T3, T4, T5 and T6 kept models have NO course- or teacher-level input at all; the Ramo/docente group exists only in T2.

---

## 5. Externo-financiero (financial benefits; outside the student's control, with caveats)

All come from `banner.banner_beneficios` (annual rows by person, program, code; 180,493 rows in `neural_stg`, years 2017-2026, 67 codes) and, for the load history, `banner_beneficios_cargas` (182,695 rows; first load 8-1-2024).

| id | variables | n | tasks / cuts | kept | coverage | ambiguity / note |
|---|---|---|---|---|---|---|
| F1 | `tiene_gratuidad`, `tiene_credito` (FSCU or CAE), `tiene_beca_estatal` (`BG_*`), `tiene_beca_ucn` (`BI_*`) | 4 | T1 k1,2,4; T3 k2,4 (side table 027, rules `previo` / `con_t`) | T1b only (k=1, cut year >= 2024) | T1 56/82/80; T3 42/86 | Presence of a benefit is also a socioeconomic marker (Estudiante). |
| F2 | `expiro_gratuidad` (0/1/2 = N+1/N+2), `etapa_capstone`, `expiro_alguna`, `capstone_alguna` | 4 | T1, T3 | T1b (first two) | T1 56/82/80; T3 42/86 | Gratuidad expires after the nominal duration + 1: it is a consequence of academic delay (student), not purely external. |
| F3 | `n_beneficios`, `monto_sem1` (corrected amount, D111), `anios_con_gratuidad`, `anio_ben`, `regla` | 5 | T1, T3 | T1b (first two) | T1 56/82/80; T3 42/86 (`anios_con_gratuidad` 42/81) | Amount is a mixture of tuition and benefit level. |
| F4 | Loss of benefits: `perdio_gratuidad`, `perdio_credito`, `perdio_cualquier_beneficio`, `obtuvo_gratuidad` | 4 | T1 k=4 only; T3 k=4 only | NO (D99, D104, D109: not adopted) | T1 0/0/73; T3 0/42 (k2/k4) | The direct "lost a benefit" signal. NULL at k=1 and k=2 because the cut falls in the entry year and there is no previous year. A loss can follow bad academic results, exceeding the duration, or a policy change (P93, P105): not purely external. |
| F5 | Missing flags `ben_sin_dato`, `perdida_sin_dato` | 2 | T1, T3 | T1b (`ben_sin_dato`) | 100 | Flags that a row is absent from the benefit file; they are informative because exits have fewer rows (D92). |

Excluded for leakage (section 7): `benef_sem2` / `monto_sem2`, `total` / `monto_total`.

Related but not extracted: arrears (`banner.reportes_deudas`, 2017-2024 only), see section 9.

---

## 6. Contexto (program, campus, period, cohort; neither student nor course nor external)

| id | variables | n | tasks / cuts | kept | coverage | ambiguity / note |
|---|---|---|---|---|---|---|
| C1 | `cod_programa` (categorical, ~48+ values) | 1 | T1, T2, T3, T4/T5 (T6 uses `facultad`) | T1a, T1b, T2, T3a, T3g, T5a, T5g | 100 | Program is context, but a program effect also carries course design, culture and labour market. |
| C2 | `sede` (campus) | 1 | all | all | 100 | |
| C3 | `cohorte_anio` (numeric admission year) | 1 | T1, T2 | T1a, T1b, T2 (a feature there) | 100 | Banned in T3-T6 (extrapolation across cohort splits; D59), yet an input in T1 and T2. See concerns. |
| C4 | `k` (cut index) | 1 | T2 | T2 | 100 | Banned in T3-T6 inputs (it defines the cut). |
| C5 | Plan facts: `duracion_nominal`, `creditos_malla_total`, `malla_conocida`, `trayectoria_plan_comun`, `especialidad_conocida_al_corte` | 5 | T3-T6 (not T1) | T3a, T3g, T5a, T5g | 100 | `creditos_malla_total` was inflated by elective pools (P126); corrected version in C6. |
| C6 | Plan facts corrected / flags (`snapshot_variables_nuevas`): `creditos_malla_total_corr`, `malla_creditos_confiable`, `malla_tiene_capstone`, `malla_tiene_practica` | 4 | T3-T6 side | NO (D119) | 100 | |
| C7 | T6 only: `facultad` (categorical), `area_conocimiento` | 2 | T6 | T6 exploratory only | 100 | |
| C8 | Period / pandemic markers: no explicit pandemic dummy exists. Proxies: `rb_n_p58`, `tr_n_p58`, `fam_n_p58_prev`, `tipo_n_p58_prev` (counts attempts from periods 201920 / 202010, which have no failures recorded); `neural_meta.calendario_periodo.periodo_atipico` exists in the core | 4 + 1 | side tables | NO | 100 | An atypical-period flag could be the Contexto group for "pandemic periods"; it does not exist as a feature. T2 `periodo` is not an input either. |

---

## 7. Excluido por regla (never a feature, or not stored)

| id | columns | rule / source | where it still lives |
|---|---|---|---|
| X1 | `sexo`, `sexo_equidad` | M1 (D13, D21): fairness tables only. Guards: `data.FORBIDDEN`, `t2_data.PRIOR_OUTCOME`, `t3_data.PROHIBIDAS`, `t6_data.PROHIBIDAS`, `PROHIBIDAS_NUEVAS` | all snapshots (`sexo_equidad` 100 %); `neural_core.persona.sexo` 53,882 of 69,971 non-null (77 %) |
| X2 | `cohorte_anio` in T3-T6; `anio_egreso` (T6) | D59 / `t3_data`: a numeric year can only be extrapolated across cohort splits | snapshots (needed for splits and subgroup tables); still an input in T1 and T2 |
| X3 | `periodo_admision`, `k` (T3+), `persona_key`, `episodio_id`, `split`, `estado_muestra`, `periodo_corte`, `periodo_horizonte`, `episodio_especialidad_id` | keys, cut/audit fields, decided with the future (Plan Comun link) | snapshots |
| X4 | Labels: `continua`, `continua_mismo_programa`, `no_continua_tipo`, `seguimiento_max`, `tiempo`, `causa`, `salida_tipo`, `salida_a_otro_programa`, `tiempo_titulacion`, `resultado`, `otra_salida_tipo`, `hubo_transicion_en_horizonte`, `hubo_eliminacion_en_horizonte`, `eliminacion_con_reintegro`, `eliminacion_efectiva`, `horizonte_e_dudoso`, `y`, `y4`, `y5`, `y5e`, `yc`, `u`, `t_evento`, `evento`, T6 `evento*`, `tiempo*`, `previo_estados`... | `FORBIDDEN` / `PROHIBIDAS` | snapshots |
| X5 | `benef_sem2` / `monto_sem2`, `total` / `monto_total` | D92: the second-semester amount and the total are zeroed after the year closes for part of the leavers (reveals the exit) | `neural_stg.banner_beneficios` (180,493 rows, all non-null) |
| X6 | `banda_nota`, `nota`, `intento_id` (T2 outcome-related) | `t2_data.PRIOR_OUTCOME` | `snapshot_t2.banda_nota` (100 %) |
| X7 | `docente_key` | pseudonymised key never copied into snapshots; module exposes no teacher-level view | `neural_core.seccion_docente` (80,921 rows, 4,456 distinct keys), `neural_stg.ban_oferta_academica` |

---

## 8. Extra columns that exist in staging / core but no model uses

| column / table | where | coverage (aggregate) | why unused (documented?) |
|---|---|---|---|
| `comuna_colegio`, `cod_comuna` | `neural_core.postulacion_via`, `neural_stg.banner_admision` | 111,733 admission rows; 6.6 % empty string (7,352); 293 distinct communes (313 codes) | D14 / M2 (11-11-2026): extracted as descriptive context of the application file. Never wired into a snapshot. It is the commune of the SCHOOL, not the home (05_modelo_datos rule 5 forbids the residence commune). |
| `id_sede`, `pref_demre`, `cod_demre` | `neural_core.postulacion_via` | 100 % | `sede` and `preferencia` already cover them; not documented as a decision. |
| `promedio_lm`, `puntaje_*` raw, `ponderado_normalizado`, `notas_em` raw | `postulacion_via` | `promedio_lm` 98 %; `ponderado` 58 % | Replaced by `mm_*` (P47, D81). |
| `matricula_elegida`, `alguna_via_matriculo`, `n_vias`, `fecha_matricula` | `neural_core.postulacion[_via]` | n/a | Admission file bookkeeping; not documented. |
| Benefit columns beyond sections 5 and 7: `financiamiento`, `cobertura`, `codigo` (67 codes, 58 names), per-load history (`first_ts`, `last_ts`, `n_loads`, `presente_ultima_carga`, `sem1_primera`, `sem2_primera`, `sem1_ultima`, `sem2_ultima`) | `neural_stg.banner_beneficios[_cargas]` | 100 % | Collapsed to the section-5 variables (D91, D96, D111). `sem2_*` excluded for leakage (D92). The load history only starts in 2024 (P93). |
| `banda_decil_eq`, `expiro_alguna`, `capstone_alguna`, `anios_con_gratuidad` | `snapshot_t3_beneficios` | 42-91 % | T3 benefits not adopted (D109). |
| Exit causal: `cod_causal` / `causal` (article of the regulation; 32 codes) | `neural_core.evento_estado`, `neural_stg.ban_estados_academicos` | 33,001 of 735,932 state rows (only for `E` = eliminated); 97.9-100 % of `E` since 2016 | Ex post by nature (arrives with the exit), so it is a label, not a feature; but it is the only per-exit "why" in the system. Top codes: `0Z` 6,116, `0D` 4,136, `0A` 3,795, `0B` 3,789, `2D` 3,673, `84` 3,196. Family `5x` replaces `0x`/`2x` from 202520 (new regulation). |
| Exit state class: `dic_estado.clase_estado` (10 codes of class `salida`; `interrupcion` 6; etc.) and `cod_estado` of the last state | `neural_meta.dic_estado`, `evento_estado` | 100 % | Used to build labels (`no_continua_tipo`: at k=1 among 4,460 observed non-continuations, 3,146 `salida`, 1,121 `ausencia`, 193 `interrupcion`; 0 left unclassified), not features. Renuncia (`B`, 6,728 persons) has no reason field. |
| Sections: `tipo_clase` (CAT 44,618, TAL 8,204, LAB 6,820, AYU 1,737, TER, CLI, PER, TUT, SUP, EXA), `cupo`, `utilizado`, `paralelo`, `departamento`, `sede` | `neural_core.seccion` (65,074 sections, 201610-202650) | 100 % | Only the teacher history of ablation `d` reads sections; class type, quota and use are not features. Not documented as excluded; viabilidad doc rates "oferta histórica" as viable but medium effort. |
| `seccion_docente.tipo_profesor` | `neural_core.seccion_docente` | 80,921 rows, 100 % | `tipo_profesor` semantics open (P14, answered without attribution rule). |
| Course attributes: `area`, `depto_desc`, `formato_codigo`, `creditos_reconocidos`, `n_equivalencias`, `oportunidad_conflicto` | `asignatura_malla`, `intento_asignatura`, `inscripcion_asignatura` | n/a | Core bookkeeping; `depto` is used in T2, `area` is not. |
| Per-attempt text: `comentario` (181,902 of 2,670,731 non-null), `cod_depto`/`nom_depto` (99.9 %) | `neural_stg.ban_historia_notas` | see left | `comentario` (CONVA, CCAT, CCAR) feeds convalidation rules (RA13); meaning of CCAT/CCAR open (P36). |
| Pre-computed marts | `neural_mart.indicador_periodo`, `ficha_episodio`, `cohorte_*`, `programa_semestre`, `postulante_contexto`, `avance_malla` | n/a | Descriptive "Lo que pasó" views, not model inputs. `indicador_periodo` holds per-semester credits and mean (already in `snapshot_*_semestre`). |
| Warehouse tables the repo references but are NOT in the local DB: `banner.ban_encuesta`, `banner.ban_parciales_notas`, `banner.reportes_deudas`, `banner.ban_inscripciones`, `vridt.*`, `pde.intercambio_saliente`, `ses.casos` | warehouse (checked: `to_regclass` is NULL in the local `banner` schema for encuesta, parciales, inscripciones, oferta, beneficios, admisión) | see section 9 | Not extracted yet; see section 9. |

---

## 9. Data NOT in the system that would fill each group

Source of the statements: repo docs (`05_modelo_datos.md`, `01_diccionario_datos.md`, `preguntas_abiertas.md`, `14_revision_tareas`, `evidencia/viabilidad_variables_2026-11-18.md`). "Owner" is the likely data owner, inferred, not stated in the repo. Privacy: H = high (special-category or directly re-identifying), M = medium, L = low.

| group it would fill | data | exists in the warehouse? | likely owner | privacy | notes |
|---|---|---|---|---|---|
| Estudiante · territorio | Home residence / commune of residence and distance to campus | No evidence in any repo doc. Explicitly NOT extracted by design (`05_modelo_datos.md` rule 5 lists "ciudad, comuna de residencia"). Only the school's region/commune is extracted (M2). | Admissions / registry (DEMRE application form, student file) | H (location of a person; re-identification through small communes) | Two regions hold ~74 % of admissions, so a commune-level variable needs coarse binning (region of origin vs campus region, or "far from campus" flag) to stay safe. |
| Estudiante · perfil / Externo | FUAS or socioeconomic form (income, quintile, family size, first-generation) | No. Only proxies: `banda_decil` from benefit codes (D91) and school dependency. | Student benefits office / Finance; MINEDUC (FUAS) | H | Gap: "decil" is known only for beneficiaries. |
| Externo | Work status / hours worked, family obligations | No evidence in repo. The entry survey (ENCE) might hold it. | Student affairs, DAI (ENCE Excel pending, P31) | H | |
| Externo | Arrears / tuition debt (`banner.reportes_deudas`: year, person, program, `total_deuda_aranceles`, `saldo_por_pagar`) | Yes in the warehouse, 2017-2024 (96-99 % of enrolled undergraduates), no 2025-2026, no generation date. Not extracted. | Finance | M | High point-in-time risk: annual snapshot that can include those who later leave (viabilidad, P110). |
| Externo | Benefit assignment dates and monthly load history before 2024 | Partial: `banner_beneficios_full` loads start 8-1-2024; amounts corrected after first load (P90, P97, P98). | Student benefits office | M | Makes the `con_t` rule verifiable; today only T1 k=1 >= 2024 is usable. |
| Externo | Reason for withdrawal / renuncia (B), suspension or postponement requests with dates | No: the status exists, the reason and the request date do not (viabilidad P109; only `cod_causal` for `E`). | Registry / DAI | M | This is the most direct "why" field for non-academic exits. |
| Externo | Exit survey / egresado follow-up | Not found; P116 open. | DAI / Alumni | M | Likeliest route to learn who left for non-academic reasons. |
| Ramo / docente | Teacher survey / course evaluation results | Possibly: `banner.ban_encuesta` has 18 survey types (`ENC_GPR` 3,023,184 rows 202210-202610; `ENC_TRA5` 374,389 rows 201520-201910; `ENC_MNPG` 252,988 rows 202110-202220) keyed by period, section (NRC), teacher RUT, question, answer count. Semantics unverified (P31 open), ENCE Excel not yet delivered, not extracted. | DAI / Quality unit | H for teacher-level (labour evaluation of an identifiable person); M if aggregated to department x year | Could supply "evaluated negatively" only if the survey is a teacher evaluation, which is not confirmed. The module forbids teacher-level views; aggregate to department or program, never expose `docente_key`. |
| Ramo / docente | Date of teacher assignment per section (P111); multi-teacher attribution rule | Not known (offer is loaded without publication date). | Academic offer / Deans | L-M | Without it, teacher history cannot be proven point-in-time. |
| Ramo / docente | Partial grades during the semester | `banner.ban_parciales_notas` exists (components, sub-components; includes personal names, excluded by rule); only 202510 and 202610 (D-plan: "solo hay 202510 y 202610"). Not extracted. | Registry | M | Rated priority 1 for T1 in `14_revision_tareas` (mid-semester alert). |
| Ramo / docente | Attendance, LMS (aula virtual) activity, tutoring use | No evidence in the repo. | Faculties / digital learning unit | M-H (behavioural trace) | |
| Estudiante · salud | Health, psychosocial or counselling records, disability | No evidence in the repo. | Student wellbeing services | H (special category) | Should stay outside the model; an aggregate service-use flag at most, with legal review. |
| Ramo / docente | Course load published for the next period; inscription and withdrawals before 2025 | Partial: `ban_inscripciones` only 202510-202610 (withdrawals 6,078 in 202510). | Registry | L | |
| Contexto | Atypical-period (pandemic) flag | Present in `neural_meta.calendario_periodo.periodo_atipico`, not used as a feature. | DAI | L | Cheap to add. |

---

## 10. Feasibility notes for an aggregated attribution

**Method per kept model**

| model | method | groups attributable today | what is missing |
|---|---|---|---|
| T1 `cb_acad` (k=1), `cb_ben_pit` (k=1, >=2024) | CatBoost `ShapValues` summed by group (additive, so group sums are exact); report per exit or mean absolute contribution. 3 seeds averaged, as the kept predictor. | Estudiante (académico, perfil, territorio) and Contexto (`cod_programa`, `sede`, `cohorte_anio`). Externo only for `cb_ben_pit` and only cut year >= 2024 (cohorts 2024-2026, ~2,700 rows each). | Ramo/docente: none. Loss of benefits: `perdio_*` NULL at k=1. |
| T1 `lr_acad` (k=2) | Exact: coefficient x standardized value per column, summed by group, with `__na` indicators and one-hot levels assigned to the group of their parent column. | Estudiante, Contexto. | Externo: none (benefits not in the kept k=2 model, +0.011 not detectable, D99). Ramo: none. |
| T3 `dt_lr_adm` (k=0) | Same exact logistic decomposition; period-index terms of the discrete-time model go to Contexto. | Perfil, territorio, Contexto only (no academics at k=0). | Everything else. |
| T3 `nn_gru` (k=2, 4), T5 `gru_adm` (k=2), `gru_agg` (k=4) | Grouped permutation importance (existing `evaluation/familias_variables.py` family map and "Cómo decide el modelo"), then map families to the 4 groups; the `seq:*` channels already map to their static family. Alternative: grouped KernelSHAP on the GRU, heavier. | Estudiante académico (static + sequence), perfil, territorio, Contexto. | Ramo and Externo: no inputs. Permutation importance is conditional on correlations (perfil vs `via_clase` vs `prueba_admision`) and measures usefulness, not cause. |

Required code change for the grouping: add a `FAMILIA -> GRUPO` map (about 20 families to 4 groups). `familias_variables.agrupar` raises on columns without a family, and the benefit block of `cb_ben_pit` (`tiene_*`, `banda_decil`, ...) and `cohorte_anio` for T1 are not mapped yet (`anio_ingreso` exists; benefits do not). Estimated 1-2 days per model family plus validation that group sums reproduce the saved test predictions (`TOL = 1e-4` check already in `modelos_conservados`).

**Ramo / docente needs a model change.** Course signals exist only in T2 (`cb_c_nuevas`). Proposed split (no new data):
1. For each (student, semester) take T2 failure probabilities for the student's inscribed courses (strict past, so available at inscription).
2. Expected failures from the course side = sum over courses of the course-only difficulty (`tasa_hist_curso_suav`, or T2 set `b` minus set `a`); expected from the student side = T2 set `a` prediction (student + load). Observed failures minus expected-from-courses is the student residual.
3. Aggregate to exits: among students who left (T1 k=1/2, T5 elimination), the share whose failures were mostly "expected from their courses" vs "worse than their courses predict". Feed `sum(p_T2)` per semester as an input to T1/T5 only as an experiment (it is a model change and must pass D114 selection).
Limits: course difficulty is confounded by the students who take it; teacher history (`doc_*`) is 2016+ and 72-98 % covered, has no proven assignment date (P111), and the module forbids teacher-level displays. "Teacher evaluated negatively" has no verified data source (survey semantics open).

**Externo: what can be said now.** Only through benefits and only for T1 k=1 with cut year >= 2024. The direct signal "lost a benefit" (`perdio_*`) exists only at k=4 and in a model that is not kept. To attribute "lost gratuidad" in T1/T3 one would (a) use T1 k=4 / T3 k=4 side tables (coverage 73 % and 42 %), or (b) add the loss variables to `cb_ben_pit` and re-run D114. Report "lost gratuidad" as a flag of **mixed** causality (academic delay → expiry, policy change), never as a pure external cause.

**Defining "salida inesperada" (proxy for "tenía todo para continuar").**
1. Use out-of-sample predictions only (`artefactos/preds/`; test and posterior cohorts), from the calibrated kept model for the cut (T1 k=1, k=2; T5 k=2, k=4).
2. Define the risk band of each row by quantile of predicted `P(no continua)` within the same cut and cohort window (lowest quintile, and a stricter lowest decile as sensitivity). A student is "expected to continue" if in the lowest band.
3. Unexpected exit = observed exit AND in the lowest band. Report (i) count and share of exits that are unexpected, (ii) observed exit rate within the band vs mean predicted (calibration in the band), (iii) excess exits = observed - expected in the band, which is the part the model cannot explain.
4. Cross with: exit type (`no_continua_tipo` salida / ausencia / interrupcion), benefit presence/loss, program and campus, to see whether unexpected exits concentrate in the Externo-looking cases.
Scale: T1 k=1 has 4,460 observed non-continuations (11 % of 40,572 observed rows; test 280 of 4,934; posterior 223 of 5,397); T5 k=2 has 2,499 eliminations among 24,992 rows (incl. censored). With AP 0.32 (k=1 valid), many true exits will fall in low bands by construction, so the band must be judged against calibration, not against a fixed cut.
Caveats: low risk plus exit is also model error, not necessarily an external cause; only an outside-data variable (survey, arrears, work, residence) can turn the proxy into a cause; CIs by person-clustered bootstrap, as in D60.

**Also available now at low cost:** the exit label itself (`cod_estado` of the last state and, for elimination, `cod_causal` article) can split the aggregated attribution by exit type: eliminations by regulation (academic), voluntary renuncia (no reason recorded), silent absence.

---

## 11. Concerns (also in the 5-line summary)

1. `cohorte_anio` is an input in T1 and T2 but banned in T3-T6 because a numeric year extrapolates across cohort splits (D59). In T1 it would absorb period effects (pandemic, regulation change) into "Contexto". Needs a decision or an explicit note.
2. `region_colegio` (and school type/dependency) are inputs of every kept model while D14/M2 approved the region/commune only as "contexto descriptivo"; any "territorio" attribution would rest on a variable approved for description only, and it is the school region, not residence.
3. The Externo group is essentially empty in the kept models: benefits only in `cb_ben_pit` (k=1, >= 2024); loss-of-benefit variables are NULL at k=1,2 and not kept at k=4.
4. Ramo/docente exists only in T2; teacher-assignment timing (P111) is unproven and the module forbids teacher-level views; `formacion` is only 23 % filled.
5. Candidate blocks `ramos_basicos` and `tipo_ramo` have ablation artefacts and side tables but no decision row in `00_plan.md`; another job is writing the mart/evaluation files now, so their status may change.
6. Coverage of `mm_historia` (45-49 %), `mm_ciencias` (67-71 %), `mm_ponderado` (51-77 %) is low and route-dependent; missingness is itself informative (admission route), so the perfil group partly measures route.
7. Warehouse sources (`ban_encuesta`, `ban_parciales_notas`, `reportes_deudas`) are not in the local DB; their semantics/availability could only be read from docs.

---

## 12. Counts per group (columns listed in the tables; approximate, a column shared by two rows is counted twice)

| group | rows | columns listed | of which used by at least one kept model |
|---|---|---|---|
| Estudiante · académico | 23 | 142 (many are side-table candidates: A10-A13, A17-A22 = 94) | 47 |
| Estudiante · perfil de ingreso | 7 | 24 (8 `pct_*` unused) | 16 |
| Estudiante · territorio / procedencia | 3 | 3 (+2 unused: `comuna_colegio`, `cod_comuna`) | 3 |
| Ramo / docente | 7 | 52 (T2 only) | 25 |
| Externo-financiero | 5 | 19 (+4 excluded for leakage) | 15, all in `cb_ben_pit` only |
| Contexto | 8 | 19 | 11 |
| Excluido por regla | 7 | about 60 (labels, keys, `sexo`, `benef_sem2`, `total`, ...) | 0 by definition |
