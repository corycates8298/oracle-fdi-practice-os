/* AppShell.jsx — top app bar, side rail, screen router, command palette */

const { useState: useStateA, useEffect: useEffectA } = React;

function AppShell() {
  const [screen, setScreen] = useStateA('command-center');
  const [activeEng, setActiveEng] = useStateA('eng-tenant-alpha');
  const [railCollapsed, setRailCollapsed] = useStateA(false);
  const [paletteOpen, setPaletteOpen] = useStateA(false);
  const [helpOpen, setHelpOpen] = useStateA(false);

  useEffectA(() => {
    const onKey = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPaletteOpen(true);
        return;
      }
      // Help modal toggle — only when no text field has focus.
      if (e.key === '?' && !['INPUT','TEXTAREA','SELECT'].includes(document.activeElement?.tagName)) {
        e.preventDefault();
        setHelpOpen(h => !h);
        return;
      }
      if (e.key === 'Escape') {
        setPaletteOpen(false);
        setHelpOpen(false);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const goTo = (screen, eng) => {
    setScreen(screen);
    if (eng) setActiveEng(eng);
  };

  const SCREENS = {
    'command-center':   { component: CommandCenter },
    'onboarding':       { component: OnboardingWizard },
    'replication-lab':  { component: ReplicationLab },
    'harness':          { component: HarnessConsole },
    'ladder':           { component: ReadinessLadder },
    'registry':         { component: TemplateRegistry },
    'deploy':           { component: DeployFlow },
    'proof':            { component: ProofPackStudio },
    'security':         { component: SecurityIdcs },
    'audit':            { component: AuditLog },
    'twin':             { component: LivingTwin },
  };

  const Active = SCREENS[screen].component;

  return (
    <div className={`app ${railCollapsed ? 'rail-collapsed' : ''}`}>
      <TopBar onPalette={() => setPaletteOpen(true)} activeEng={activeEng} setActiveEng={setActiveEng} />
      <SideRail screen={screen} goTo={(s) => setScreen(s)} railCollapsed={railCollapsed} setRailCollapsed={setRailCollapsed} />
      <main className="content">
        <Active goTo={goTo} activeEng={activeEng} />
        <NotAffiliatedFooter />
      </main>
      {paletteOpen && <CommandPalette onClose={() => setPaletteOpen(false)} goTo={(s) => { setScreen(s); setPaletteOpen(false); }} />}
      {helpOpen && <HelpModal onClose={() => setHelpOpen(false)} />}
    </div>
  );
}

// ── HelpModal ──────────────────────────────────────────────────────────
function HelpModal({ onClose }) {
  const SHORTCUTS = [
    { keys: ['⌘', 'K'],     alt: ['Ctrl', 'K'], label: 'Open command palette' },
    { keys: ['Esc'],                              label: 'Close modal, palette, or this help' },
    { keys: ['?'],                                label: 'Toggle this help' },
    { keys: ['←', '→'],                         label: 'Onboarding wizard — navigate steps' },
    { keys: ['↑', '↓'],                         label: 'Command palette — navigate results' },
    { keys: ['↵'],                               label: 'Command palette — select' },
  ];
  return (
    <div className="help-modal-mask" onClick={onClose}>
      <div className="help-modal" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-labelledby="help-modal-title">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
          <h3 id="help-modal-title">Keyboard shortcuts</h3>
          <button onClick={onClose} aria-label="Close help" style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--fg-3)', fontSize: 14, padding: 4 }}>✕</button>
        </div>
        <div className="meta" style={{ marginBottom: 12 }}>Press <kbd>Esc</kbd> to close.</div>
        {SHORTCUTS.map((s, i) => (
          <div key={i} className="row">
            <span>{s.label}</span>
            <span>{s.keys.map((k, j) => <kbd key={j}>{k}</kbd>)}{s.alt && <span style={{ color: 'var(--fg-3)', margin: '0 6px' }}>·</span>}{s.alt && s.alt.map((k, j) => <kbd key={j}>{k}</kbd>)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

// ── Top bar ───────────────────────────────────────────────────────────
function TopBar({ onPalette, activeEng, setActiveEng }) {
  const { ENGAGEMENTS } = window.FDIData;
  const eng = ENGAGEMENTS.find(e => e.id === activeEng) || ENGAGEMENTS[0];
  const [open, setOpen] = useStateA(false);

  return (
    <header className="app-bar">
      <div className="brand">
        <img src="../../assets/fdi-practice-os-mark.svg" style={{ color: 'var(--fg-1)' }} alt=""/>
        <div style={{ display: 'flex', flexDirection: 'column', lineHeight: 1.1 }}>
          <span className="name">FDI Practice OS</span>
          <span className="sub">v0.1.0 · build 7f3a91c</span>
        </div>
      </div>

      <div className="env-switch" onClick={() => setOpen(o => !o)} style={{ position: 'relative' }} title={`${eng.tenant} · ${eng.env}`}>
        <div style={{ display: 'flex', flexDirection: 'column', lineHeight: 1.1 }}>
          <span className="label-eyebrow">Engagement</span>
          <span className="value" title={eng.tenant}>{eng.name} · {eng.tenant}</span>
        </div>
        <Icon name="chev-d" size={14} />
        {open && (
          <div style={{ position: 'absolute', top: 'calc(100% + 6px)', left: 0, minWidth: 320, background: 'var(--surface-2)', border: '1px solid var(--border-strong)', borderRadius: 'var(--radius-2)', boxShadow: 'var(--shadow-overlay)', zIndex: 10, padding: 4 }}>
            {ENGAGEMENTS.map(e => (
              <div key={e.id} onClick={(ev) => { ev.stopPropagation(); setActiveEng(e.id); setOpen(false); }} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '8px 10px', borderRadius: 2, cursor: 'pointer', background: e.id === activeEng ? 'var(--surface-3)' : 'transparent' }}>
                <div style={{ display: 'flex', flexDirection: 'column' }}>
                  <span style={{ fontSize: 13, color: 'var(--fg-1)' }}>{e.name}</span>
                  <span className="mono" style={{ fontSize: 11, color: 'var(--fg-3)' }}>{e.tenant} · {e.env}</span>
                </div>
                <RungPill rung={e.rung} />
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="palette" onClick={onPalette}>
        <button className="palette-trigger">
          <Icon name="palette" size={14} />
          <span>Search engagements, suites, templates, evidence…</span>
          <kbd>⌘K</kbd>
        </button>
      </div>

      <div className="user">
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', lineHeight: 1.2 }}>
          <span style={{ fontSize: 12.5, color: 'var(--fg-1)' }}>C. Cates</span>
          <span className="role">FDI consultant · dual-approver</span>
        </div>
        <div className="avatar">CC</div>
      </div>
    </header>
  );
}

// ── Side rail ─────────────────────────────────────────────────────────
function SideRail({ screen, goTo, railCollapsed, setRailCollapsed }) {
  const items = [
    { group: 'Operate' },
    { id: 'command-center',  label: 'Command Center',   icon: 'engagement' },
    { id: 'onboarding',      label: 'Onboarding',       icon: 'plus' },
    { id: 'replication-lab', label: 'Replication Lab',  icon: 'lab' },
    { id: 'harness',         label: 'Conformance Harness', icon: 'harness' },
    { group: 'Govern' },
    { id: 'ladder',          label: 'Readiness Ladder', icon: 'ladder' },
    { id: 'registry',        label: 'Template Registry',icon: 'registry' },
    { id: 'security',        label: 'Security · IDCS',  icon: 'shield' },
    { id: 'audit',           label: 'Audit Log',        icon: 'audit' },
    { group: 'Deliver' },
    { id: 'deploy',          label: 'Deploy / Rollback',icon: 'deploy' },
    { id: 'proof',           label: 'Proof Pack Studio',icon: 'proof' },
    { group: 'Roadmap' },
    { id: 'twin',            label: 'Living Twin (preview)', icon: 'twin' },
    { id: 'roadmap-external', label: 'Roadmap ↗',       icon: 'arrow-r', external: '../../roadmap.html' },
  ];
  return (
    <nav className="rail">
      {items.map((it, i) => it.group ? (
        <div key={i} className="group">{it.group}</div>
      ) : it.external ? (
        <a key={it.id} className="rail-item" href={it.external} target="_blank" rel="noopener noreferrer" title={railCollapsed ? it.label : undefined} style={{ textDecoration: 'none' }}>
          <Icon name={it.icon} size={18} className="ico" />
          <span className="label">{it.label}</span>
        </a>
      ) : (
        <div key={it.id} className={`rail-item ${screen === it.id ? 'active' : ''}`} onClick={() => goTo(it.id)} title={railCollapsed ? it.label : undefined} aria-current={screen === it.id ? 'page' : undefined}>
          <Icon name={it.icon} size={18} className="ico" />
          <span className="label">{it.label}</span>
        </div>
      ))}
      <div className="spacer" />
      <button className="collapse-toggle" onClick={() => setRailCollapsed(c => !c)} title={railCollapsed ? 'Expand' : 'Collapse'}>
        <Icon name={railCollapsed ? 'expand' : 'collapse'} size={12} />
        {!railCollapsed && <span style={{ marginLeft: 8 }}>Collapse</span>}
      </button>
    </nav>
  );
}

// ── Command palette ───────────────────────────────────────────────────
function CommandPalette({ onClose, goTo }) {
  const { PALETTE_ITEMS } = window.FDIData;
  const [q, setQ] = useStateA('');
  const [sel, setSel] = useStateA(0);
  const filtered = PALETTE_ITEMS.filter(it => it.label.toLowerCase().includes(q.toLowerCase()));
  const SCREEN_FOR = { engagement: 'command-center', harness: 'harness', ladder: 'ladder', proof: 'proof', registry: 'registry', deploy: 'deploy', lab: 'replication-lab', audit: 'audit', rollback: 'deploy', graph: 'replication-lab' };

  return (
    <div className="palette-overlay" onClick={onClose}>
      <div className="palette-box" onClick={(e) => e.stopPropagation()}>
        <input autoFocus value={q} onChange={e => { setQ(e.target.value); setSel(0); }} placeholder="Type a command — go to, run, promote, generate, issue…" />
        <div className="palette-list">
          {filtered.map((it, i) => (
            <div key={i} className={`pi ${i === sel ? 'sel' : ''}`} onClick={() => goTo(SCREEN_FOR[it.where] || 'command-center')}>
              <Icon name={({ engagement: 'engagement', harness: 'harness', ladder: 'ladder', proof: 'proof', registry: 'registry', deploy: 'deploy', lab: 'lab', rollback: 'rollback', graph: 'graph', audit: 'audit' })[it.where] || 'arrow-r'} size={14} className="ico" />
              <span className="label">{it.label}</span>
              <span className="where">{it.where}</span>
            </div>
          ))}
          {filtered.length === 0 && <div className="pi" style={{ color: 'var(--fg-3)' }}>No matches.</div>}
        </div>
      </div>
    </div>
  );
}

Object.assign(window, { AppShell, TopBar, SideRail, CommandPalette, HelpModal });
