/* HarnessConsole.jsx — test suite matrix + run controls + evidence drawer */

function HarnessConsole({ goTo, activeEng }) {
  const { ENGAGEMENTS, SUITES, STATUS_GRID } = window.FDIData;
  const eng = ENGAGEMENTS.find(e => e.id === activeEng);
  const grid = STATUS_GRID[activeEng] || STATUS_GRID['eng-tenant-alpha'];
  const envs = ['DuckDB sim', 'Oracle Free 23ai', 'OAC static', 'OAC live'];

  const [tab, setTab] = React.useState('matrix');
  const [drawer, setDrawer] = React.useState(null);

  const measured = SUITES.filter(s => s.kind === 'classify');
  const future = SUITES.filter(s => s.kind === 'future');

  // run progress (fake)
  const passCount = measured.length * 3; // 9 suites x 3 first envs
  const ranCount = measured.length * 3;

  return (
    <>
      <div className="page-head">
        <div>
          <div className="crumbs">{eng?.name} · {eng?.tenant} › harness</div>
          <h1>Conformance Harness Console</h1>
          <p className="sub">9 measured categories · 5 future categories. Negative controls are first-class — they prove the harness has teeth.</p>
        </div>
        <div className="actions">
          <Button kind="ghost" icon="evidence">Open evidence drawer</Button>
          <Button kind="secondary" icon="rollback">Re-run failed</Button>
          <Button kind="primary" icon="play">Run all suites</Button>
        </div>
      </div>

      <div className="oci-bar">
        <OciBadge region="us-ashburn-1" compartment={`ocid1.compartment.oc1..aaa${eng?.tenant?.slice(-4) || '0000'}`} label={`${eng?.name} — conformance run`}/>
        <NetworkPathIndicator state="public" ms={142}/>
      </div>

      <div className="tabs">
        {['matrix', 'semantic', 'negative'].map(t => (
          <div key={t} className={`tab ${tab === t ? 'active' : ''}`} onClick={() => setTab(t)}>
            { ({ matrix: 'Test suite matrix', semantic: 'Semantic layer explorer', negative: 'Negative controls' })[t] }
          </div>
        ))}
      </div>

      {tab !== 'semantic' && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 12, marginBottom: 20 }}>
          <MetricTile eyebrow="Measured categories" value="9" delta="100% pass rate required" />
          <MetricTile eyebrow="Future categories" value="5" color="var(--fg-3)" delta="defined; scorer not yet wired" />
          <MetricTile eyebrow="Last full run" value="9/9 + 1 warn" color="var(--cert-green)" delta="2026-05-18 14:02 UTC · 1m 14s" />
          <MetricTile eyebrow="Negative controls caught" value="12" color="var(--negative-violet)" delta="harness refused 12 unsafe paths" />
        </div>
      )}

      {tab === 'matrix' && <MatrixView measured={SUITES.filter(s => s.kind === 'classify')} future={SUITES.filter(s => s.kind === 'future')} envs={envs} grid={grid} setDrawer={setDrawer}/>}
      {tab === 'semantic' && <SemanticLayerExplorer/>}
      {tab === 'negative' && <NegativeControlsPanel/>}

      {drawer && <EvidenceDrawer payload={drawer} onClose={() => setDrawer(null)} />}
    </>
  );
}

