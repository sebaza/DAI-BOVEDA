-- DAI Neural 039: T5 target = ACADEMIC elimination (one meaning of "eliminacion" across Neural, decision D125).
-- The outcome `resultado` of snapshot_t45 is NOT changed (T4 shares it: its label and rows stay as they were). The new column marks the
-- rows whose outcome is `eliminacion` AND whose first academic `E` state (cause code read by pipelines/snapshots/rules_causal.py) falls
-- inside the horizon k+1 .. k+2: an `E` closed for an administrative reason (no inscribe asignaturas, egresado sin titularse) or for an
-- `otras` / missing cause is an exit, not an academic elimination. `python -m pipelines.snapshots.t45` fills it. Idempotent.

ALTER TABLE neural_mart.snapshot_t45 ADD COLUMN IF NOT EXISTS eliminacion_academica boolean NOT NULL DEFAULT false;
