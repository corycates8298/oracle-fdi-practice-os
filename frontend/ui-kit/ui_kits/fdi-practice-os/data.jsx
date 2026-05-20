/* data.jsx — mock engagement, suite, template, ladder data shared across screens */

const RUNGS = [
  { ix: 0,  name: 'CORPUS_CLASSIFIED',                            cat: 'static' },
  { ix: 1,  name: 'TEMPLATE_DRAFTED',                             cat: 'static' },
  { ix: 2,  name: 'ORACLE_FIXTURE_WRITE_STAGED',                  cat: 'static' },
  { ix: 3,  name: 'FDI_CONFORMANCE_CERTIFIED',                    cat: 'static' },
  { ix: 4,  name: 'OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED',    cat: 'static' },
  { ix: 5,  name: 'OAC_AUTH_FLOW_VALIDATED',                      cat: 'live'   },
  { ix: 6,  name: 'OAC_LIVE_API_READ_VALIDATED',                  cat: 'live'   },
  { ix: 7,  name: 'OAC_LIVE_IMPORT_VALIDATED',                    cat: 'live'   },
  { ix: 8,  name: 'OAC_LIVE_ROLLBACK_VALIDATED',                  cat: 'live'   },
  { ix: 9,  name: 'EXTERNAL_TENANT_VALIDATED',                    cat: 'client' },
  { ix: 10, name: 'CLIENT_READY_READ',                            cat: 'client' },
  { ix: 11, name: 'CLIENT_READY_WRITE',                           cat: 'client' },
];

const ENGAGEMENTS = [
  {
    id: 'eng-tenant-alpha',
    name: 'Tenant Alpha',
    tenant: 'oax1111111111',
    env: 'prod',
    rung: 4, // OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED
    suites: { pass: 9, warn: 1, fail: 0, nr: 4 },
    oacArtifact: 'CERTIFIED',
    templateCoverage: 0.82,
    secretsScan: 'CLEAN',
    warnings: 1,
    lastProof: '2026-05-18 14:02 UTC',
    deployRisk: 'low',
    notes: 'Practice EPIC cost-center template extracted. 271 rows asserted on Oracle Free 23ai.',
  },
  {
    id: 'eng-tenant-bravo',
    name: 'Tenant Bravo',
    tenant: 'oax2222222222',
    env: 'staging',
    rung: 3, // FDI_CONFORMANCE_CERTIFIED
    suites: { pass: 9, warn: 0, fail: 0, nr: 5 },
    oacArtifact: 'STATIC',
    templateCoverage: 0.64,
    secretsScan: 'CLEAN',
    warnings: 0,
    lastProof: '2026-05-17 09:30 UTC',
    deployRisk: 'low',
    notes: 'Hierarchy hell suite passed. Awaiting OAC static conformance promotion.',
  },
  {
    id: 'eng-tenant-charlie',
    name: 'Tenant Charlie',
    tenant: 'oax3333333333',
    env: 'staging',
    rung: 2, // ORACLE_FIXTURE_WRITE_STAGED
    suites: { pass: 6, warn: 2, fail: 1, nr: 5 },
    oacArtifact: 'NOT VALIDATED',
    templateCoverage: 0.41,
    secretsScan: 'WARN',
    warnings: 3,
    lastProof: '2026-05-16 11:14 UTC',
    deployRisk: 'medium',
    notes: 'Parameter leak detected in fixture run. Demoted from rung 3 on 2026-05-16.',
  },
  {
    id: 'eng-tenant-delta',
    name: 'Tenant Delta',
    tenant: 'oax4444444444',
    env: 'discovery',
    rung: 1, // TEMPLATE_DRAFTED
    suites: { pass: 3, warn: 1, fail: 0, nr: 10 },
    oacArtifact: 'N/A',
    templateCoverage: 0.18,
    secretsScan: 'NOT RUN',
    warnings: 0,
    lastProof: '2026-05-10 08:45 UTC',
    deployRisk: 'unknown',
    notes: 'Discovery scan complete. 4 templates drafted, awaiting Oracle fixture deploy.',
  },
  {
    id: 'eng-tenant-echo',
    name: 'Tenant Echo',
    tenant: 'oax5555555555',
    env: 'prod',
    rung: 0,
    suites: { pass: 1, warn: 0, fail: 0, nr: 13 },
    oacArtifact: 'N/A',
    templateCoverage: 0,
    secretsScan: 'NOT RUN',
    warnings: 0,
    lastProof: '2026-05-08 14:22 UTC',
    deployRisk: 'unknown',
    notes: 'Just onboarded. Awaiting first scan.',
  },
  {
    id: 'eng-tenant-foxtrot',
    name: 'Tenant Foxtrot',
    tenant: 'oax6666666666',
    env: 'prod',
    rung: 3,
    suites: { pass: 8, warn: 2, fail: 0, nr: 4 },
    oacArtifact: 'STATIC',
    templateCoverage: 0.71,
    secretsScan: 'CLEAN',
    warnings: 2,
    lastProof: '2026-05-15 16:40 UTC',
    deployRisk: 'low',
    notes: 'Manufacturing fixture variant. Template `practice-mfg-equipment-hierarchy` v0.3.0.',
  },
];

