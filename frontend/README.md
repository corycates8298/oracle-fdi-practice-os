# FDI Practice OS — Frontend

Two surfaces sit next to the Python backend (`harness/`, `lab/`, `fdi-conformance-lab/`):

| Surface | Path | What it is |
|---|---|---|
| **Pitch deck** | `/` (`index.html`) | 17-slide editorial deck — the sales surface |
| **UI kit** | `/ui-kit/` | Full enterprise GUI mock (Engagement Command Center → Replication Lab → Conformance Harness → Readiness Ladder → Template Registry → Deploy Flow → Proof Pack Studio → Living Twin) |

Both sourced from Claude Design handoff bundles (May 2026). Both are static — no build step.

---

## Pitch deck

Static, self-contained pitch deck. Original filename in the design bundle was `FDI Practice OS Pitch.html` — renamed to `index.html` here so any static server / GitHub Pages / Vercel deploy serves it at the frontend root.

### Files

- `index.html` — 17-slide deck, 1920×1080 boards, all CSS inline
- `deck-stage.js` — custom element `<deck-stage>` that absolute-positions each `<section>` into a fixed-aspect board (no external deps)

## View locally

```bash
cd frontend
python3 -m http.server 8000
# then open http://localhost:8000
```

Or open `index.html` directly in a browser — no build step.

## Deck structure (17 slides)

