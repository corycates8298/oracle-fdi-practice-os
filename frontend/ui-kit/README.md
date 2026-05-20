# FDI Practice OS — Design System

The design system for **FDI Replication / FDI Practice OS** — the enterprise flight deck for governed Oracle Fusion Data Integrator (FDI) and Oracle Analytics Cloud (OAC) engagements. This system covers the visual language, components, and screen patterns for the GUI that sits on top of the existing Python conformance harness.

## Source materials

| Source | Where | Status |
|---|---|---|
| GitHub repo | `https://github.com/corycates8298/oracle-fdi-practice-os` (default branch `main`) | Connected. Backend only. |
| Local checkout | `~/repos/oracle-fdi-practice-os/` | Referenced by user; not directly accessible. |
| Figma file | _(none yet — placeholder name `fdi-practice-os-ui.fig`)_ | Not provided. |
| Brand assets | _(none)_ | Designed from product intent. |

The repo contains the harness, lab, conformance suites, negative controls, and template manifests — **no frontend exists yet**. This design system is derived from the product's certification model, safety boundaries, and roadmap stages so the eventual frontend can evolve from demo to enterprise product without redesign.

> Note: Oracle, FDI, and OAC are protected marks of Oracle Corporation. This design system does **not** copy Oracle's identity — it uses an Oracle-compatible enterprise aesthetic (deep navy + restrained crimson accent) suitable for a third-party tool that operates on Oracle artifacts.

---

## What this system is for

The product turns scattered Oracle consulting work — discovery, SQL, workbooks, grants, semantic artifacts, validation scripts — into a **governed operating system**. Every status has a source. Every readiness level has a gate. Every deployment has rollback. Every automation declares what it is allowed to do and what it refuses to do.

The interface must feel like an **enterprise flight deck**, not a SaaS admin panel. CIOs, architects, and auditors should trust it on sight; a non-technical executive should understand the risk posture without help.

### What "FDI" means in this product

The "FDI" in **FDI Practice OS** refers to the *practice* of governed Oracle Analytics Cloud (OAC) + Fusion Data Intelligence (FDI) engagement delivery — not to a tool that replicates FDI's internal ETL pipelines. The product governs three layers of an Oracle analytics engagement: (1) the OAC semantic layer — semantic models, subject areas, logical joins, workbooks, grants; (2) FDI augmentation overlays — custom extensions on top of Oracle's managed FDI subject areas; and (3) the Fusion Application data surface — DDL, grants, and role assignments that feed the analytics warehouse. The conformance harness validates each layer independently and refuses to blur their boundaries.

### Five personas the GUI must serve

1. **FDI consultant** — onboards a client, runs checks, validates artifacts, produces proof packs.
2. **Oracle/OAC architect** — needs semantic model visibility, artifact dependencies, joins, grants, roles, rollback safety.
3. **Client finance/analytics leader** — needs confidence the work is repeatable, auditable, not risky.
4. **Security/compliance reviewer** — needs RBAC proof, audit trails, secret handling, non-destructive execution evidence.
5. **Practice leader / executive** — needs portfolio visibility, engagement readiness, delivery velocity, reusable-IP metrics.

### Core screens

1. Engagement Command Center
2. Client / Tenant Onboarding Wizard
3. Replication Lab
4. Conformance Harness Console
5. Readiness Ladder View
6. Export-as-Template Registry
7. Deploy / Validate / Rollback Flow
8. Proof Pack & Certificate Studio
9. Living Twin Preview Mode _(roadmap-flagged)_

### Product vocabulary you must use

These terms come straight from the codebase. Use them verbatim in copy — they are the product, not jargon.

