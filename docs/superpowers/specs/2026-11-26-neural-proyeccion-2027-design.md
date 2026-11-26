# DAI Neural — 2027 projection, yearly cohort outlook and 2026 in Histórico (short design)

Approved by the user in chat on 2026-11-26. Data is closed up to 202610; 202620 is in progress and is never read.

## Intent
The user wants to see, from what is known today, what happens next: for a chosen cohort, year by year; for the whole institution, in 2027. Histórico must show everything already observed, including 2026.

## Changes
1. **Yearly outlook per cohort (Cohortes tab).** For the current students of the selected cohort (vigentes at the close of 202610), show per year after the cut (+1, +2, …) the expected number who graduated, who left, and who are still studying, each with its range. Source: the kept T3 models (competing risks: graduation vs exit, discrete time per semester after the cut). Exits include elimination (T3 does not separate it). The outlook stops at the T3 horizon; no extrapolation. Same scopes (UCN, faculty, program) and publication rule as the other projection blocks.
2. **Modelo por facultad.** «Comparar todos los programas» is hidden while a faculty or program is selected.
3. **«Sin cierre» is replaced** by three parts for in-progress cohorts: «Matriculado, dentro del plazo» (enrolled in 202610, time since entry ≤ nominal duration + 2 regular semesters, the N+1 rule), «Matriculado, superó el plazo de titulación» (enrolled in 202610, beyond that), «Sin matrícula en 2026-1» (no graduation, exit or change recorded and not enrolled in 202610: interruptions and absences not yet counted as exit). The three add up to the old «sin cierre».
4. **Histórico includes 2026.** Yearly totals and every yearly block extend to 2026 with the data closed so far (202610), labelled «2026 (solo 1.er semestre)». Year-over-year comparisons must not treat 2026 as a full year.
5. **Projection horizon 2027 (Proyecciones).** Every model block answers about 2027 from data up to 202610: continuidad = current students expected to be enrolled in 2027; egreso = expected graduates up to the end of 2027 (same T3 computation as change 1); eliminación = expected eliminations up to 2027 (orientative, as today). Umbral and dispersión stay as descriptive counts of today.

## Decisions
- T6 keeps `cox_perfil` (user, 2026-11-26): the `+ramos_basicos` candidate fails D114 on the published population.
- Approaches considered for change 1: T3 competing-risk incidences (chosen: one model gives graduation and exit for every semester ahead); chaining T1 and T5 (rejected: they only look one or two semesters ahead).

## Constraints
Aggregates only, no person-level rows; kept models are rebuilt and must reproduce saved predictions; no automated decisions; UI copy in neutral Spanish, sentence case; code and comments in English; tests first.
