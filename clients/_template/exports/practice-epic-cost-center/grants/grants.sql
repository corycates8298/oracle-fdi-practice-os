-- grants.sql — 5-grantee fan-out matching Tenant Alpha-engagement convention

GRANT SELECT ON {{ schema_owner }}.COST_CENTER_MASTER         TO {{ oac_role_name }};
GRANT SELECT ON {{ schema_owner }}.COST_CENTER_MASTER         TO {{ dc_role_name }};
GRANT SELECT ON {{ schema_owner }}.COST_CENTER_MASTER         TO {{ dw_role_name }};
GRANT SELECT ON {{ schema_owner }}.COST_CENTER_MASTER         TO {{ infra_role_name }};
GRANT SELECT ON {{ schema_owner }}.COST_CENTER_MASTER         TO {{ security_role_name }};

GRANT SELECT ON {{ schema_owner }}.HIERARCHY_RELATIONSHIPS    TO {{ oac_role_name }};
GRANT SELECT ON {{ schema_owner }}.HIERARCHY_RELATIONSHIPS    TO {{ dc_role_name }};
GRANT SELECT ON {{ schema_owner }}.HIERARCHY_RELATIONSHIPS    TO {{ dw_role_name }};
GRANT SELECT ON {{ schema_owner }}.HIERARCHY_RELATIONSHIPS    TO {{ infra_role_name }};
GRANT SELECT ON {{ schema_owner }}.HIERARCHY_RELATIONSHIPS    TO {{ security_role_name }};

GRANT SELECT ON {{ schema_owner }}.ROBUST_FACT_COSTCENTER     TO {{ oac_role_name }};
GRANT SELECT ON {{ schema_owner }}.ROBUST_FACT_COSTCENTER     TO {{ dc_role_name }};
GRANT SELECT ON {{ schema_owner }}.ROBUST_FACT_COSTCENTER     TO {{ dw_role_name }};
GRANT SELECT ON {{ schema_owner }}.ROBUST_FACT_COSTCENTER     TO {{ infra_role_name }};
GRANT SELECT ON {{ schema_owner }}.ROBUST_FACT_COSTCENTER     TO {{ security_role_name }};
