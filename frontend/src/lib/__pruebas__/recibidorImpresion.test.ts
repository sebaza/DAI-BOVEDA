import assert from "node:assert/strict";
import { test } from "node:test";

import { colorImpresion, opcionImpresion } from "../recibidorImpresion";

test("los colores claros de texto y ejes pasan a oscuros; los de series se conservan", () => {
  assert.equal(colorImpresion("#E6E8EB", "texto"), "#111111");
  assert.equal(colorImpresion("#a3a9b1", "texto"), "#333333");
  assert.equal(colorImpresion("#9DBAD6", "texto"), "#1f4e79");
  assert.equal(colorImpresion("#343A42", "eje"), "#bbbbbb");
  assert.equal(colorImpresion("#759CC0", "serie"), "#759CC0");
  assert.equal(colorImpresion("#9DBAD6", "serie"), "#9DBAD6");
  assert.equal(colorImpresion("#A3A9B1", "serie"), "#A3A9B1");
});

test("las superficies oscuras pasan a blanco, salvo como texto sobre una marca de color", () => {
  assert.equal(colorImpresion("#20242A", "serie"), "#ffffff");
  assert.equal(colorImpresion("#20242A", "texto"), "#20242A");
});

test("los velos claros translúcidos pasan a velos oscuros", () => {
  assert.equal(colorImpresion("rgba(237,237,239,0.14)", "serie"), "rgba(0,0,0,0.14)");
  assert.equal(colorImpresion("rgba(255, 255, 255, 0.3)", "eje"), "rgba(0,0,0,0.3)");
});

test("la opción para imprimir no modifica la original ni anima", () => {
  const formato = () => "x";
  const original = {
    xAxis: { type: "category", data: ["a"], axisLabel: { color: "#A3A9B1", formatter: formato } },
    yAxis: [{ type: "value" }],
    legend: { data: ["s"] },
    series: [{ type: "bar", itemStyle: { color: "#759CC0" }, label: { show: true, color: "#E6E8EB" } }],
  };
  const copia = structuredClone({ ...original, xAxis: { ...original.xAxis, axisLabel: { color: "#A3A9B1" } } });
  const r = opcionImpresion(original) as any;
  assert.equal(r.animation, false);
  assert.equal(r.xAxis.axisLabel.color, "#333333");
  assert.equal(r.xAxis.axisLabel.formatter, formato);
  assert.equal(r.yAxis[0].axisLabel.color, "#333333");
  assert.equal(r.yAxis[0].splitLine.lineStyle.color, "#dddddd");
  assert.equal(r.legend.textStyle.color, "#333333");
  assert.equal(r.textStyle.color, "#333333");
  assert.equal(r.series[0].itemStyle.color, "#759CC0");
  assert.equal(r.series[0].label.color, "#111111");
  assert.equal("animation" in original, false);
  assert.equal(original.xAxis.axisLabel.color, copia.xAxis.axisLabel.color);
  assert.equal(original.series[0].label.color, "#E6E8EB");
  assert.equal("axisLabel" in original.yAxis[0], false);
});

test("sin ejes ni leyenda no se agregan", () => {
  const r = opcionImpresion({ series: [] });
  assert.equal("xAxis" in r, false);
  assert.equal("legend" in r, false);
});
