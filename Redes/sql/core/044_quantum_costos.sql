-- DAI Quantum 044: versioned aggregate document of the direct teaching cost per program (one row per program and version, plus the row `meta`
-- of each version): planta, honorarios and otros of the base year, allocated from the cost of the academic units. AGGREGATES ONLY: no person
-- key, no episode id; the allocation weights come from cells of at least 5 students.
-- Written INSERT-only by `python -m evaluation.quantum_costos --escribir`; a version is never rewritten.
-- Idempotent: safe to run more than once.
CREATE TABLE IF NOT EXISTS neural_mart.quantum_costos (
    version_datos text        NOT NULL,
    cod_programa  text        NOT NULL,
    facultad      text,
    contenido     jsonb       NOT NULL,
    creado        timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (version_datos, cod_programa)
);
