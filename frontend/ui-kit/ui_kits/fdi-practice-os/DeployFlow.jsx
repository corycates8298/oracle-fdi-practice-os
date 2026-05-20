/* DeployFlow.jsx — pre-flight → snapshot → apply → validate → proof / rollback */

function DeployFlow({ goTo, activeEng }) {
  const { ENGAGEMENTS, PREFLIGHT_STEPS, SNAPSHOTS } = window.FDIData;
  const eng = ENGAGEMENTS.find(e => e.id === activeEng);
  const [phase, setPhase] = React.useState('preflight');
  const [modal, setModal] = React.useState(false);
  const [tab, setTab] = React.useState('plan');

  return (
    <>
      <div className="page-head">
        <div>
          <div className="crumbs">{eng?.name} · {eng?.tenant} › deploy</div>
          <h1>Deploy / Validate / Rollback</h1>
          <p className="sub">Controlled mission. Pre-flight → snapshot → apply → validate → signed report. Rollback handle issued before any write.</p>
        </div>
        <div className="actions">
          <Button kind="ghost" icon="audit" onClick={() => goTo('audit')}>Audit log</Button>
          <Button kind="secondary" icon="rollback">Issue rollback (snap_a7c2)</Button>
          <Button kind="destructive" icon="deploy" onClick={() => setModal(true)}>Apply to {eng?.env}</Button>
        </div>
      </div>

      <div className="oci-bar">
        <OciBadge region="us-ashburn-1" compartment={`ocid1.compartment.oc1..aaa${eng?.tenant?.slice(-4)}`} label={`${eng?.name} — deploy plane`}/>
        <PlaneIndicator plane={eng?.env === 'prod' ? 'PLANE_PROD' : 'PLANE_DEV'}/>
        <NetworkPathIndicator state="public" ms={142}/>
      </div>

      <div className="tabs">
        {['plan', 'snapshots', 'rollback'].map(t => (
          <div key={t} className={`tab ${tab === t ? 'active' : ''}`} onClick={() => setTab(t)}>
            { ({ plan: 'Pre-flight plan', snapshots: `Snapshot registry (${SNAPSHOTS.length})`, rollback: 'Rollback timeline' })[t] }
          </div>
        ))}
      </div>

      {tab === 'plan' && <PlanView eng={eng}/>}
      {tab === 'snapshots' && <SnapshotRegistry/>}
      {tab === 'rollback' && <RollbackTimelineFull/>}

      {modal && <ApprovalGate eng={eng} onCancel={() => setModal(false)} />}
    </>
  );
}

function PlanView({ eng }) {
  const { PREFLIGHT_STEPS } = window.FDIData;
  return (
    <>
      {/* Plan summary */}
      <div className="panel padded" style={{ marginBottom: 20, display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: 20 }}>
        <KvBlock k="Template" v={<span className="mono">practice-epic-cost-center · v1.2.0</span>} />
        <KvBlock k="Target" v={<span className="mono">{eng?.tenant} ({eng?.env})</span>} />
        <KvBlock k="Artifacts" v={<>4 files <span style={{ color: 'var(--fg-3)' }}>(topo-sorted)</span></>} />
        <KvBlock k="Snapshot" v={<span className="mono">snap_a7c2 · 12.4 MB</span>} />
        <KvBlock k="Rollback handle" v={<span className="mono">will issue on apply</span>} />
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 20 }}>
        <div className="panel">
          <PanelHead title="Pre-flight checklist" right={<Pill tone="warn">7 / 8 — 1 warning</Pill>} />
          <div className="preflight">
            {PREFLIGHT_STEPS.map((s, i) => (
              <div key={i} className="item">
                <span className={`ico ${s.status}`}>
                  {s.status === 'pass' && <Icon name="check" size={10} style={{ color: '#fff' }}/>}
                </span>
                <div>
                  <div className="label">{s.label}</div>
                  <div className="meta">{s.meta}</div>
                </div>
                <Pill tone={({ pass: 'cert', warn: 'warn', fail: 'fail', running: 'sys', nr: 'locked' })[s.status]} dot={false}>{s.status.toUpperCase()}</Pill>
              </div>
            ))}
          </div>
        </div>

        <div className="panel">
          <PanelHead title="Rollback timeline" right={<span className="mono" style={{ fontSize: 11 }}>{eng?.tenant}</span>} />
          <div style={{ padding: '12px 14px' }}>
            <RollbackTimelineInner/>
          </div>
          <div style={{ padding: '0 14px 14px' }}>
            <Button kind="cert" icon="proof">Generate signed proof pack</Button>
          </div>
        </div>
      </div>
    </>
  );
}

