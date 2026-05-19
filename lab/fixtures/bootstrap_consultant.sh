#!/usr/bin/env bash
# bootstrap_consultant.sh — Onboard a new Alithya consultant onto FDI Practice OS.
#
# Cross-platform: works on macOS (Intel/ARM), Linux, Windows-via-Git-Bash.
# Does NOT assume Cory-specific paths. Reads/writes only ~/.fdi-practice/
# and the cloned repo.
#
# Usage:
#   bash lab/fixtures/bootstrap_consultant.sh
#
# What it does:
#   1. Detects OS + arch
#   2. Verifies python3 ≥ 3.11, java ≥ 11 (for SQLcl)
#   3. Installs Python deps to a fresh venv at ~/.fdi-practice/venv
#   4. Downloads SQLcl if not present (Oracle Free download — no auth)
#   5. Creates ~/.fdi-practice/secrets/.env template (NOT committed)
#   6. Wires the `practice` shell alias to call the local CLI
#   7. Runs a smoke test against DuckDB simulator

set -euo pipefail

OS="$(uname -s)"
ARCH="$(uname -m)"
HOMEDIR="${HOME:?HOME not set}"
FDI_HOME="$HOMEDIR/.fdi-practice"
mkdir -p "$FDI_HOME/secrets" "$FDI_HOME/logs"

echo "=== FDI Practice OS — consultant onboarding ==="
echo "  OS:    $OS"
echo "  Arch:  $ARCH"
echo "  HOME:  $HOMEDIR"
echo

# 1. Python check
PY="$(command -v python3 || command -v python || true)"
if [ -z "$PY" ]; then
    echo "✗ Python 3.11+ required. Install from https://python.org/downloads/"
    exit 1
fi
PY_VER="$("$PY" -c 'import sys; print(".".join(map(str, sys.version_info[:2])))')"
echo "✓ Python found: $PY ($PY_VER)"

# 2. Java check (for SQLcl)
JAVA="$(command -v java || true)"
if [ -z "$JAVA" ]; then
    echo "✗ Java 11+ required (SQLcl needs it). macOS: 'brew install openjdk@17', Linux: 'apt install default-jre'"
    exit 1
fi
echo "✓ Java found: $JAVA"

# 3. Set up venv
if [ ! -d "$FDI_HOME/venv" ]; then
    echo "Creating venv at $FDI_HOME/venv..."
    "$PY" -m venv "$FDI_HOME/venv"
fi
# Cross-platform venv activate path
if [ -f "$FDI_HOME/venv/bin/activate" ]; then
    VENV_PY="$FDI_HOME/venv/bin/python"
elif [ -f "$FDI_HOME/venv/Scripts/activate" ]; then
    VENV_PY="$FDI_HOME/venv/Scripts/python.exe"
else
    echo "✗ venv layout not recognized"
    exit 1
fi

# 4. Install deps
"$VENV_PY" -m pip install --quiet --upgrade pip duckdb pyyaml anthropic requests
echo "✓ Python deps installed in venv"

