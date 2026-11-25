# Neural Cohortes: «what happened / what is expected» as charts — design

Date: 2026-11-24. Approved by the user in chat: «Si, avanza con la propuesta».

## Intent
Directors read the Cohortes tab visually first («todo entra por la vista»). Today the per-generation «6 preguntas» block is a text table, projections are long sentences, and there is no reference point to say whether a generation is doing better or worse than usual. Histórico repeats the same chart twice. New data (basic-science course failure, retraining before/after) has no place to appear.

## Goals
1. Cohortes: a «Pasó / se espera» chart per selected generation, with a 2–3 sentence summary generated from the same numbers, and the text table folded under «Ver detalle».
2. Cohortes: the headline of an in-progress generation shows what is already observed, not the «sin cierre» share.
3. Cohortes: a first-year basic-science panel (failure rate in mathematics, physics and chemistry courses for that generation vs the program's usual).
4. Histórico: «Trayectoria de una generación» stops repeating the portada chart and shows the same breakdown generation by generation (2015–2019).
5. Modelos: a slot for the retraining before/after table, hidden while the data is absent.

## Non-goals / anti-goals
- No per-student output, lists or rankings; aggregates only; «pocos casos» marker for groups < 10.
- No empty placeholders visible to users: a block without data is not rendered.
- No new model or prediction in this change; it only displays existing or optional data.
- No chart that mixes bases silently: every percentage states its base.

## Decisions
- **Chart (approach A, chosen over small multiples per question).** One row per question on a 0–100 % scale: observed value as a bar, expected value as a range with the most likely point, and a tick for the program's usual value (median of its closed generations; at least 3 closed generations, otherwise no tick). Rows:
  - T1 «Siguen el año siguiente»: base = entrants of the generation. Expected = expected continuing count / entrants.
  - T2 «Reprobación de ramos del primer año»: base = course enrolments (stated in the row); observed and usual only (no projection exists).
  - T3 «Egreso dentro de la duración oficial» and «… más 2 semestres»: base = entrants. Expected = (already graduated + expected graduates among current students) / entrants, so observed, expected and usual share one base.
  - T4 «Cambio de carrera o sede» and T5 «Eliminación»: observed and usual; expected only where a projection exists.
  - T6 has no per-generation figure: listed in a one-line note under the chart, not as an empty row.
- **Summary text** is generated in the frontend from the chart's numbers with fixed rules (compare observed or expected to usual: «más que lo habitual», «similar», «menos que lo habitual», threshold stated in code), never free text.
- **Basic-science panel** data comes from Redes `vista_historica` `generaciones` rows (new optional field per row), computed with the same family mapping as the model signals (DAMA = mathematics, DAFI = physics, DAQU = chemistry; DAIQ and HAEF excluded), the first two regular semesters, P58 periods excluded, counted per course enrolment.
- **Modelos slot**: optional backend field; the producer comes with the retraining adoption step.

## Left to the builder
Exact component split, chart library details (ECharts as the existing charts), copy wording within these rules, the threshold for «similar».