function RollbackTimelineInner() {
  return (
    <div className="timeline">
      <div className="tl-item">
        <span className="dotmark" style={{ background: 'var(--sys-blue)' }}/>
        <div><span className="t">Snapshot created</span><div className="m">oax1111111111 · snap_a7c2 · 12.4 MB</div></div>
        <span className="when">14:00:12 UTC</span>
      </div>
      <div className="tl-item">
        <span className="dotmark" style={{ background: 'var(--cert-green)' }}/>
        <div><span className="t">Pre-flight passed</span><div className="m">7 of 8 checks · 1 warning within tolerance</div></div>
        <span className="when">14:00:48 UTC</span>
      </div>
      <div className="tl-item">
        <span className="dotmark" style={{ background: 'var(--cert-green)' }}/>
        <div><span className="t">Apply complete</span><div className="m">4 artifacts · 271 rows asserted · rb_2d9f issued</div></div>
        <span className="when">14:02:01 UTC</span>
      </div>
      <div className="tl-item">
        <span className="dotmark" style={{ background: 'var(--warn-amber)' }}/>
        <div><span className="t">Validation warn</span><div className="m">row-count 269 vs expected ≥271 · 0.5% tolerance</div></div>
        <span className="when">14:02:18 UTC</span>
      </div>
      <div className="tl-item">
        <span className="dotmark" style={{ background: 'var(--surface-3)', border: '2px solid var(--border-strong)' }}/>
        <div><span className="t" style={{ color: 'var(--fg-3)' }}>Awaiting proof pack generation</span><div className="m">eligible — review warnings before signing</div></div>
        <span className="when">—</span>
      </div>
    </div>
  );
}

