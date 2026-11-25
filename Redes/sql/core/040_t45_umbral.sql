-- DAI Neural 040: rule-proximity columns of the T4 / T5 snapshot (decision D126, features of the academic-elimination rule in force at the cut).
-- Every column uses only attempts of the slots <= k (point in time) and is appended AFTER the columns that already existed: nothing earlier
-- changes, so the T4 label and every earlier column keep their values. Definitions and sources of the thresholds (P117, P118):
-- pipelines/snapshots/features_umbral.py. `um_p58` / `um_ult_p58` flag the students whose counts are lower bounds because 201920 and 202010
-- have no recorded failures (P58). `um_reglamento_nuevo` (cut in 202520 or later, Art. 46) is stored for audit and is not a model input.
-- `python -m pipelines.snapshots.t45` fills them. Idempotent.

ALTER TABLE neural_mart.snapshot_t45
    ADD COLUMN IF NOT EXISTS um_pend_1ra integer,
    ADD COLUMN IF NOT EXISTS um_pend_2da integer,
    ADD COLUMN IF NOT EXISTS um_rep2_total integer,
    ADD COLUMN IF NOT EXISTS um_rep3_cursos integer,
    ADD COLUMN IF NOT EXISTS um_max_fallas_curso integer,
    ADD COLUMN IF NOT EXISTS um_fallas_ult_sem integer,
    ADD COLUMN IF NOT EXISTS um_avance_ult double precision,
    ADD COLUMN IF NOT EXISTS um_consec_avance_lt50 integer,
    ADD COLUMN IF NOT EXISTS um_dist_avance double precision,
    ADD COLUMN IF NOT EXISTS um_bajo_avance double precision,
    ADD COLUMN IF NOT EXISTS um_distancia double precision,
    ADD COLUMN IF NOT EXISTS um_reglamento_nuevo boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS um_p58 boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS um_ult_p58 boolean NOT NULL DEFAULT false;