- **Readiness label** — one of twelve ordered rungs: `CORPUS_CLASSIFIED`, `TEMPLATE_DRAFTED`, `ORACLE_FIXTURE_WRITE_STAGED`, `FDI_CONFORMANCE_CERTIFIED`, `OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED`, `OAC_AUTH_FLOW_VALIDATED`, `OAC_LIVE_API_READ_VALIDATED`, `OAC_LIVE_IMPORT_VALIDATED`, `OAC_LIVE_ROLLBACK_VALIDATED`, `EXTERNAL_TENANT_VALIDATED`, `CLIENT_READY_READ`, `CLIENT_READY_WRITE`.
- **Evidence gate** — the artifacts that must exist to claim a rung.
- **Promotion / demotion** — moving up the ladder (one rung at a time, requires evidence) or down (always allowed; failure rolls back).
- **Negative control** — a deliberately broken case the harness must catch (e.g. `concierge_basic_auth_idcs_bypass`, `tenant_secret_leak`). These are **celebrated**, not hidden — they prove the lab has teeth.
- **Conformance category** — one of 9 measured + 5 future scoring buckets (`seeded_exclusion`, `legacy_obia_handling`, `prefix_origin_classification`, `role_classification`, `grain_inference_safety`, `parameter_leak_detection`, `hierarchy_fanout_detection`, `lifecycle_exclusion`, `manual_review_honesty`, plus future categories).
- **Template** — parameterized engagement artifact (id, version, manifest, parameter schema, artifacts, validation, rollback).
- **Proof pack** — boardroom-ready output with certificate body, SHA fingerprint, scorer manifest, coverage report, warnings, "not claimed" panel.
- **Static vs live** — the most important distinction in the product. `STATIC_CONFORMANCE_CERTIFIED` means the harness handles OAC artifacts on disk; it does **not** mean the tool has called a real OAC API. Never blur these in copy or UI.
- **Execution plane** — every action is scoped to one of four planes (see below). The plane is shown explicitly on every destructive action.

### Execution planes

Every write or read in the system is scoped to exactly one of four execution planes. The UI renders the plane prominently on every screen that performs work; the harness refuses to act outside the plane the operator declared.

| Plane | Where | Writes | Token |
|---|---|---|---|
| **PLANE_STATIC** | artifacts on disk, no tenant connection | safe — all operations permitted | `--plane-static` |
| **PLANE_DEV** | Oracle Free Tier or internal dev OAC instance | write-permitted with rollback handle | `--plane-dev` |
| **PLANE_PROD** | client production OAC / ADW tenant | all writes require Approval Gate + blast-radius declaration | `--plane-prod` |
| **PLANE_FDI_MANAGED** | Oracle-managed FDI subject area partition | **READ ONLY** — write = Oracle SR required | `--plane-fdi-managed` |

**The harness must NEVER write to `PLANE_FDI_MANAGED`.** If a promotion would touch this plane, it is blocked at the gate with the verbatim message:

> _"Cannot promote: target artifact is Oracle-managed FDI content. Raise an Oracle SR for changes to this layer."_

The `Plane indicator` component (rendered on every tenant card, deploy screen, and approval gate) carries the plane token in mono. The four plane tokens map to colors in `colors_and_type.css`: `--plane-static`, `--plane-dev`, `--plane-prod`, `--plane-fdi-managed`.

### Artifact taxonomy

The harness recognises nine artifact kinds. Each has a custom domain glyph in `assets/icons/` and a precise validation contract.

| Kind | What | Risk if corrupted |
|---|---|---|
| `artifact-ddl` | physical DDL `.sql` | schema drift; recoverable via snapshot |
| `artifact-grants` | grants & roles `.sql` | access regression; users lose visibility during propagation |
| `artifact-semantic` | OAC semantic model `.json` (`.smml.json`) | join logic / metric definitions break |
| `artifact-workbook` | OAC workbook `.dva` | dashboards fail to render |
| `artifact-augmentation` | FDI augmentation overlay | adds untrusted joins on top of Oracle-managed SAs |
| `artifact-dataflow` | OAC Data Flow `.json` — **NEW** | breaks ETL if corrupted; downstream datasets stale |
| `artifact-dataset` | OAC Dataset `.json` / `.dva` — **NEW** | upstream of workbooks; corruption fans out |
| `artifact-connection` | OAC Connection API record — **NEW · CRITICAL** | embeds ADW wallet / credentials; highest secret-leak risk; **always redacted in the UI** |
| `artifact-subject-area` | Subject Area slice of semantic model — **NEW** | in FDI, Oracle-managed SAs are upgrade-protected; modifications must be in overlays |

