// Tests of the data date parsed from `version_datos` (DAI Simulador).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { fechaDeVersion } from "../simuladorDatos";

describe("fecha de la versión de datos", () => {
  it("reads qYYYYMMDDHHmm as dd-mm-yyyy", () => {
    assert.equal(fechaDeVersion("q202612231742"), "23-12-2026");
  });
  it("returns null for any other format or an impossible date", () => {
    for (const v of ["", "v1", "q2026122317", "q202612231742x", "202612231742", "q202613011200", "q202602301200", "q202612232460"]) assert.equal(fechaDeVersion(v), null, v);
  });
});