| # | Section            | Purpose                                                       |
|---|--------------------|---------------------------------------------------------------|
| 01 | Cover             | Title lockup, tagline, author/audience/distribution           |
| 02 | Origin            | The YC Slack DM that re-architected the tool                  |
| 03 | Problem           | Naming chaos · hidden carryover · unprovable claims           |
| 04 | Thesis            | Engagement = input. Proof pack = deliverable.                 |
| 05 | Definition        | What FDI Practice OS is, in one paragraph                     |
| 06 | Classifier        | Three-layer adaptive classifier (catalog → corpus → Claude)   |
| 07 | Ladder            | 12-rung readiness ladder + single-rung promotion rule         |
| 08 | Conformance Lab   | Nine hostile suites (negative controls last)                  |
| 09 | What's in the box | Section divider · 5 modules                                   |
| 10 | Module 01 · CLI   | `practice scan / classify / generate / fixture`               |
| 11 | Module 02 · Pack  | 15-artifact proof pack, one signed `evidence_bundle.zip`      |
| 12 | Module 03 · Cert  | Conformance certificate (names what it does and doesn't)      |
| 13 | Module 04 · Fixture | 9-vertical seed fixture                                     |
| 14 | Module 05 · Honesty | SIM_ONLY / CERTIFIED / MANUAL_REVIEW / HARD_FAIL stamps     |
| 15 | Outcomes          | Before (3–6 weeks) → after (≈4 hours)                         |
| 16 | Channels          | Upwork $4,800 · In-person $22,000 · Online $1,200/yr          |
| 17 | Close             | "Send me the read-only credentials. I'll send back the proof pack." |

## Design language

Editorial lab-notebook. Warm near-black background, cream text, amber + chartreuse accents in oklch. Newsreader (serif, display) + JetBrains Mono (mono, labels/captions). No emoji, no gradient cards, no rounded-corner SaaS tropes — the deck reads like a technical product spec sheet, mirroring the tool's "evidence over claims" identity.

Color tokens, type scale, and spacing live in the `:root` block of `index.html`.

## Editing

Each slide is a `<section>` inside `<deck-stage>`. Slide-specific styles use class prefixes (`.s-cover`, `.s-quote`, `.s-thesis`, `.s-unbox`, `.s-close`) plus shared building blocks (`.meta-strip`, `.crop`, `.eyebrow`, `.stamp`, `.module`, `.pipeline`, `.ladder`, `.lab-grid`, `.outcomes`, `.channels`).

Source of truth for what each slide says lives in the slide itself — no external content file.

---

## UI kit

The full enterprise GUI mock — the "flight deck for governed Oracle FDI / OAC engagements" derived from the product's certification model, safety boundaries, and roadmap stages.

### Run

Open `ui-kit/` (or `ui-kit/ui_kits/fdi-practice-os/index.html` directly). Runtime-Babel React 18 + JSX — no build step. The root `ui-kit/index.html` is a meta-refresh redirect to the actual entry.

### Screens (12)

App Shell · Engagement Command Center · Onboarding Wizard · Replication Lab · Conformance Harness Console · Readiness Ladder · Template Registry · Deploy / Validate / Rollback · Proof Pack Studio · Security · IDCS · Audit Log · Living Twin Preview · Roadmap.

### Layout

```
ui-kit/
├── index.html                  ← redirect → ui_kits/fdi-practice-os/index.html
├── README.md                   ← design system overview (read this)
├── SKILL.md                    ← skill manifest (Claude Code compatible)
├── colors_and_type.css         ← design tokens (Inter + JetBrains Mono, dark/light themes)
├── roadmap.html                ← 5-lane horizontal timeline
├── assets/                     ← logo, certificate seal, 15 domain icons
├── preview/                    ← 27 design-system preview cards (type, colors, spacing, components, brand)
├── screenshots/                ← reference PNGs from the design tool
├── fonts/                      ← font README (no local files — Google Fonts via @import)
└── ui_kits/fdi-practice-os/    ← the React UI kit
    ├── index.html              ← app entry (loads React + Babel from unpkg)
    ├── styles.css              ← component styles
    ├── data.jsx                ← mock engagement / suite / template data
    ├── primitives.jsx          ← StatusPill, RungPill, EvidenceCard, MetricTile, Icon, Button
    ├── shared.jsx              ← OciBadge, NetworkPathIndicator, NotAffiliatedFooter, etc.
    ├── AppShell.jsx            ← top bar + side rail + screen router + help modal
    ├── CommandCenter.jsx       ← portfolio grid
    ├── OnboardingWizard.jsx    ← 7-step client + tenant onboarding
    ├── ReplicationLab.jsx      ← artifact dependency graph + inspector
    ├── HarnessConsole.jsx      ← test-suite matrix + semantic layer explorer
    ├── ReadinessLadder.jsx     ← 12-rung promotion ladder with evidence gates
    ├── TemplateRegistry.jsx    ← parameterized engagement templates
    ├── DeployFlow.jsx          ← preflight → snapshot → apply → rollback timeline
    ├── ProofPackStudio.jsx     ← certificate seal + chain of custody + not-claimed panel
    ├── SecurityIdcs.jsx        ← IDCS role map + credential rotation
    ├── AuditLog.jsx            ← 12-entry SIEM-exportable audit trail
    └── LivingTwin.jsx          ← roadmap-flagged simulation preview (SIMULATION banner)
```

### Design language (UI kit)

Enterprise flight deck — deep navy canvas (`#070D17` / `#0E1726`), restrained crimson Signal Red (`#C8341E`) as the brand accent, with semantic colors for certified-green / warn-amber / sys-blue / negative-control-violet / demote-rust. Inter + JetBrains Mono. Tight radii (0–6px), hairline 1px borders, no shadows except modal overlays, no gradients, no emoji. Status is conveyed by typography, color, and 15 custom domain glyphs (artifact kinds, rungs, proof seal, rollback handle, negative control).

Full design tokens, voice rules, and component patterns are documented in [ui-kit/README.md](ui-kit/README.md) — that's the source of truth for the design system.

### Notes

- React 18 + Babel are loaded from `unpkg.com` CDN; no `node_modules` needed
- Mock data only — no fetch, no backend calls, no persistence
- All 5 personas (consultant / architect / finance leader / compliance reviewer / executive) are addressed by different screens
- The harness / lab / fdi-conformance-lab Python modules in this repo are the real implementation surface that this UI is a mockup of