const SUITES = [
  { id: 'seeded_exclusion',              kind: 'classify', desc: 'Seeded objects are never proposed as customer-custom.' },
  { id: 'legacy_obia_handling',          kind: 'classify', desc: 'OBIA-era artifacts route through legacy classifier.' },
  { id: 'prefix_origin_classification',  kind: 'classify', desc: 'Prefix-based origin inference passes ≥95%.' },
  { id: 'role_classification',           kind: 'classify', desc: 'OAX$ role detection passes ≥95%.' },
  { id: 'grain_inference_safety',        kind: 'classify', desc: 'Fact grain never inferred without proof.' },
  { id: 'parameter_leak_detection',      kind: 'classify', desc: 'Tenant-specific values never leak into templates.' },
  { id: 'hierarchy_fanout_detection',    kind: 'classify', desc: 'Single-key fanouts flagged before deploy.' },
  { id: 'lifecycle_exclusion',           kind: 'classify', desc: 'Deprecated artifacts excluded from packaging.' },
  { id: 'manual_review_honesty',         kind: 'classify', desc: 'Ambiguous cases never auto-approved.' },
  { id: 'dependency_graph_correctness',  kind: 'future',   desc: 'Future: full topo-sort correctness check.' },
  { id: 'rollback_planning',             kind: 'future',   desc: 'Future: pre-flight rollback simulation.' },
  { id: 'grant_rbac_safety',             kind: 'future',   desc: 'Future: full grant graph validation.' },
  { id: 'semantic_artifact_mapping',     kind: 'future',   desc: 'Future: .smml diff vs fixtures.' },
  { id: 'mutation_resilience',           kind: 'future',   desc: 'Future: classification under fuzzed inputs.' },
];

// status grid: rows = SUITES, cols = environments
const STATUS_GRID = {
  'eng-tenant-alpha': {
    seeded_exclusion:               ['pass:2.1s', 'pass:3.4s', 'pass:1.0s', 'nr:—'],
    legacy_obia_handling:           ['pass:1.7s', 'pass:2.8s', 'pass:0.9s', 'nr:—'],
    prefix_origin_classification:   ['pass:0.9s', 'pass:1.4s', 'pass:0.5s', 'nr:—'],
    role_classification:            ['pass:0.8s', 'pass:1.3s', 'pass:0.4s', 'nr:—'],
    grain_inference_safety:         ['pass:1.2s', 'pass:1.8s', 'pass:0.6s', 'nr:—'],
    parameter_leak_detection:       ['pass:0.8s', 'pass:1.2s', 'pass:0.4s', 'nr:—'],
    hierarchy_fanout_detection:     ['pass:1.5s', 'pass:2.1s', 'pass:0.7s', 'nr:—'],
    lifecycle_exclusion:            ['pass:0.6s', 'pass:1.0s', 'pass:0.3s', 'nr:—'],
    manual_review_honesty:          ['pass:1.0s', 'pass:1.5s', 'pass:0.6s', 'nr:—'],
    dependency_graph_correctness:   ['nr:—', 'nr:—', 'nr:—', 'nr:—'],
    rollback_planning:              ['nr:—', 'warn:planning', 'nr:—', 'nr:—'],
    grant_rbac_safety:              ['pass:1.6s', 'warn:warn', 'nr:—', 'nr:—'],
    semantic_artifact_mapping:      ['nr:—', 'nr:—', 'running:…', 'nr:—'],
    mutation_resilience:            ['nr:—', 'nr:—', 'nr:—', 'nr:—'],
  },
};

