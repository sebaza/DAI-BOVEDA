-- DAI Neural 038: performance by course type relative to the student's program (profesional / ciencias basicas / formacion general /
-- otras disciplinas) as candidate model signals (design docs/superpowers/specs/2026-11-24-neural-ramos-basicos-design.md, section
-- "Course-type groups"; pipelines/snapshots/features_tipo_ramo.py).
-- DESIGN: SIDE tables, as 031 and 037 do: the official snapshots and the 037 tables keep their columns and values; the loaders merge
-- these tables by key. `python -m pipelines.snapshots.tipo_ramo` rebuilds them after every rebuild of snapshot_t1, snapshot_t2,
-- snapshot_t3 or snapshot_t6.
-- Grain: one row per (episode, k) of snapshot_t1 (T1) and of snapshot_t3 (T3; the T4 / T5 rows are a subset: same units and cuts), one row
-- per episode of snapshot_t6 (k = the graduation semester) and one row per attempt of snapshot_t2. Per group (prof, bas, gen, otr):
-- evaluated attempts up to the cut, failed ones, failure rate (NULL without an evaluated attempt), mean grade, a no-attempt indicator;
-- plus the attempts in the periods without recorded failures (P58, never counted as evaluated). T2: group of the target course (one-hot;
-- all zero for an excluded course) and the record in that group in strictly earlier periods (NULL for an excluded course).
-- Pseudonymous keys only: no persona_key. Idempotent: safe to run more than once.

CREATE TABLE IF NOT EXISTS neural_mart.snapshot_tipo_ramo_t1 (
    episodio_id             bigint   NOT NULL,
    k                       smallint NOT NULL CHECK (k >= 0),
    prof_n_eval             double precision CHECK (prof_n_eval >= 0),
    prof_n_rep              double precision CHECK (prof_n_rep >= 0),
    prof_tasa_rep           double precision CHECK (prof_tasa_rep BETWEEN 0 AND 1),
    prof_prom               double precision,
    prof_sin_intentos       double precision CHECK (prof_sin_intentos IN (0, 1)),
    bas_n_eval              double precision CHECK (bas_n_eval >= 0),
    bas_n_rep               double precision CHECK (bas_n_rep >= 0),
    bas_tasa_rep            double precision CHECK (bas_tasa_rep BETWEEN 0 AND 1),
    bas_prom                double precision,
    bas_sin_intentos        double precision CHECK (bas_sin_intentos IN (0, 1)),
    gen_n_eval              double precision CHECK (gen_n_eval >= 0),
    gen_n_rep               double precision CHECK (gen_n_rep >= 0),
    gen_tasa_rep            double precision CHECK (gen_tasa_rep BETWEEN 0 AND 1),
    gen_prom                double precision,
    gen_sin_intentos        double precision CHECK (gen_sin_intentos IN (0, 1)),
    otr_n_eval              double precision CHECK (otr_n_eval >= 0),
    otr_n_rep               double precision CHECK (otr_n_rep >= 0),
    otr_tasa_rep            double precision CHECK (otr_tasa_rep BETWEEN 0 AND 1),
    otr_prom                double precision,
    otr_sin_intentos        double precision CHECK (otr_sin_intentos IN (0, 1)),
    tr_n_p58                double precision CHECK (tr_n_p58 >= 0),
    PRIMARY KEY (episodio_id, k)
);

