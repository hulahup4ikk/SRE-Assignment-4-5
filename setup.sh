#!/bin/bash
# One-command local setup

set -e

ROOT_DIR="$(CDPATH= cd -- "$(dirname "$0")" && pwd)"
ENV_FILE="$ROOT_DIR/.env"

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

compose() {
    if docker compose version >/dev/null 2>&1; then
        docker compose "$@"
    else
        docker-compose "$@"
    fi
}

build_http_url() {
    local host=$1
    local port=$2

    if [ "$port" = "80" ]; then
        printf 'http://%s' "$host"
    else
        printf 'http://%s:%s' "$host" "$port"
    fi
}

load_env

APP_URL=$(build_http_url "$APP_HOST" "$NGINX_PORT")
PROMETHEUS_URL=$(build_http_url "$APP_HOST" "$PROMETHEUS_PORT")
GRAFANA_URL=$(build_http_url "$APP_HOST" "$GRAFANA_PORT")

echo "Starting Microservices Platform..."
compose up -d --build
echo "Waiting for services..."
sleep 15
echo "Running health checks..."
"$ROOT_DIR/scripts/test.sh"
echo ""
echo "Setup complete."
echo "App: $APP_URL"
echo "Prometheus: $PROMETHEUS_URL"
echo "Grafana: $GRAFANA_URL (${GF_SECURITY_ADMIN_USER}/${GF_SECURITY_ADMIN_PASSWORD})"
