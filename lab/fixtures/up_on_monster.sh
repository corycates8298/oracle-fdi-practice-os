#!/usr/bin/env bash
# up_on_monster.sh — Deploy the Oracle Free 23ai fixture to Monster via Tailscale.
#
# Why Monster: this Mac has no Docker. Monster does, sits on the tailnet at
# 100.66.205.88, and is reachable on direct path. The container ends up
# exposed on Monster:1521; we scan via SQLcl over Tailscale.
#
# Usage:
#   ./up_on_monster.sh              # deploy + seed
#   ./up_on_monster.sh down         # tear down
#   ./up_on_monster.sh status       # check status
#
# Connect-string after deploy:
#   OAX_USER/AdminPass123@//100.66.205.88:1521/FREEPDB1

set -euo pipefail

MONSTER_HOST="${MONSTER_HOST:-monster}"      # tailscale ssh alias
MONSTER_IP="${MONSTER_IP:-100.66.205.88}"
CONTAINER_NAME="fdi-practice-oracle-free"
REMOTE_DIR="/home/cory-cates/fdi-practice-fixture"
LOCAL_DIR="$(cd "$(dirname "$0")" && pwd)"

action="${1:-up}"

ssh_run() {
    tailscale ssh "$MONSTER_HOST" -- "$@"
}

case "$action" in
    up)
        echo "[1/4] Verifying Monster connectivity..."
        ssh_run "echo Monster reachable: \$(hostname)"

        echo "[2/4] Syncing fixture files to Monster:$REMOTE_DIR"
        ssh_run "mkdir -p $REMOTE_DIR"
        scp -q "$LOCAL_DIR/oracle-free.compose.yml" "$MONSTER_HOST":"$REMOTE_DIR/"
        scp -q "$LOCAL_DIR/seed_oracle.sql"          "$MONSTER_HOST":"$REMOTE_DIR/"

        echo "[3/4] Starting container (first boot is ~3-5 min)..."
        # Monster has docker-compose v1 at ~/.local/bin/, no v2 plugin. Try v2 first,
        # fall back to v1, fall back to raw docker run.
        ssh_run "cd $REMOTE_DIR && (
            docker compose -f oracle-free.compose.yml up -d 2>/dev/null ||
            ~/.local/bin/docker-compose -f oracle-free.compose.yml up -d 2>/dev/null ||
            docker run -d \
              --name $CONTAINER_NAME \
              --restart unless-stopped \
              -p 1521:1521 -p 5500:5500 \
              -e ORACLE_PASSWORD=AdminSys2026 \
              -e APP_USER=OAX_USER \
              -e APP_USER_PASSWORD=AdminPass123 \
              -v fdi-practice-oracle-free-data:/opt/oracle/oradata \
              -v $REMOTE_DIR/seed_oracle.sql:/container-entrypoint-initdb.d/01-seed.sql:ro \
              gvenzl/oracle-free:23-slim
        )"

        echo "[4/4] Waiting for healthcheck..."
        for i in {1..30}; do
            status=$(ssh_run "docker inspect --format='{{.State.Health.Status}}' $CONTAINER_NAME 2>/dev/null || echo missing")
            echo "    attempt $i: $status"
            if [ "$status" = "healthy" ]; then
                echo "✓ Oracle Free 23ai is healthy on Monster"
                echo
                echo "Connect from this Mac:"
                echo "  ~/tools/sqlcl/bin/sql 'OAX_USER/AdminPass123@//$MONSTER_IP:1521/FREEPDB1'"
                echo
                echo "Scan with practice CLI:"
                echo "  practice scan --connector oracle \\"
                echo "    --connect 'OAX_USER/AdminPass123@//$MONSTER_IP:1521/FREEPDB1' \\"
                echo "    --schema OAX_USER \\"
                echo "    --out /tmp/oracle-free-scan.json"
                exit 0
            fi
            sleep 15
        done
        echo "✗ Container did not become healthy in 7.5 min — check 'docker logs $CONTAINER_NAME' on Monster"
        exit 1
        ;;

    down)
        ssh_run "cd $REMOTE_DIR && docker compose -f oracle-free.compose.yml down"
        echo "✓ Container stopped (volume preserved — use 'docker volume rm fdi-practice-oracle-free-data' to wipe)"
        ;;

    status)
        ssh_run "docker ps --filter name=$CONTAINER_NAME --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'"
        ;;

    *)
        echo "Usage: $0 {up|down|status}"
        exit 2
        ;;
esac
