import assert from "node:assert/strict";
import { test } from "node:test";

import { respondeAlClic } from "../graficoCursor";

const sordo = { _$handlers: { mouseover: [1] } };
const conClic = { _$handlers: { click: [1] } };

test("a mark nobody listens to does not promise a click", () => {
  assert.equal(respondeAlClic(null), false);
  assert.equal(respondeAlClic({ ...sordo, parent: { ...sordo, parent: null } }), false);
});

test("a legend entry does, also when the listener is on its group", () => {
  assert.equal(respondeAlClic(conClic), true);
  assert.equal(respondeAlClic({ ...sordo, parent: conClic }), true);
});