### Conformance categories — precise definitions

The scorer module (`fdi-conformance-lab/runners/scorer.py`) currently measures **9 categories**. Five additional categories are defined and reserved but not yet wired — the certificate publishes the honest split.

**Measured (scorer-wired) — each must hit its threshold for `FDI_CONFORMANCE_CERTIFIED`:**

- **`seeded_exclusion`** — verifies that Oracle FDI-seeded content (subject areas, metrics, hierarchies prefixed per Oracle's published taxonomy) is correctly identified as `DO_NOT_MODIFY` and excluded from any write promotion. Threshold: **100%**.
- **`legacy_obia_handling`** — validates correct handling of OBIA-era warehouse tables (`W_` fact, `C_` dimension prefix convention) during migration. Surfaces which Fusion modules (GL, AR, FA, HCM, SCM) are in scope per the engagement manifest. Threshold: **≥98%**.
- **`prefix_origin_classification`** — tests the harness's ability to distinguish seeded (Oracle-managed), custom (client-created), and practice (practice IP) prefixes. Oracle reserves: `W_`, `C_`, `OAX_` for FDI augmentation. Threshold: **≥95%**.
- **`role_classification`** — validates correct classification of OAC application roles (BI Consumer, BI Author, BI Administrator, BI Service Administrator) vs. Fusion duty roles synced via PDSC. These are distinct governance surfaces. Threshold: **≥95%**.
- **`grain_inference_safety`** — tests that the harness correctly infers and asserts the grain of each metric (e.g., `COST_CENTER × PERIOD × LEDGER`). A grain assertion must be present before an artifact can be promoted past `FDI_CONFORMANCE_CERTIFIED`. Threshold: **100%** (hard-fail safety).
- **`parameter_leak_detection`** — tests that OAC session variables (user-context parameters) and Fusion OAuth parameters are correctly scoped and cannot cross tenant boundaries. **Leak = automatic demotion.** Threshold: **100%**.
- **`hierarchy_fanout_detection`** — tests for multiplicative row-count joins in the semantic model. A detected fanout must be explained (intentional ragged hierarchy) or blocked. Threshold: **100%**.
- **`lifecycle_exclusion`** — verifies that FDI pipeline schedule artifacts and Data Replication configurations are excluded from the static conformance scope (they are Oracle-managed and cannot be validated offline). Threshold: **100%**.
- **`manual_review_honesty`** — the harness explicitly declares what it cannot automate. **This score is INVERTED** — a higher `manual_review_honesty` score means LESS was auto-approved. It is celebrated, not minimized. Threshold: **100%** (no unsafe auto-approval).

**Future (defined; scorer not yet wired — contribute 0 to the score until wired):**

- **`oac_connection_security`** — validates that no Connection artifact embeds plaintext credentials; checks ADW wallet freshness.
- **`idcs_role_propagation`** — tests that IDCS group → OAC application role mappings are complete and match the engagement's RBAC manifest.
- **`fdi_upgrade_compatibility`** — checks custom artifacts against Oracle's published FDI upgrade compatibility matrix for the next scheduled patch.
- **`subject_area_coverage`** — verifies that every subject area referenced in a workbook artifact has a corresponding conformance test run.
- **`data_residency_compliance`** — validates that all OCI endpoint URLs in connection artifacts point to the correct OCI region per the engagement's data residency declaration.

---

## CONTENT FUNDAMENTALS

The voice is **authoritative, evidence-backed, enterprise-safe, and direct**. The codebase reads like an internal pilot's manual; the UI must read the same way.

### Tone

- **Sober and confident.** "Certified static conformance." "OAC auth not validated." "Rollback handle available." "Manual approval required."
- **No hype.** Never use words like _seamless_, _magical_, _AI-powered_, _next-gen_, _revolutionary_, _effortless_.
- **Evidence over vibes.** Every status sentence implies a source. "Passed 9/9 measured categories on 2026-05-18 — see scorer manifest" is better than "Looking great!"
- **Plain language for risk.** "This template can reduce new-client onboarding from weeks to under an hour." "Live import not yet certified — promotion blocked." "Demote reason: parameter leak detected in fixture run."
- **No overclaiming.** When something is not yet validated, the UI must say so in the same sentence the feature appears. The "Not claimed yet" panel is a first-class UI surface.

### Casing & grammar

- **Sentence case** for almost everything: buttons, nav, table headers, modal titles, page titles. _"Run conformance suite"_ — not _"Run Conformance Suite"_.
- **TITLE-CASE-WITH-UNDERSCORES** only for readiness labels and other domain identifiers that come straight from the system. _`FDI_CONFORMANCE_CERTIFIED`_, _`OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED`_. These read as data, not prose — render them in mono.
- **kebab-case** for template ids and artifact files. _`practice-epic-cost-center`_, _`001_cost_center_master.sql`_.
- **Second person sparingly.** Prefer system-voice declarations ("Snapshot created", "Rollback handle issued") over "We snapshotted your environment". When addressing the operator, use _"you"_ in confirmations and gates: _"You are about to run a write on a production tenant. Continue?"_
- **No exclamation marks.** Ever. This is an audit tool.
- **No emoji.** Status is conveyed by typography, color, and icon glyphs only.
- **Numbers are precise.** _"9/9 measured"_, _"271 rows expected"_, _"SHA `7f3a…b21c`"_. Never round when an exact value is available.
- **Timestamps are absolute.** _"2026-05-18 14:02 UTC"_ — not _"a few minutes ago"_. Relative time is allowed as a secondary line under the absolute timestamp.

### Example copy

| Context | Yes | No |
|---|---|---|
| Status pill | `STATIC CONFORMANCE CERTIFIED` | Looking good! |
| Empty state | _"No engagements yet. Add a client to begin onboarding."_ | _"Let's get started! 🚀"_ |
| Destructive gate | _"You are about to apply 4 artifacts to `tenant_alpha` (production). Rollback handle will be issued. Continue?"_ | _"Apply now?"_ |
| Negative control passed | _"Caught: `concierge_basic_auth_idcs_bypass`. The harness refused the unsafe auth path."_ | _"Test failed (as expected)."_ |
| Roadmap feature | _"Living Twin simulation — preview only. Not certified for production decisions."_ | _"Coming soon!"_ |
| Promotion blocked | _"Cannot promote to `OAC_LIVE_API_READ_VALIDATED`: missing `list_catalog_objects_via_rest_succeeded` evidence."_ | _"Not ready yet."_ |

### Microcopy patterns

- **Verb-led buttons.** _"Run suite"_, _"Generate proof pack"_, _"Issue rollback handle"_, _"Promote rung"_, _"Demote with reason"_.
- **Evidence-first sentence.** Lead with the proof, end with the claim. _"9/9 measured categories passed → `FDI_CONFORMANCE_CERTIFIED`"_.
- **Refuse out loud.** When the system refuses, it says so. _"The harness refused to auto-approve this import: ambiguous classification. Reason: 3 objects matched both seeded and custom prefixes."_

---

## VISUAL FOUNDATIONS

The aesthetic is **enterprise flight deck**: deep canvas, surgical type, dense data, restrained accents. Closer to Bloomberg Terminal or air-traffic-control software than SaaS dashboard. Calm, precise, audit-grade. Restrained futuristic — no glow effects, no glassmorphism gradients, no playful AI motifs.

### Themes

Two themes ship together. Dark is default (this is a long-session operations tool — operators sit in it).

- **Deck Dark** — deep navy canvas. Primary surface for the command center, lab, harness, proof pack studio.
- **Brief Light** — high-contrast cool gray. Used for printable proof packs, certificates, and exports that go to clients and auditors.

### Colors

The palette is built on **deep navy + slate + graphite** with semantic accents. There is one brand accent — a restrained crimson called **Signal Red** — used for the brand mark, the most critical destructive gates, and not much else. Status colors carry their own meaning:

| Token | Hex | Meaning |
|---|---|---|
| `--canvas` | `#070D17` | Deepest background. The "void" behind everything. |
| `--surface-1` | `#0E1726` | Primary panel surface. |
| `--surface-2` | `#15203247` | Raised panel / drawer. |
| `--surface-3` | `#1B2840` | Hover / focus row. |
| `--border-strong` | `#26334D` | Default border, dividers. |
| `--border-soft` | `#1A2336` | Subtle separators. |
| `--fg-1` | `#E8ECF2` | Primary text. |
| `--fg-2` | `#A8B3C7` | Secondary text. |
| `--fg-3` | `#6B7894` | Tertiary / metadata. |
| `--fg-disabled` | `#3F4A60` | Disabled / placeholder. |
| `--signal-red` | `#C8341E` | Brand mark + critical destructive accent. Use sparingly. |
| `--cert-green` | `#3B9D6E` | Certified / passing / promoted. |
| `--warn-amber` | `#D89A1E` | Warning / manual review required. |
| `--sys-blue` | `#4A8DD8` | System state / informational / running. |
| `--negative-violet` | `#7A6BD8` | Negative control caught (proof of safety). |
| `--demote-rust` | `#A85E2E` | Demotion / rollback issued / regression. |

Status colors have a paired **tinted background** at ~12% alpha for pills, banners, and row highlights.

### Typography

Two families. No display font, no decorative weights.

- **Inter** — UI, body, headings. Weights 400 / 500 / 600 / 700. Tabular numerics enabled in tables and metrics (`font-feature-settings: "tnum" 1`).
- **JetBrains Mono** — readiness labels, template ids, SHA fingerprints, SQL snippets, evidence file paths, anything that is _data_, not _prose_. Weights 400 / 500 / 700.

> Inter and JetBrains Mono are loaded from Google Fonts (open-source, redistribution-safe). If the user wants Oracle Sans or a licensed alternative substituted in production, this is the single substitution point. **Flag this to the user when reviewing.**

Type ramp (px / line-height / weight / tracking):

| Token | Spec | Use |
|---|---|---|
| `--type-display` | 36 / 1.15 / 600 / −0.02em | Page title (rare) |
| `--type-h1` | 28 / 1.2 / 600 / −0.015em | Screen title |
| `--type-h2` | 20 / 1.3 / 600 / −0.01em | Section header |
| `--type-h3` | 16 / 1.4 / 600 / 0 | Card title |
| `--type-body` | 14 / 1.5 / 400 / 0 | Default body |
| `--type-body-strong` | 14 / 1.5 / 500 / 0 | Emphasised body |
| `--type-meta` | 12 / 1.4 / 400 / 0.01em | Metadata, captions |
| `--type-micro` | 11 / 1.3 / 500 / 0.06em | UPPERCASE eyebrows, status pills |
| `--type-mono` | 13 / 1.45 / 400 / 0 | Code, ids, SHAs |
| `--type-mono-strong` | 13 / 1.45 / 500 / 0 | Emphasised mono |
| `--type-metric` | 32 / 1.1 / 600 / −0.02em (tabular) | Big numbers on cards |

### Spacing & rhythm

4px base grid. Most layouts use multiples of 8.

`--space-0` 0 · `--space-1` 4 · `--space-2` 8 · `--space-3` 12 · `--space-4` 16 · `--space-5` 24 · `--space-6` 32 · `--space-7` 48 · `--space-8` 64 · `--space-9` 96.

### Corner radii

The product is grid-and-data-heavy, so radii are tight. Nothing is pill-rounded except small status chips.

- `--radius-0` 0 — full-bleed dividers, table cells
- `--radius-1` 2 — inputs, buttons, panels (default)
- `--radius-2` 4 — cards, drawers
- `--radius-3` 6 — modals, large containers
- `--radius-pill` 999 — only for small status pills (≤22px tall)

### Borders

Borders carry meaning. Hairline 1px is default; nothing thicker except focus rings.

- **Default** — `1px solid var(--border-soft)`
- **Strong** — `1px solid var(--border-strong)` for prominent cards
- **Focus ring** — `0 0 0 2px var(--sys-blue) inset` — never an outer glow
- **Status-bordered card** — 1px solid in the status color; the left edge gets a 3px solid bar in that same color (this is the only colored-left-border pattern, and only on **evidence cards** and **gate cards**).

### Shadows & elevation

The product is **mostly flat**. Elevation is conveyed by background lift (surface-1 → surface-2 → surface-3), not by shadow. Shadows exist only on overlays:

- `--shadow-overlay` — `0 12px 32px rgba(0, 0, 0, 0.45), 0 2px 6px rgba(0, 0, 0, 0.6)` — for modals, popovers
- `--shadow-toast` — `0 6px 18px rgba(0, 0, 0, 0.5)` — for toasts
- No drop shadows on cards, no inner shadows on inputs.

### Backgrounds

- Solid surfaces always. **No gradient backgrounds on panels.**
- One permitted gradient: a **scan-line texture** at 3% opacity on the deepest canvas, evoking a CRT/flight-deck without being kitsch. Optional, off by default.
- The Living Twin Preview area is the **only** screen allowed a subtle vignette — to signal "this is not the certified plane of the product".

### Animation

Movement is functional, not decorative.

- **Easing:** `cubic-bezier(0.2, 0, 0, 1)` (custom, "instrument needle"). Falls back to `ease-out`.
- **Durations:** `--motion-fast` 120ms (hover, focus), `--motion-base` 180ms (panels, drawers), `--motion-slow` 280ms (modals, page transitions). Nothing animates longer than 320ms.
- **No bounces, no springs, no slide-ins-from-offscreen.** Drawers fade + translate 8px. Modals fade + scale from 0.98.
- **Run-state animation:** the only continuous animation is a **2-segment progress sweeper** on running test suites — a 1.4s ease-in-out loop. It is the system's heartbeat.
- **Respect `prefers-reduced-motion`.** All movement collapses to opacity-only transitions.

### Hover & press states

- **Hover** — background lifts one surface step (e.g. `surface-1` → `surface-2`). Text does not change color. No underlines appear on hover for links inside dense tables; underlines only on inline-text links.
- **Press** — background drops to `surface-1`, transform `translateY(1px)`. No scale shrink.
- **Focus** — 2px inner ring in `--sys-blue`. Always visible on keyboard, suppressed on mouse via `:focus-visible`.
- **Selected** — `surface-3` background with a 2px left bar in `--sys-blue` (rows, list items).

### Transparency & blur

- **Backdrop blur** is allowed only on the modal scrim (`backdrop-filter: blur(2px)`) and the command palette overlay. Never on cards.
- **Tinted alpha overlays** (12% of the status color) carry the semantic meaning behind pills, banners, and selected-evidence rows.

### Layout primitives

- **Top app bar** — 56px tall, `--surface-1`, with a 1px bottom border in `--border-strong`. Holds environment switcher (left), command palette trigger (center), user/role (right).
- **Side rail** — 240px, collapsible to 56px. Sections: _Engagements, Lab, Harness, Registry, Deploy, Proof, Audit_.
- **Content frame** — max-width none; this is an operations tool, content should breathe at large resolutions. Inner padding 24px.
- **Drawer** — right-side, 480px or 720px. Used for **Evidence drawer**, **Audit lineage viewer**, **Artifact inspector**.
- **Command palette** — `⌘K`. Single global surface for "go to engagement", "run suite", "promote rung", "issue proof pack".

### Component patterns

- **Evidence card** — small card with a 3px left bar in the status color, a mono filename or SHA, a verb-led result line, a timestamp, and a "see source" link. **First-class object.** They appear everywhere.
- **Readiness rung pill** — pill containing the mono rung name + a 6px dot in the rung's category color (static / live / client). Always rendered in JetBrains Mono.
- **Gate card** — what's missing to promote. Lists evidence required vs evidence present. Promotion button is **disabled** until present == required, with the missing list as the tooltip.
- **Test-suite matrix** — dense table: rows = suites, columns = environments (dev / Oracle Free / OAC static / live). Cells show `pass / fail / warn / not-run` glyph + duration. Click a cell → opens the evidence drawer with the exact log file.
- **Dependency graph** — nodes for artifacts (DDL, grants, semantic, workbook), edges from `requires:`. Always topologically laid out. Clicking a node opens an inspector with lineage, owner, last validation, rollback impact, template eligibility.
- **Not-claimed panel** — always visible at the bottom of the proof pack. Lists explicitly what the product is **not** claiming. Every proof pack MUST include these non-claims **verbatim**, in addition to any engagement-specific items:
  - _This certificate does not assert compatibility with Oracle's next scheduled FDI upgrade patch._
  - _This certificate does not assert that custom extensions will survive FDI patch 25.R1 or later._
  - _This certificate does not replace Oracle's Cloud Readiness assessment._
  - _Static conformance (`OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED`) does not imply live OAC API validation._
  - _This tool is not affiliated with, endorsed by, or a product of Oracle Corporation._
- **Approval gate modal** — destructive action confirmations. Shows what will change, who is approving, what the rollback handle looks like, and asks for an explicit type-the-tenant-name confirmation for production writes.

### Imagery & illustration

- **No stock photography.** No illustrations. No 3D renders.
- The only "imagery" in the product is the **dependency graph**, the **readiness ladder visualization**, the **rollback timeline**, the **certificate seal**, and **inline diagrams** rendered as SVG from real data.
- The certificate seal is a wax-seal-inspired SVG with the SHA fingerprint embossed as the inscription — designed in `assets/certificate-seal.svg`.

### Chain of custody

Every proof pack SHA fingerprint is a hash of the **chain-of-custody block**, not just the report body. The block is rendered verbatim into the certificate and must contain all of the following fields:

| Field | Source | Example |
|---|---|---|
| `execution_principal` | IDCS user UPN or OCI user OCID of who ran the harness | `c.consultant@practice.com` |
| `execution_host` | OCI Compute instance OCID or IP (proves not run from a modified local dev env) | `ocid1.instance.oc1.iad.abc…` / `compute-01.practice.oci` |
| `target_tenant_url` | Full OAC service URL + OCI compartment OCID | `https://oax1111111111.analytics.ocp.oraclecloud.com` |
| `oci_compartment` | OCI compartment OCID | `ocid1.compartment.oc1..aaa…` |
| `harness_version` | Tagged git SHA of the harness at run time | `v0.9.4 · abc1234` |
| `scoring_engine_version` | Python scorer module version | `scorer_v2.py · def5678` |
| `run_timestamp` | ISO 8601 UTC | `2026-05-18T14:02:31Z` |
| `artifact_hashes` | SHA-256 of each individual artifact file at time of submission | array of `{ file, sha256 }` |

The **proof pack SHA fingerprint** is `SHA-256(canonical-JSON(chain_of_custody) || canonical-JSON(report_body))`. Changing any chain field invalidates the proof pack; the UI must surface this as a hard rejection (no soft warnings).

### Iconography

See [ICONOGRAPHY](#iconography).

---

## ICONOGRAPHY

Icons are **stroke-based, 1.5px stroke, 20px default**. They are sober and instrumental — closer to schematic symbols than friendly UI glyphs. Set is sourced from **[Lucide](https://lucide.dev)** (open source, MIT) via CDN, with a small set of **custom domain glyphs** for product-specific concepts (artifact kinds, readiness rungs, proof pack seal) shipped in `assets/icons/`.

### Usage rules

- **Default size:** 20px. Inline-with-text: 16px. Large feature icons: 24px. Never larger than 32px outside dedicated empty-state illustrations.
- **Color:** icons inherit `currentColor`. Never apply gradients, drop shadows, or filters to icons.
- **Stroke weight stays constant** even at small sizes — never use thicker variants at 24px.
- **No emoji.** Anywhere. Status is conveyed by typed glyph + color, not by emoji.
- **No unicode-as-icon** (e.g. ✓ ✗ ⚠). Use the real icon component.
- **No filled variants** unless the icon represents an active/selected toggle state. Filled = active.
- **Pair an icon with a label** in nav, buttons, and headers — icons alone are only allowed in toolbars and the side rail when collapsed (and there, with tooltips).

### Domain glyphs (custom)

These ship in `assets/icons/` and represent concepts not in Lucide:

- `artifact-ddl.svg` — physical DDL artifact
- `artifact-grants.svg` — grants & roles artifact
- `artifact-semantic.svg` — semantic model / `.smml` artifact
- `artifact-workbook.svg` — OAC workbook artifact
- `artifact-augmentation.svg` — augmentation overlay artifact
- `artifact-dataflow.svg` — OAC Data Flow artifact
- `artifact-dataset.svg` — OAC Dataset artifact
- `artifact-connection.svg` — OAC Connection artifact (credentials — always redacted)
- `artifact-subject-area.svg` — Subject Area artifact
- `rung-static.svg` — static / simulator rung
- `rung-live.svg` — live OAC rung
- `rung-client.svg` — client-tenant rung
- `proof-seal.svg` — certificate / proof pack seal
- `rollback-handle.svg` — rollback handle issued
- `negative-control.svg` — negative control caught

### CDN substitution flag

> The user's spec listed _"oracle-inspired-artifact-icons.svg"_ and _"readiness-ladder-icons.svg"_ as suggested assets but none were provided. The custom glyphs above are designed to slot in for them. The Lucide CDN substitution for the general icon set is a deliberate choice — flag it to the user if they want a custom set commissioned instead.

---

## Index

The root of this design system contains:

```
README.md                  ← you are here
SKILL.md                   ← skill manifest (cross-compatible with Claude Code skills)
colors_and_type.css        ← CSS variables for color + type tokens, semantic styles
fonts/                     ← (Inter, JetBrains Mono via @import — no local files)
assets/                    ← logo, certificate seal, custom domain icons
preview/                   ← design-system preview cards (registered for the Design System tab)
ui_kits/
  fdi-practice-os/         ← the full product UI kit
    index.html             ← interactive demo: command center → lab → harness → proof pack
    README.md              ← kit overview + component manifest
    *.jsx                  ← component files
```

### Quick links

- Visual foundations: see [VISUAL FOUNDATIONS](#visual-foundations) above.
- Content & voice: see [CONTENT FUNDAMENTALS](#content-fundamentals) above.
- Iconography: see [ICONOGRAPHY](#iconography) above.
- Live UI kit: open `ui_kits/fdi-practice-os/index.html` — it boots into the Engagement Command Center and you can click through to the Replication Lab, Conformance Harness, Readiness Ladder, Template Registry, Deploy flow, and Proof Pack Studio.

---

## Caveats & substitutions to confirm

- **Fonts** — Inter + JetBrains Mono via Google Fonts. If you want Oracle Sans / IBM Plex / Geist / Berkeley Mono instead, this is a one-line swap in `colors_and_type.css`.
- **Icon set** — Lucide via CDN + 11 custom domain glyphs. The custom glyphs are first-pass placeholders rendered to the system's vocabulary; commission proper artwork before client demos.
- **Logo** — the `fdi-practice-os-logo.svg` mark is original to this design system. No Oracle marks used.
- **Color** — the Signal Red accent (`#C8341E`) is deliberately **not** Oracle's red (`#F80000`). Adjust if a different relationship to Oracle's identity is desired.
- **Living Twin** — designed as a clearly-flagged preview surface. It is **not** wired to any real simulation engine.
