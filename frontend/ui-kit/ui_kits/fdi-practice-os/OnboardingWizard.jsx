/* OnboardingWizard.jsx — 7-step client / tenant onboarding wizard */

function OnboardingWizard({ goTo }) {
  const [step, setStep] = React.useState(0);
  const [form, setForm] = React.useState({
    // step 1
    tenancy_ocid: 'ocid1.tenancy.oc1..aaaaaaaabcdef1234567890',
    compartment_ocid: 'ocid1.compartment.oc1..aaaaaaaa3kf91c4b21cd041',
    region: 'us-ashburn-1',
    // step 2
    oac_url: 'https://oax9999999999.analytics.ocp.oraclecloud.com',
    oac_version: '2026.Q1',
    fdi_provisioned: true,
    // step 3
    idcs_url: 'idcs-a7c2f3.identity.oraclecloud.com',
    idcs_client_id: 'a7c2f3b491cd041e9d8a',
    idcs_client_secret: '••••••••••••••••••',
    federation: 'native',
    // step 4
    adw_wallet: '',
    adw_schema: 'PRACTICE_USER',
    adw_password: '••••••••••••',
    adw_service: 'practice_high',
    // step 5
    fusion_skip: true,
    fusion_url: '',
    fusion_client_id: '',
    fusion_modules: { GL: true, AR: true, AP: false, FA: false, HCM: false, SCM: false, CX: false },
    // step 6
    client_name: 'Practice Demo Tenant',
    engagement_id: 'eng-2026-05-19-demo',
    engagement_type: 'New implementation',
    residency: 'us-ashburn-1',
    obia_version: '',
    // step 7
    preflight_run: false,
  });
  const [revealOcid, setRevealOcid] = React.useState(false);

  const set = (k, v) => setForm(f => ({ ...f, [k]: v }));

  const STEPS = [
    { id: 'oci',    label: 'OCI Identity',          icon: 'oci' },
    { id: 'oac',    label: 'OAC Service',           icon: 'lab' },
    { id: 'idcs',   label: 'IDCS / Auth',           icon: 'shield' },
    { id: 'adw',    label: 'ADW Connection',        icon: 'evidence' },
    { id: 'fusion', label: 'Fusion App (optional)', icon: 'audit' },
    { id: 'manifest', label: 'Engagement Manifest', icon: 'engagement' },
    { id: 'review', label: 'Review + Validate',     icon: 'check' },
  ];

  const REGIONS = ['us-ashburn-1','us-phoenix-1','eu-frankfurt-1','eu-amsterdam-1','ap-sydney-1','ap-tokyo-1','uk-london-1','ca-toronto-1'];
  const isEU = form.region.startsWith('eu-');

  const validUrl = /^https:\/\/[\w-]+\.analytics\.ocp\.oraclecloud\.com\/?$/.test(form.oac_url);
  const canNext = (() => {
    if (step === 0) return form.tenancy_ocid && form.compartment_ocid && form.region;
    if (step === 1) return validUrl && form.oac_version;
    if (step === 2) return form.idcs_url && form.idcs_client_id;
    if (step === 3) return form.adw_schema && form.adw_service;
    if (step === 4) return form.fusion_skip || (form.fusion_url && form.fusion_client_id);
    if (step === 5) return form.client_name && form.engagement_id && form.engagement_type;
    if (step === 6) return form.preflight_run;
    return false;
  })();

  return (
    <>
      <div className="page-head">
        <div>
          <div className="crumbs">portfolio › onboarding</div>
          <h1>Client / Tenant onboarding wizard</h1>
          <p className="sub">Seven steps. Every value is validated before next. No secrets stored in plaintext.</p>
        </div>
        <div className="actions">
          <Button kind="ghost">Cancel</Button>
        </div>
      </div>

      {/* Stepper */}
      <div className="wiz-stepper">
        {STEPS.map((s, i) => (
          <React.Fragment key={s.id}>
            <div className={`wiz-step ${i < step ? 'done' : ''} ${i === step ? 'active' : ''}`} onClick={() => i <= step && setStep(i)}>
              <span className="dot">{i < step ? <Icon name="check" size={12}/> : (i + 1)}</span>
              <span className="lbl">{s.label}</span>
            </div>
            {i < STEPS.length - 1 && <span className={`wiz-conn ${i < step ? 'done' : ''}`}/>}
          </React.Fragment>
        ))}
      </div>

      <div className="panel" style={{ marginTop: 18 }}>
        <PanelHead title={`Step ${step + 1} of ${STEPS.length} · ${STEPS[step].label}`} right={<span className="mono">{STEPS[step].id}.yaml</span>}/>
        <div style={{ padding: '20px 24px' }}>
          {step === 0 && (
            <div className="wiz-grid">
              <Field label="OCI Tenancy OCID" hint="Identifies your top-level OCI tenancy.">
                <div className="reveal-input">
                  <input type={revealOcid ? 'text' : 'password'} value={form.tenancy_ocid} onChange={e => set('tenancy_ocid', e.target.value)} className="mono" autoComplete="off" spellCheck={false} data-lpignore="true"/>
                  <button onClick={() => setRevealOcid(r => !r)}>{revealOcid ? 'Hide' : 'Reveal'}</button>
                </div>
              </Field>
              <Field label="OCI Compartment OCID" hint="The compartment where the OAC service lives.">
                <input value={form.compartment_ocid} onChange={e => set('compartment_ocid', e.target.value)} className="mono" autoComplete="off" spellCheck={false} data-lpignore="true"/>
              </Field>
              <Field label="OCI Region" hint="The region where artifacts will be created. Cannot be changed after onboarding.">
                <select value={form.region} onChange={e => { set('region', e.target.value); set('residency', e.target.value); }}>
                  {REGIONS.map(r => <option key={r}>{r}</option>)}
                </select>
              </Field>
              {isEU && (
                <div style={{ gridColumn: '1 / -1' }}>
                  <div className="wiz-banner warn">
                    <Icon name="shield" size={16} />
                    <span>Data residency constraint active — artifacts will not leave this region.</span>
                  </div>
                </div>
              )}
            </div>
          )}

          {step === 1 && (
            <div className="wiz-grid">
              <Field label="OAC Service URL" hint="Must end in .analytics.ocp.oraclecloud.com" error={!validUrl ? "Invalid OAC URL pattern." : null}>
                <input value={form.oac_url} onChange={e => set('oac_url', e.target.value)} className="mono" autoComplete="off" spellCheck={false} data-lpignore="true"/>
              </Field>
              <Field label="OAC Version">
                <select value={form.oac_version} onChange={e => set('oac_version', e.target.value)}>
                  {['2024.Q4','2025.Q1','2025.Q2','2025.Q3','2025.Q4','2026.Q1'].map(v => <option key={v}>{v}</option>)}
                </select>
              </Field>
              <Field label="FDI provisioned?" hint="Enable if this tenant has Fusion Data Intelligence provisioned.">
                <label className="toggle">
                  <input type="checkbox" checked={form.fdi_provisioned} onChange={e => set('fdi_provisioned', e.target.checked)}/>
                  <span>{form.fdi_provisioned ? 'Yes' : 'No'}</span>
                </label>
              </Field>
              {form.fdi_provisioned && (
                <div style={{ gridColumn: '1 / -1' }}>
                  <div className="wiz-banner fdi">
                    <Icon name="lock" size={16} />
                    <span><strong>PLANE_FDI_MANAGED detected.</strong> Oracle-managed content is read-only. The harness will refuse all writes to Oracle-seeded subject areas.</span>
                  </div>
                </div>
              )}
            </div>
          )}

          {step === 2 && (
            <div className="wiz-grid">
              <Field label="IDCS Domain URL" hint="Auto-derived from OAC URL but editable.">
                <input value={form.idcs_url} onChange={e => set('idcs_url', e.target.value)} className="mono"/>
              </Field>
              <Field label="Federation type">
                <select value={form.federation} onChange={e => set('federation', e.target.value)}>
                  <option value="native">Native IDCS</option>
                  <option value="adfs">ADFS</option>
                  <option value="azuread">Azure AD</option>
                  <option value="okta">Okta</option>
                </select>
              </Field>
              <Field label="Confidential Application Client ID">
                <input value={form.idcs_client_id} onChange={e => set('idcs_client_id', e.target.value)} className="mono" autoComplete="off" spellCheck={false} data-lpignore="true"/>
              </Field>
              <Field label="Client Secret" hint="Never displayed. Stored in OCI Vault; only the reference is kept.">
                <input type="password" value={form.idcs_client_secret} onChange={e => set('idcs_client_secret', e.target.value)} className="mono" autoComplete="off" spellCheck={false} data-lpignore="true"/>
              </Field>
              <div style={{ gridColumn: '1 / -1' }}>
                <Button kind="secondary" icon="play">Test auth flow</Button>
                <span className="mono" style={{ marginLeft: 12, fontSize: 12, color: 'var(--cert-green)' }}>● IDCS auth flow validated · token received · 200 OK</span>
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="wiz-grid">
              <Field label="ADW Wallet" hint="Upload a .zip wallet bundle. Stored in OCI Vault." span2>
                <div className="dropzone">
                  <Icon name="evidence" size={18}/>
                  <span>Drop wallet .zip here or <a>browse</a></span>
                  <span className="meta">Wallet contents are never persisted — only the OCI Vault reference is kept.</span>
                </div>
              </Field>
              <Field label="ADW Schema">
                <input value={form.adw_schema} onChange={e => set('adw_schema', e.target.value)} className="mono"/>
              </Field>
              <Field label="ADW Service Name">
                <select value={form.adw_service} onChange={e => set('adw_service', e.target.value)}>
                  <option>practice_high</option><option>practice_medium</option><option>practice_low</option><option>practice_tp</option><option>practice_tpurgent</option>
                </select>
              </Field>
              <Field label="ADW Password" hint="Redacted. Never shown.">
                <input type="password" value={form.adw_password} onChange={e => set('adw_password', e.target.value)} className="mono" autoComplete="off" spellCheck={false} data-lpignore="true"/>
              </Field>
              <div style={{ gridColumn: '1 / -1' }}>
                <Button kind="secondary" icon="play">Test connection</Button>
                <span className="mono" style={{ marginLeft: 12, fontSize: 12, color: 'var(--cert-green)' }}>● ADW reachable · 38ms · service practice_high</span>
              </div>
            </div>
          )}

          {step === 4 && (
            <div className="wiz-grid">
              <div style={{ gridColumn: '1 / -1', display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '8px 12px', background: 'var(--surface-2)', borderRadius: 2, border: '1px solid var(--border-soft)' }}>
                <span style={{ fontSize: 13, color: 'var(--fg-2)' }}>Fusion Application integration is optional — skip if this engagement is OAC-only.</span>
                <label className="toggle">
                  <input type="checkbox" checked={form.fusion_skip} onChange={e => set('fusion_skip', e.target.checked)}/>
                  <span>Skip Fusion</span>
                </label>
              </div>
              {!form.fusion_skip && <>
                <Field label="Fusion Base URL">
                  <input value={form.fusion_url} onChange={e => set('fusion_url', e.target.value)} className="mono" autoComplete="off" spellCheck={false} data-lpignore="true"/>
                </Field>
                <Field label="Fusion OAuth Client ID">
                  <input value={form.fusion_client_id} onChange={e => set('fusion_client_id', e.target.value)} className="mono" autoComplete="off" spellCheck={false} data-lpignore="true"/>
                </Field>
                <Field label="Fusion OAuth Client Secret">
                  <input type="password" value="••••••••••••••••" readOnly className="mono" autoComplete="off" spellCheck={false} data-lpignore="true"/>
                </Field>
                <Field label="Modules in scope" span2>
                  <div className="modules">
                    {['GL','AR','AP','FA','HCM','SCM','CX'].map(m => (
                      <label key={m} className="mod">
                        <input type="checkbox" checked={form.fusion_modules[m]} onChange={e => set('fusion_modules', { ...form.fusion_modules, [m]: e.target.checked })}/>
                        <span>{m}</span>
                      </label>
                    ))}
                  </div>
                </Field>
              </>}
            </div>
          )}

          {step === 5 && (
            <div className="wiz-grid">
              <Field label="Client name">
                <input value={form.client_name} onChange={e => set('client_name', e.target.value)}/>
              </Field>
              <Field label="Engagement ID" hint="Auto-generated; editable before creation.">
                <input value={form.engagement_id} onChange={e => set('engagement_id', e.target.value)} className="mono"/>
              </Field>
              <Field label="Engagement type">
                <select value={form.engagement_type} onChange={e => set('engagement_type', e.target.value)}>
                  <option>New implementation</option><option>Migration from OBIA</option><option>OAC Upgrade</option><option>FDI Adoption</option>
                </select>
              </Field>
              <Field label="Data residency declaration" hint="Must match OCI region.">
                <select value={form.residency} onChange={e => set('residency', e.target.value)}>
                  {REGIONS.map(r => <option key={r}>{r}</option>)}
                </select>
              </Field>
              {form.engagement_type === 'Migration from OBIA' && (
                <Field label="OBIA version">
                  <select value={form.obia_version} onChange={e => set('obia_version', e.target.value)}>
                    <option value="">— select —</option>
                    {['11.1.1.7','11.1.1.8','11.1.1.9','11.1.1.10','11.1.1.11'].map(v => <option key={v}>{v}</option>)}
                  </select>
                </Field>
              )}
            </div>
          )}

          {step === 6 && (
            <div>
              {/* summary */}
              <h3 style={{ marginBottom: 10 }}>Summary</h3>
              <div className="review-grid">
                <ReviewKv k="OCI Tenancy"          v={form.tenancy_ocid}/>
                <ReviewKv k="OCI Compartment"      v={form.compartment_ocid}/>
                <ReviewKv k="OCI Region"           v={form.region}/>
                <ReviewKv k="OAC URL"              v={form.oac_url}/>
                <ReviewKv k="OAC Version"          v={form.oac_version}/>
                <ReviewKv k="FDI provisioned"      v={form.fdi_provisioned ? 'Yes (PLANE_FDI_MANAGED active)' : 'No'}/>
                <ReviewKv k="IDCS Domain"          v={form.idcs_url}/>
                <ReviewKv k="IDCS Client ID"       v={form.idcs_client_id}/>
                <ReviewKv k="IDCS Client Secret"   v="••••••• [redacted]"/>
                <ReviewKv k="Federation"           v={form.federation}/>
                <ReviewKv k="ADW Schema"           v={form.adw_schema}/>
                <ReviewKv k="ADW Service"          v={form.adw_service}/>
                <ReviewKv k="ADW Password"         v="••••••• [redacted]"/>
                <ReviewKv k="Fusion"               v={form.fusion_skip ? 'skipped' : `${form.fusion_url} · modules ${Object.keys(form.fusion_modules).filter(k => form.fusion_modules[k]).join(', ') || 'none'}`}/>
                <ReviewKv k="Client"               v={form.client_name}/>
                <ReviewKv k="Engagement ID"        v={form.engagement_id}/>
                <ReviewKv k="Engagement type"      v={form.engagement_type}/>
                <ReviewKv k="Data residency"       v={form.residency}/>
              </div>

              <h3 style={{ marginTop: 24, marginBottom: 10 }}>Pre-flight check</h3>
              <Button kind="secondary" icon="play" onClick={() => set('preflight_run', true)} disabled={form.preflight_run}>
                {form.preflight_run ? 'Pre-flight complete' : 'Run pre-flight check'}
              </Button>
              {form.preflight_run && (
                <div style={{ marginTop: 14, display: 'flex', flexDirection: 'column', gap: 8 }}>
                  <NetworkPathIndicator state="public" endpoint={form.oac_url.replace('https://', '')} ms={142} note="OAC reachable"/>
                  <PreflightLine ok label="IDCS auth flow validated"        meta="token received · 200 OK · audit-logged"/>
                  <PreflightLine ok label="ADW connection successful"        meta={`38ms · service ${form.adw_service} · wallet stored in OCI Vault`}/>
                  <PreflightLine ok label="OCI compartment access verified"  meta={form.compartment_ocid}/>
                  <PreflightLine ok label="Region consistency check"         meta={`OCI region matches engagement residency · ${form.region}`}/>
                  {form.fdi_provisioned && <PreflightLine warn label="PLANE_FDI_MANAGED detected" meta="Oracle-managed content will be read-only for this engagement"/>}
                </div>
              )}
            </div>
          )}
        </div>
        <div className="wiz-nav">
          <Button kind="ghost" onClick={() => setStep(s => Math.max(0, s - 1))} disabled={step === 0}>← Back</Button>
          <span className="mono" style={{ fontSize: 11, color: 'var(--fg-3)' }}>{step + 1} / {STEPS.length}</span>
          {step < STEPS.length - 1
            ? <Button kind="primary" icon="chev-r" onClick={() => canNext && setStep(s => s + 1)} disabled={!canNext}>Next →</Button>
            : <Button kind="cert" icon="check" disabled={!form.preflight_run} onClick={() => goTo('command-center')}>Create engagement</Button>}
        </div>
      </div>
    </>
  );
}

