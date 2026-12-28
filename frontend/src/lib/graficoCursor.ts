// ECharts shows a hand cursor on every mark, which promises a click that most charts do not handle. Its `series.cursor` option is
// ignored by lines and areas, so the chart asks here, on every move, whether what is under the pointer listens to clicks (the legend does).
// `_$handlers` is where zrender keeps the listeners; ECharts is pinned to one version, and without it the plain arrow is shown.
export interface ElementoGrafico { _$handlers?: Record<string, unknown[] | undefined> | null; parent?: ElementoGrafico | null }

export function respondeAlClic(elemento: ElementoGrafico | null | undefined): boolean {
  for (let e = elemento; e; e = e.parent) if (e._$handlers?.click?.length) return true;
  return false;
}