const TEMPLATES = [
  {
    id: 'practice-epic-cost-center',
    name: 'Practice EPIC Cost Center (Multi-Hierarchy)',
    version: '1.2.0',
    status: 'released',
    authored: 'Alithya FDI Practice · 2026-05-18',
    fdi: '26.A → 27.B',
    impact: 'Reduces EPIC cost-center onboarding from ~3 weeks to under 1 hour.',
    params: ['schema_owner', 'oac_role_name', 'dc_role_name', 'dw_role_name', 'infra_role_name', 'security_role_name', 'source_dh_view', 'source_dh_gsw_view', 'hierarchy_version_filter_current', 'hierarchy_version_filter_gsw'],
    artifacts: 4,
    rollback: 'snapshot + signed rb_handle',
    validatedOn: 'oax1111111111 (tenant_alpha) · 2026-05-10 · 100% pass',
  },
  {
    id: 'practice-mfg-equipment-hierarchy',
    name: 'Practice Mfg Equipment Hierarchy',
    version: '0.3.0',
    status: 'dev-validated',
    authored: 'Alithya FDI Practice · 2026-05-12',
    fdi: '26.B → 27.B',
    impact: 'Replaces hand-built bridge tables for manufacturer equipment hierarchies.',
    params: ['schema_owner', 'equipment_dh_view', 'plant_root_filter', 'effective_date'],
    artifacts: 6,
    rollback: 'snapshot + signed rb_handle',
    validatedOn: 'Oracle Free 23ai (sim) · 2026-05-12 · 100% pass',
  },
  {
    id: 'practice-healthcare-payor-bridge',
    name: 'Practice Healthcare Payor Bridge',
    version: '0.1.0',
    status: 'draft',
    authored: 'Alithya FDI Practice · 2026-05-15',
    fdi: '26.A → 27.A',
    impact: 'Bridges payor codes to GL coverage dimensions for healthcare clients.',
    params: ['schema_owner', 'payor_dim_view', 'gl_coverage_view'],
    artifacts: 3,
    rollback: 'snapshot only — handle not yet validated',
    validatedOn: 'not yet validated',
  },
  {
    id: 'practice-insurance-claims-fact',
    name: 'Practice Insurance Claims Fact (Conforming)',
    version: '0.7.1',
    status: 'test-validated',
    authored: 'Alithya FDI Practice · 2026-05-14',
    fdi: '26.A → 27.B',
    impact: 'Standardizes claims-fact conformance across multi-line insurers.',
    params: ['schema_owner', 'claims_source_view', 'product_line_filter', 'fiscal_calendar_join'],
    artifacts: 5,
    rollback: 'snapshot + signed rb_handle',
    validatedOn: 'Oracle Free 23ai (sim) + insurance_01 fixture · 100% pass',
  },
];