function Field({ label, hint, error, children, span2 }) {
  return (
    <div className="wiz-field" style={{ gridColumn: span2 ? '1 / -1' : 'auto' }}>
      <label className="micro" style={{ color: 'var(--fg-3)', letterSpacing: '0.06em', textTransform: 'uppercase' }}>{label}</label>
      {children}
      {error && <div className="wiz-err">{error}</div>}
      {hint && !error && <div className="wiz-hint">{hint}</div>}
    </div>
  );
}

function ReviewKv({ k, v }) {
  return (
    <div className="review-kv">
      <span className="k">{k}</span>
      <span className="v mono">{v}</span>
    </div>
  );
}

function PreflightLine({ ok, warn, label, meta }) {
  const state = warn ? 'warn' : (ok ? 'cert' : 'fail');
  return (
    <div className="preflight-line" style={{ borderLeft: `3px solid var(--${state === 'cert' ? 'cert-green' : state === 'warn' ? 'warn-amber' : 'signal-red'})` }}>
      <Pill tone={state} dot={true}>{warn ? 'WARN' : 'PASS'}</Pill>
      <span style={{ fontSize: 13, color: 'var(--fg-1)' }}>{label}</span>
      <span className="meta">{meta}</span>
    </div>
  );
}

Object.assign(window, { OnboardingWizard });
