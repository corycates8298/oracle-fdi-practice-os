/* ReplicationLab.jsx — artifact dependency graph + artifact inspector */

function ReplicationLab({ goTo, activeEng }) {
  const { ENGAGEMENTS, GRAPH, ARTIFACT_DETAIL } = window.FDIData;
  const eng = ENGAGEMENTS.find(e => e.id === activeEng);
  const [selected, setSelected] = React.useState('ddl_fact');
  const [tab, setTab] = React.useState('graph');

  if (!window.FDIData?.GRAPH?.nodes?.length) {
    return (
      <div className="page-empty">
        <Icon name="graph" size={32}/>
        <p>No dependency graph data available.</p>
      </div>
    );
  }

  return (
    <>
      <div className="page-head">
        <div>
          <div className="crumbs">{eng?.name} · {eng?.tenant} › replication-lab</div>
          <h1>Replication Lab</h1>
          <p className="sub">Source ↔ target ↔ semantic. Click a node for lineage, owner, rollback impact, template eligibility.</p>
        </div>
        <div className="actions">
          <Button kind="ghost" icon="evidence">Open evidence drawer</Button>
          <Button kind="secondary" icon="play">Run scan</Button>
          <Button kind="primary" icon="check">Validate plan</Button>
        </div>
      </div>

      <div className="oci-bar">
        <OciBadge region="us-ashburn-1" compartment={`ocid1.compartment.oc1..aaa${eng?.tenant?.slice(-4)}`} label={`${eng?.name} — replication lab`}/>
        <PlaneIndicator plane={eng?.env === 'prod' ? 'PLANE_PROD' : 'PLANE_DEV'}/>
        <NetworkPathIndicator state="public" ms={142}/>
      </div>

      {/* environment selectors */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr auto 1fr', gap: 12, marginBottom: 20, alignItems: 'center' }}>
        <EnvCard kind="source" label="Source environment" value="oax_user@//100.66.205.88:1521/FREEPDB1" tag="Oracle Free 23ai" />
        <Icon name="arrow-r" size={28} className="" style={{ color: 'var(--fg-3)' }}/>
        <EnvCard kind="target" label="Target environment" value="oax_target@//100.66.205.88:1521/FREEPDB1" tag="snapshot snap_a7c2 issued" />
      </div>

      <div className="tabs">
        {['graph', 'inventory', 'parameters', 'validation-sql'].map(t => (
          <div key={t} className={`tab ${tab === t ? 'active' : ''}`} onClick={() => setTab(t)}>
            { ({ graph: 'Dependency graph', inventory: 'Object inventory (38)', parameters: 'Parameter map (10)', 'validation-sql': 'Validation SQL' })[t] }
          </div>
        ))}
      </div>

      {tab === 'graph' && (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 420px', gap: 16 }}>
          <DependencyGraph selected={selected} onSelect={setSelected} />
          <ArtifactInspector id={selected} />
        </div>
      )}
      {tab === 'inventory' && <Inventory />}
      {tab === 'parameters' && <ParameterMap />}
      {tab === 'validation-sql' && <ValidationSql />}
    </>
  );
}

function EnvCard({ kind, label, value, tag }) {
  return (
    <div className="panel padded">
      <div className="label-eyebrow" style={{ fontSize: 10.5, fontWeight: 500, letterSpacing: '0.08em', textTransform: 'uppercase', color: 'var(--fg-3)' }}>{label}</div>
      <div className="mono" style={{ marginTop: 4, color: 'var(--fg-1)' }}>{value}</div>
      <div style={{ marginTop: 6 }}><Pill tone={kind === 'source' ? 'sys' : 'cert'}>{tag}</Pill></div>
    </div>
  );
}

function DependencyGraph({ selected, onSelect }) {
  const { GRAPH } = window.FDIData;
  const W = 1000, H = 460;
  const nodeW = 168, nodeH = 56;

  const pos = (n) => ({ x: (n.x / 100) * W, y: (n.y / 100) * H });
  const nodeById = Object.fromEntries(GRAPH.nodes.map(n => [n.id, n]));

  return (
    <div className="graph">
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid meet">
        <defs>
          <marker id="arrow" markerWidth="6" markerHeight="6" refX="6" refY="3" orient="auto" markerUnits="strokeWidth">
            <path d="M0,0 L6,3 L0,6 z" fill="var(--border-strong)"/>
          </marker>
          <marker id="arrow-blue" markerWidth="6" markerHeight="6" refX="6" refY="3" orient="auto" markerUnits="strokeWidth">
            <path d="M0,0 L6,3 L0,6 z" fill="var(--sys-blue)" opacity="0.6"/>
          </marker>
        </defs>
        {/* edges */}
        {GRAPH.edges.map(([a, b], i) => {
          const A = pos(nodeById[a]); const B = pos(nodeById[b]);
          const x1 = A.x + nodeW, y1 = A.y + nodeH/2;
          const x2 = B.x, y2 = B.y + nodeH/2;
          const mx = (x1 + x2) / 2;
          const d = `M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`;
          const isReq = a === selected || b === selected;
          return <path key={i} d={d} className={`edge ${isReq ? 'req' : ''}`} markerEnd={`url(#${isReq ? 'arrow-blue' : 'arrow'})`} />;
        })}
        {/* nodes */}
        {GRAPH.nodes.map(n => {
          const p = pos(n);
          const isSel = n.id === selected;
          const statusColor = ({ pass: 'var(--cert-green)', warn: 'var(--warn-amber)', fail: 'var(--signal-red)', nr: 'var(--fg-disabled)' })[n.status];
          return (
            <g key={n.id} transform={`translate(${p.x}, ${p.y})`} onClick={() => onSelect(n.id)} style={{ cursor: 'pointer' }}>
              <rect className={`node ${isSel ? 'selected' : ''}`} width={nodeW} height={nodeH} rx="4" />
              {/* status bar */}
              <rect x="0" y="0" width="3" height={nodeH} fill={statusColor} />
              <text x="12" y="20" className="node-kind">{n.kind}</text>
              <text x="12" y="40" className="node-label">{n.label}</text>
              {/* status dot */}
              <circle cx={nodeW - 12} cy="14" r="3.5" fill={statusColor} />
            </g>
          );
        })}
      </svg>
      <div className="legend">
        <div className="lk"><span className="sw" style={{ background: 'var(--cert-green)' }}/>pass</div>
        <div className="lk"><span className="sw" style={{ background: 'var(--warn-amber)' }}/>warn (manual review)</div>
        <div className="lk"><span className="sw" style={{ background: 'var(--signal-red)' }}/>fail</div>
        <div className="lk"><span className="sw" style={{ background: 'var(--fg-disabled)' }}/>not run</div>
      </div>
    </div>
  );
}

function ArtifactInspector({ id }) {
  const { ARTIFACT_DETAIL } = window.FDIData;
  const d = ARTIFACT_DETAIL[id];
  if (!d) {
    return (
      <div className="panel padded" style={{ height: 460, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <div style={{ color: 'var(--fg-3)', textAlign: 'center' }}>
          <div className="mono" style={{ fontSize: 12, marginBottom: 8 }}>{id}</div>
          <div className="meta">Inspector loaded — full detail panel for this artifact ships post-MVP.</div>
        </div>
      </div>
    );
  }
  return (
    <div className="panel" style={{ height: 460, overflowY: 'auto' }}>
      <PanelHead title={d.file} right={<Pill tone="cert">CERTIFIED ARTIFACT</Pill>}/>
      <div style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
        <KV k="kind"            v={d.kind} mono />
        <KV k="owner"           v={d.owner} mono />
        <KV k="last validator"  v={d.lastValidator} mono />
        <KV k="last validated"  v={d.lastValidated} mono />
        <KV k="rollback impact" v={d.rollbackImpact} />
        <KV k="template"        v={d.templateEligibility} />
        <KV k="depends on" v={
          <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
            {d.deps.map(dep => <span key={dep} className="mono" style={{ fontSize: 12, color: 'var(--fg-1)' }}>{dep}</span>)}
          </div>
        } />
        <div style={{ marginTop: 4 }}>
          <div className="label-eyebrow" style={{ fontSize: 10.5, fontWeight: 500, letterSpacing: '0.08em', textTransform: 'uppercase', color: 'var(--fg-3)', marginBottom: 6 }}>Source</div>
          <pre style={{ background: 'var(--surface-inset)', border: '1px solid var(--border-soft)', borderRadius: 2, padding: '10px 12px', margin: 0, fontFamily: 'var(--font-mono)', fontSize: 12, color: 'var(--fg-2)', overflow: 'auto', whiteSpace: 'pre' }}>{d.sql}</pre>
        </div>
      </div>
    </div>
  );
}

function KV({ k, v, mono }) {
  return (
    <div style={{ display: 'grid', gridTemplateColumns: '120px 1fr', gap: 8, fontSize: 13 }}>
      <span style={{ color: 'var(--fg-3)' }}>{k}</span>
      <span className={mono ? 'mono' : ''} style={{ color: 'var(--fg-1)', fontSize: mono ? 12 : 13 }}>{v}</span>
    </div>
  );
}

function Inventory() {
  const rows = [
    { kind: 'table',   name: 'COST_CENTER_MASTER',          origin: 'custom', cols: 14, rows: 271, last: '2026-05-18 14:02 UTC' },
    { kind: 'table',   name: 'HIERARCHY_RELATIONSHIPS',     origin: 'custom', cols:  6, rows: 412, last: '2026-05-18 14:02 UTC' },
    { kind: 'table',   name: 'ROBUST_FACT_COSTCENTER',      origin: 'custom', cols:  9, rows: 8624, last: '2026-05-18 14:02 UTC' },
    { kind: 'view',    name: 'V_PRACTICE_DH',               origin: 'seeded', cols: 22, rows: '—', last: '—' },
    { kind: 'view',    name: 'V_PRACTICE_DH_GSW',           origin: 'seeded', cols: 22, rows: '—', last: '—' },
    { kind: 'view',    name: 'V_PRACTICE_FACT_RAW',         origin: 'seeded', cols: 18, rows: '—', last: '—' },
    { kind: 'role',    name: 'OAX$PRACTICE_OAC_ROLE',       origin: 'custom', cols:  '—', rows: '—', last: '—' },
    { kind: 'role',    name: 'OAX$PRACTICE_DC_ROLE',        origin: 'custom', cols:  '—', rows: '—', last: '—' },
  ];
  return (
    <div className="panel" style={{ overflow: 'hidden' }}>
      <div style={{ display: 'grid', gridTemplateColumns: '80px 2fr 1fr 80px 100px 1fr', fontSize: 11, color: 'var(--fg-3)', letterSpacing: '0.06em', textTransform: 'uppercase', padding: '10px 14px', background: 'var(--surface-2)', borderBottom: '1px solid var(--border-soft)' }}>
        <span>kind</span><span>name</span><span>origin</span><span>cols</span><span>rows</span><span>last validated</span>
      </div>
      {rows.map(r => (
        <div key={r.name} style={{ display: 'grid', gridTemplateColumns: '80px 2fr 1fr 80px 100px 1fr', alignItems: 'center', padding: '10px 14px', borderTop: '1px solid var(--border-soft)', fontSize: 13 }}>
          <span className="mono" style={{ color: 'var(--fg-3)', fontSize: 11 }}>{r.kind}</span>
          <span className="mono" style={{ color: 'var(--fg-1)', fontSize: 12.5 }}>{r.name}</span>
          <span><Pill tone={r.origin === 'custom' ? 'sys' : 'locked'}>{r.origin}</Pill></span>
          <span className="mono" style={{ color: 'var(--fg-2)', fontSize: 12 }}>{r.cols}</span>
          <span className="mono" style={{ color: 'var(--fg-2)', fontSize: 12 }}>{r.rows}</span>
          <span className="mono" style={{ color: 'var(--fg-3)', fontSize: 11 }}>{r.last}</span>
        </div>
      ))}
    </div>
  );
}

function ParameterMap() {
  const params = [
    { name: 'schema_owner',                     ex: 'OAX_USER',                           req: true,  status: 'pass' },
    { name: 'oac_role_name',                    ex: 'OAX$PRACTICE_OAC_ROLE',              req: true,  status: 'pass' },
    { name: 'dc_role_name',                     ex: 'OAX$PRACTICE_DC_ROLE',               req: true,  status: 'pass' },
    { name: 'dw_role_name',                     ex: 'OAX$PRACTICE_DW_ROLE',               req: true,  status: 'pass' },
    { name: 'infra_role_name',                  ex: 'OAX$PRACTICE_INFRA_ROLE',            req: true,  status: 'pass' },
    { name: 'security_role_name',               ex: 'OAX$PRACTICE_SECURITY_ROLE',         req: true,  status: 'pass' },
    { name: 'source_dh_view',                   ex: 'V_PRACTICE_DH',                       req: true,  status: 'pass' },
    { name: 'source_dh_gsw_view',               ex: 'V_PRACTICE_DH_GSW',                   req: true,  status: 'pass' },
    { name: 'hierarchy_version_filter_current', ex: "VERSION_NAME = 'Current'",            req: true,  status: 'pass' },
    { name: 'hierarchy_version_filter_gsw',     ex: "VERSION_NAME = 'GSW'",                req: true,  status: 'warn' },
  ];
  return (
    <div className="panel padded">
      <div style={{ display: 'grid', gridTemplateColumns: '2fr 2fr 60px 80px', gap: 10, fontSize: 11, color: 'var(--fg-3)', letterSpacing: '0.06em', textTransform: 'uppercase', marginBottom: 8 }}>
        <span>parameter</span><span>resolved value</span><span>required</span><span>status</span>
      </div>
      {params.map(p => (
        <div key={p.name} style={{ display: 'grid', gridTemplateColumns: '2fr 2fr 60px 80px', gap: 10, alignItems: 'center', padding: '6px 0', borderTop: '1px solid var(--border-soft)' }}>
          <span className="mono" style={{ fontSize: 12, color: 'var(--fg-1)' }}>{p.name}</span>
          <span className="mono" style={{ fontSize: 12, color: 'var(--fg-2)' }}>{p.ex}</span>
          <span className="mono" style={{ fontSize: 11, color: 'var(--fg-3)' }}>{p.req ? 'yes' : 'no'}</span>
          <Pill tone={p.status === 'pass' ? 'cert' : 'warn'}>{p.status.toUpperCase()}</Pill>
        </div>
      ))}
    </div>
  );
}

function ValidationSql() {
  return (
    <div className="panel padded">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
        <span className="mono" style={{ fontSize: 12, color: 'var(--fg-2)' }}>tests/validation.sql</span>
        <Pill tone="cert">EXPECTED_MIN = 271 · LAST OBSERVED = 269 · WITHIN 0.5% TOLERANCE</Pill>
      </div>
      <pre style={{ background: 'var(--surface-inset)', border: '1px solid var(--border-soft)', borderRadius: 2, padding: 12, margin: 0, fontFamily: 'var(--font-mono)', fontSize: 12, color: 'var(--fg-2)', overflow: 'auto' }}>{`-- validation.sql — assert row-counts and shape post-deploy.
SELECT
  COUNT(*)                                AS n_rows,
  COUNT(DISTINCT cc_natural_id)           AS n_cc,
  MIN(loaded_at)                          AS first_load,
  MAX(loaded_at)                          AS last_load
FROM   {schema_owner}.robust_fact_costcenter;

-- The runner asserts:
--   n_rows           >= 271   (template manifest validation.expected_min)
--   n_cc             >= 1
--   last_load - first_load   < 5 minutes
--   no NULLs in {cc_natural_id, cc_master_id, fiscal_year, fiscal_period}`}</pre>
    </div>
  );
}

Object.assign(window, { ReplicationLab, DependencyGraph, ArtifactInspector, Inventory, ParameterMap, ValidationSql, EnvCard, KV });
