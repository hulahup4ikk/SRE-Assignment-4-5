#!/bin/bash
# Integration test script

set -e

ROOT_DIR="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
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

build_base_url() {
    printf 'http://%s:%s' "$APP_HOST" "$NGINX_PORT"
}

extract_json_value() {
    local key=$1
    local payload=$2
    printf '%s' "$payload" | grep -o "\"${key}\":\"[^\"]*\"" | head -n 1 | cut -d'"' -f4
}

load_env

echo "==================================="
echo "  INTEGRATION TEST SUITE"
echo "==================================="
echo ""

BASE_URL="$(build_base_url)"
FAILED=0
PASSED=0

test_endpoint() {
    local name=$1
    local url=$2
    local expected=$3
    local response

    echo -n "Testing $name... "
    response=$(curl -s -o /dev/null -w "%{http_code}" "$url" 2>/dev/null || echo "000")
    if [ "$response" = "$expected" ]; then
        echo "PASS"
        PASSED=$((PASSED + 1))
    else
        echo "FAIL (Expected $expected, got $response)"
        FAILED=$((FAILED + 1))
    fi
}

echo "1. Health Checks"
test_endpoint "Gateway" "$BASE_URL/health" "200"
test_endpoint "Auth Service" "$BASE_URL/api/auth/health" "200"
test_endpoint "Product Service" "$BASE_URL/api/products/health" "200"
test_endpoint "Order Service" "$BASE_URL/api/orders/health" "200"
test_endpoint "User Service" "$BASE_URL/api/users/health" "200"
test_endpoint "Chat Service" "$BASE_URL/api/chat/health" "200"

echo ""
echo "2. API Tests"
test_endpoint "Product List" "$BASE_URL/api/products/products" "200"
test_endpoint "User List" "$BASE_URL/api/users/users" "200"
test_endpoint "Internal Username Lookup Is Not Public" "$BASE_URL/api/users/by-username/demo-user" "404"

echo ""
echo "3. Auth Flow"
SUFFIX=$(date +%s%N)
SENDER_USERNAME="sender${SUFFIX}"
SENDER_EMAIL="sender${SUFFIX}@example.com"
RECEIVER_USERNAME="receiver${SUFFIX}"
RECEIVER_EMAIL="receiver${SUFFIX}@example.com"
PASSWORD="$TEST_USER_PASSWORD"
SENDER_REGISTER_BODY=$(printf '{"username":"%s","email":"%s","password":"%s"}' "$SENDER_USERNAME" "$SENDER_EMAIL" "$PASSWORD")
SENDER_REGISTER_RESPONSE=$(curl -s -X POST "$BASE_URL/api/auth/register" -H "Content-Type: application/json" -d "$SENDER_REGISTER_BODY")
REGISTER_TOKEN=$(extract_json_value "access_token" "$SENDER_REGISTER_RESPONSE")
SENDER_USER_ID=$(extract_json_value "id" "$SENDER_REGISTER_RESPONSE")

if [ -n "$REGISTER_TOKEN" ] && [ -n "$SENDER_USER_ID" ]; then
    echo "Sender registration PASS"
    PASSED=$((PASSED + 1))
else
    echo "Sender registration FAIL"
    FAILED=$((FAILED + 1))
fi

RECEIVER_REGISTER_BODY=$(printf '{"username":"%s","email":"%s","password":"%s"}' "$RECEIVER_USERNAME" "$RECEIVER_EMAIL" "$PASSWORD")
RECEIVER_REGISTER_RESPONSE=$(curl -s -X POST "$BASE_URL/api/auth/register" -H "Content-Type: application/json" -d "$RECEIVER_REGISTER_BODY")
RECEIVER_USER_ID=$(extract_json_value "id" "$RECEIVER_REGISTER_RESPONSE")

if [ -n "$RECEIVER_USER_ID" ]; then
    echo "Receiver registration PASS"
    PASSED=$((PASSED + 1))
else
    echo "Receiver registration FAIL"
    FAILED=$((FAILED + 1))
fi

LOGIN_BODY=$(printf '{"username":"%s","password":"%s"}' "$SENDER_USERNAME" "$PASSWORD")
LOGIN_RESPONSE=$(curl -s -X POST "$BASE_URL/api/auth/login" -H "Content-Type: application/json" -d "$LOGIN_BODY")
LOGIN_TOKEN=$(extract_json_value "access_token" "$LOGIN_RESPONSE")

if [ -n "$LOGIN_TOKEN" ]; then
    echo "Login PASS"
    PASSED=$((PASSED + 1))
else
    echo "Login FAIL"
    FAILED=$((FAILED + 1))
fi

UNAUTHORIZED_ORDER_STATUS=$(curl -s -o /dev/null -w "%{http_code}" -X POST "$BASE_URL/api/orders/orders" -H "Content-Type: application/json" -d '{"items":[{"product_id":1,"quantity":1}]}' 2>/dev/null || echo "000")
if [ "$UNAUTHORIZED_ORDER_STATUS" = "401" ] || [ "$UNAUTHORIZED_ORDER_STATUS" = "403" ]; then
    echo "Unauthorized order PASS"
    PASSED=$((PASSED + 1))
else
    echo "Unauthorized order FAIL"
    FAILED=$((FAILED + 1))
fi

ORDER_BODY='{"items":[{"product_id":1,"quantity":1}]}'
ORDER_RESPONSE=$(curl -s -X POST "$BASE_URL/api/orders/orders" -H "Content-Type: application/json" -H "Authorization: Bearer $LOGIN_TOKEN" -d "$ORDER_BODY")

if printf '%s' "$ORDER_RESPONSE" | grep -q '"orders":\['; then
    echo "Order PASS"
    PASSED=$((PASSED + 1))
else
    echo "Order FAIL"
    FAILED=$((FAILED + 1))
fi

MESSAGE_BODY=$(printf '{"receiver_id":"%s","content":"Bash integration test"}' "$RECEIVER_USER_ID")
MESSAGE_RESPONSE=$(curl -s -X POST "$BASE_URL/api/chat/messages" -H "Content-Type: application/json" -H "Authorization: Bearer $LOGIN_TOKEN" -d "$MESSAGE_BODY")
MESSAGE_ID=$(extract_json_value "id" "$MESSAGE_RESPONSE")

if [ -n "$MESSAGE_ID" ]; then
    echo "Message PASS"
    PASSED=$((PASSED + 1))
else
    echo "Message FAIL"
    FAILED=$((FAILED + 1))
fi

CONVERSATION_RESPONSE=$(curl -s -X GET "$BASE_URL/api/chat/conversations/$SENDER_USER_ID/$RECEIVER_USER_ID" -H "Authorization: Bearer $LOGIN_TOKEN")
if printf '%s' "$CONVERSATION_RESPONSE" | grep -q '"messages":\['; then
    echo "Conversation PASS"
    PASSED=$((PASSED + 1))
else
    echo "Conversation FAIL"
    FAILED=$((FAILED + 1))
fi

echo ""
echo "==================================="
echo "Results: $PASSED passed, $FAILED failed"
if [ "$FAILED" -eq 0 ]; then
    echo "All tests passed."
else
    echo "Some tests failed."
fi

exit "$FAILED"