function NegativeControlsPanel() {
  const data = window.FDIData?.NEGATIVE_CONTROLS || [];
  const SEV_COLOR = { critical: 'var(--signal-red)', high: 'var(--warn-amber)', medium: 'var(--fg-3)' };
  if (!data.length) return null;
  return (
    <div className="panel padded">
      <PanelHead title="Negative controls — the harness refused" right={<span className="mono" style={{ fontSize: 11, color: 'var(--fg-3)' }}>{data.length} caught</span>}/>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginTop: 12 }}>
        {data.map(nc => (
          <div key={nc.id} className="preflight-line" style={{ borderLeft: `3px solid ${SEV_COLOR[nc.severity] || 'var(--fg-3)'}` }}>
            <Pill tone="neg" dot={true}>{nc.result}</Pill>
            <span style={{ fontSize: 13, color: 'var(--fg-1)' }}>{nc.label}</span>
            <span className="meta">{nc.detail}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function EvidenceDrawer({ payload, onClose }) {
  const { suite, env, status, t } = payload;
  return (
    <>
      <div className="drawer-mask" onClick={onClose}/>
      <aside className="drawer">
        <span className="x" onClick={onClose}><Icon name="x" size={14}/></span>
        <div>
          <div className="crumbs mono" style={{ fontSize: 11, color: 'var(--fg-3)' }}>harness › evidence</div>
          <h2 style={{ marginTop: 4 }}>{suite.id}</h2>
          <div className="meta" style={{ marginTop: 4 }}>{suite.desc}</div>
        </div>
        <div className="panel padded">
          <KV k="environment"    v={env} mono />
          <div style={{ height: 6 }}/>
          <KV k="status"         v={
            <Pill tone={status === 'pass' ? 'cert' : status === 'warn' ? 'warn' : status === 'fail' ? 'fail' : status === 'running' ? 'sys' : 'locked'}>
              {status.toUpperCase()} · {t}
            </Pill>
          } />
          <div style={{ height: 6 }}/>
          <KV k="threshold"      v={suite.kind === 'classify' ? '100% (hard-fail)' : 'future · 0% required'} />
          <div style={{ height: 6 }}/>
          <KV k="evidence file"  v="harness/tests/test_certify::test_full_suite" mono />
          <div style={{ height: 6 }}/>
          <KV k="started"        v="2026-05-18 14:02:01 UTC" mono />
          <div style={{ height: 6 }}/>
          <KV k="completed"      v="2026-05-18 14:02:03 UTC" mono />
        </div>
        <div className="panel padded">
          <div className="label-eyebrow" style={{ fontSize: 10.5, color: 'var(--fg-3)', letterSpacing: '0.08em', textTransform: 'uppercase', marginBottom: 8 }}>What this suite tests</div>
          <p style={{ fontSize: 13, color: 'var(--fg-2)', margin: 0 }}>The harness loads the tenant fixture, runs the classifier, and asserts that {suite.id.replace(/_/g, ' ')} matches the threshold for the {env} environment.</p>
        </div>
        <div className="panel padded">
          <div className="label-eyebrow" style={{ fontSize: 10.5, color: 'var(--fg-3)', letterSpacing: '0.08em', textTransform: 'uppercase', marginBottom: 8 }}>Why it matters</div>
          <p style={{ fontSize: 13, color: 'var(--fg-2)', margin: 0 }}>A failure here would block promotion to <span className="mono" style={{ color: 'var(--fg-1)' }}>FDI_CONFORMANCE_CERTIFIED</span> and trigger automatic demotion of any engagement currently claiming it.</p>
        </div>
        <div className="panel padded">
          <div className="label-eyebrow" style={{ fontSize: 10.5, color: 'var(--fg-3)', letterSpacing: '0.08em', textTransform: 'uppercase', marginBottom: 8 }}>Run output</div>
          <pre style={{ background: 'var(--surface-inset)', borderRadius: 2, padding: 10, margin: 0, fontFamily: 'var(--font-mono)', fontSize: 11.5, color: 'var(--fg-2)', maxHeight: 200, overflow: 'auto' }}>{`[14:02:01] loading fixture: healthcare_01 + manufacturing_01 + insurance_01
[14:02:01] scoring ${suite.id}…
[14:02:02]   measured: ${suite.id} = ${status === 'pass' ? '100.0%' : status === 'warn' ? '97.5%' : '—'}
[14:02:02]   threshold: ${suite.kind === 'classify' ? '100.0%' : 'n/a (future)'}
[14:02:03]   result: ${status.toUpperCase()}
[14:02:03] writing evidence → fdi-conformance-lab/expected/${suite.id}.json
[14:02:03] SHA: 7f3a91c4b21cd041e9...`}</pre>
        </div>
      </aside>
    </>
  );
}

Object.assign(window, { HarnessConsole, NegativeControlsPanel, EvidenceDrawer, MatrixView, SemanticLayerExplorer });

// ─────────────────────────────────────────────────────────────────────
// MatrixView — extracted; adds the 5th FDI-MANAGED column
// ─────────────────────────────────────────────────────────────────────
function MatrixView({ measured, future, envs, grid, setDrawer }) {
  return (
    <>
      <PanelHead title="Measured categories (scorer-wired)" right={<span className="mono">9 suites × 5 environments</span>} />
      <div className="matrix with-fdi" style={{ marginBottom: 24 }}>
        <div className="h">Suite</div>
        {envs.map(e => <div key={e} className="h">{e}</div>)}
        <div className="h fdi-managed">FDI-MANAGED · read only</div>
        {measured.map(s => (
          <React.Fragment key={s.id}>
            <div className="c name" title={s.desc}>{s.id}</div>
            {(grid[s.id] || ['nr:—','nr:—','nr:—','nr:—']).map((cellSpec, i) => {
              const [status, t] = cellSpec.split(':');
              return <div key={i} className={`c cell ${status}`} onClick={() => setDrawer({ suite: s, env: envs[i], status, t })}>
                <span className="dot" /><span className="t">{t}</span>
              </div>;
            })}
            <div className="c cell ro" title="Oracle-managed partition — write blocked by harness">
              <span className="dot"/><span className="t">READ ONLY — write blocked</span>
            </div>
          </React.Fragment>
        ))}
      </div>

      <PanelHead title="Future categories (defined; not yet wired)" right={<span className="mono">5 suites · contribute 0 to score</span>} />
      <div className="matrix with-fdi" style={{ marginBottom: 24 }}>
        <div className="h">Suite</div>
        {envs.map(e => <div key={e} className="h">{e}</div>)}
        <div className="h fdi-managed">FDI-MANAGED · read only</div>
        {future.map(s => (
          <React.Fragment key={s.id}>
            <div className="c name" title={s.desc} style={{ color: 'var(--fg-3)' }}>{s.id}</div>
            {(grid[s.id] || ['nr:—','nr:—','nr:—','nr:—']).map((cellSpec, i) => {
              const [status, t] = cellSpec.split(':');
              return <div key={i} className={`c cell ${status}`} onClick={() => setDrawer({ suite: s, env: envs[i], status, t })}>
                <span className="dot" /><span className="t">{t}</span>
              </div>;
            })}
            <div className="c cell ro"><span className="dot"/><span className="t">READ ONLY — write blocked</span></div>
          </React.Fragment>
        ))}
      </div>
    </>
  );
}

// ─────────────────────────────────────────────────────────────────────
// SemanticLayerExplorer — three-layer read-only view (Physical / Business Model / Presentation)
// ─────────────────────────────────────────────────────────────────────
function SemanticLayerExplorer() {
  const [open, setOpen] = React.useState({ physical: false, model: true, presentation: false });
  const toggle = (k) => setOpen(o => ({ ...o, [k]: !o[k] }));

  return (
    <div>
      <div className="oci-bar" style={{ marginTop: 0, marginBottom: 14 }}>
        <span className="micro" style={{ color: 'var(--fg-3)' }}>Semantic model</span>
        <span className="mono" style={{ color: 'var(--fg-1)', fontSize: 12.5 }}>model.smml.json · v2.1</span>
        <PlaneIndicator plane="PLANE_STATIC"/>
        <span style={{ marginLeft: 'auto' }}><Pill tone="cert">FDI_CONFORMANCE_CERTIFIED</Pill></span>
      </div>

      {/* PHYSICAL */}
      <div className="slx-panel">
        <div className="slx-head" onClick={() => toggle('physical')}>
          <h4>Physical layer · 4 tables mapped</h4>
          <div className="right">
            <span className="mono">read only</span>
            <Icon name={open.physical ? 'chev-d' : 'chev-r'} size={12}/>
          </div>
        </div>
        {open.physical && (
          <div className="slx-body">
            <div className="slx-row" style={{ fontSize: 10.5, color: 'var(--fg-3)', letterSpacing: '0.06em', textTransform: 'uppercase' }}>
              <span>table</span><span>row count</span><span>last validated</span><span>join key</span>
            </div>
            {[
              { name: 'W_COST_CENTER_D',   rows: 271,    when: '2026-05-18 14:02 UTC', key: 'COST_CENTER_ID' },
              { name: 'W_GL_BALANCE_F',    rows: 8624,   when: '2026-05-18 14:02 UTC', key: 'COST_CENTER_ID, PERIOD_ID, LEGAL_ENTITY_ID' },
              { name: 'W_LEGAL_ENTITY_D',  rows: 14,     when: '2026-05-18 14:02 UTC', key: 'LEGAL_ENTITY_ID' },
              { name: 'W_PERIOD_D',        rows: 96,     when: '2026-05-18 14:02 UTC', key: 'PERIOD_ID' },
            ].map(t => (
              <div key={t.name} className="slx-row">
                <span className="mono">{t.name}</span>
                <span className="mono" style={{ color: 'var(--fg-2)' }}>{t.rows.toLocaleString()}</span>
                <span className="mono" style={{ color: 'var(--fg-3)' }}>{t.when}</span>
                <span className="mono" style={{ color: 'var(--fg-2)' }}>{t.key}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* BUSINESS MODEL */}
      <div className="slx-panel">
        <div className="slx-head" onClick={() => toggle('model')}>
          <h4>Business model layer · 1 logical fact · 3 logical dimensions</h4>
          <div className="right">
            <span className="mono">grain asserted</span>
            <Icon name={open.model ? 'chev-d' : 'chev-r'} size={12}/>
          </div>
        </div>
        {open.model && (
          <div className="slx-body">
            <div style={{ marginBottom: 14 }}>
              <span className="micro" style={{ color: 'var(--fg-3)', letterSpacing: '0.08em', textTransform: 'uppercase' }}>Logical fact</span>
              <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--fg-1)', marginTop: 2 }}>GL Balance Fact</div>
              <div className="meta">3 logical dimensions · Cost Center Dim · Period Dim · Legal Entity Dim</div>
            </div>

            <div className="micro" style={{ color: 'var(--fg-3)', letterSpacing: '0.08em', textTransform: 'uppercase', marginBottom: 6 }}>Join assertions</div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              <div className="slx-join">
                <span style={{ color: 'var(--fg-2)' }}>Cost Center Dim ON </span>
                <span className="key">W_COST_CENTER_D.COST_CENTER_ID</span>
                <span style={{ color: 'var(--fg-2)' }}> = </span>
                <span className="key">W_GL_BALANCE_F.COST_CENTER_ID</span>
                <div style={{ marginTop: 4, color: 'var(--fg-3)' }}>· Cardinality: N:1 · Fanout: None detected</div>
              </div>
              <div className="slx-join">
                <span style={{ color: 'var(--fg-2)' }}>Period Dim ON </span>
                <span className="key">W_PERIOD_D.PERIOD_ID</span>
                <span style={{ color: 'var(--fg-2)' }}> = </span>
                <span className="key">W_GL_BALANCE_F.PERIOD_ID</span>
                <div style={{ marginTop: 4, color: 'var(--fg-3)' }}>· Cardinality: N:1 · Fanout: None detected</div>
              </div>
              <div className="slx-join">
                <span style={{ color: 'var(--fg-2)' }}>Legal Entity Dim ON </span>
                <span className="key">W_LEGAL_ENTITY_D.LEGAL_ENTITY_ID</span>
                <span style={{ color: 'var(--fg-2)' }}> = </span>
                <span className="key">W_GL_BALANCE_F.LEGAL_ENTITY_ID</span>
                <div style={{ marginTop: 4, color: 'var(--fg-3)' }}>· Cardinality: N:1 · Fanout: None detected</div>
              </div>
            </div>

            <div className="slx-grain">
              <strong style={{ marginRight: 6, letterSpacing: '0.04em' }}>GRAIN ASSERTED</strong>
              GL Balance Fact grain: <span className="mono">COST_CENTER × PERIOD × LEDGER</span> — asserted 2026-05-18 ·{' '}
              <span className="mono">FDI_CONFORMANCE_CERTIFIED</span> evidence gate satisfied
            </div>
          </div>
        )}
      </div>

      {/* PRESENTATION */}
      <div className="slx-panel">
        <div className="slx-head" onClick={() => toggle('presentation')}>
          <h4>Presentation layer · 1 subject area</h4>
          <div className="right">
            <PlaneIndicator plane="PLANE_FDI_MANAGED"/>
            <Icon name={open.presentation ? 'chev-d' : 'chev-r'} size={12}/>
          </div>
        </div>
        {open.presentation && (
          <div className="slx-body">
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 }}>
              <div>
                <div style={{ fontSize: 14, fontWeight: 600 }}>Cost Center Analytics</div>
                <div className="meta">Subject area · Oracle-managed</div>
              </div>
              <Pill tone="demote">ORACLE-MANAGED — read only</Pill>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 10 }}>
              {[['Measures', 3], ['Dimensions', 4], ['Hierarchies', 2]].map(([k, n]) => (
                <div key={k} style={{ padding: 10, background: 'var(--surface-inset)', borderRadius: 2, border: '1px solid var(--border-soft)' }}>
                  <div className="micro" style={{ color: 'var(--fg-3)' }}>{k}</div>
                  <div className="metric" style={{ fontSize: 20, marginTop: 2 }}>{n}</div>
                </div>
              ))}
            </div>
            <div style={{ marginTop: 10, padding: 10, background: 'rgba(168,94,46,0.08)', border: '1px solid rgba(168,94,46,0.3)', borderRadius: 2, fontSize: 12.5, color: 'var(--plane-fdi-managed)' }}>
              <strong>Cannot promote write actions to this subject area.</strong> Raise an Oracle SR for changes to Oracle-managed content.
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
