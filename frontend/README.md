# FDI Practice OS — Pitch Deck

Static, self-contained pitch deck for FDI Practice OS. The marketing surface that sits next to the backend (`harness/`, `lab/`, `fdi-conformance-lab/`) in this repo.

Sourced from a Claude Design handoff bundle (May 2026). Original filename: `FDI Practice OS Pitch.html` — renamed to `index.html` here so any static server / GitHub Pages / Vercel deploy serves it at the frontend root.

## Files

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
