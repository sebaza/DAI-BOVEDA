-- DAI Quantum 042: versioned aggregate document of the cohort-component enrollment simulator (one row per program and version,
-- plus the rows `meta` and `backtest` of each version). AGGREGATES ONLY: no person key, no episode id.
-- Written INSERT-only by tools/exportar_resumen_modelos.py from artefactos/quantum_tasas.json; a version is never rewritten.
-- Idempotent: safe to run more than once.
CREATE TABLE IF NOT EXISTS neural_mart.quantum_tasas (
    version_datos text        NOT NULL,
    cod_programa  text        NOT NULL,
    facultad      text,
    contenido     jsonb       NOT NULL,
    creado        timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (version_datos, cod_programa)
);
