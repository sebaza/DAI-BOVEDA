# DAI Neural para directivos — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the DAI Neural entry decision-oriented for directors: shorter header, key figures on the first screen, a UCN comparison, a shareable link to a view, a clean print/PDF output, and less model jargon.

**Architecture:** Frontend-only changes inside the existing Neural components. URL state lives in a new dependency-free helper (`lib/neuralEnlace.ts`), read once on mount and written with `history.replaceState`. Print uses a `@media print` block in `app/globals.css` plus `data-` markers on the elements to hide or show.

**Tech Stack:** Next.js (static export in Pages mode), React, TypeScript, Tailwind. There is no frontend test runner. Every task is checked with `cd frontend && npx tsc --noEmit`, and the controller checks each scenario in the browser at the end.

**Spec:** `docs/superpowers/specs/2026-11-20-neural-adopcion-directivos-design.md`

## Global Constraints
- **Frontend only** (`frontend/src`):
  - No backend, model, exporter or wh-api change.
  - No new API query. The UCN comparison uses `neuralApi.historico({ facultad: null, programa: null })`, which is already published.
- **Copy:**
  - New user-facing copy goes in `frontend/src/lib/neuralLenguaSimple.ts`, in neutral Spanish.
  - No `curacion`, `forzar`, `dev-login` or `accounts.google.com` anywhere in the bundle (CI grep in `.github/workflows/pages.yml`). Watch out for words like «reforzar».
- **Layout:**
  - No horizontal overflow at 375 px.
  - New controls have a touch target of at least 44 px (`min-h-11`).
- **Line endings:** keep each file's existing line endings (some files are CRLF, some LF).
- **Model labels:** T1–T6 codes always appear next to their Spanish name.
- **Kept as is:** the acceptance gate, the Pages PIN, the «pocos casos» marks (threshold `POCOS_CASOS`) and the `resolverFiltro` rule.
- **No ranking cues:** the comparison is plain text, «UCN: 94 %», with no arrows and no better/worse colors.

## Review Focus
1. **A link with a program code and the facultad «Toda la UCN»**, or a facultad name that no longer exists: it must resolve through `resolverFiltro` and show its existing notes, never a blank page or a crash. Checked in Task 4, step 4.
2. **A link with an unknown `vista`** (`?vista=xyz`): it must fall back to Histórico. Checked in Task 4, step 4.
3. **A link opened in Pages before entering the PIN, or before the acceptance box:** the parameters must survive both gates. The first render must not overwrite the URL with defaults. Checked in Task 4, step 4.
4. **The clipboard is unavailable** (permission denied, or the page is not in a secure context): «Copiar enlace» must say it could not copy and tell the user to copy the address bar. Checked in Task 4, step 4.
5. **The UCN request fails or is still loading** while a program is selected: the cards render without the comparison and show no error. Checked in Task 3, step 3.

---

### Task 1: Model label without the algorithm name

**Files:**
- Modify: `frontend/src/components/NeuralModeloEtiqueta.tsx`, around `textoModelo` (~l.35) and `EtiquetaModelo` (~l.40-60), plus its `TX` copy object (wherever it lives).

**Interfaces:**
- Produces: `textoModelo(m: ModeloVisible): string` now returns `"T1 · Continuidad · corte al 1.er semestre"`, without `modelo_nombre`. `EtiquetaModelo` gets a new first-or-last `<dl>` row whose label is «Modelo» and whose value is `m.modelo_nombre`. Omit the row when `modelo_nombre` is empty.

- [ ] **Step 1:** Drop `m.modelo_nombre` from the array in `textoModelo`. Add the «Modelo» row to the `<dl>` in `EtiquetaModelo`, styled like the existing rows. Put the label string in the same `TX` object as `TX.poblacion`.
- [ ] **Step 2:** Confirm that the «Modelos» tab components (`NeuralModelos*.tsx`) do not import `textoModelo` or `EtiquetaModelo`, so they keep their technical names: `grep -rn "textoModelo\|EtiquetaModelo" frontend/src` lists only `NeuralModeloEtiqueta.tsx` and `NeuralLoQueViene.tsx`.
- [ ] **Step 3:** Run `cd frontend && npx tsc --noEmit`. Expected: no output, exit 0.
- [ ] **Step 4:** Commit: `feat(neural): etiqueta de modelo sin el nombre del algoritmo`.

### Task 2: Decision-oriented header and compact purpose

**Files:**
- Modify: `frontend/src/components/NeuralPanel.tsx` (header block ~l.86-111, `Proposito` ~l.141-149).
- Modify: `frontend/src/lib/neuralLenguaSimple.ts` (new header copy; `PROPOSITO_PESTANA` stays as is).

