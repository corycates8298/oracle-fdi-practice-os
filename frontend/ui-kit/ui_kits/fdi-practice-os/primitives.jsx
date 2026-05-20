/* primitives.jsx — shared atoms used everywhere */

const { useState, useEffect, useRef, useMemo } = React;

// ── Icon — small inline SVG by name. Stroke-only, currentColor. ───────────
function Icon({ name, size = 18, className = '' }) {
  const paths = {
    'engagement':   <><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M9 4v16"/></>,
    'lab':          <><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/></>,
    'harness':      <><path d="M3 3h18v6H3zM3 15h18v6H3z"/><path d="M7 9v6M17 9v6"/></>,
    'ladder':       <><path d="M7 3v18M17 3v18M7 7h10M7 11h10M7 15h10M7 19h10"/></>,
    'registry':     <><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></>,
    'deploy':       <><path d="M12 19V5M5 12l7-7 7 7"/></>,
    'proof':        <><polygon points="12,3 17,5 19,10 19,14 17,19 12,21 7,19 5,14 5,10 7,5"/><path d="M9 12l2 2 4-4"/></>,
    'audit':        <><path d="M3 12h7l2 4 4-12 2 8h3"/></>,
    'twin':         <><circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a13 13 0 0 1 0 18M12 3a13 13 0 0 0 0 18"/></>,
    'search':       <><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></>,
    'collapse':     <><path d="M15 18l-6-6 6-6"/></>,
    'expand':       <><path d="M9 18l6-6-6-6"/></>,
    'x':            <><path d="M6 6l12 12M18 6L6 18"/></>,
    'check':        <><path d="M5 12l5 5 9-11"/></>,
    'chev-r':       <><path d="M9 6l6 6-6 6"/></>,
    'chev-d':       <><path d="M6 9l6 6 6-6"/></>,
    'plus':         <><path d="M12 5v14M5 12h14"/></>,
    'play':         <><polygon points="6,4 20,12 6,20" fill="currentColor" stroke="none"/></>,
    'rollback':     <><path d="M3 8v5h5"/><path d="M3.5 13a9 9 0 1 0 9-9 9 9 0 0 0-6.7 3"/></>,
    'graph':        <><circle cx="5" cy="6" r="2"/><circle cx="19" cy="6" r="2"/><circle cx="5" cy="18" r="2"/><circle cx="19" cy="18" r="2"/><circle cx="12" cy="12" r="2"/><path d="M6.5 7l4 4M17.5 7l-4 4M6.5 17l4-4M17.5 17l-4-4"/></>,
    'evidence':     <><rect x="4" y="3" width="16" height="18" rx="1.5"/><path d="M8 8h8M8 12h8M8 16h5"/></>,
    'shield':       <><path d="M12 3l8 3v6c0 4.5-3.5 8-8 9-4.5-1-8-4.5-8-9V6l8-3z"/><path d="M9 12l2 2 4-4"/></>,
    'caught':       <><path d="M12 3l8 3v6c0 4.5-3.5 8-8 9-4.5-1-8-4.5-8-9V6l8-3z"/><path d="M9 9l6 6M15 9l-6 6"/></>,
    'dot':          <><circle cx="12" cy="12" r="3" fill="currentColor"/></>,
    'lock':         <><rect x="5" y="11" width="14" height="9" rx="1.5"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></>,
    'arrow-r':      <><path d="M5 12h14M13 6l6 6-6 6"/></>,
    'menu':         <><path d="M3 6h18M3 12h18M3 18h18"/></>,
    'palette':      <><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></>,
    'rail':         <><rect x="3" y="3" width="6" height="18" rx="1"/></>,
    'oci':          <><path d="M12 3l8 4v10l-8 4-8-4V7l8-4z"/><path d="M4 7l8 4 8-4M12 11v10"/></>,
    'wand':         <><path d="M15 4V2M15 16v-2M8 9h2M20 9h2M17.8 11.8L19 13M15 9h0M17.8 6.2L19 5M3 21l8-8M14.7 7.3l-1.4-1.4"/></>,
  };
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" className={className} aria-hidden="true" focusable="false">
      {paths[name] || null}
    </svg>
  );
}

// ── Pill ─────────────────────────────────────────────────────────────
function Pill({ tone = 'sys', dot = true, children }) {
  return (
    <span className={`pill ${tone}`}>
      {dot && <span className="dot" style={{ background: ({
        cert: 'var(--cert-green)', warn: 'var(--warn-amber)', sys: 'var(--sys-blue)',
        fail: 'var(--signal-red)', neg: 'var(--negative-violet)', demote: 'var(--demote-rust)',
        locked: 'var(--fg-disabled)',
      })[tone] }} />}
      {children}
    </span>
  );
}

// ── RungPill — pill for a readiness label ────────────────────────────
function RungPill({ rung }) {
  const { RUNGS } = window.FDIData;
  const r = RUNGS[rung];
  if (!r) return null;
  const catColor = { static: 'sys', live: 'neg', client: 'cert' }[r.cat];
  return (
    <Pill tone={catColor}>{r.name}</Pill>
  );
}

// ── Button ────────────────────────────────────────────────────────────
function Button({ kind = 'secondary', children, icon, onClick, disabled, tiny }) {
  return (
    <button className={`btn ${kind} ${tiny ? 'tiny' : ''}`} onClick={onClick} disabled={disabled}>
      {icon && <Icon name={icon} size={tiny ? 12 : 14} />}
      {children}
    </button>
  );
}

// ── EvidenceCard ──────────────────────────────────────────────────────
function EvidenceCard({ tone = 'pass', label, file, desc, when }) {
  return (
    <div className={`ev-card ${tone}`}>
      <div className="row1">
        <Pill tone={({ pass: 'cert', warn: 'warn', fail: 'fail', caught: 'neg' })[tone]}>{label}</Pill>
        {when && <span className="meta">{when}</span>}
      </div>
      {file && <div className="file">{file}</div>}
      {desc && <div className="desc">{desc}</div>}
    </div>
  );
}

// ── MetricTile ────────────────────────────────────────────────────────
function MetricTile({ eyebrow, value, delta, color }) {
  return (
    <div className="metric-tile" role="region" aria-label={eyebrow}>
      <span className="eyebrow">{eyebrow}</span>
      <span className="value" style={{ color: color || 'var(--fg-1)' }}>{value}</span>
      {delta && <span className="delta">{delta}</span>}
    </div>
  );
}

// ── PanelHead ─────────────────────────────────────────────────────────
function PanelHead({ title, right }) {
  return (
    <div className="panel-head">
      <h3>{title}</h3>
      {right && <div className="right">{right}</div>}
    </div>
  );
}

// ── MiniSuite — colored bars showing pass/warn/fail/nr counts ────────
function MiniSuite({ suites }) {
  const { pass, warn, fail, nr } = suites;
  const total = pass + warn + fail + nr;
  const cells = [];
  for (let i = 0; i < pass; i++) cells.push('pass');
  for (let i = 0; i < warn; i++) cells.push('warn');
  for (let i = 0; i < fail; i++) cells.push('fail');
  for (let i = 0; i < nr; i++)   cells.push('nr');
  return (
    <div className="mini-suite" title={`pass ${pass} · warn ${warn} · fail ${fail} · not-run ${nr}`}>
      {cells.map((c, i) => <span key={i} className={c}></span>)}
    </div>
  );
}

Object.assign(window, { Icon, Pill, RungPill, Button, EvidenceCard, MetricTile, PanelHead, MiniSuite });
