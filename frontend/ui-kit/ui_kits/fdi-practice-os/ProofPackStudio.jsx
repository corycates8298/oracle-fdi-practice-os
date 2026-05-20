/* ProofPackStudio.jsx — certificate body, scorer manifest, coverage, not-claimed */

function ProofPackStudio({ goTo, activeEng }) {
  const { ENGAGEMENTS, ARTIFACT_DETAIL } = window.FDIData;
  const eng = ENGAGEMENTS.find(e => e.id === activeEng);
  const packSha = ARTIFACT_DETAIL?.hash || '7f3a91c4b21cd041e9…';

  return (
    <>
      <div className="page-head">
        <div>
          <div className="crumbs">{eng?.name} · {eng?.tenant} › proof-pack-studio</div>
          <h1>Proof Pack & Certificate Studio</h1>
          <p className="sub">Boardroom-ready · auditor-ready. Every line traceable. Receipts engine.</p>
        </div>
        <div className="actions">
          <Button kind="ghost" icon="evidence">Re-verification commands</Button>
          <Button kind="secondary" icon="evidence">Export Markdown</Button>
          <Button kind="primary" icon="proof">Export PDF + ZIP</Button>
        </div>
      </div>

      <div className="oci-bar">
        <OciBadge region="us-ashburn-1" compartment={`ocid1.compartment.oc1..aaa${eng?.tenant?.slice(-4)}`} label={`${eng?.name} — certified output`}/>
        <PlaneIndicator plane="PLANE_STATIC"/>
      </div>

      <div className="proof">
        {/* seal column */}
        <div className="seal-col">
          <img src="../../assets/certificate-seal.svg" alt="Certificate" style={{ color: 'var(--cert-green)' }}/>
          <div style={{ textAlign: 'center' }}>
            <Pill tone="cert">CERTIFIED · STATIC CONFORMANCE</Pill>
            <div className="mono" style={{ fontSize: 11, color: 'var(--fg-3)', marginTop: 6 }}>SHA {packSha}</div>
            <div className="meta" style={{ marginTop: 2 }}>signed 2026-05-18 14:02 UTC</div>
          </div>
          <div style={{ background: 'var(--surface-1)', border: '1px solid var(--border-strong)', borderRadius: 4, padding: 12, fontSize: 12, color: 'var(--fg-2)', width: '100%' }}>
            <div className="label-eyebrow" style={{ fontSize: 10.5, color: 'var(--fg-3)', letterSpacing: '0.08em', textTransform: 'uppercase', marginBottom: 6 }}>Re-verify command</div>
            <pre style={{ background: 'var(--surface-inset)', borderRadius: 2, padding: 8, margin: 0, fontFamily: 'var(--font-mono)', fontSize: 11, color: 'var(--fg-1)', whiteSpace: 'pre-wrap' }}>{`practice certify verify \\
  --pack proof-2026-05-18-tenant-alpha.zip \\
  --sha 7f3a91c4b21cd041e9`}</pre>
          </div>
        </div>

        {/* body */}
        <div className="body">
          <div className="sect">
            <h4>Certificate body</h4>
            <div className="kv">
              <span className="k">engagement</span>     <span className="v">{eng?.name}</span>
              <span className="k">tenant</span>         <span className="v">{eng?.tenant} · {eng?.env}</span>
              <span className="k">readiness</span>      <span className="v">OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED</span>
              <span className="k">conformance score</span><span className="v" style={{ color: 'var(--cert-green)' }}>100.0% (9/9 measured)</span>
              <span className="k">scorer manifest</span><span className="v">scorer_manifest_v3.json</span>
              <span className="k">coverage</span>       <span className="v">9 measured · 5 future · 0 skipped</span>
              <span className="k">negative ctrls caught</span><span className="v" style={{ color: 'var(--negative-violet)' }}>12 / 12</span>
              <span className="k">signed by</span>      <span className="v">C. Cates (dual-approver) + D. Pearson (lead)</span>
              <span className="k">signed at</span>      <span className="v">2026-05-18 14:02:31 UTC</span>
              <span className="k">SHA-256</span>        <span className="v">7f3a91c4b21cd041e9 39b8a2e7c0142fe1</span>
            </div>
          </div>

          <div className="sect">
            <h4>Scorer manifest — measured categories</h4>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr auto auto auto', gap: '4px 16px', fontSize: 12.5 }}>
              <div className="mono" style={{ color: 'var(--fg-3)', fontSize: 10.5, letterSpacing: '0.06em', textTransform: 'uppercase' }}>category</div>
              <div className="mono" style={{ color: 'var(--fg-3)', fontSize: 10.5, letterSpacing: '0.06em', textTransform: 'uppercase' }}>required</div>
              <div className="mono" style={{ color: 'var(--fg-3)', fontSize: 10.5, letterSpacing: '0.06em', textTransform: 'uppercase' }}>observed</div>
              <div className="mono" style={{ color: 'var(--fg-3)', fontSize: 10.5, letterSpacing: '0.06em', textTransform: 'uppercase' }}>status</div>
              {[
                ['seeded_exclusion','100%','100.0%'],
                ['legacy_obia_handling','≥98%','100.0%'],
                ['prefix_origin_classification','≥95%','97.4%'],
                ['role_classification','≥95%','100.0%'],
                ['grain_inference_safety','100%','100.0%'],
                ['parameter_leak_detection','100%','100.0%'],
                ['hierarchy_fanout_detection','100%','100.0%'],
                ['lifecycle_exclusion','100%','100.0%'],
                ['manual_review_honesty','100%','100.0%'],
              ].map(([n, r, o]) => (
                <React.Fragment key={n}>
                  <span className="mono" style={{ color: 'var(--fg-1)' }}>{n}</span>
                  <span className="mono" style={{ color: 'var(--fg-3)' }}>{r}</span>
                  <span className="mono" style={{ color: 'var(--cert-green)' }}>{o}</span>
                  <Pill tone="cert" dot={false}>PASS</Pill>
                </React.Fragment>
              ))}
            </div>
          </div>

          {/* warnings */}
          <div className="sect" style={{ borderLeft: '3px solid var(--warn-amber)' }}>
            <h4>Warnings — surfaced, not suppressed</h4>
            <ul style={{ margin: 0, paddingLeft: 18, color: 'var(--fg-2)', fontSize: 13, lineHeight: 1.7 }}>
              <li>Row-count tolerance triggered: <span className="mono">269 / 271 (0.5%)</span> — within bounds, surfaced for sign-off.</li>
              <li><span className="mono">grant_rbac_safety</span> reported a warn on the Oracle Free environment — review before deploy.</li>
            </ul>
          </div>

          {/* not claimed — with required boilerplate */}
          <div className="sect" style={{ borderLeft: '3px solid var(--warn-amber)' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
              <Pill tone="warn">NOT CLAIMED</Pill>
              <h4 style={{ margin: 0 }}>This proof pack does not claim:</h4>
            </div>
            <ul style={{ margin: 0, paddingLeft: 18, color: 'var(--fg-2)', fontSize: 13, lineHeight: 1.7 }}>
              <li>Live OAC REST integration (rung <span className="mono" style={{ color: 'var(--fg-1)' }}>OAC_LIVE_API_READ_VALIDATED</span> not reached)</li>
              <li>Live OAC import or rollback</li>
              <li>External customer-tenant validation</li>
              <li>Client-ready read/write deploy</li>
              <li>Living Twin simulation (preview-only feature)</li>
            </ul>
            <div style={{ marginTop: 12, paddingTop: 12, borderTop: '1px dashed rgba(216,154,30,0.4)' }}>
              <div className="micro" style={{ color: 'var(--warn-amber)', letterSpacing: '0.08em', textTransform: 'uppercase', marginBottom: 6 }}>Required boilerplate — included verbatim in every proof pack</div>
              <ul style={{ margin: 0, paddingLeft: 18, color: 'var(--fg-2)', fontSize: 12.5, lineHeight: 1.7 }}>
                <li>This certificate does not assert compatibility with Oracle's next scheduled FDI upgrade patch.</li>
                <li>This certificate does not assert that custom extensions will survive FDI patch 25.R1 or later.</li>
                <li>This certificate does not replace Oracle's Cloud Readiness assessment.</li>
                <li>Static conformance (<span className="mono" style={{ color: 'var(--fg-1)' }}>OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED</span>) does not imply live OAC API validation.</li>
                <li><strong>This tool is not affiliated with, endorsed by, or a product of Oracle Corporation.</strong></li>
              </ul>
            </div>
          </div>
        </div>
      </div>

      <ChainOfCustody/>
    </>
  );
}

Object.assign(window, { ProofPackStudio, ChainOfCustody });

function ChainOfCustody() {
  const [open, setOpen] = React.useState(true);
  const [artOpen, setArtOpen] = React.useState(false);
  const artifacts = [
    { name: '001_cost_center_master.sql',     sha: 'sha256:abc1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcd' },
    { name: '002_hierarchy_relationships.sql',sha: 'sha256:def4567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef1' },
    { name: '003_robust_fact_costcenter.sql', sha: 'sha256:9876543210fedcba9876543210fedcba9876543210fedcba9876543210fedcba9' },
    { name: 'grants.sql',                     sha: 'sha256:1a2b3c4d5e6f7890a1b2c3d4e5f6789012345abcdef67890123456789abcdef01' },
    { name: 'tests/validation.sql',           sha: 'sha256:fedcba0987654321fedcba0987654321fedcba0987654321fedcba0987654321a' },
    { name: 'model.smml.json',                sha: 'sha256:00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff0' },
    { name: 'wb_costcenter_overview.dva',     sha: 'sha256:aabbccddeeff00112233445566778899aabbccddeeff00112233445566778899a' },
    { name: 'aug_subject_areas.json',         sha: 'sha256:1122334455667788aabbccddeeff00114488ccddeeff001122334455667788aab' },
  ];

  return (
    <div className="chain-block">
      <div className="chain-head" onClick={() => setOpen(o => !o)}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <Icon name={open ? 'chev-d' : 'chev-r'} size={12}/>
          <h4>Chain of custody</h4>
        </div>
        <span className="sha">SHA-256 (full chain) · 7f3a91c4b21cd041e9...39b8a2e7c0142fe1</span>
      </div>
      {open && (
        <>
          <div className="chain-grid">
            <span className="k">execution_principal</span><span className="v">c.consultant@practice.com <span style={{ color: 'var(--fg-3)' }}>(IDCS UPN)</span></span>
            <span className="k">execution_host</span><span className="v">ocid1.instance.oc1.iad.abcde1234567890fghij <span style={{ color: 'var(--fg-3)' }}>(compute-01.practice.oci)</span></span>
            <span className="k">target_tenant</span><span className="v">https://oax1111111111.analytics.ocp.oraclecloud.com</span>
            <span className="k">oci_compartment</span><span className="v">ocid1.compartment.oc1..aaaaaaaa3kf91c4b21cd041</span>
            <span className="k">harness_version</span><span className="v">v0.9.4 · git SHA abc1234</span>
            <span className="k">scoring_engine</span><span className="v">scorer_v2.py · SHA def5678</span>
            <span className="k">run_timestamp</span><span className="v">2026-05-18T14:02:31Z</span>
            <span className="k">artifact_hashes</span>
            <div className="chain-artifacts">
              <div className="ah" onClick={() => setArtOpen(o => !o)}>
                <span><Icon name={artOpen ? 'chev-d' : 'chev-r'} size={11}/> <span style={{ marginLeft: 4 }}>{artifacts.length} artifacts · click to {artOpen ? 'collapse' : 'expand'}</span></span>
                <span style={{ color: 'var(--fg-3)' }}>all hashes verified</span>
              </div>
              {artOpen && (
                <div className="alist">
                  {artifacts.map(a => (
                    <div key={a.name}><span className="name">{a.name}</span><span className="sha">→ {a.sha}</span></div>
                  ))}
                </div>
              )}
            </div>
          </div>
          <div style={{ marginTop: 10, fontSize: 11.5, color: 'var(--fg-3)' }}>
            <strong style={{ color: 'var(--fg-2)' }}>Pack fingerprint:</strong> <span className="mono">SHA-256(canonical-JSON(chain) ∥ canonical-JSON(report)) = 7f3a91c4b21cd041e9…</span>
          </div>
        </>
      )}
    </div>
  );
}