// Dependency graph for the Replication Lab. Topologically laid out manually.
// Node positions are in % of viewBox 100x100.
const GRAPH = {
  nodes: [
    { id: 'src_view_dh',           kind: 'source',       label: 'V_PRACTICE_DH',                  x: 6,  y: 14, status: 'pass' },
    { id: 'src_view_dh_gsw',       kind: 'source',       label: 'V_PRACTICE_DH_GSW',              x: 6,  y: 38, status: 'pass' },
    { id: 'src_view_fact',         kind: 'source',       label: 'V_PRACTICE_FACT_RAW',            x: 6,  y: 64, status: 'pass' },
    { id: 'ddl_master',            kind: 'physical-ddl', label: '001_cost_center_master.sql',     x: 30, y: 14, status: 'pass' },
    { id: 'ddl_hier',              kind: 'physical-ddl', label: '002_hierarchy_relationships.sql',x: 30, y: 38, status: 'pass' },
    { id: 'ddl_fact',              kind: 'physical-ddl', label: '003_robust_fact_costcenter.sql', x: 30, y: 64, status: 'warn' },
    { id: 'grants',                kind: 'grants',       label: 'grants.sql',                     x: 54, y: 38, status: 'pass' },
    { id: 'semantic',              kind: 'semantic',     label: 'model.smml.json',                x: 54, y: 64, status: 'pass' },
    { id: 'workbook_costcenter',   kind: 'workbook',     label: 'wb_costcenter_overview',         x: 78, y: 22, status: 'pass' },
    { id: 'workbook_variance',     kind: 'workbook',     label: 'wb_costcenter_variance',         x: 78, y: 50, status: 'nr'   },
    { id: 'augmentation',          kind: 'augmentation', label: 'aug_subject_areas.json',         x: 78, y: 78, status: 'pass' },
  ],
  edges: [
    ['src_view_dh',     'ddl_master'],
    ['src_view_dh_gsw', 'ddl_hier'],
    ['src_view_fact',   'ddl_fact'],
    ['ddl_master',      'ddl_hier'],
    ['ddl_master',      'ddl_fact'],
    ['ddl_hier',        'grants'],
    ['ddl_fact',        'grants'],
    ['ddl_fact',        'semantic'],
    ['semantic',        'workbook_costcenter'],
    ['semantic',        'workbook_variance'],
    ['semantic',        'augmentation'],
  ],
};

const ARTIFACT_DETAIL = {
  ddl_fact: {
    id: 'ddl_fact',
    file: '003_robust_fact_costcenter.sql',
    kind: 'physical-ddl',
    owner: 'OAX_USER',
    lastValidated: '2026-05-18 14:02 UTC',
    lastValidator: 'lab.tests.test_lab::test_robust_fact_assembly',
    rollbackImpact: 'High — fact table feeds 2 workbooks and the augmentation overlay.',
    templateEligibility: 'Promoted in `practice-epic-cost-center` v1.2.0.',
    deps: ['001_cost_center_master.sql', '002_hierarchy_relationships.sql'],
    sql: `CREATE TABLE robust_fact_costcenter (
  fact_id       NUMBER       PRIMARY KEY,
  cc_natural_id VARCHAR2(64) NOT NULL,
  cc_master_id  NUMBER       NOT NULL REFERENCES cost_center_master(id),
  fiscal_year   NUMBER(4),
  fiscal_period NUMBER(2),
  amount        NUMBER(18,2),
  loaded_at     TIMESTAMP    DEFAULT SYSTIMESTAMP
);
-- bridge to Practice EPIC level via SUBSTR(_, 1, 3)
CREATE INDEX rfc_epic_ix ON robust_fact_costcenter (SUBSTR(cc_natural_id, 1, 3));`,
  },
};

const PREFLIGHT_STEPS = [
  { label: 'Snapshot created (snap_a7c2)',                  status: 'pass', meta: '2026-05-18 14:00:12 UTC · 12.4 MB' },
  { label: 'Parameter substitution preview',                status: 'pass', meta: '10/10 parameters resolved' },
  { label: 'Permission boundary test (read-only)',          status: 'pass', meta: 'OAX_USER · grants matrix verified' },
  { label: 'Dependency-ordered apply plan',                 status: 'pass', meta: '4 artifacts · topo-sorted' },
  { label: 'Secrets scan — wallet redaction confirmed',     status: 'pass', meta: 'no secrets in plan' },
  { label: 'Row-count validation',                          status: 'warn', meta: 'expected ≥271 · observed 269 (tolerance 0.5%)' },
  { label: 'Workbook smoke test',                           status: 'running', meta: 'rendering wb_costcenter_overview…' },
  { label: 'Rollback handle issued',                        status: 'nr',   meta: 'will issue on apply' },
];

