/* SecurityIdcs.jsx — IDCS role assignment map + credential freshness */

function SecurityIdcs({ goTo, activeEng }) {
  const { ENGAGEMENTS } = window.FDIData;
  const eng = ENGAGEMENTS.find(e => e.id === activeEng);
  const ROWS = [
    { idcs: 'FDI_Admins',       oac: 'BI Service Administrator', source: 'PDSC sync', when: '2026-05-18 09:14 UTC', status: 'ACTIVE',  tone: 'cert' },
    { idcs: 'FDI_Authors',      oac: 'BI Author',                source: 'PDSC sync', when: '2026-05-18 09:14 UTC', status: 'ACTIVE',  tone: 'cert' },
    { idcs: 'FDI_Consumers',    oac: 'BI Consumer',              source: 'Manual',    when: '2026-05-15 11:30 UTC', status: 'WARN · not synced via PDSC', tone: 'warn' },
    { idcs: 'Analytics_Leads',  oac: 'BI Author',                source: 'Manual',    when: '2026-05-10 08:00 UTC', status: 'WARN · 8 days since sync',    tone: 'warn' },
    { idcs: 'PracticeIP_Authors', oac: 'BI Author',              source: 'PDSC sync', when: '2026-05-18 09:14 UTC', status: 'ACTIVE',  tone: 'cert' },
    { idcs: 'Audit_Readers',    oac: 'BI Consumer',              source: 'PDSC sync', when: '2026-05-18 09:14 UTC', status: 'ACTIVE',  tone: 'cert' },
  ];

  return (
    <>
      <div className="page-head">
        <div>
          <div className="crumbs">{eng?.name} · {eng?.tenant} › security › idcs</div>
          <h1>Security · IDCS role assignment map</h1>
          <p className="sub">Identity Cloud Service group mapping to OAC application roles. PDSC-synced rows are auto-managed; manual rows require sign-off.</p>
        </div>
        <div className="actions">
          <Button kind="ghost" icon="audit">View audit log</Button>
          <Button kind="secondary" icon="rollback">Re-sync PDSC</Button>
          <Button kind="primary" icon="check">Validate role map</Button>
        </div>
      </div>

      <div className="oci-bar">
        <OciBadge region="us-ashburn-1" compartment={`ocid1.compartment.oc1..aaa${eng?.id?.slice(-4) || '0000'}`} label={`FDI Practice — ${eng?.name}`} />
        <NetworkPathIndicator state="public" ms={142}/>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 360px', gap: 16, marginTop: 16 }}>
        {/* MAIN PANEL */}
        <div className="panel">
          <PanelHead title="IDCS role assignment map" right={<CredentialFreshness rotated="2026-04-12" state="fresh" />}/>

          <div style={{ padding: '12px 16px', display: 'flex', alignItems: 'center', gap: 12, borderBottom: '1px solid var(--border-soft)' }}>
            <span className="micro" style={{ color: 'var(--fg-3)' }}>IDCS Domain</span>
            <span className="mono" style={{ fontSize: 12.5, color: 'var(--fg-1)' }}>idcs-a7c2f3.identity.oraclecloud.com</span>
            <span className="pill" style={{ background: 'rgba(74,141,216,0.16)', color: 'var(--idcs-native-color)', border: '1px solid rgba(74,141,216,0.3)' }}><span className="dot" style={{ background: 'var(--idcs-native-color)' }}/>NATIVE</span>
          </div>

          {/* table */}
          <div className="idcs-table">
            <div className="idcs-row idcs-head">
              <span>IDCS group</span>
              <span>OAC application role</span>
              <span>Source</span>
              <span>Last synced</span>
              <span>Status</span>
            </div>
            {ROWS.map((r, i) => (
              <div key={i} className="idcs-row">
                <span className="mono" style={{ color: 'var(--fg-1)', fontSize: 12.5 }}>{r.idcs}</span>
                <span style={{ fontSize: 13, color: 'var(--fg-1)' }}>{r.oac}</span>
                <span>
                  <Pill tone={r.source === 'PDSC sync' ? 'sys' : 'warn'} dot={false}>{r.source.toUpperCase()}</Pill>
                </span>
                <span className="mono" style={{ color: 'var(--fg-3)', fontSize: 11.5 }}>{r.when}</span>
                <Pill tone={r.tone}>{r.status}</Pill>
              </div>
            ))}
          </div>
        </div>

        {/* SIDE PANELS */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="panel padded">
            <div className="micro" style={{ color: 'var(--fg-3)', letterSpacing: '0.08em', textTransform: 'uppercase' }}>Federation</div>
            <h3 style={{ marginTop: 4 }}>Native IDCS</h3>
            <p style={{ fontSize: 13, color: 'var(--fg-2)', marginTop: 4 }}>
              This domain uses Oracle's native Identity Cloud Service. No external federation is configured.
            </p>
            <div style={{ marginTop: 10, display: 'flex', flexDirection: 'column', gap: 6 }}>
              {[
                ['NATIVE',         'sys',  true],
                ['ADFS-FEDERATED', 'neg',  false],
                ['AZURE-AD-FEDERATED', 'neg', false],
                ['OKTA-FEDERATED', 'neg',  false],
              ].map(([n, t, on]) => (
                <div key={n} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <span className="mono" style={{ fontSize: 12, color: on ? 'var(--fg-1)' : 'var(--fg-disabled)' }}>{n}</span>
                  {on ? <Pill tone={t} dot={false}>ACTIVE</Pill> : <span className="mono" style={{ fontSize: 11, color: 'var(--fg-disabled)' }}>—</span>}
                </div>
              ))}
            </div>
          </div>

          <div className="panel padded">
            <div className="micro" style={{ color: 'var(--fg-3)', letterSpacing: '0.08em', textTransform: 'uppercase' }}>Credentials</div>
            <h3 style={{ marginTop: 4 }}>Secret rotation</h3>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 8 }}>
              <CredentialFreshness rotated="2026-04-12" state="fresh"   label="OAC client secret" />
              <CredentialFreshness rotated="2026-03-04" state="stale"   label="ADW wallet"        />
              <CredentialFreshness rotated="2025-11-22" state="expired" label="Fusion OAuth"      />
            </div>
            <p style={{ fontSize: 12, color: 'var(--fg-3)', marginTop: 10 }}>
              Secrets are never displayed in plaintext. Rotation timestamps come from OCI Vault metadata.
            </p>
          </div>

          <div className="panel padded">
            <div className="micro" style={{ color: 'var(--fg-3)', letterSpacing: '0.08em', textTransform: 'uppercase' }}>Refused (last 7d)</div>
            <div style={{ marginTop: 8, display: 'flex', flexDirection: 'column', gap: 6 }}>
              <EvidenceCard tone="caught" label="CAUGHT" file="concierge_basic_auth_idcs_bypass" desc="Harness refused a basic-auth login path that would have bypassed IDCS." when="2026-05-17 09:12 UTC"/>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}

Object.assign(window, { SecurityIdcs });
