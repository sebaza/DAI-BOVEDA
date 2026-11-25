-- DAI Neural 037: performance in the basic-science families (Mathematics DAMA, Physics DAFI, Chemistry DAQU) as candidate model
-- signals (design docs/superpowers/specs/2026-11-24-neural-ramos-basicos-design.md; pipelines/snapshots/features_ramos_basicos.py).
-- DESIGN: SIDE tables, as 031 does: the official snapshots keep their columns and values, so the kept models stay reproducible; the
-- loaders merge these tables by key. `python -m pipelines.snapshots.ramos_basicos` rebuilds them after every rebuild of snapshot_t1,
-- snapshot_t2, snapshot_t3 or snapshot_t6.
-- Grain: one row per (episode, k) of snapshot_t1 (T1) and of snapshot_t3 (T3; the T4 / T5 rows are a subset: same units and cuts),
-- one row per episode of snapshot_t6 (k = the graduation semester) and one row per attempt of snapshot_t2. Per family: evaluated
-- attempts up to the cut, failed ones, failure rate (NULL without an evaluated attempt), mean grade, a no-attempt indicator and the
-- attempts in the periods without recorded failures (P58, never counted as evaluated). T2: family of the course (one-hot) and the
-- record in that family in strictly earlier periods (NULL for a course outside the families). Pseudonymous keys only: no persona_key.
-- Idempotent: safe to run more than once.

CREATE TABLE IF NOT EXISTS neural_mart.snapshot_ramos_basicos_t1 (
    episodio_id             bigint   NOT NULL,
    k                       smallint NOT NULL CHECK (k >= 0),
    mat_n_eval              double precision CHECK (mat_n_eval >= 0),
    mat_n_rep               double precision CHECK (mat_n_rep >= 0),
    mat_tasa_rep            double precision CHECK (mat_tasa_rep BETWEEN 0 AND 1),
    mat_prom                double precision,
    mat_sin_intentos        double precision CHECK (mat_sin_intentos IN (0, 1)),
    fis_n_eval              double precision CHECK (fis_n_eval >= 0),
    fis_n_rep               double precision CHECK (fis_n_rep >= 0),
    fis_tasa_rep            double precision CHECK (fis_tasa_rep BETWEEN 0 AND 1),
    fis_prom                double precision,
    fis_sin_intentos        double precision CHECK (fis_sin_intentos IN (0, 1)),
    qui_n_eval              double precision CHECK (qui_n_eval >= 0),
    qui_n_rep               double precision CHECK (qui_n_rep >= 0),
    qui_tasa_rep            double precision CHECK (qui_tasa_rep BETWEEN 0 AND 1),
    qui_prom                double precision,
    qui_sin_intentos        double precision CHECK (qui_sin_intentos IN (0, 1)),
    rb_n_p58                double precision CHECK (rb_n_p58 >= 0),
    PRIMARY KEY (episodio_id, k)
);

CREATE TABLE IF NOT EXISTS neural_mart.snapshot_ramos_basicos (
    episodio_id             bigint   NOT NULL,
    k                       smallint NOT NULL CHECK (k >= 0),
    mat_n_eval              double precision CHECK (mat_n_eval >= 0),
    mat_n_rep               double precision CHECK (mat_n_rep >= 0),
    mat_tasa_rep            double precision CHECK (mat_tasa_rep BETWEEN 0 AND 1),
    mat_prom                double precision,
    mat_sin_intentos        double precision CHECK (mat_sin_intentos IN (0, 1)),
    fis_n_eval              double precision CHECK (fis_n_eval >= 0),
    fis_n_rep               double precision CHECK (fis_n_rep >= 0),
    fis_tasa_rep            double precision CHECK (fis_tasa_rep BETWEEN 0 AND 1),
    fis_prom                double precision,
    fis_sin_intentos        double precision CHECK (fis_sin_intentos IN (0, 1)),
    qui_n_eval              double precision CHECK (qui_n_eval >= 0),
    qui_n_rep               double precision CHECK (qui_n_rep >= 0),
    qui_tasa_rep            double precision CHECK (qui_tasa_rep BETWEEN 0 AND 1),
    qui_prom                double precision,
    qui_sin_intentos        double precision CHECK (qui_sin_intentos IN (0, 1)),
    rb_n_p58                double precision CHECK (rb_n_p58 >= 0),
    PRIMARY KEY (episodio_id, k)
);

CREATE TABLE IF NOT EXISTS neural_mart.snapshot_ramos_basicos_t6 (
    episodio_id             bigint   NOT NULL,
    mat_n_eval              double precision CHECK (mat_n_eval >= 0),
    mat_n_rep               double precision CHECK (mat_n_rep >= 0),
    mat_tasa_rep            double precision CHECK (mat_tasa_rep BETWEEN 0 AND 1),
    mat_prom                double precision,
    mat_sin_intentos        double precision CHECK (mat_sin_intentos IN (0, 1)),
    fis_n_eval              double precision CHECK (fis_n_eval >= 0),
    fis_n_rep               double precision CHECK (fis_n_rep >= 0),
    fis_tasa_rep            double precision CHECK (fis_tasa_rep BETWEEN 0 AND 1),
    fis_prom                double precision,
    fis_sin_intentos        double precision CHECK (fis_sin_intentos IN (0, 1)),
    qui_n_eval              double precision CHECK (qui_n_eval >= 0),
    qui_n_rep               double precision CHECK (qui_n_rep >= 0),
    qui_tasa_rep            double precision CHECK (qui_tasa_rep BETWEEN 0 AND 1),
    qui_prom                double precision,
    qui_sin_intentos        double precision CHECK (qui_sin_intentos IN (0, 1)),
    rb_n_p58                double precision CHECK (rb_n_p58 >= 0),
    PRIMARY KEY (episodio_id)
);

CREATE TABLE IF NOT EXISTS neural_mart.snapshot_ramos_basicos_t2 (
    intento_id              bigint   NOT NULL,
    fam_mat                 double precision CHECK (fam_mat IN (0, 1)),
    fam_fis                 double precision CHECK (fam_fis IN (0, 1)),
    fam_qui                 double precision CHECK (fam_qui IN (0, 1)),
    fam_n_eval_prev         double precision CHECK (fam_n_eval_prev >= 0),
    fam_n_rep_prev          double precision CHECK (fam_n_rep_prev >= 0),
    fam_tasa_rep_prev       double precision CHECK (fam_tasa_rep_prev BETWEEN 0 AND 1),
    fam_prom_prev           double precision,
    fam_sin_intentos_prev   double precision CHECK (fam_sin_intentos_prev IN (0, 1)),
    fam_n_p58_prev          double precision CHECK (fam_n_p58_prev >= 0),
    PRIMARY KEY (intento_id)
);

CREATE TABLE IF NOT EXISTS neural_mart.snapshot_ramos_basicos_resumen (
    clave   text PRIMARY KEY,
    valor   text NOT NULL,
    nota    text
);
