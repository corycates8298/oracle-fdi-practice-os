# FDI Practice OS — UI Kit

Pixel-fidelity recreation of the FDI Replication / FDI Practice OS GUI. Boots into the Engagement Command Center; navigate through the side rail or by clicking into an engagement card.

## Run

Open `index.html` in a browser (or via the preview pane). Everything is React + Babel-in-browser. No build step.

## Files

| File | Purpose |
|---|---|
| `index.html` | Entry — boots the app shell and routes the active screen |
| `styles.css` | Component styles (in addition to the root `colors_and_type.css`) |
| `data.jsx` | Mock engagement / suite / template data shared across screens |
| `primitives.jsx` | `StatusPill`, `RungPill`, `Button`, `EvidenceCard`, `MetricTile`, `Icon` |
| `AppShell.jsx` | Top app bar + collapsible side rail + screen router |
| `CommandCenter.jsx` | Engagement portfolio grid |
| `ReplicationLab.jsx` | Artifact dependency graph + inspector |
| `HarnessConsole.jsx` | Test-suite matrix + run controls |
| `ReadinessLadder.jsx` | 12-rung vertical ladder with gates |
| `TemplateRegistry.jsx` | Export-as-template registry (marketplace-style) |
| `DeployFlow.jsx` | Pre-flight → snapshot → apply → validate → proof / rollback |
| `ProofPackStudio.jsx` | Certificate seal + scorer manifest + not-claimed panel |
| `LivingTwin.jsx` | Roadmap-flagged preview surface |

## Components covered

- App shell: top bar, side rail (expanded / collapsed), command-palette trigger
- Engagement cards with readiness pill + suite counts + warnings
- Readiness ladder pill + full ladder
- Status pills (cert / warn / fail / sys / neg / demote / locked)
- Evidence card (passed / caught / failed variants)
- Gate card (promotion-blocked)
- Test-suite matrix
- Dependency graph (SVG, real topo layout)
- Artifact inspector drawer
- Pre-flight checklist
- Rollback timeline
- Certificate seal
- Not-claimed panel
- Approval gate modal
- Living Twin preview banner

## What this kit does NOT do

- Run real tests. The matrix and graph are populated from `data.jsx`.
- Talk to Oracle, OAC, or any backend. There is no fetch.
- Persist state across reloads. The active engagement and screen reset.

This is a UI kit, not a runtime. For the actual harness, see the parent repo.
