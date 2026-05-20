---
name: fdi-practice-os-design
description: Use this skill to generate well-branded interfaces and assets for FDI Practice OS (the enterprise flight deck for Oracle FDI / OAC replication, validation, conformance, and proof-pack workflows), either for production or throwaway prototypes / mocks / decks. Contains essential design guidelines, colors, type, fonts, assets, and UI-kit components for prototyping.
user-invocable: true
---

Read the `README.md` file within this skill, and explore the other available files.

If creating visual artifacts (slides, mocks, throwaway prototypes, etc), copy assets out and create static HTML files for the user to view. If working on production code, you can copy assets and read the rules here to become an expert in designing with this brand.

If the user invokes this skill without any other guidance, ask them what they want to build or design, ask some questions, and act as an expert designer who outputs HTML artifacts _or_ production code, depending on the need.

## Quick orientation

This is the design system for **FDI Replication / FDI Practice OS** — a third-party operating system that sits on top of Oracle Fusion Data Integrator and Oracle Analytics Cloud engagements. The product turns scattered Oracle consulting work into a governed, evidence-backed, rollback-safe operating system.

**Tone:** authoritative, evidence-backed, enterprise-safe, direct. No hype, no emoji, no exclamation marks. _"Certified static conformance"_ — not _"Looking great!"_

**Aesthetic:** enterprise flight deck. Deep navy canvas, slate surfaces, surgical Inter + JetBrains Mono, restrained crimson accent. Closer to Bloomberg Terminal than SaaS dashboard. Mostly flat — elevation by background, not shadow.

**Top files to read:**
- `README.md` — full design system documentation (content fundamentals, visual foundations, iconography)
- `colors_and_type.css` — all CSS tokens
- `ui_kits/fdi-practice-os/index.html` — the full interactive UI kit (open in browser to see the system in motion)
- `ui_kits/fdi-practice-os/*.jsx` — reusable components: `AppShell`, `CommandCenter`, `ReplicationLab`, `HarnessConsole`, `ReadinessLadder`, `TemplateRegistry`, `DeployFlow`, `ProofPackStudio`, `LivingTwin`, plus shared primitives.

**Never blur:** static-conformance vs live-OAC vs client-tenant proof. The product's whole credibility rests on that distinction. When a feature is not yet validated, the UI must say so in the same sentence the feature appears.

**Domain vocabulary** to use verbatim (see README): `CORPUS_CLASSIFIED`, `FDI_CONFORMANCE_CERTIFIED`, `OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED`, `OAC_LIVE_API_READ_VALIDATED`, `CLIENT_READY_WRITE`, evidence gate, promotion, demotion, negative control, scorer manifest, proof pack, not-claimed panel, rollback handle, dual approval, template manifest, parameter schema.
