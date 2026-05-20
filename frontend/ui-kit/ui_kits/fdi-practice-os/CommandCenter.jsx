/* CommandCenter.jsx — engagement portfolio grid */

function CommandCenter({ goTo, activeEng }) {
  const { ENGAGEMENTS, RUNGS } = window.FDIData;
  const [filter, setFilter] = React.useState('all');

  const filtered = ENGAGEMENTS.filter(e => filter === 'all'
    ? true
    : filter === 'prod' ? e.env === 'prod'
    : filter === 'warnings' ? e.warnings > 0
    : true);

  // portfolio metrics
  const total = ENGAGEMENTS.length;
  const certified = ENGAGEMENTS.filter(e => e.rung >= 3).length;
  const warnings  = ENGAGEMENTS.reduce((s, e) => s + e.warnings, 0);
  const clientReady = ENGAGEMENTS.filter(e => e.rung >= 10).length;

  return (
    <>
      <div className="page-head">
        <div>
          <div className="crumbs">portfolio › engagements</div>
          <h1>Engagement Command Center</h1>
          <p className="sub">Operating picture across {total} engagements. All status fields trace to evidence on disk.</p>
        </div>
        <div className="actions">
          <Button kind="ghost" icon="audit">Audit log</Button>
          <Button kind="secondary" icon="plus">Add engagement</Button>
          <Button kind="primary" icon="play">Run all conformance suites</Button>
        </div>
      </div>

      {/* Portfolio metrics */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 12, marginBottom: 20 }}>
        <MetricTile eyebrow="Engagements" value={total} delta="2 onboarded this week" />
        <MetricTile eyebrow="FDI-conformance certified" value={`${certified}/${total}`} color="var(--cert-green)" delta="ladder rung ≥ 3" />
        <MetricTile eyebrow="Open warnings" value={warnings} color={warnings > 0 ? 'var(--warn-amber)' : 'var(--fg-1)'} delta="manual review required" />
        <MetricTile eyebrow="Client-ready" value={`${clientReady}/${total}`} color={clientReady > 0 ? 'var(--cert-green)' : 'var(--fg-3)'} delta="rung ≥ 10" />
      </div>

      {/* Filter chips */}
      <div style={{ display: 'flex', gap: 6, marginBottom: 14 }}>
        {[['all', 'All'], ['prod', 'Production'], ['warnings', 'Open warnings']].map(([k, l]) => (
          <button key={k} onClick={() => setFilter(k)} className={`chip ${filter === k ? 'chip--active' : ''}`}>
            {l}
          </button>
        ))}
      </div>

      {/* Engagement grid */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(360px, 1fr))', gap: 12 }}>
        {filtered.map(e => <EngagementCard key={e.id} e={e} goTo={goTo} />)}
      </div>
    </>
  );
}

function EngagementCard({ e, goTo }) {
  const { RUNGS } = window.FDIData;
  const rungLabel = RUNGS[e.rung].name;
  return (
    <div className="eng-card" onClick={() => goTo('replication-lab', e.id)}>
      <div className="head">
        <div>
          <div className="title">{e.name}</div>
          <div className="tenant">{e.tenant} · {e.env}</div>
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 4 }}>
          {e.warnings > 0 && <Pill tone="warn">{e.warnings} WARN</Pill>}
          {e.deployRisk === 'medium' && <Pill tone="fail">RISK · MEDIUM</Pill>}
        </div>
      </div>
      <OciBadge region={({ prod: 'us-ashburn-1', staging: 'us-phoenix-1', discovery: 'us-phoenix-1' })[e.env] || 'us-ashburn-1'} compartment={`ocid1.compartment.oc1..aaa${e.tenant.slice(-4)}`} label={e.name} compact={true}/>
      <div>
        <RungPill rung={e.rung} />
        <MiniSuite suites={e.suites} />
      </div>
      <div className="row"><span className="k">OAC artifact</span><span className={`v ${e.oacArtifact === 'CERTIFIED' ? 'cert' : e.oacArtifact === 'NOT VALIDATED' ? 'fail' : ''}`}>{e.oacArtifact}</span></div>
      <div className="row"><span className="k">Template coverage</span><span className="v">{Math.round(e.templateCoverage * 100)}%</span></div>
      <div className="row"><span className="k">Secrets scan</span><span className={`v ${e.secretsScan === 'CLEAN' ? 'cert' : e.secretsScan === 'WARN' ? 'warn' : ''}`}>{e.secretsScan}</span></div>
      <div className="row"><span className="k">Suites</span><span className="v">{e.suites.pass}<span style={{ color: 'var(--fg-3)' }}>/{e.suites.pass + e.suites.warn + e.suites.fail + e.suites.nr}</span> pass</span></div>
      <div className="foot">
        <span className="when">Last proof · {e.lastProof}</span>
        <Button kind="ghost" tiny icon="chev-r">Open</Button>
      </div>
    </div>
  );
}

Object.assign(window, { CommandCenter, EngagementCard });
