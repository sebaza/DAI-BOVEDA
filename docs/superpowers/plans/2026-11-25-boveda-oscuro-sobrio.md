# Bóveda sober dark theme Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the decorative «vault» dark theme with a sober dark token system, one typeface and sentence-case labels across the Bóveda frontend.

**Architecture:** Tokens live in `frontend/src/app/globals.css` (`:root`) and `frontend/tailwind.config.ts`; canvas charts read hex constants from `frontend/src/lib/paleta.ts`. Change those first, then remove ornaments and caps labels from components. Legacy `--portal-*` / `--boveda-*` names stay as aliases so untouched components keep working.

**Tech Stack:** Next 16, React 19, TypeScript, Tailwind 3, ECharts 5.5.1 (CDN), Node test runner (`npm run test:lib`).

**Spec:** `docs/superpowers/specs/2026-11-25-boveda-oscuro-sobrio-design.md`

## Global Constraints
- Palette exactly: ground `#1a1d21`, surface `#20242a`, line `#343a42`, ink `#e6e8eb`, muted `#a3a9b1`, accent `#759cc0`. UCN tierra (`#c06125` / `--dato-adverso` `#d27a45`) only as a data colour.
- One typeface: Public Sans (Google Fonts, weights 400/500/600/700), `font-variant-numeric: tabular-nums` on tables and figures. No Manrope, no Space Grotesk.
- Floor 13 px: Tailwind `text-xs` = 13 px / 18 px line; `text-sm` = 14.5 px; body 15 px.
- No `uppercase`, no `tracking-[...]`/`tracking-wide*` on labels; no gradients, glow, `backdrop-blur`, shadows larger than none on panels; no animation on scroll; `prefers-reduced-motion` respected.
- Radius family 4 / 6 / 8 px.
- UI copy unchanged except removing the «DAI NEURAL» kicker. Spanish copy stays neutral professional Spanish; code and comments in English.
- Never touch `Redes/`, backend or `.env`; do not commit or stage.

## Review Focus
1. Print / PDF export (`@media print` block of `globals.css`): must still render white with dark text.
2. The `<select>` popup and native controls: opaque `surface` background, readable `ink` text.
3. Charts drawn on canvas with hardcoded `#121314` / `#232528` rings and backgrounds: must use the new surface, or markers show a visible dark halo.
4. Mobile at 390 px: tab bars (`.pestanas-scroll`) and the header must not overflow after the larger text sizes.
5. Percepción module (shares the tokens): panels, alerts and word cloud still legible.

---

### Task 1: Tokens, Tailwind scale and typeface

**Files:**
- Modify: `frontend/src/app/globals.css` (`@import`, `:root`, `body`, scrollbars, `select`, `.portal-panel-strong`, `.portal-pill`, `.portal-title`, `@media print` stays)
- Modify: `frontend/tailwind.config.ts` (`borderRadius`, `slate` scale, `fontSize`, `fontFamily`)
- Modify: `frontend/src/lib/paleta.ts` (add `SUPERFICIE = "#20242a"`, `FONDO = "#1a1d21"`)
- Test: `frontend/src/lib/__pruebas__/tema.test.ts`

**Interfaces:** Produces `PALETA`-adjacent exports `FONDO`, `SUPERFICIE` (hex strings) used by Task 3.

- [ ] **Step 1: Write the failing test** `tema.test.ts`: parse `globals.css` `:root` and assert `--portal-bg` resolves to `#1a1d21`, `--portal-panel-strong` to `#20242a`, `--portal-fg` to `#e6e8eb`, `--portal-muted` to `#a3a9b1`, `--accent` to `#759cc0`; assert WCAG contrast(ink, surface) ≥ 7 and contrast(muted, surface) ≥ 4.5 (implement the relative-luminance formula in the test); assert the file contains no `Manrope`, `Space Grotesk`, `radial-gradient`, `backdrop-blur`.
- [ ] **Step 2:** `npm run test:lib` → the new test FAILS.
- [ ] **Step 3:** Set the tokens; `@import` Public Sans; `body` font 15 px / 1.55, background plain `var(--portal-bg)`; `--portal-bg-gradient: var(--portal-bg)`; `--portal-glow: none`; scrollbars neutral (`--boveda-linea-fuerte`); `.portal-panel-strong` without shadow/blur, radius 6 px; `.portal-pill` sentence case, no tracking, 13 px / 500; `.portal-title` = same family, weight 600. Tailwind: radius `sm 4px, DEFAULT 4px, md 6px, lg 6px, xl 8px, 2xl 8px, 3xl 8px`; `slate` re-based on the new palette (900 = surface, 950 = ground, 700 = line, 400 = muted, 100 = ink); `fontSize.xs ["13px","18px"]`, `sm ["14.5px","21px"]`; `fontFamily.sans ["Public Sans", "system-ui", "sans-serif"]`.
- [ ] **Step 4:** `npm run test:lib` and `npm run typecheck` → PASS.

