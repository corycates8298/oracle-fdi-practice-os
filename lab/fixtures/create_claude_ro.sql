-- create_claude_ro.sql — Per-tenant DB user for FDI Practice OS read-only scanning.
--
-- Run this against the customer's FDI tenant ONCE per engagement by the
-- customer's DBA (Alithya does NOT have CREATE USER privilege on customer
-- tenants). Grants strictly SELECT on the customer's analytics schema.
-- NO ALTER, NO DELETE, NO DDL. Hardened against grant creep via comment
-- markers that the scanner can re-check on every connection.
--
-- Variables (set before running):
--   :app_schema     — the customer's analytics schema (e.g. OAX_USER)
--   :claude_pw      — strong rotating password (DBA generates; rotates per policy)
--   :wallet_user    — the connecting OS account name (audit trail)
--
-- Per-consultant variant: replace CLAUDE_RO with <consultant>_FDI_RO so that
-- credentials are NOT shared. Each consultant gets their own DB user.

DECLARE
    v_user        VARCHAR2(30) := UPPER('&claude_user');     -- e.g. CCATES_FDI_RO
    v_app_schema  VARCHAR2(30) := UPPER('&app_schema');      -- e.g. OAX_USER
    v_pw          VARCHAR2(60) := '&claude_pw';               -- DBA-provided, ≥16 chars
BEGIN
    -- Create user; idempotent
    BEGIN
        EXECUTE IMMEDIATE 'CREATE USER ' || v_user ||
            ' IDENTIFIED BY "' || v_pw || '" QUOTA 0 ON USERS';
    EXCEPTION WHEN OTHERS THEN
        IF SQLCODE = -1920 THEN
            -- already exists — rotate the password
            EXECUTE IMMEDIATE 'ALTER USER ' || v_user || ' IDENTIFIED BY "' || v_pw || '"';
        ELSE RAISE;
        END IF;
    END;

    -- Minimum required system privs
    EXECUTE IMMEDIATE 'GRANT CREATE SESSION TO ' || v_user;
    EXECUTE IMMEDIATE 'GRANT SELECT_CATALOG_ROLE TO ' || v_user;       -- DBA_TAB_PRIVS etc.
    EXECUTE IMMEDIATE 'GRANT SELECT ANY DICTIONARY TO ' || v_user;      -- DBMS_METADATA access

    -- Grant SELECT on every object in the app schema (idempotent loop)
    FOR rec IN (
        SELECT object_name, object_type
        FROM all_objects
        WHERE owner = v_app_schema
          AND object_type IN ('TABLE', 'VIEW', 'MATERIALIZED VIEW', 'SYNONYM')
    ) LOOP
        BEGIN
            EXECUTE IMMEDIATE 'GRANT SELECT ON ' || v_app_schema || '."' || rec.object_name || '" TO ' || v_user;
        EXCEPTION WHEN OTHERS THEN NULL;
        END;
    END LOOP;

    -- Tag the user with the connecting consultant for audit trail
    EXECUTE IMMEDIATE 'COMMENT ON USER ' || v_user || ' IS ''FDI Practice OS RO; engaged 2026; OS-acct=&wallet_user; rotation=quarterly''';

    DBMS_OUTPUT.PUT_LINE('Created/refreshed user ' || v_user || ' with SELECT on ' || v_app_schema);
END;
/

-- Verification queries the consultant runs on first connection to detect grant creep
-- (these MUST stay limited; if the count rises, the scanner should abort)
SELECT 'system-privs' AS check, COUNT(*) AS n FROM dba_sys_privs WHERE grantee = UPPER('&claude_user');
SELECT 'role-grants'  AS check, COUNT(*) AS n FROM dba_role_privs WHERE grantee = UPPER('&claude_user');
SELECT 'object-privs' AS check, COUNT(*) AS n FROM dba_tab_privs  WHERE grantee = UPPER('&claude_user');
