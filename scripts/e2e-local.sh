#!/usr/bin/env bash
# Local end-to-end check of the delivery channels, against stand-ins in Docker.
#
#   scripts/e2e-local.sh <channel|all>
#   channels: email matrix ntfy webhook-hmac webhook-standard-webhooks webhook-bearer
#
# For each channel: a config with ONLY that notifier enabled (scripts/e2e/<channel>.json), a
# fresh data volume, real `herald notify send --sample` runs in the runtime image (the briefing,
# then the failed-run alert where the channel sends alerts), and assertions through the
# stand-in's own API (Mailpit, Matrix /messages, ntfy poll, sink output). Webhooks also prove the
# receiver refuses a wrong credential. Prints PASS/FAIL per channel and exits non-zero on any
# failure. Opt-in, never run in CI. E2E_KEEP=1 leaves the stand-ins running afterwards.
# Needs docker (compose v2), curl and openssl.

set -uo pipefail

CHANNELS=(email matrix ntfy webhook-hmac webhook-standard-webhooks webhook-bearer)
LANGUAGES=(pt-BR en es fr it de nl pl tr id ja ko)
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MAILPIT="http://127.0.0.1:${E2E_MAILPIT_PORT:-18025}"
CONDUIT="http://127.0.0.1:${E2E_CONDUIT_PORT:-16167}"
NTFY="http://127.0.0.1:${E2E_NTFY_PORT:-18080}"
RUN_ID="$(date +%s)"
ALERT_MARK="sample failure"  # in every failed-run alert `notify send --alert` sends
# fresh webhook credentials per run (docker-compose.e2e.yml requires them); nothing is committed
E2E_HMAC_SECRET="$(openssl rand -hex 32)"
E2E_SW_SECRET="whsec_$(openssl rand -base64 24)"
E2E_BEARER_TOKEN="$(openssl rand -hex 24)"
export E2E_HMAC_SECRET E2E_SW_SECRET E2E_BEARER_TOKEN

usage() {
    echo "usage: $0 <channel|all>   channels: ${CHANNELS[*]}" >&2
    exit 2
}

compose() {
    docker compose -f "$ROOT/docker-compose.e2e.yml" "$@"
}

# one-shot Herald in the runtime image: only this channel's config, its own data volume
herald() {
    local channel=$1
    shift
    compose run --rm --no-deps \
        -v "$ROOT/scripts/e2e/$channel.json:/app/config.json:ro" \
        -v "herald-e2e-data-$channel:/app/data" \
        "${HERALD_ENV[@]}" herald "$@"
}

# a check script from scripts/e2e/, run with the runtime image's Python on the stand-ins' network
e2e_python() {
    compose run --rm --no-deps -v "$ROOT/scripts/e2e:/e2e:ro" \
        --entrypoint /app/.venv/bin/python herald "$@"
}

wait_for() {
    local url=$1
    for _ in $(seq 1 60); do
        if curl -fs -o /dev/null "$url"; then
            return 0
        fi
        sleep 1
    done
    echo "timed out waiting for $url" >&2
    return 1
}

# one subscriber per output language; check_email.py asserts subject, parts and headers
check_email() {
    HERALD_ENV=()
    curl -fsS -X DELETE "$MAILPIT/api/v1/messages" >/dev/null || return 1
    local lang
    for lang in "${LANGUAGES[@]}"; do
        herald email subscribers add "e2e-${lang,,}@example.com" --lang "$lang" --confirmed ||
            return 1
    done
    herald email notify send --sample || return 1
    e2e_python /e2e/check_email.py http://mailpit:8025
}

