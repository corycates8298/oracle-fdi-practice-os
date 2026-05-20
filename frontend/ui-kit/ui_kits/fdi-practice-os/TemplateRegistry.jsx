/* TemplateRegistry.jsx — internal marketplace for parameterized engagement templates */

function TemplateRegistry({ goTo }) {
  const { TEMPLATES } = window.FDIData;
  const [selected, setSelected] = React.useState(TEMPLATES[0]);
  const [filter, setFilter] = React.useState('all');
  const [cloned, setCloned] = React.useState(null);

  const filtered = filter === 'all' ? TEMPLATES : TEMPLATES.filter(t => t.status === filter);

  return (
    <>
      <div className="page-head">
        <div>
          <div className="crumbs">registry › templates</div>
          <h1>Export-as-Template Registry</h1>
          <p className="sub">Reusable-IP engine. Engagement artifacts become parameterized, versioned, validation-fixtured templates.</p>
        </div>
        <div className="actions">
          <Button kind="ghost" icon="audit">Audit log</Button>
          <Button kind="primary" icon="plus">New template from scan</Button>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 12, marginBottom: 20 }}>
        <MetricTile eyebrow="Templates" value={TEMPLATES.length} delta="4 active" />
        <MetricTile eyebrow="Released" value={TEMPLATES.filter(t => t.status === 'released').length} color="var(--cert-green)" delta="full validation chain" />
        <MetricTile eyebrow="Draft / dev-validated" value={TEMPLATES.filter(t => t.status === 'draft' || t.status === 'dev-validated').length} color="var(--warn-amber)" delta="not for client deploy" />
        <MetricTile eyebrow="Avg time saved per use" value="~3 wks" color="var(--cert-green)" delta="vs hand-built engagement" />
      </div>

      <div style={{ display: 'flex', gap: 6, marginBottom: 14 }}>
        {[['all','All'],['released','Released'],['test-validated','Test-validated'],['dev-validated','Dev-validated'],['draft','Draft']].map(([k,l]) => (
          <button key={k} onClick={() => setFilter(k)} style={{ padding: '4px 10px', fontSize: 12, fontFamily: 'inherit', borderRadius: 2, border: '1px solid var(--border-strong)', background: filter === k ? 'var(--surface-3)' : 'var(--surface-1)', color: filter === k ? 'var(--fg-1)' : 'var(--fg-3)', cursor: 'pointer' }}>{l}</button>
        ))}
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 480px', gap: 20 }}>
        <div className="tpl-grid">
          {filtered.map(t => (
            <div key={t.id} className="tpl" onClick={() => setSelected(t)} style={{ outline: selected?.id === t.id ? '2px solid var(--sys-blue)' : 'none', outlineOffset: '-1px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                <div>
                  <div className="id">{t.id} · v{t.version}</div>
                  <div className="name">{t.name}</div>
                </div>
                <Pill tone={({ released: 'cert', 'test-validated': 'sys', 'dev-validated': 'warn', draft: 'locked', deprecated: 'demote' })[t.status]}>{t.status.toUpperCase()}</Pill>
              </div>
              <div className="impact">{t.impact}</div>
              <div className="params">
                {t.params.slice(0, 6).map(p => <span key={p} className="p">{p}</span>)}
                {t.params.length > 6 && <span className="p">+{t.params.length - 6}</span>}
              </div>
              <div className="foot">
                <span className="mono" style={{ fontSize: 11, color: 'var(--fg-3)' }}>{t.artifacts} artifacts · FDI {t.fdi}</span>
                <div style={{ display: 'flex', gap: 6 }}>
                  <Button kind="ghost" tiny icon="plus" onClick={(e) => { e.stopPropagation(); setCloned(t.id); }}>Clone</Button>
                  <Button kind="ghost" tiny icon="chev-r">Inspect</Button>
                </div>
              </div>
            </div>
          ))}
        </div>

        {/* Detail panel */}
        {selected && (
          <div className="panel" style={{ position: 'sticky', top: 0, alignSelf: 'flex-start' }}>
            <PanelHead title={selected.name} right={<Pill tone={({ released: 'cert', 'test-validated': 'sys', 'dev-validated': 'warn', draft: 'locked', deprecated: 'demote' })[selected.status]}>{selected.status.toUpperCase()}</Pill>}/>
            <div style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
              <KV k="template id"    v={selected.id} mono />
              <KV k="version"        v={`v${selected.version}`} mono />
              <KV k="authored"       v={selected.authored} />
              <KV k="FDI compat"     v={selected.fdi} mono />
              <KV k="artifacts"      v={`${selected.artifacts} files`} />
              <KV k="rollback"       v={selected.rollback} />
              <KV k="validated on"   v={selected.validatedOn} />
              <div>
                <div className="label-eyebrow" style={{ fontSize: 10.5, color: 'var(--fg-3)', letterSpacing: '0.08em', textTransform: 'uppercase', margin: '6px 0' }}>Business impact</div>
                <p style={{ fontSize: 13, color: 'var(--fg-2)', margin: 0 }}>{selected.impact}</p>
              </div>
              <div>
                <div className="label-eyebrow" style={{ fontSize: 10.5, color: 'var(--fg-3)', letterSpacing: '0.08em', textTransform: 'uppercase', margin: '6px 0' }}>Required parameters</div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                  {selected.params.map(p => <span key={p} className="mono" style={{ padding: '2px 6px', background: 'var(--surface-inset)', border: '1px solid var(--border-soft)', borderRadius: 2, fontSize: 11.5, color: 'var(--fg-2)' }}>{p}</span>)}
                </div>
              </div>
              <div style={{ display: 'flex', gap: 8, marginTop: 4 }}>
                <Button kind="primary" icon="deploy" disabled={selected.status === 'draft'}>Apply to engagement</Button>
                <Button kind="ghost" icon="evidence">View manifest</Button>
              </div>
              {selected.status === 'draft' && (
                <p style={{ fontSize: 12, color: 'var(--warn-amber)', margin: 0 }}>This template is <span className="mono">draft</span>. Cannot be applied until at least <span className="mono">dev-validated</span>.</p>
              )}
            </div>
          </div>
        )}
      </div>

      {cloned && (
        <div className="toast" style={{ position:'fixed', bottom:24, right:24, background:'var(--surface-3)', border:'1px solid var(--border-strong)', borderRadius:4, padding:'10px 16px', fontSize:13, color:'var(--fg-1)', zIndex:200, boxShadow:'var(--shadow-toast)', display:'flex', alignItems:'center', gap:12 }}>
          <span>Template cloned → <span className="mono" style={{ color:'var(--cert-green)' }}>eng-{new Date().toISOString().slice(0,10)}-draft</span></span>
          <button onClick={() => setCloned(null)} aria-label="Dismiss" style={{ background:'none', border:'none', cursor:'pointer', color:'var(--fg-3)', fontSize:14, padding:0, lineHeight:1 }}>✕</button>
        </div>
      )}
    </>
  );
}

Object.assign(window, { TemplateRegistry });