**Interfaces:**
- Produces: `NeuralPanel`'s header has a container for actions, a `<div>` with `data-acciones-neural` placed on the same row as the badges. Tasks 4 and 5 add their buttons there.

- [ ] **Step 1:** Add `ENCABEZADO_NEURAL = { titulo, bajada }` to `neuralLenguaSimple.ts`.
  - Keep the title «Trayectorias estudiantiles».
  - Write a `bajada` of at most two sentences: where and when students are lost, what is coming, and how much to trust each figure.
  - Keep the guarantee «son cifras de conjuntos: no se muestran nombres, RUT ni listas de estudiantes».
  - Do not promise per-student predictions.
- [ ] **Step 2:** In `NeuralPanel`, render the `bajada` instead of the current paragraph.
  - Put the two `Insignia`s, the glossary `<details>` (summary text unchanged) and the empty actions container on one wrapping row (`flex flex-wrap items-center gap-2`).
  - Keep the Pages line «Datos publicados el …».
- [ ] **Step 3:** Change `Proposito` so that it renders `t.proposito` as one paragraph and `t.leer` inside a `<details>`.
  - The `<summary>` is «Cómo leerla», with the same focus-visible style as the glossary summary.
  - This applies to every tab.
- [ ] **Step 4:** Run `cd frontend && npx tsc --noEmit`. Expected: exit 0.
- [ ] **Step 5:** Commit: `feat(neural): encabezado orientado a decisiones y propósito compacto`.

### Task 3: UCN comparison in «Lo esencial»

**Files:**
- Modify: `frontend/src/components/NeuralLoQuePaso.tsx` (`NeuralLoQuePaso` ~l.37-77, `CifraEsencial`/`cifrasEsenciales`/`LoEsencial` ~l.80-144).
- Modify: `frontend/src/lib/neuralLenguaSimple.ts` (one string, `comparacionUcn: "UCN: {valor}"`, inside the existing `esencial` copy).

**Interfaces:**
- Consumes: `neuralApi.historico(filtro, signal)` and `useCarga`, as already used in this file.
- Produces:
  - `cifrasEsenciales(d: HistoricoVista, ucn: HistoricoVista | null): CifraEsencial[]`.
  - `CifraEsencial.cifra` gains `comparacion: { valor: string; pocos: boolean } | null`.

- [ ] **Step 1:** In `NeuralLoQuePaso`, load the UCN response only when `r.filtro.facultad !== null || r.filtro.programa !== null`.
  - Use a second `useCarga` with `neuralApi.historico({ facultad: null, programa: null }, s)`. Give it a dependency that flips with "is UCN", so it does not refetch on every program change.
  - Pass `ucn` to `LoEsencial`: the data when that load is `ok` and `disponible`, otherwise `null`.
- [ ] **Step 2:** In `cifrasEsenciales`, fill `comparacion` only for the `continuidad` and `bajas` cards, and only when `ucn` has the same figure.
  - The value is computed the same way: `pct(ucn.siguieron.pct_siguieron, 0)` and `pct(ucn.semestres.pct_bajas_primer_anio, 0)`.
  - `pocos` uses the same rule as the main figure.
  - `eliminados` always gets `null`.
  - In `LoEsencial`, render `llenar(t.comparacionUcn, { valor })` in a muted `text-xs` line under the detail, followed by `<PocosCasos />` when `pocos`. No arrows and no colors.
- [ ] **Step 3:** Run `cd frontend && npx tsc --noEmit`. Expected: exit 0.
  - Review Focus 5: with the UCN load in `error` or `cargando`, `ucn` is `null` and the cards render exactly as today. The code path must not depend on the UCN load to show the main figures.
- [ ] **Step 4:** Commit: `feat(neural): comparar las cifras esenciales con toda la UCN`.

### Task 4: Shareable link to a view

**Files:**
- Create: `frontend/src/lib/neuralEnlace.ts` (no imports from React or components).
- Modify: `frontend/src/components/NeuralPanel.tsx` (state init and the actions container from Task 2).
- Modify: `frontend/src/lib/neuralLenguaSimple.ts` (copy: `copiarEnlace: "Copiar enlace a esta vista"`, `enlaceCopiado: "Enlace copiado."`, `enlaceNoCopiado: "No se pudo copiar. Copia la dirección desde la barra del navegador."`).

**Interfaces:**
- Produces:
  - `export interface EnlaceNeural { vista: string | null; facultad: string | null; programa: string | null }`
  - `export function leerEnlace(search: string): EnlaceNeural`. It parses `?vista=&facultad=&programa=` with `URLSearchParams` and turns empty values into `null`.
  - `export function escribirEnlace(e: EnlaceNeural): string`. It returns `""` when every field is `null`, and otherwise `"?" + URLSearchParams` in the fixed order vista, facultad, programa, omitting `null` fields.
  - The facultad travels by name (the `SeleccionPoblacion.facultad` value, «Toda la UCN» omitted) and the program by code.