### Task 2: Remove vault ornaments from shell and base components

**Files:**
- Modify: `frontend/src/app/globals.css` (`.boveda-banda`, `.boveda-madera`, `.boveda-baul*`, `.boveda-faja`, `.boveda-esquina`, `.boveda-placa*`, `.boveda-remache`, `.boveda-kicker`, `.boveda-cta`)
- Modify: `frontend/src/components/BovedaCabecera.tsx`, `LoginScreen.tsx`, `PinScreen.tsx`, `NeuralUI.tsx`, `NeuralPanel.tsx`, `NeuralHistoricoPortada.tsx`, `NeuralSelectorPoblacion.tsx`, `PercepcionPanel.tsx`, `PercepcionAlertas.tsx`, `src/app/neural/page.tsx`, `src/app/percepcion/page.tsx`
- Test: extend `tema.test.ts`

- [ ] **Step 1: Failing test:** no `.tsx` under `src/components` or `src/app` references `boveda-remache`, `boveda-esquina`, `boveda-faja`, `boveda-kicker`, `boveda-laton`; `globals.css` defines none of them.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** Header: opaque `--portal-bg`, 1 px `--portal-line` bottom border, no gradient/shadow. `.boveda-madera`/`.boveda-baul`/`.boveda-placa*` become the single card recipe (surface, 1 px line, radius 6 px, no shadow, no transform on hover; linked cards only change border to `--accent` at 150 ms). Delete rivets, straps, corners, brass, kicker; remove the «DAI NEURAL» kicker element. Primary button (`.boveda-cta`) = solid accent with ground-coloured label (check ≥ 4.5:1, else ink label on a darker accent `#5f86ab`).
- [ ] **Step 4:** test:lib + typecheck PASS.

### Task 3: Sentence-case labels and chart surfaces

**Files:**
- Modify: every `frontend/src/components/*.tsx` that uses `uppercase` or `tracking-` (29 files; list with `grep -rl "uppercase" frontend/src`)
- Modify: `frontend/src/components/EChartsChart.tsx:49`, `NeuralModelosDiagramas.tsx:342`, `src/lib/neuralGraficosHistorico.ts`, `neuralGraficosModelos.ts`, `neuralGraficosTareas.ts`, `neuralGraficosTraslados.ts` (hardcoded `#121314`, `#232528`)
- Test: extend `tema.test.ts`

- [ ] **Step 1: Failing test:** no file under `src/components`, `src/app`, `src/lib` contains the class `uppercase` or `tracking-[`/`tracking-wide`/`tracking-widest`; no `#121314` or `#232528` literal outside `paleta.ts`.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** Drop `uppercase` and tracking classes (labels become 13 px / 500 `--portal-muted`); where the text itself is stored in caps in code, leave the copy (copy is out of scope) but render it as written. Replace chart literals with `SUPERFICIE` (tooltip background, marker rings).
- [ ] **Step 4:** Re-validate chart palettes against the new surfaces: `node <dataviz skill>/scripts/validate_palette.js "<PALETA hexes>" --mode dark` with surface `#20242a` (and `#1a1d21`); record the output in the report; fix any FAIL by snapping to the nearest passing step.
- [ ] **Step 5:** test:lib + typecheck PASS.

### Task 4: Verification

- [ ] `npm run typecheck`; `npm run test:lib`; `build:pages` on a scratch copy as in previous runs.
- [ ] Browser (preview `boveda-frontend`, port 3001; dev login button): screenshots at 1440 and 390 px of Neural Histórico, Cohortes (program 8616), Proyecciones, Modelos; Percepción; login. Check the five Review Focus items, including print preview (emulate print media).
- [ ] Report before/after notes and any residual decoration left on purpose.