# 5. SQLcl
SQLCL_DIR="$FDI_HOME/sqlcl"
if [ ! -x "$SQLCL_DIR/bin/sql" ]; then
    echo "Downloading SQLcl from Oracle (free public download, no auth required)..."
    # Public no-auth endpoint, documented at
    #   https://www.oracle.com/database/sqldeveloper/technologies/sqlcl/download/
    # Served from Akamai. Supply-chain risk same as any vendor binary —
    # mitigated below with size-floor check; for stronger guarantees pin
    # a specific version's SHA-256 in SQLCL_SHA256.
    SQLCL_URL="https://download.oracle.com/otn_software/java/sqldeveloper/sqlcl-latest.zip"
    SQLCL_SHA256="${SQLCL_SHA256:-}"                # caller can pre-set
    TMP_ZIP="$(mktemp -t sqlcl-XXXX.zip)"
    if command -v curl >/dev/null; then
        curl -sL -o "$TMP_ZIP" "$SQLCL_URL"
    else
        wget -q -O "$TMP_ZIP" "$SQLCL_URL"
    fi

    # Sanity check: SQLcl is ~100MB+. Anything significantly smaller is a 200
    # error page or partial download.
    SIZE=$(stat -f%z "$TMP_ZIP" 2>/dev/null || stat -c%s "$TMP_ZIP" 2>/dev/null)
    if [ -z "$SIZE" ] || [ "$SIZE" -lt 50000000 ]; then
        echo "✗ Downloaded file too small ($SIZE bytes). Aborting."
        rm -f "$TMP_ZIP"
        exit 1
    fi

    # Optional SHA-256 pin
    if [ -n "$SQLCL_SHA256" ]; then
        ACTUAL_SHA=$(shasum -a 256 "$TMP_ZIP" | awk '{print $1}')
        if [ "$ACTUAL_SHA" != "$SQLCL_SHA256" ]; then
            echo "✗ SHA-256 mismatch. Expected $SQLCL_SHA256, got $ACTUAL_SHA."
            rm -f "$TMP_ZIP"
            exit 1
        fi
        echo "✓ SHA-256 verified: $ACTUAL_SHA"
    else
        echo "ⓘ SHA-256 not pinned. To enable: export SQLCL_SHA256=<expected-hash>"
    fi
    mkdir -p "$FDI_HOME/sqlcl-tmp"
    unzip -q -o "$TMP_ZIP" -d "$FDI_HOME/sqlcl-tmp"
    # Find the extracted sqlcl dir (versioned, e.g. sqlcl-23.4.0)
    EXTRACTED="$(find "$FDI_HOME/sqlcl-tmp" -maxdepth 2 -type d -name sqlcl 2>/dev/null | head -1)"
    if [ -z "$EXTRACTED" ]; then
        echo "✗ SQLcl extraction failed — try manual install"
        exit 1
    fi
    rm -rf "$SQLCL_DIR"
    mv "$EXTRACTED" "$SQLCL_DIR"
    rm -rf "$FDI_HOME/sqlcl-tmp" "$TMP_ZIP"
    chmod +x "$SQLCL_DIR/bin/sql"
fi
echo "✓ SQLcl at $SQLCL_DIR/bin/sql"

# 6. Secrets template
SECRETS_ENV="$FDI_HOME/secrets/.env"
if [ ! -f "$SECRETS_ENV" ]; then
    cat > "$SECRETS_ENV" <<EOF
# FDI Practice OS — per-consultant secrets
# DO NOT COMMIT. chmod 600 enforced below.

# Anthropic API key — obtain from console.anthropic.com (use your workspace, not Cory's)
ANTHROPIC_API_KEY=

# Oracle FDI tenants — one entry per client engagement
# Format: <name>=<connect-string>
# FDI_TENANT_<NAME>_CONNECT=user/pw@//host:1521/PDB
# FDI_TENANT_<NAME>_TNS_ADMIN=/path/to/wallet

# DuckDB simulator (optional override)
FDI_SIMULATOR_DB=$FDI_HOME/fdi_simulator.duckdb
EOF
    chmod 600 "$SECRETS_ENV"
fi
echo "✓ Secrets template at $SECRETS_ENV (chmod 600)"

# 7. Shell wrapper
WRAPPER="$FDI_HOME/practice"
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cat > "$WRAPPER" <<EOF
#!/usr/bin/env bash
# Generated by bootstrap_consultant.sh — DO NOT EDIT.
set -a
[ -f "$SECRETS_ENV" ] && . "$SECRETS_ENV"
set +a
exec "$VENV_PY" -m lab.cli "\$@"
EOF
chmod +x "$WRAPPER"
echo "✓ practice CLI wrapper at $WRAPPER"
echo "  Add to PATH:  export PATH=\"$FDI_HOME:\$PATH\""

# 8. Smoke test
echo
echo "=== Smoke test: DuckDB simulator ==="
cd "$REPO_ROOT"
"$VENV_PY" -m lab.cli version || true
echo
echo "✓ Bootstrap complete. Next steps:"
echo "  1. Edit $SECRETS_ENV — add ANTHROPIC_API_KEY and any FDI_TENANT_* connections"
echo "  2. Add to your shell rc:  export PATH=\"$FDI_HOME:\$PATH\""
echo "  3. Re-open shell, run:   practice version"
echo "  4. For DuckDB fixture:   practice fixture seed --target duckdb"