- [ ] **Step 1:** Write `neuralEnlace.ts` with the two functions above.
- [ ] **Step 2:** In `NeuralPanel`:
  - **On mount** (`useEffect`, empty deps, because `window` does not exist at static prerender):
    - Read `leerEnlace(window.location.search)`.
    - If `vista` is one of the `Vista` ids, set `vista` and add it to `visitadas`.
    - If `facultad` or `programa` is present, set `seleccion` to `{ facultad: facultad ?? UCN, programa, nombrePrograma: null }`. `resolverFiltro` fills the name or adds its notes.
    - Then set a `leido` flag.
  - **On every later change** of `vista` or `seleccion`, only when `leido` is true: `history.replaceState(history.state, "", window.location.pathname + escribirEnlace(...))`. Use `vista` `null` when it is `"historico"`. This writes nothing before the read, so the URL survives the acceptance gate and the Pages PIN gate (Review Focus 3).
- [ ] **Step 3:** Add a button with the `copiarEnlace` label to the actions container (`min-h-11`, same style as other secondary buttons in Neural).
  - It calls `navigator.clipboard.writeText(window.location.href)`.
  - On success it shows `enlaceCopiado` in a `role="status"` `aria-live="polite"` element for a few seconds.
  - If the API is missing or the promise rejects, it shows `enlaceNoCopiado` (Review Focus 4).
- [ ] **Step 4:** Run `cd frontend && npx tsc --noEmit` (exit 0). Then write down for the controller the browser cases to check:
  - `?vista=xyz` opens Histórico.
  - `?programa=<a real code>` with no facultad lands on that program.
  - `?facultad=No existe` shows the existing «not available» note.
  - The URL survives a reload before accepting the box.
- [ ] **Step 5:** Commit: `feat(neural): enlace directo a una vista del módulo`.

### Task 5: Print or save as PDF

**Files:**
- Modify: `frontend/src/components/NeuralPanel.tsx` (print button in the actions container; print-only heading).
- Modify: `frontend/src/app/neural/page.tsx` (mark the breadcrumb `nav` with `data-no-imprimir`).
- Modify: `frontend/src/components/BovedaCabecera.tsx` (mark its root `data-no-imprimir`), and `PaginaPages.tsx` if it renders its own header.
- Modify: `frontend/src/app/globals.css` (one `@media print` block).
- Modify: `frontend/src/lib/neuralLenguaSimple.ts` (copy: `imprimir: "Imprimir o guardar en PDF"`, `impresoEl: "Impreso el {fecha}"`).

**Interfaces:**
- Consumes: the actions container from Task 2. In Pages, the publication date comes from `usePublicadoEl()`, which already exists.

- [ ] **Step 1:** Add a button with the `imprimir` label that calls `window.print()` (`min-h-11`).
  - Add a heading block visible only in print (`data-solo-imprimir`) with:
    - «DAI Neural · {active tab label}»;
    - the active population, `textoPoblacion` or the `seleccion` facultad and program name;
    - `impresoEl` with today's date as `dd-mm-aaaa`;
    - in Pages, «Datos publicados el …».
- [ ] **Step 2:** Mark with `data-no-imprimir`:
  - the app header;
  - the breadcrumb;
  - the `Pestanas` bar;
  - the actions container;
  - the glossary `<details>`.
- [ ] **Step 3:** In `globals.css`, add `@media print`:
  - `[data-no-imprimir]{display:none!important}` and `[data-solo-imprimir]{display:block!important}`, with a screen rule hiding `[data-solo-imprimir]`.
  - Light values on `:root` for `--portal-bg`, `--portal-bg-soft`, `--portal-fg`, `--portal-muted`, `--boveda-linea` and `--portal-bg-gradient` (`none`).
  - `body{background:#fff}`.
  - `break-inside: avoid` on the Neural cards (`section`).
  - Inactive tab panels are already `hidden`, so leave them alone.
- [ ] **Step 4:** Run `cd frontend && npx tsc --noEmit` (exit 0). Then run `cd frontend && npm run build:pages`, which must exit 0, and `grep -rlE "curacion|forzar|dev-login|accounts\.google\.com" out/` must print nothing.
- [ ] **Step 5:** Commit: `feat(neural): imprimir o guardar en PDF la pestaña activa`.

### Final check (controller)
- **Desktop, 1366×768:** in local mode, on Histórico, the three «Lo esencial» cards are visible without scrolling.
- **375 px:** no horizontal overflow, and the action buttons wrap.
- **Every Review Focus case**, checked in the browser.
- **Print preview** in light paper colors, showing the population and the date.
- **Comparison:** «UCN: …» appears for a selected program and disappears for Toda la UCN.
