// Tests for the texts of the 2024 undergraduate regulation (D130): the yearly notice of the Histórico, the threshold lines of «Lo que viene»
// (letter c of Art. 46 and the Art. 45 alert) and the disclosure of the level shifts. Exact copy, and each line only when its data is there.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { cambioReglamentoEliminacion } from "../neuralAnioParcial";
import { lineasUmbralReglamento, textoAjusteReglamento, textoCambioReglamento } from "../neuralReglamento";

describe("textoCambioReglamento", () => {
  it("explains the transition of 2024 and the new regulation of 2025 and 2026, and says nothing before", () => {
    assert.equal(cambioReglamentoEliminacion(2023), null);
    assert.equal(textoCambioReglamento(2023), null);
    assert.equal(
      textoCambioReglamento(2024),
      "Desde junio de 2024 rige un nuevo reglamento de pregrado (Decreto 64/2024). Entre 2024-2 y 2025-1 casi no se registraron eliminaciones académicas mientras se aplicaba el cambio; la cifra no es comparable con años anteriores.",
    );
    const nuevo = "Desde 2025-2 las eliminaciones siguen el reglamento de 2024, que da hasta una cuarta oportunidad y una alerta previa. Son menos que antes por el cambio de reglas, no por falta de registro.";
    assert.equal(textoCambioReglamento(2025), nuevo);
    assert.equal(textoCambioReglamento(2026), nuevo);
  });
  it("no longer claims that the records are incomplete", () => {
    for (const a of [2024, 2025, 2026]) assert.doesNotMatch(textoCambioReglamento(a) ?? "", /Banner|incompleta|subregistro|probablemente es mayor/);
  });
});

describe("lineasUmbralReglamento", () => {
  it("renders the letter c line and the Art. 45 alert only when the fields are present", () => {
    const l = lineasUmbralReglamento({ alerta_art45: 642, letra_cercana: { a: 453, b: 1630, c: 10452 } });
    assert.equal(l.letraC, "Incluye la letra c del Art. 46: reprobar una asignatura en cuarta oportunidad.");
    assert.equal(l.alerta, "642 están en alerta académica (Art. 45) por lo ocurrido en 2026-1; esta cifra se superpone con las anteriores.");
  });
  it("renders nothing for a document exported before the 2024 regulation was read", () => {
    assert.deepEqual(lineasUmbralReglamento({}), { letraC: null, alerta: null });
    assert.deepEqual(lineasUmbralReglamento({ alerta_art45: null, letra_cercana: null }), { letraC: null, alerta: null });
  });
  it("keeps a zero alert count (nobody in alert is still a figure) and formats thousands", () => {
    assert.equal(lineasUmbralReglamento({ alerta_art45: 0 }).alerta?.startsWith("0 están"), true);
    assert.equal(lineasUmbralReglamento({ alerta_art45: 12345 }).alerta?.startsWith(`${(12345).toLocaleString("es-CL")} están`), true);
    assert.equal(lineasUmbralReglamento({ alerta_art45: 5 }).letraC, null);
  });
});

describe("textoAjusteReglamento", () => {
  const supuesto = "El mismo ajuste se aplica a todos los horizontes; se estimó con uno o dos semestres del reglamento nuevo.";
  it("is shown only when some cell was adopted, followed by the assumption", () => {
    const a = { celdas_adoptadas: [{ tarea: "t3", k: 0, causa: "salida" }], celdas_evaluadas: 13, supuesto };
    assert.equal(
      textoAjusteReglamento(a),
      `Algunas estimaciones se ajustaron al reglamento nuevo con lo observado en 2025-2 y comprobado en 2026-1. ${supuesto}`,
    );
  });
  it("says nothing when no cell was adopted or the block is absent", () => {
    assert.equal(textoAjusteReglamento({ celdas_adoptadas: [], celdas_evaluadas: 13, supuesto }), null);
    assert.equal(textoAjusteReglamento(null), null);
    assert.equal(textoAjusteReglamento(undefined), null);
  });
});