check_matrix() {
    local user="herald-e2e-$RUN_ID"
    local reg token room path
    reg="$(curl -fsS -X POST "$CONDUIT/_matrix/client/v3/register" \
        -H "Content-Type: application/json" \
        -d "{\"username\":\"$user\",\"password\":\"local-only-$RUN_ID\",\"auth\":{\"type\":\"m.login.dummy\"}}")" || return 1
    token="$(sed -n 's/.*"access_token":"\([^"]*\)".*/\1/p' <<<"$reg")"
    [ -n "$token" ] || return 1
    room="$(curl -fsS -X POST "$CONDUIT/_matrix/client/v3/createRoom" \
        -H "Authorization: Bearer $token" -H "Content-Type: application/json" \
        -d '{"name":"Herald e2e"}' | sed -n 's/.*"room_id":"\([^"]*\)".*/\1/p')"
    [ -n "$room" ] || return 1
    HERALD_ENV=(-e "E2E_MATRIX_TOKEN=$token" -e "E2E_MATRIX_ROOM=$room")
    herald matrix notify send --sample || return 1
    herald matrix notify send --sample --alert || return 1
    path="$(sed 's/!/%21/; s/:/%3A/g' <<<"$room")"
    local events
    events="$(curl -fsS "$CONDUIT/_matrix/client/v3/rooms/$path/messages?dir=b&limit=50" \
        -H "Authorization: Bearer $token")" || return 1
    grep -q '"msgtype":"m.text"' <<<"$events" || return 1
    grep -q '"format":"org.matrix.custom.html"' <<<"$events" || return 1
    grep -q '"formatted_body":"<h1>Herald' <<<"$events" || return 1
    grep -q 'Copom' <<<"$events" || return 1
    grep -q "$ALERT_MARK" <<<"$events"
}

check_ntfy() {
    local topic="herald-e2e-$RUN_ID"
    HERALD_ENV=(-e "E2E_NTFY_TOPIC=$topic")
    herald ntfy notify send --sample || return 1
    herald ntfy notify send --sample --alert || return 1
    local messages
    messages="$(curl -fsS "$NTFY/$topic/json?poll=1")" || return 1
    grep -q '"event":"message"' <<<"$messages" || return 1
    grep -q 'Copom' <<<"$messages" || return 1
    grep -q '"click":"https://example.com/herald/2026-11-30.pt-BR.html"' <<<"$messages" || return 1
    grep -q "$ALERT_MARK" <<<"$messages"
}

# The sink validates every envelope against docs/schemas/herald-event-v1.json (400 otherwise)
# and answers 401 on a bad credential, so a saved event proves the auth and the schema.
check_sink() {
    local channel=$1 sink=$2 var=$3 wrong=$4
    HERALD_ENV=()
    compose exec -T "$sink" sh -c 'rm -f /tmp/sink/*.json' || return 1
    herald "$channel" notify send --sample || return 1
    herald "$channel" notify send --sample --alert || return 1
    compose exec -T "$sink" grep -rlq '"type": "briefing.published"' /tmp/sink || return 1
    compose exec -T "$sink" grep -rlq '"type": "run.failed"' /tmp/sink || return 1
    # a wrong credential: the send must fail and the sink must keep nothing
    HERALD_ENV=(-e "$var=$wrong")
    compose exec -T "$sink" sh -c 'rm -f /tmp/sink/*.json' || return 1
    if herald "$channel" notify send --sample; then
        echo "a wrong $var was accepted" >&2
        return 1
    fi
    ! compose exec -T "$sink" sh -c 'ls /tmp/sink/*.json' >/dev/null 2>&1
}

run_channel() {
    case "$1" in
        email) check_email ;;
        matrix) check_matrix ;;
        ntfy) check_ntfy ;;
        webhook-hmac)
            check_sink webhook-hmac sink-hmac E2E_HMAC_SECRET "$(openssl rand -hex 32)" ;;
        webhook-standard-webhooks)
            check_sink webhook-standard-webhooks sink-standard-webhooks E2E_SW_SECRET \
                "whsec_$(openssl rand -base64 24)" ;;
        webhook-bearer)
            check_sink webhook-bearer sink-bearer E2E_BEARER_TOKEN "$(openssl rand -hex 24)" ;;
        *) usage ;;
    esac
}

[ $# -eq 1 ] || usage
if [ "$1" = "all" ]; then
    selected=("${CHANNELS[@]}")
else
    printf '%s\n' "${CHANNELS[@]}" | grep -qx -- "$1" || usage
    selected=("$1")
fi

compose up -d --build || exit 1
wait_for "$MAILPIT/api/v1/messages" || exit 1
wait_for "$CONDUIT/_matrix/client/versions" || exit 1
wait_for "$NTFY/v1/health" || exit 1

declare -A result
failed=0
for channel in "${selected[@]}"; do
    echo "=== $channel"
    docker volume rm -f "herald-e2e-data-$channel" >/dev/null
    if run_channel "$channel"; then
        result[$channel]=PASS
    else
        result[$channel]=FAIL
        failed=1
    fi
    docker volume rm -f "herald-e2e-data-$channel" >/dev/null
done

if [ "${E2E_KEEP:-0}" != "1" ]; then
    compose down -v >/dev/null 2>&1
fi

echo
printf '%-28s %s\n' CHANNEL RESULT
for channel in "${selected[@]}"; do
    printf '%-28s %s\n' "$channel" "${result[$channel]}"
done
exit "$failed"
