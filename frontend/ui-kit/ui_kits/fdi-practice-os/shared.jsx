/* shared.jsx — reusable atoms used across multiple screens
   Components exported (to window):
     OciBadge            — OCI region + compartment badge
     NetworkPathIndicator — inline network state strip
     BlastRadiusPanel    — destructive-action impact panel (used in Approval Gate)
     PlaneIndicator      — execution plane pill (PLANE_STATIC / _DEV / _PROD / _FDI_MANAGED)
     SimWatermark        — Living-Twin diagonal "SIMULATION" overlay
     SimBanner           — pinned warn banner for sim mode
     NotAffiliatedFooter — required disclaimer pinned to every screen
     CredentialFreshness — "Rotated N days ago · FRESH/STALE/EXPIRED" pill
*/

// ── OciBadge ───────────────────────────────────────────────────────
function OciBadge({ region = 'us-ashburn-1', compartment = 'ocid1.compartment.oc1..aaaaaaaa3kf', label = 'FDI Practice — Alpha Tenant', compact = false }) {
  return (
    <span className={`oci-badge ${compact ? 'compact' : ''}`} title={`${region} · ${compartment} · ${label}`}>
      <Icon name="oci" size={12} className="oci-glyph" />
      <span className="seg region">{region}</span>
      <span className="sep">·</span>
      <span className="seg compartment">{compartment.length > 36 ? compartment.slice(0, 33) + '…' : compartment}</span>
      {!compact && <>
        <span className="sep">·</span>
        <span className="seg label">{label}</span>
      </>}
    </span>
  );
}

// ── NetworkPathIndicator ──────────────────────────────────────────────
function NetworkPathIndicator({ state = 'public', endpoint, ms, note }) {
  const META = {
    public:    { tone: 'cert',   label: 'PUBLIC_ENDPOINT',   defaultEp: 'api.analytics.ocp.oraclecloud.com', defaultNote: 'reachable' },
    private:   { tone: 'sys',    label: 'PRIVATE_ENDPOINT',  defaultEp: 'private.analytics.internal',        defaultNote: 'VCN-routed' },
    bastion:   { tone: 'warn',   label: 'BASTION_TUNNEL',    defaultEp: 'bastion-01.client.internal → OAC',  defaultNote: 'tunneled' },
    unreachable: { tone: 'fail', label: 'UNREACHABLE',       defaultEp: 'api.analytics.ocp.oraclecloud.com', defaultNote: 'no route · pre-flight failed' },
  };
  const m = META[state];
  return (
    <div className={`net-path ${state}`}>
      <span className={`pill ${m.tone}`}><span className="dot"/>{m.label}</span>
      <span className="net-ep mono">{endpoint || m.defaultEp}</span>
      <span className="net-sep">·</span>
      <span className="net-note">{note || m.defaultNote}</span>
      {ms !== undefined && state !== 'unreachable' && <><span className="net-sep">·</span><span className="net-ms mono">{ms}ms</span></>}
      {state === 'unreachable' && <span className="pill fail" style={{ marginLeft: 'auto' }} dot={false}><span className="dot"/>PROMOTION BLOCKED</span>}
    </div>
  );
}

// ── PlaneIndicator ────────────────────────────────────────────────────
function PlaneIndicator({ plane = 'PLANE_STATIC' }) {
  const COLORS = {
    PLANE_STATIC:       { bg: 'rgba(74,141,216,0.14)',  fg: 'var(--plane-static)',       bd: 'rgba(74,141,216,0.35)'  },
    PLANE_DEV:          { bg: 'rgba(59,157,110,0.14)',  fg: 'var(--plane-dev)',          bd: 'rgba(59,157,110,0.35)'  },
    PLANE_PROD:         { bg: 'rgba(216,154,30,0.14)',  fg: 'var(--plane-prod)',         bd: 'rgba(216,154,30,0.40)'  },
    PLANE_FDI_MANAGED:  { bg: 'rgba(168,94,46,0.14)',   fg: 'var(--plane-fdi-managed)',  bd: 'rgba(168,94,46,0.45)'   },
  };
  const c = COLORS[plane] || COLORS.PLANE_STATIC;
  return (
    <span className="plane-indicator" style={{ background: c.bg, color: c.fg, border: `1px solid ${c.bd}` }}>
      <span className="dot" style={{ background: c.fg }}/>
      <span className="mono">{plane}</span>
      {plane === 'PLANE_FDI_MANAGED' && <span className="ro">· read only</span>}
    </span>
  );
}

