-- DAI Simulador 041: vacancy-simulator steps by program (one row per program, content as JSON; one extra row `meta`).
-- AGGREGATES ONLY: steps of 5 people with their expected values, variances and half-widths; no row-level prediction, no person key.
-- Written by tools/exportar_resumen_modelos.py from artefactos/simulador_vacantes.json. Idempotent: safe to run more than once.
CREATE TABLE IF NOT EXISTS neural_mart.simulador_vacantes (
    cod_programa text  PRIMARY KEY,
    facultad     text  NOT NULL,
    contenido    jsonb NOT NULL
);
