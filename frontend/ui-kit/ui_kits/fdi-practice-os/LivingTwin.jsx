/* LivingTwin.jsx — clearly-flagged preview surface
   In simulation mode: pinned banner, watermark overlay, SIM_ prefixes,
   completely-disabled Promote Rung control. */

function LivingTwin({ goTo, activeEng }) {
  const { ENGAGEMENTS } = window.FDIData;
  const eng = ENGAGEMENTS.find(e => e.id === activeEng);

  return (
    <>
      <SimBanner/>
      <SimWatermark/>

      <div className="page-head" style={{ position: 'relative', zIndex: 2 }}>
        <div>
          <div className="crumbs">roadmap › living-twin</div>
          <h1>Living Twin Preview</h1>
          <p className="sub">A what-if executive cockpit. Forward-looking surface — not certified for production decisions.</p>
        </div>
        <div className="actions">
          <Button kind="ghost" icon="evidence">Roadmap doc</Button>
          <Button kind="secondary" icon="play" disabled>Run scenario (preview)</Button>
          {/* Polish #13: Promote Rung must be completely disabled in sim mode — no onclick, no handler */}
          <button
            className="btn primary"
            disabled={true}
            aria-disabled="true"
            title="Promotion requires exit to a certified plane. Living Twin is simulation-only."
            style={{ opacity: 0.45, cursor: 'not-allowed', pointerEvents: 'none' }}
          >
            <Icon name="check" size={14}/>Promote rung (sim only)
          </button>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16, marginBottom: 16, position: 'relative', zIndex: 2 }}>
        <div className="panel padded">
          <div className="label-eyebrow" style={{ fontSize: 10.5, color: 'var(--fg-3)', letterSpacing: '0.08em', textTransform: 'uppercase' }}>Current-state read model</div>
          <div style={{ marginTop: 8, fontSize: 13, color: 'var(--fg-2)' }}>Sourced from the latest certified static conformance run. Refresh cadence: nightly.</div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, marginTop: 12 }}>
            <KvBlock k="Engagements" v={<span className="mono">SIM_ENGAGEMENTS · 6 active</span>} />
            <KvBlock k="Certified" v={<span style={{ color: 'var(--cert-green)' }}>4 / 6</span>} />
            <KvBlock k="Avg time to certified" v={<span className="mono">SIM_METRIC · 11.4 days</span>} />
            <KvBlock k="Avg artifacts per template" v={<span className="mono">SIM_METRIC · 4.5</span>} />
          </div>
        </div>

        <div className="panel padded" style={{ position: 'relative' }}>
          <div className="label-eyebrow" style={{ fontSize: 10.5, color: 'var(--fg-3)', letterSpacing: '0.08em', textTransform: 'uppercase' }}>Scenario branch (preview)</div>
          <div style={{ marginTop: 8, fontSize: 13, color: 'var(--fg-2)' }}>"What if we onboard 3 new healthcare clients next quarter, all on FDI 27.B?"</div>
          <div style={{ marginTop: 12, padding: 12, background: 'var(--surface-inset)', borderRadius: 4, border: '1px solid var(--border-soft)', display: 'grid', gridTemplateColumns: '1fr auto', gap: '6px 16px', fontSize: 13, alignItems: 'baseline' }}>
            <span style={{ color: 'var(--fg-3)' }}>Estimated time saved (vs hand-built)</span>
            <span className="mono" style={{ color: 'var(--cert-green)' }}>SIM_FORECAST · ~9 weeks</span>
            <span style={{ color: 'var(--fg-3)' }}>Templates reused</span>
            <span className="mono" style={{ color: 'var(--fg-1)' }}>SIM_FORECAST · 2 of 4 (50%)</span>
            <span style={{ color: 'var(--fg-3)' }}>Divergence warning</span>
            <span className="mono" style={{ color: 'var(--warn-amber)' }}>SIM_WARN · payor_dim shape may differ</span>
          </div>
        </div>
      </div>

      <div className="panel padded" style={{ position: 'relative', zIndex: 2 }}>
        <div className="label-eyebrow" style={{ fontSize: 10.5, color: 'var(--fg-3)', letterSpacing: '0.08em', textTransform: 'uppercase', marginBottom: 8 }}>Draft recommended actions (preview)</div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          {[
            ['SIM_ACTION_001 · Promote `practice-healthcare-payor-bridge` to dev-validated', 'Required before scenario branch can apply.', 'manual approval required'],
            ['SIM_ACTION_002 · Snapshot Tenant Charlie before next mutation run',           'Auto-rollback handle expiring in 18 hrs.',      'auto'],
            ['SIM_ACTION_003 · Re-run grant_rbac_safety on Tenant Alpha',                   'Warning observed on last Oracle Free pass.',    'manual approval required'],
          ].map(([t, d, kind], i) => (
            <div key={i} style={{ display: 'grid', gridTemplateColumns: '24px 1fr auto', alignItems: 'center', gap: 10, padding: '8px 10px', background: 'var(--surface-2)', borderRadius: 2, border: '1px solid var(--border-soft)' }}>
              <span style={{ width: 18, height: 18, borderRadius: '50%', background: 'var(--negative-violet)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}><Icon name="dot" size={10} style={{ color: '#fff' }}/></span>
              <div>
                <div className="mono" style={{ fontSize: 13, color: 'var(--fg-1)' }}>{t}</div>
                <div className="meta">{d}</div>
              </div>
              <Pill tone={kind === 'auto' ? 'sys' : 'warn'} dot={false}>{kind.toUpperCase()}</Pill>
            </div>
          ))}
        </div>
        <div style={{ marginTop: 12, padding: '10px 12px', background: 'var(--sim-banner-bg)', border: '1px solid var(--sim-banner-border)', borderRadius: 2, fontSize: 12.5, color: 'var(--warn-amber)' }}>
          <strong>None of these actions can be executed from this surface.</strong> Living Twin produces drafts only — promotion, deployment, and proof-pack generation require an exit to a certified plane.
        </div>
      </div>
    </>
  );
}

Object.assign(window, { LivingTwin });
