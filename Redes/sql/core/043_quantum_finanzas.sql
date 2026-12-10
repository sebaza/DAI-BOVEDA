-- DAI Quantum 043: versioned aggregate document of the revenue layer of the cohort-component simulator (one row per program and version,
-- plus the row `meta` of each version): mean tuition amount per student and payer, by program and year. AGGREGATES ONLY: no person key,
-- no episode id; cells under 5 students are suppressed upstream.
-- Written INSERT-only by `python -m evaluation.quantum_finanzas --escribir`; a version is never rewritten.
-- Idempotent: safe to run more than once.
CREATE TABLE IF NOT EXISTS neural_mart.quantum_finanzas (
    version_datos text        NOT NULL,
    cod_programa  text        NOT NULL,
    facultad      text,
    contenido     jsonb       NOT NULL,
    creado        timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (version_datos, cod_programa)
);