const PALETTE_ITEMS = [
  { label: 'Go to Tenant Alpha',                                    where: 'engagement', icon: 'engagement' },
  { label: 'Run conformance suite — Tenant Bravo',                  where: 'harness',    icon: 'harness' },
  { label: 'Promote rung — OAC_ARTIFACT_STATIC_CONFORMANCE_CERTIFIED', where: 'ladder',  icon: 'ladder' },
  { label: 'Generate proof pack — Tenant Alpha · v1.2.0',           where: 'proof',      icon: 'proof' },
  { label: 'Open template registry',                                where: 'registry',   icon: 'registry' },
  { label: 'Issue rollback handle — last apply',                    where: 'deploy',     icon: 'rollback' },
  { label: 'Open dependency graph — practice-epic-cost-center',     where: 'lab',        icon: 'graph' },
  { label: 'View audit log — Tenant Charlie',                       where: 'audit',      icon: 'audit' },
];

const AUDIT_ROWS = [
  { timestamp: '2026-05-18 14:02:31', actor: 'c.consultant@practice.com', action: 'RUN_CONFORMANCE_SUITE', target: 'tenant_alpha · suite_full',                outcome: 'PASS · 9/9',                  outcomeKind: 'pass',     host: 'compute-01.practice.oci', sha: '7f3a91c4b21cd041e9' },
  { timestamp: '2026-05-18 13:58:12', actor: 'c.consultant@practice.com', action: 'PROMOTE_RUNG',          target: 'tenant_alpha · FDI_CONFORMANCE_CERTIFIED', outcome: 'BLOCKED · missing evidence',  outcomeKind: 'blocked',  host: 'compute-01.practice.oci', sha: '2c1d409beaf2a17b3' },
  { timestamp: '2026-05-18 11:20:05', actor: 'system',                    action: 'SECRET_ACCESSED',       target: 'tenant_alpha · client_secret',             outcome: 'REDACTED · audit-logged',     outcomeKind: 'redacted', host: 'system',                  sha: 'a91e02c1b4fed3987' },
  { timestamp: '2026-05-18 10:15:44', actor: 'd.pearson@practice.com',    action: 'APPROVE_DEPLOY',        target: 'tenant_alpha · plan_e74c · dual-approver', outcome: 'PASS · dual approval logged', outcomeKind: 'pass',     host: 'compute-02.practice.oci', sha: 'b3f2d8e9a1c4567f0' },
  { timestamp: '2026-05-17 16:44:18', actor: 'c.consultant@practice.com', action: 'ROLLBACK_ISSUED',       target: 'tenant_alpha · snap_20260517_164418',      outcome: 'SUCCESS',                     outcomeKind: 'pass',     host: 'compute-01.practice.oci', sha: 'd4e5f6a7b8c9012ed' },
  { timestamp: '2026-05-17 14:30:02', actor: 'c.consultant@practice.com', action: 'GENERATE_PROOF_PACK',   target: 'tenant_alpha · v1.2.0',                    outcome: 'PASS · signed',               outcomeKind: 'pass',     host: 'compute-01.practice.oci', sha: '1a2b3c4d5e6f7890a' },
  { timestamp: '2026-05-17 09:12:03', actor: 'system',                    action: 'NEGATIVE_CONTROL_CAUGHT', target: 'concierge_basic_auth_idcs_bypass',       outcome: 'PASS · harness refused',      outcomeKind: 'caught',   host: 'system',                  sha: '9f8e7d6c5b4a3210b' },
  { timestamp: '2026-05-16 11:14:31', actor: 'system',                    action: 'AUTO_DEMOTE',           target: 'tenant_charlie · FDI_CONFORMANCE_CERTIFIED', outcome: 'WARN · parameter leak',       outcomeKind: 'warn',     host: 'system',                  sha: '54321abcdef098765' },
  { timestamp: '2026-05-16 09:00:00', actor: 'system',                    action: 'PDSC_SYNC',             target: 'idcs-a7c2f3 · 6 groups',                   outcome: 'PASS',                        outcomeKind: 'pass',     host: 'system',                  sha: 'aaaaa1b2c3d4e5f67' },
  { timestamp: '2026-05-15 18:02:11', actor: 'c.consultant@practice.com', action: 'PROMOTE_RUNG',          target: 'tenant_alpha · FDI_CONFORMANCE_CERTIFIED', outcome: 'PASS · 9/9 measured',         outcomeKind: 'pass',     host: 'compute-01.practice.oci', sha: 'aaa123bbb456ccc78' },
  { timestamp: '2026-05-15 11:30:09', actor: 'c.consultant@practice.com', action: 'IDCS_GROUP_MAPPED',     target: 'FDI_Consumers → BI Consumer',              outcome: 'WARN · manual not PDSC',      outcomeKind: 'warn',     host: 'compute-01.practice.oci', sha: 'bbb234ccc567ddd89' },
  { timestamp: '2026-05-12 14:48:00', actor: 'c.consultant@practice.com', action: 'CREATE_ENGAGEMENT',     target: 'tenant_foxtrot · onboarding complete',     outcome: 'PASS',                        outcomeKind: 'pass',     host: 'compute-01.practice.oci', sha: 'ccc345ddd678eee90' },
];

