/* AuditLog.jsx — immutable audit log viewer with filters + SIEM export */

function AuditLog({ goTo, activeEng }) {
  const { ENGAGEMENTS, AUDIT_ROWS } = window.FDIData;
  const eng = ENGAGEMENTS.find(e => e.id === activeEng);
  const [filter, setFilter] = React.useState({ actor: 'all', action: 'all', outcome: 'all' });
  const [selected, setSelected] = React.useState(null);

  const filtered = AUDIT_ROWS.filter(r =>
    (filter.actor === 'all' || r.actor === filter.actor) &&
    (filter.action === 'all' || r.action === filter.action) &&
    (filter.outcome === 'all' || r.outcomeKind === filter.outcome));

  const actors = ['all', ...new Set(AUDIT_ROWS.map(r => r.actor))];
  const actions = ['all', ...new Set(AUDIT_ROWS.map(r => r.action))];

  return (
    <>
      <div className="page-head">
        <div>
          <div className="crumbs">{eng?.name} · {eng?.tenant} › audit</div>
          <h1>Audit log <span style={{ fontSize: 14, fontWeight: 500, color: 'var(--fg-3)', letterSpacing: 0, marginLeft: 8 }}>immutable · {AUDIT_ROWS.length} entries · filtered: last 7 days</span></h1>
          <p className="sub">Every action by every actor — including the harness itself — recorded with timestamp, host, target, and outcome. Lines cannot be edited or removed.</p>
        </div>
        <div className="actions">
          <Button kind="ghost" icon="rollback">Refresh</Button>
          <Button kind="primary" icon="evidence" onClick={() => {
            const blob = new Blob([JSON.stringify(window.FDIData.AUDIT_ROWS, null, 2)], { type: 'application/json' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `audit-export-${new Date().toISOString().slice(0,10)}.json`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
          }}>Export to SIEM (JSON)</Button>
        </div>
      </div>

      {/* filter bar */}
      <div className="audit-filters">
        <div className="afilt">
          <span className="micro" style={{ color: 'var(--fg-3)' }}>Actor</span>
          <select value={filter.actor} onChange={e => setFilter(f => ({ ...f, actor: e.target.value }))}>
            {actors.map(a => <option key={a} value={a}>{a}</option>)}
          </select>
        </div>
        <div className="afilt">
          <span className="micro" style={{ color: 'var(--fg-3)' }}>Action type</span>
          <select value={filter.action} onChange={e => setFilter(f => ({ ...f, action: e.target.value }))}>
            {actions.map(a => <option key={a} value={a}>{a}</option>)}
          </select>
        </div>
        <div className="afilt">
          <span className="micro" style={{ color: 'var(--fg-3)' }}>Outcome</span>
          <select value={filter.outcome} onChange={e => setFilter(f => ({ ...f, outcome: e.target.value }))}>
            <option value="all">all</option>
            <option value="pass">PASS</option>
            <option value="warn">WARN</option>
            <option value="fail">FAIL</option>
            <option value="blocked">BLOCKED</option>
            <option value="redacted">REDACTED</option>
            <option value="caught">CAUGHT</option>
          </select>
        </div>
        <span className="mono audit-count">{filtered.length} of {AUDIT_ROWS.length} matching</span>
      </div>

      <div className="panel" style={{ overflow: 'hidden' }}>
        <div className="audit-table">
          <div className="audit-row audit-head">
            <span>Timestamp (UTC)</span>
            <span>Actor (IDCS UPN)</span>
            <span>Action</span>
            <span>Target</span>
            <span>Outcome</span>
            <span>Execution host</span>
          </div>
          {filtered.map((r, i) => (
            <div key={i} className={`audit-row ${selected === i ? 'sel' : ''}`} onClick={() => setSelected(selected === i ? null : i)}>
              <span className="mono" style={{ color: 'var(--fg-1)' }}>{r.timestamp}</span>
              <span className="mono" style={{ color: r.actor === 'system' ? 'var(--fg-3)' : 'var(--fg-1)' }}>{r.actor}</span>
              <span className="mono" style={{ color: 'var(--fg-1)' }}>{r.action}</span>
              <span className="mono" style={{ color: 'var(--fg-2)' }}>{r.target}</span>
              <Pill tone={({ pass: 'cert', warn: 'warn', fail: 'fail', blocked: 'fail', redacted: 'sys', caught: 'neg' })[r.outcomeKind]}>{r.outcome}</Pill>
              <span className="mono" style={{ color: 'var(--fg-3)' }}>{r.host}</span>
            </div>
          ))}
          {filtered.length === 0 && <div style={{ padding: 24, textAlign: 'center', color: 'var(--fg-3)' }}>No entries match filters.</div>}
        </div>
      </div>

      {selected !== null && filtered[selected] && (
        <div className="audit-detail panel padded" style={{ marginTop: 16 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
            <h3>Entry detail</h3>
            <Icon name="x" size={14} style={{ color: 'var(--fg-3)', cursor: 'pointer' }} onClick={() => setSelected(null)}/>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: '160px 1fr', gap: '6px 14px', fontSize: 13 }}>
            <span style={{ color: 'var(--fg-3)' }}>timestamp</span><span className="mono" style={{ color: 'var(--fg-1)' }}>{filtered[selected].timestamp}</span>
            <span style={{ color: 'var(--fg-3)' }}>actor</span><span className="mono" style={{ color: 'var(--fg-1)' }}>{filtered[selected].actor}</span>
            <span style={{ color: 'var(--fg-3)' }}>action</span><span className="mono" style={{ color: 'var(--fg-1)' }}>{filtered[selected].action}</span>
            <span style={{ color: 'var(--fg-3)' }}>target</span><span className="mono" style={{ color: 'var(--fg-1)' }}>{filtered[selected].target}</span>
            <span style={{ color: 'var(--fg-3)' }}>outcome</span><span className="mono" style={{ color: 'var(--fg-1)' }}>{filtered[selected].outcome}</span>
            <span style={{ color: 'var(--fg-3)' }}>execution host</span><span className="mono" style={{ color: 'var(--fg-1)' }}>{filtered[selected].host}</span>
            {filtered[selected].action === 'SECRET_ACCESSED' && (
              <>
                <span style={{ color: 'var(--fg-3)' }}>redacted value</span><span className="mono" style={{ color: 'var(--fg-1)' }}>•••••••••••••••• [redacted · audit-logged]</span>
                <span style={{ color: 'var(--fg-3)' }}>vault ref</span><span className="mono" style={{ color: 'var(--fg-1)' }}>ocid1.vaultsecret.oc1.iad.amba2bcc4… (last 4 chars only)</span>
                <span style={{ color: 'var(--fg-3)' }}>access reason</span><span style={{ color: 'var(--fg-1)' }}>harness pre-flight · OAC auth flow validation</span>
              </>
            )}
            <span style={{ color: 'var(--fg-3)' }}>chain-of-custody SHA</span><span className="mono" style={{ color: 'var(--fg-1)' }}>{filtered[selected].sha || '7f3a91c4b21cd041e9…'}</span>
          </div>
        </div>
      )}
    </>
  );
}

Object.assign(window, { AuditLog });
