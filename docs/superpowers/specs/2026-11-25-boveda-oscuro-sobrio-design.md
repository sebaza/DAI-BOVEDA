# Bóveda DAI — sober dark theme (short design)

Date: 2026-11-25. Status: approved by the user in chat («Sí, apruebo»), theme chosen by the user («Oscuro sobrio»).

## Intent
Before committing the pending work, make the frontend look sober, following the guidance of Anthropic's Frontend Design skill and Leonxlnx's Taste Skill (only the parts that apply to a data dashboard). Audience: university leadership and program heads reading dense tables and charts.

## Goals, non-goals, anti-goals
- Goals: one neutral dark token system with a single interface accent; one typeface; readable sizes; sentence-case labels; no decoration that carries no information.
- Non-goals: copy changes, tab structure (pending the «Dónde apoyar» decision), chart forms, new features.
- Anti-goals: tracked ALL-CAPS eyebrows, gradients, glow, blur, large shadows, brass/rivet ornaments, scroll animations, a second accent colour in the interface, text under 13 px, muted text under 4.5:1.

## Approaches
- **Token-level restyle + cleanup of shell and base components (chosen):** the whole app reads `globals.css` tokens and Tailwind classes, so most of the change happens in one place; residual decoration is removed in the few components that use it.
- Rewrite each component's styling one by one: far more edits for the same decisions.
- Adopt a UI kit: new dependency and a migration of every component, out of proportion.

## Design (as approved)
Palette (contrast measured on the surface `#20242a`):
| Token | Hex | Role |
|---|---|---|
| ground | `#1a1d21` | page background (graphite, not near-black) |
| surface | `#20242a` | panels, cards, controls |
| line | `#343a42` | 1 px borders; no shadows |
| ink | `#e6e8eb` | text, 12.7:1 |
| muted | `#a3a9b1` | labels, meta, 6.6:1 |
| accent | `#759cc0` (UCN blue) | the only interface accent: focus ring, links, active tab, primary button |

- UCN tierra stays a data colour only (adverse). Chart palettes are unchanged but re-validated against the new ground and surface (`dataviz` validator, dark mode).
- Type: one family, Public Sans (Google Fonts), replacing Manrope and Space Grotesk; tabular figures for numbers. Read text 15-16 px, floor 13 px (`text-xs` maps to 13 px globally).
- Labels in sentence case at 13 px / 500, no letter-spacing: remove `uppercase` + tracking classes (70 uses in 29 files). Drop the «DAI NEURAL» kicker.
- Remove: rivets, brass, the iron band gradient, glow, panel blur and large shadows, background gradient, accent-tinted scrollbars.
- One radius family, small (4 / 6 / 8 px). One card recipe: 1 px line, no shadow, at most two boxes deep. Opaque header with a 1 px line.
- Motion: colour transitions on hover only (~150 ms); nothing animates on scroll; `prefers-reduced-motion` respected.
- Scope: tokens reach Neural, Percepción, the Recibidor and the login. Manual cleanup in the header, login/PIN screens, Neural base components (`NeuralUI.tsx`) and the caps labels everywhere. Print styles keep working.

## Left to the builder
Exact token names (keep the legacy `--portal-*` aliases so modules keep reading them), the Tailwind config mapping, which ornaments map to plain borders, and the per-component cleanup.

## Verification
`npm run typecheck`, `npm run test:lib`, `build:pages` on a scratch copy, screenshots at 1440 and 390 px of Neural (Histórico, Cohortes, Proyecciones, Modelos), Percepción and the login, and the palette validator output.