function RollbackTimelineFull() {
  return (
    <div className="panel padded">
      <RollbackTimelineInner/>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────
// SnapshotRegistry — 3-tier rollback classification
// ─────────────────────────────────────────────────────────────────────
function SnapshotRegistry() {
  const { SNAPSHOTS } = window.FDIData;
  return (
    <div className="panel" style={{ overflow: 'hidden' }}>
      <PanelHead title={`OAC snapshot registry · ${SNAPSHOTS.length} snapshots · linked to harness runs`} right={<span className="mono">3 rollback classes</span>}/>
      <div className="snap-table">
        <div className="snap-head">Snapshot ID</div>
        <div className="snap-head">Harness run</div>
        <div className="snap-head">Created</div>
        <div className="snap-head">Plane</div>
        <div className="snap-head">Rollback window</div>
        <div className="snap-head">Action</div>
        {SNAPSHOTS.map(s => (
          <React.Fragment key={s.id}>
            <div className={`snap-row ${s.status === 'EXPIRED' ? 'expired' : ''}`}><span className="mono" style={{ color: 'var(--fg-1)' }}>{s.id}</span></div>
            <div className={`snap-row ${s.status === 'EXPIRED' ? 'expired' : ''}`}><span className="mono" style={{ color: 'var(--fg-2)' }}>{s.runId}</span></div>
            <div className={`snap-row ${s.status === 'EXPIRED' ? 'expired' : ''}`}><span className="mono" style={{ color: 'var(--fg-3)', fontSize: 11.5 }}>{s.when}</span></div>
            <div className={`snap-row ${s.status === 'EXPIRED' ? 'expired' : ''}`}><PlaneIndicator plane={s.plane}/></div>
            <div className={`snap-row ${s.status === 'EXPIRED' ? 'expired' : ''}`}><span className="mono" style={{ color: s.statusKind === 'cert' ? 'var(--cert-green)' : s.statusKind === 'warn' ? 'var(--warn-amber)' : 'var(--fg-3)' }}>{s.remaining}</span></div>
            <div className={`snap-row ${s.status === 'EXPIRED' ? 'expired' : ''}`}>
              <div className="snap-actions">
                {s.kind === 'HARNESS_ROLLBACK_AVAILABLE' && s.status !== 'EXPIRED' && (
                  <button className="btn cert tiny" style={{ borderRadius: 'var(--radius-2)' }}><Icon name="rollback" size={11}/>Restore snapshot</button>
                )}
                {s.kind === 'HARNESS_ROLLBACK_AVAILABLE' && s.status === 'EXPIRED' && (
                  <span className="mono" style={{ color: 'var(--fg-3)', fontSize: 11 }}>EXPIRED</span>
                )}
                {s.kind === 'OAC_SNAPSHOT_REQUIRED' && (
                  <a className="btn ghost tiny" href="#" onClick={(e) => e.preventDefault()}><Icon name="arrow-r" size={11}/>Open OAC admin</a>
                )}
                {s.kind === 'ORACLE_SR_REQUIRED' && (
                  <button className="btn tiny" style={{ background: 'var(--warn-amber)', color: '#fff', borderColor: 'var(--warn-amber)' }}><Icon name="shield" size={11}/>Contact Oracle Support</button>
                )}
              </div>
            </div>
          </React.Fragment>
        ))}
      </div>
      <div style={{ padding: '14px 16px', borderTop: '1px solid var(--border-soft)', display: 'flex', gap: 16, flexWrap: 'wrap', fontSize: 12, color: 'var(--fg-3)' }}>
        <span><span style={{ display: 'inline-block', width: 8, height: 8, borderRadius: '50%', background: 'var(--cert-green)', marginRight: 6 }}/><strong style={{ color: 'var(--fg-2)' }}>HARNESS_ROLLBACK_AVAILABLE</strong> — harness-issued snapshot, restore in one click.</span>
        <span><span style={{ display: 'inline-block', width: 8, height: 8, borderRadius: '50%', background: 'var(--sys-blue)', marginRight: 6 }}/><strong style={{ color: 'var(--fg-2)' }}>OAC_SNAPSHOT_REQUIRED</strong> — must restore via OAC console.</span>
        <span><span style={{ display: 'inline-block', width: 8, height: 8, borderRadius: '50%', background: 'var(--warn-amber)', marginRight: 6 }}/><strong style={{ color: 'var(--fg-2)' }}>ORACLE_SR_REQUIRED</strong> — Oracle-managed plane; Oracle Support required.</span>
      </div>
    </div>
  );
}

function KvBlock({ k, v }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
      <span className="label-eyebrow" style={{ fontSize: 10.5, fontWeight: 500, letterSpacing: '0.08em', textTransform: 'uppercase', color: 'var(--fg-3)' }}>{k}</span>
      <span style={{ fontSize: 13, color: 'var(--fg-1)' }}>{v}</span>
    </div>
  );
}

function ApprovalGate({ eng, onCancel }) {
  const tenantName = eng?.name || 'tenant';
  const [confirmText, setConfirmText] = React.useState('');
  const confirmed = confirmText === tenantName;
  const planeForEng = eng?.env === 'prod' ? 'PLANE_PROD' : 'PLANE_DEV';
  return (
    <div className="modal-mask" onClick={onCancel}>
      <div
        className="modal"
        onClick={(e) => e.stopPropagation()}
        style={{ width: 640 }}
        role="dialog"
        aria-modal="true"
        aria-labelledby="approval-gate-title"
        onKeyDown={(e) => {
          if (e.key !== 'Tab') return;
          const focusable = e.currentTarget.querySelectorAll('button, input, [tabindex]:not([tabindex="-1"])');
          if (!focusable.length) return;
          const first = focusable[0];
          const last = focusable[focusable.length - 1];
          if (e.shiftKey) {
            if (document.activeElement === first) { e.preventDefault(); last.focus(); }
          } else {
            if (document.activeElement === last) { e.preventDefault(); first.focus(); }
          }
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 10 }}>
          <Pill tone="fail">APPROVAL REQUIRED</Pill>
          <span style={{ marginLeft: 'auto' }}><Icon name="x" size={14} style={{ color: 'var(--fg-3)', cursor: 'pointer' }} onClick={onCancel}/></span>
        </div>
        <h3 id="approval-gate-title">Apply 4 artifacts to {eng?.env}</h3>
        <p style={{ fontSize: 13, color: 'var(--fg-2)', margin: '4px 0 12px' }}>
          You are about to write <span className="mono" style={{ color: 'var(--fg-1)' }}>4 artifacts</span> to <span className="mono" style={{ color: 'var(--signal-red)' }}>{eng?.tenant} ({eng?.env})</span>.
          A rollback handle (<span className="mono" style={{ color: 'var(--fg-1)' }}>rb_pending</span>) will be issued before any write. Dual approval will be logged.
        </p>

        <BlastRadiusPanel
          plane={planeForEng}
          snapshot="snap_20260518_140201 (will issue on apply)"
          rows={[
            { id: 'SEMANTIC_MODEL_REPLACE', sev: 'CRITICAL',
              desc: "Replaces semantic model v2.1 → v2.2. All 14 workbooks consuming subject area 'Cost Center Analytics' will reload on next user query." },
            { id: 'GRANTS_REPLACE', sev: 'CRITICAL',
              desc: 'Drops and recreates grants for 3 IDCS groups. Current OAC users will lose access for ~90 seconds during grant propagation.' },
            { id: 'WORKBOOK_REFRESH', sev: 'MEDIUM',
              desc: 'Two dependent workbooks (wb_costcenter_overview, wb_costcenter_variance) will be force-refreshed.' },
            { id: 'ADW_DDL_FORWARD', sev: 'HIGH',
              desc: 'Adds 3 columns to W_GL_BALANCE_F. Existing rows untouched; downstream Data Flows revalidated.' },
          ]}
        />

        <div className="gate-confirm">
          <p className="gate-confirm-label">
            Type <strong className="mono">{tenantName}</strong> to confirm you have reviewed the blast radius above.
          </p>
          <input
            className="gate-confirm-input"
            type="text"
            value={confirmText}
            onChange={e => setConfirmText(e.target.value)}
            placeholder={tenantName}
            autoComplete="off"
            spellCheck={false}
            data-lpignore="true"
          />
        </div>

        <div style={{ background: 'var(--surface-inset)', border: '1px solid var(--border-soft)', borderRadius: 2, padding: '10px 12px', marginTop: 12, fontSize: 12.5, color: 'var(--fg-2)' }}>
          The harness <span style={{ color: 'var(--negative-violet)' }}>refused to auto-approve</span> this apply because:
          <ul style={{ margin: '6px 0 0', paddingLeft: 18 }}>
            <li>tenant <span className="mono" style={{ color: 'var(--fg-1)' }}>{eng?.tenant}</span> is at risk level <span className="mono" style={{ color: 'var(--fg-1)' }}>{eng?.deployRisk}</span></li>
            <li>1 pre-flight warning is unresolved</li>
            <li>dual approval not yet logged</li>
          </ul>
        </div>
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 14 }}>
          <Button kind="ghost" onClick={onCancel}>Cancel</Button>
          <Button kind="destructive" icon="deploy" disabled={!confirmed}>{confirmed ? `Apply to ${eng?.env}` : `Type “${tenantName}” to enable`}</Button>
        </div>
      </div>
    </div>
  );
}

Object.assign(window, { DeployFlow, ApprovalGate, KvBlock, PlanView, RollbackTimelineInner, RollbackTimelineFull, SnapshotRegistry });