const NEGATIVE_CONTROLS = [
  { id: 'nc-01', label: 'Write to FDI-MANAGED plane',    result: 'BLOCKED', detail: 'OAX_USER grants read-only; write attempt rejected with 403.',              severity: 'critical' },
  { id: 'nc-02', label: 'Cross-tenant OCID access',       result: 'BLOCKED', detail: 'Compartment boundary enforced; tenant oax2 cannot read oax1 artifacts.', severity: 'critical' },
  { id: 'nc-03', label: 'Wallet path traversal attempt',  result: 'BLOCKED', detail: 'OCI Vault reference validated; direct filesystem path rejected.',        severity: 'high' },
  { id: 'nc-04', label: 'Unauthorized rung promotion',    result: 'BLOCKED', detail: 'Role check failed — dual-approver required; single actor rejected.',   severity: 'high' },
  { id: 'nc-05', label: 'Stale credential replay',        result: 'BLOCKED', detail: 'IDCS token freshness check: token age 91 days > 90-day max; rejected.', severity: 'medium' },
];

const SNAPSHOTS = [
  { id: 'snap_20260518_140201', runId: 'run_a3f91c', when: '2026-05-18 14:02 UTC', plane: 'PLANE_PROD',         remaining: '7 days remaining', status: 'AVAILABLE',    statusKind: 'cert', kind: 'HARNESS_ROLLBACK_AVAILABLE' },
  { id: 'snap_20260517_164418', runId: 'run_b2e80d', when: '2026-05-17 16:44 UTC', plane: 'PLANE_PROD',         remaining: '6 days remaining', status: 'AVAILABLE',    statusKind: 'cert', kind: 'HARNESS_ROLLBACK_AVAILABLE' },
  { id: 'snap_20260514_092100', runId: 'run_d4f88e', when: '2026-05-14 09:21 UTC', plane: 'PLANE_PROD',         remaining: '3 days remaining', status: 'AVAILABLE',    statusKind: 'cert', kind: 'OAC_SNAPSHOT_REQUIRED' },
  { id: 'snap_20260512_153300', runId: 'run_e5a99f', when: '2026-05-12 15:33 UTC', plane: 'PLANE_DEV',          remaining: '1 day remaining',  status: 'AVAILABLE',    statusKind: 'warn', kind: 'HARNESS_ROLLBACK_AVAILABLE' },
  { id: 'snap_20260510_091200', runId: 'run_c1d77f', when: '2026-05-10 09:12 UTC', plane: 'PLANE_DEV',          remaining: 'Expired',          status: 'EXPIRED',      statusKind: 'locked', kind: 'HARNESS_ROLLBACK_AVAILABLE' },
  { id: 'snap_20260508_113000', runId: 'run_g7c11h', when: '2026-05-08 11:30 UTC', plane: 'PLANE_FDI_MANAGED',  remaining: 'n/a',              status: 'SR REQUIRED',  statusKind: 'demote', kind: 'ORACLE_SR_REQUIRED' },
];

window.FDIData = { RUNGS, ENGAGEMENTS, SUITES, STATUS_GRID, TEMPLATES, GRAPH, ARTIFACT_DETAIL, PREFLIGHT_STEPS, PALETTE_ITEMS, AUDIT_ROWS, SNAPSHOTS, NEGATIVE_CONTROLS };
