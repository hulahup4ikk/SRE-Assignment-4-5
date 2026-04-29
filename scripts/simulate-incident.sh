#!/bin/bash
# Incident simulation script

set -e

ROOT_DIR="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
ENV_FILE="$ROOT_DIR/.env"
BACKUP_FILE="$ROOT_DIR/.env.backup"

load_env() {
    if [ ! -f "$ENV_FILE" ]; then
        echo "Missing .env file. Copy .env.example to .env first."
        exit 1
    fi

    set -a
    # shellcheck disable=SC1090
    . "$ENV_FILE"
    set +a
}

set_env_value() {
    local key=$1
    local value=$2

    if grep -q "^${key}=" "$ENV_FILE"; then
        sed -i "s|^${key}=.*$|${key}=${value}|" "$ENV_FILE"
    else
        printf '\n%s=%s\n' "$key" "$value" >> "$ENV_FILE"
    fi
}

compose() {
    if docker compose version >/dev/null 2>&1; then
        docker compose "$@"
    else
        docker-compose "$@"
    fi
}

build_base_url() {
    printf 'http://%s:%s' "$APP_HOST" "$NGINX_PORT"
}

echo "==================================="
echo "  INCIDENT SIMULATION SCRIPT"
echo "==================================="
echo ""

usage() {
    echo "Usage: $0 [break|fix|status]"
    echo ""
    echo "Commands:"
    echo "  break   - Introduce the DB port bug in .env"
    echo "  fix     - Restore the DB port value in .env"
    echo "  status  - Check current system status"
    echo ""
    exit 1
}

if [ $# -eq 0 ]; then
    usage
fi

COMMAND=$1
load_env
BASE_URL="$(build_base_url)"

break_incident() {
    echo "INTRODUCING INCIDENT..."
    cp "$ENV_FILE" "$BACKUP_FILE"
    set_env_value "ORDER_DB_PORT" "$ORDER_DB_PORT_INCIDENT"
    ORDER_DB_PORT="$ORDER_DB_PORT_INCIDENT"
    export ORDER_DB_PORT
    compose up -d --no-deps --force-recreate order-service
    echo "Incident introduced. ORDER_DB_PORT changed to $ORDER_DB_PORT_INCIDENT in .env."
}

fix_incident() {
    echo "FIXING INCIDENT..."
    if [ -f "$BACKUP_FILE" ]; then
        cp "$BACKUP_FILE" "$ENV_FILE"
        rm "$BACKUP_FILE"
        load_env
    else
        set_env_value "ORDER_DB_PORT" "$POSTGRES_CONTAINER_PORT"
        ORDER_DB_PORT="$POSTGRES_CONTAINER_PORT"
        export ORDER_DB_PORT
    fi
    compose up -d --no-deps --force-recreate order-service
    sleep 5
    echo "Incident resolved. ORDER_DB_PORT restored in .env."
}

check_endpoint() {
    local name=$1
    local path=$2
    local status

    status=$(curl -s -o /dev/null -w "%{http_code}" "${BASE_URL}${path}" 2>/dev/null || echo "000")

    if [ "$status" = "200" ]; then
        echo "  $name: HEALTHY"
    else
        echo "  $name: UNHEALTHY (HTTP $status)"
    fi
}

check_status() {
    echo "SYSTEM STATUS"
    compose ps
    echo ""
    echo "Health Checks:"
    check_endpoint "Auth Service" "/api/auth/health"
    check_endpoint "Product Service" "/api/products/health"
    check_endpoint "Order Service" "/api/orders/health"
    check_endpoint "User Service" "/api/users/health"
    check_endpoint "Chat Service" "/api/chat/health"
}

case $COMMAND in
    break) break_incident ;;
    fix) fix_incident ;;
    status) check_status ;;
    *) usage ;;
esac