// ── CredentialFreshness ───────────────────────────────────────────────
function CredentialFreshness({ rotated = '2026-04-12', state = 'fresh', label = 'Client secret' }) {
  const days = Math.round((Date.now() - new Date(rotated).getTime()) / 86400000);
  const COLORS = {
    fresh:   { tone: 'cert', text: 'FRESH',   color: 'var(--credential-fresh)' },
    stale:   { tone: 'warn', text: 'STALE',   color: 'var(--credential-stale)' },
    expired: { tone: 'fail', text: 'EXPIRED', color: 'var(--credential-expired)' },
  };
  const c = COLORS[state];
  return (
    <span className={`pill ${c.tone}`}>
      <span className="dot" style={{ background: c.color }}/>
      <span className="mono">{label} · Rotated {rotated} · {days} days ago · {c.text}</span>
    </span>
  );
}

// ── BlastRadiusPanel ──────────────────────────────────────────────────
function BlastRadiusPanel({ rows, snapshot, plane }) {
  const SEV = {
    CRITICAL: { color: 'var(--signal-red)', bg: 'var(--signal-red-tint)' },
    HIGH:     { color: 'var(--warn-amber)', bg: 'var(--warn-amber-tint)' },
    MEDIUM:   { color: 'var(--negative-violet)', bg: 'var(--negative-violet-tint)' },
  };
  return (
    <div className="blast-panel">
      <div className="blast-head">
        <span className="micro" style={{ color: 'var(--fg-2)', textTransform: 'uppercase', letterSpacing: '0.07em' }}>Blast radius — this action affects:</span>
        {plane && <PlaneIndicator plane={plane} />}
      </div>
      <div className="blast-rows">
        {rows.map((r, i) => (
          <div key={i} className="blast-row" style={{ borderLeft: `3px solid ${SEV[r.sev].color}` }}>
            <div className="blast-row-head">
              <span className="mono blast-id">{r.id}</span>
              <span className="pill" style={{ background: SEV[r.sev].bg, color: SEV[r.sev].color, border: `1px solid ${SEV[r.sev].color}` }} >
                <span className="dot" style={{ background: SEV[r.sev].color }}/>{r.sev}
              </span>
            </div>
            <div className="blast-desc">{r.desc}</div>
          </div>
        ))}
      </div>
      {snapshot && (
        <div className="blast-rollback">
          <Icon name="rollback" size={14} />
          <span className="mono" style={{ color: 'var(--fg-1)' }}>Rollback handle: {snapshot}</span>
          <span className="meta">will be issued before write · restore available for 7 days</span>
        </div>
      )}
    </div>
  );
}

// ── SimBanner — Living Twin pinned banner ─────────────────────────────
function SimBanner() {
  return (
    <div className="sim-banner">
      <Icon name="twin" size={18} />
      <span className="sim-text"><strong>SIMULATION MODE</strong> — No evidence generated. Results are not certifiable.</span>
      <span className="sim-meta">Living Twin · preview surface</span>
    </div>
  );
}

// ── SimWatermark — diagonal SIMULATION overlay (CSS-only) ─────────────
function SimWatermark() {
  return <div className="sim-watermark" aria-hidden="true">SIMULATION · SIMULATION · SIMULATION · SIMULATION · SIMULATION · SIMULATION</div>;
}

// ── NotAffiliatedFooter — required disclaimer pinned to every screen ──
function NotAffiliatedFooter() {
  return (
    <footer className="not-affiliated">
      <span className="mono">FDI Practice OS · v0.1.0</span>
      <span className="sep">·</span>
      <span>This tool is <strong>not affiliated with, endorsed by, or a product of Oracle Corporation</strong>.</span>
      <span className="sep">·</span>
      <span className="mono">Build 7f3a91c · {new Date().getUTCFullYear()}</span>
    </footer>
  );
}

// add an OCI cube glyph to the Icon set via post-mount augmentation
window.OCI_ICON_PATHS = (
  <>
    <path d="M12 3l8 4v10l-8 4-8-4V7l8-4z"/>
    <path d="M4 7l8 4 8-4M12 11v10"/>
  </>
);

Object.assign(window, { OciBadge, NetworkPathIndicator, PlaneIndicator, BlastRadiusPanel, SimBanner, SimWatermark, NotAffiliatedFooter, CredentialFreshness });
