/* ReadinessLadder.jsx — full 12-rung ladder with gate cards on the side */

function ReadinessLadder({ goTo, activeEng }) {
  const { RUNGS, ENGAGEMENTS } = window.FDIData;
  const eng = ENGAGEMENTS.find(e => e.id === activeEng);
  const current = eng?.rung ?? 4;
  const [picked, setPicked] = React.useState(current + 1);
  const [confirmRung, setConfirmRung] = React.useState(null);
  const target = RUNGS[picked];

  // Evidence gates per rung (mirrors lab/readiness.py EVIDENCE_GATES)
  const GATES = {
    0: [['scan_report_json', true], ['classifier_output_json', true]],
    1: [['manifest_yaml_on_disk', true], ['physical_ddl_files_on_disk', true]],
    2: [['successful_deploy_report_on_oracle_free', true], ['forced_failure_rollback_proof', true]],
    3: [['seeded_catalog_test_passed', true], ['legacy_obia_test_passed', true], ['hierarchy_hell_test_passed', true], ['parameter_leak_test_passed', true], ['grant_rbac_test_passed', true], ['mutation_test_passed', true], ['rollback_test_passed', true]],
    4: [['semantic_model_diff_proven_against_fixtures', true], ['workbook_dependency_mapping_proven_against_fixtures', true], ['augmentation_parameterization_proven_against_fixtures', true], ['static_harness_label_disclaims_live_proof', true]],
    5: [['real_idp_token_issued', false], ['token_introspection_succeeded', false], ['audit_log_records_auth_attempt', false]],
    6: [['list_catalog_objects_via_rest_succeeded', false], ['fetch_workbook_metadata_via_rest_succeeded', false], ['no_write_calls_made_during_validation', false]],
    7: [['live_import_succeeded', false], ['before_after_artifact_hash_diff_recorded', false], ['audit_log_records_import', false]],
    8: [['live_import_followed_by_rollback_succeeded', false], ['post_rollback_artifact_hash_matches_pre_import', false], ['audit_log_records_both_operations', false]],
    9: [['read_only_scan_against_real_customer_tenant', false]],
    10: [['production_read_deploy_signed_off', false]],
    11: [['controlled_write_validated', false], ['dual_control_approval_logged', false], ['audit_log_entries_present', false]],
  };

  return (
    <>
      <div className="page-head">
        <div>
          <div className="crumbs">{eng?.name} · {eng?.tenant} › readiness</div>
          <h1>Readiness Ladder</h1>
          <p className="sub">12 rungs. Promotion is one rung at a time, gated by evidence. Demotion is always allowed.</p>
        </div>
        <div className="actions">
          <Button kind="ghost" icon="audit">Demotion history (1)</Button>
          <Button kind="primary" icon="check" disabled>Promote rung — gate not met</Button>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 24, alignItems: 'flex-start' }}>
        {/* Ladder */}
        <div className="panel">
          <PanelHead title="Rungs" right={<span className="mono">{eng?.name}</span>} />
          <div className="ladder">
            {[...RUNGS].reverse().map(r => {
              const reached = r.ix <= current;
              const cur = r.ix === current;
              const next = r.ix === current + 1;
              const state = cur ? 'current' : next ? 'next' : reached ? 'pass' : 'locked';
              return (
                <div key={r.ix} className={`rung ${state} ${r.cat}`} onClick={() => setPicked(r.ix)} style={{ cursor: 'pointer' }} aria-label={`Rung ${r.ix + 1}: ${r.name}`}>
                  <div className="ix">{String(r.ix).padStart(2, '0')}</div>
                  <div>
                    <div className="name" style={{ color: state === 'locked' ? 'var(--fg-disabled)' : 'var(--fg-1)' }}>{r.name}</div>
                    <div className="meta">{r.cat === 'static' ? 'static / simulator proof' : r.cat === 'live' ? 'live OAC proof' : 'client-tenant proof'}</div>
                  </div>
                  <div className="right">
                    {cur && <Pill tone="fail" dot={false}>CURRENT</Pill>}
                    {next && <Pill tone="warn" dot={false}>NEXT</Pill>}
                    {reached && !cur && <Icon name="check" size={14} style={{ color: 'var(--cert-green)' }} />}
                    <span className="cat-dot" />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Gate detail */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="panel padded" style={{ borderLeft: '3px solid var(--warn-amber)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 10 }}>
              <div>
                <div className="label-eyebrow" style={{ fontSize: 10.5, color: 'var(--fg-3)', letterSpacing: '0.08em', textTransform: 'uppercase' }}>Gate · promotion to</div>
                <h2 className="mono" style={{ fontSize: 16, marginTop: 4 }}>{target.name}</h2>
              </div>
              <Pill tone={picked > current + 1 ? 'locked' : 'warn'}>
                {picked <= current ? 'ALREADY REACHED' : picked === current + 1 ? 'EVIDENCE NEEDED' : 'CANNOT SKIP RUNGS'}
              </Pill>
            </div>
            <p style={{ fontSize: 13, color: 'var(--fg-2)', margin: '0 0 12px' }}>
              Required evidence to claim this rung. The system verifies each artifact exists on disk and was produced by an approved validator.
            </p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              {(GATES[picked] || []).map(([k, have]) => (
                <div key={k} style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '6px 0', borderTop: '1px solid var(--border-soft)' }}>
                  <span style={{ width: 16, height: 16, borderRadius: '50%', background: have ? 'var(--cert-green)' : 'var(--surface-3)', border: have ? 'none' : '1px solid var(--border-strong)', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
                    {have && <Icon name="check" size={11} style={{ color: '#fff' }}/>}
                  </span>
                  <span className="mono" style={{ fontSize: 12, color: have ? 'var(--fg-1)' : 'var(--fg-disabled)' }}>{k}</span>
                  <span style={{ marginLeft: 'auto' }}>{have ? <Pill tone="cert" dot={false}>PRESENT</Pill> : <Pill tone="locked" dot={false}>MISSING</Pill>}</span>
                </div>
              ))}
            </div>
            <div style={{ marginTop: 16, display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
              {confirmRung === picked ? (
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8, fontSize: 13, color: 'var(--warn-amber)', padding: '6px 10px', background: 'var(--warn-amber-tint)', border: '1px solid rgba(216,154,30,0.35)', borderRadius: 'var(--radius-1)' }}>
                  Confirm promote rung {picked + 1}?
                  <button onClick={() => { /* promote logic */ setConfirmRung(null); }} className="btn cert tiny" style={{ borderRadius: 'var(--radius-2)' }}>Yes, promote</button>
                  <button onClick={() => setConfirmRung(null)} className="btn ghost tiny">Cancel</button>
                </span>
              ) : (
                <Button kind="primary" icon="check" onClick={() => setConfirmRung(picked)} disabled={picked !== current + 1 || (GATES[picked] || []).some(([, h]) => !h)}>
                  Promote to {target.name}
                </Button>
              )}
              <Button kind="ghost" icon="evidence">View evidence files</Button>
            </div>
          </div>

          <div className="panel padded">
            <div className="label-eyebrow" style={{ fontSize: 10.5, color: 'var(--fg-3)', letterSpacing: '0.08em', textTransform: 'uppercase', marginBottom: 8 }}>Demotion history</div>
            <div className="timeline" style={{ paddingLeft: 18 }}>
              <div className="tl-item">
                <span className="dotmark" style={{ background: 'var(--demote-rust)' }}></span>
                <div>
                  <span className="t">Demoted from <span className="mono" style={{ color: 'var(--fg-1)' }}>FDI_CONFORMANCE_CERTIFIED</span> → <span className="mono" style={{ color: 'var(--fg-1)' }}>ORACLE_FIXTURE_WRITE_STAGED</span></span>
                  <div className="m">Reason: parameter_leak_detection failed in fixture run · auto-demote</div>
                </div>
                <span className="when">2026-05-16 11:14 UTC</span>
              </div>
              <div className="tl-item">
                <span className="dotmark" style={{ background: 'var(--cert-green)' }}></span>
                <div>
                  <span className="t">Promoted to <span className="mono" style={{ color: 'var(--fg-1)' }}>FDI_CONFORMANCE_CERTIFIED</span></span>
                  <div className="m">9/9 measured categories asserted · scorer manifest 7f3a91c4</div>
                </div>
                <span className="when">2026-05-15 18:02 UTC</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}

Object.assign(window, { ReadinessLadder });