CREATE TABLE IF NOT EXISTS neural_mart.snapshot_tipo_ramo (
    episodio_id             bigint   NOT NULL,
    k                       smallint NOT NULL CHECK (k >= 0),
    prof_n_eval             double precision CHECK (prof_n_eval >= 0),
    prof_n_rep              double precision CHECK (prof_n_rep >= 0),
    prof_tasa_rep           double precision CHECK (prof_tasa_rep BETWEEN 0 AND 1),
    prof_prom               double precision,
    prof_sin_intentos       double precision CHECK (prof_sin_intentos IN (0, 1)),
    bas_n_eval              double precision CHECK (bas_n_eval >= 0),
    bas_n_rep               double precision CHECK (bas_n_rep >= 0),
    bas_tasa_rep            double precision CHECK (bas_tasa_rep BETWEEN 0 AND 1),
    bas_prom                double precision,
    bas_sin_intentos        double precision CHECK (bas_sin_intentos IN (0, 1)),
    gen_n_eval              double precision CHECK (gen_n_eval >= 0),
    gen_n_rep               double precision CHECK (gen_n_rep >= 0),
    gen_tasa_rep            double precision CHECK (gen_tasa_rep BETWEEN 0 AND 1),
    gen_prom                double precision,
    gen_sin_intentos        double precision CHECK (gen_sin_intentos IN (0, 1)),
    otr_n_eval              double precision CHECK (otr_n_eval >= 0),
    otr_n_rep               double precision CHECK (otr_n_rep >= 0),
    otr_tasa_rep            double precision CHECK (otr_tasa_rep BETWEEN 0 AND 1),
    otr_prom                double precision,
    otr_sin_intentos        double precision CHECK (otr_sin_intentos IN (0, 1)),
    tr_n_p58                double precision CHECK (tr_n_p58 >= 0),
    PRIMARY KEY (episodio_id, k)
);

CREATE TABLE IF NOT EXISTS neural_mart.snapshot_tipo_ramo_t6 (
    episodio_id             bigint   NOT NULL,
    prof_n_eval             double precision CHECK (prof_n_eval >= 0),
    prof_n_rep              double precision CHECK (prof_n_rep >= 0),
    prof_tasa_rep           double precision CHECK (prof_tasa_rep BETWEEN 0 AND 1),
    prof_prom               double precision,
    prof_sin_intentos       double precision CHECK (prof_sin_intentos IN (0, 1)),
    bas_n_eval              double precision CHECK (bas_n_eval >= 0),
    bas_n_rep               double precision CHECK (bas_n_rep >= 0),
    bas_tasa_rep            double precision CHECK (bas_tasa_rep BETWEEN 0 AND 1),
    bas_prom                double precision,
    bas_sin_intentos        double precision CHECK (bas_sin_intentos IN (0, 1)),
    gen_n_eval              double precision CHECK (gen_n_eval >= 0),
    gen_n_rep               double precision CHECK (gen_n_rep >= 0),
    gen_tasa_rep            double precision CHECK (gen_tasa_rep BETWEEN 0 AND 1),
    gen_prom                double precision,
    gen_sin_intentos        double precision CHECK (gen_sin_intentos IN (0, 1)),
    otr_n_eval              double precision CHECK (otr_n_eval >= 0),
    otr_n_rep               double precision CHECK (otr_n_rep >= 0),
    otr_tasa_rep            double precision CHECK (otr_tasa_rep BETWEEN 0 AND 1),
    otr_prom                double precision,
    otr_sin_intentos        double precision CHECK (otr_sin_intentos IN (0, 1)),
    tr_n_p58                double precision CHECK (tr_n_p58 >= 0),
    PRIMARY KEY (episodio_id)
);

CREATE TABLE IF NOT EXISTS neural_mart.snapshot_tipo_ramo_t2 (
    intento_id              bigint   NOT NULL,
    tipo_prof               double precision CHECK (tipo_prof IN (0, 1)),
    tipo_bas                double precision CHECK (tipo_bas IN (0, 1)),
    tipo_gen                double precision CHECK (tipo_gen IN (0, 1)),
    tipo_otr                double precision CHECK (tipo_otr IN (0, 1)),
    tipo_n_eval_prev        double precision CHECK (tipo_n_eval_prev >= 0),
    tipo_n_rep_prev         double precision CHECK (tipo_n_rep_prev >= 0),
    tipo_tasa_rep_prev      double precision CHECK (tipo_tasa_rep_prev BETWEEN 0 AND 1),
    tipo_prom_prev          double precision,
    tipo_sin_intentos_prev  double precision CHECK (tipo_sin_intentos_prev IN (0, 1)),
    tipo_n_p58_prev         double precision CHECK (tipo_n_p58_prev >= 0),
    PRIMARY KEY (intento_id)
);

CREATE TABLE IF NOT EXISTS neural_mart.snapshot_tipo_ramo_resumen (
    clave   text PRIMARY KEY,
    valor   text NOT NULL,
    nota    text
);
