#!/usr/bin/env bash
# Smoke test of the real binary: ingest, query, tail, metrics, shutdown, restart, kill -9.
#
#   blood build -o build/olly && scripts/smoke.sh [binary] [port]
#
# Needs curl and python3. It works in a new directory below build/scratch and stops only the servers it started.
set -euo pipefail

BIN=${1:-build/olly}
PORT=${2:-14318}
URL=http://127.0.0.1:$PORT
mkdir -p build/scratch
WORK=$(mktemp -d build/scratch/smoke.XXXXXX)
DATA=$WORK/data
BURSTS=3
PID=
TAIL_PID=

cleanup() {
    [ -n "$TAIL_PID" ] && kill "$TAIL_PID" 2>/dev/null
    [ -n "$PID" ] && kill -9 "$PID" 2>/dev/null
    rm -rf "$WORK"
}
trap cleanup EXIT

fail() {
    echo "FAIL: $*" >&2
    [ -f "$WORK/log" ] && tail -20 "$WORK/log" >&2
    exit 1
}
ok() { echo "ok: $*"; }

start() {
    "$BIN" --data-dir "$DATA" --listen "127.0.0.1:$PORT" --shutdown-timeout 3 "$@" 2>>"$WORK/log" &
    PID=$!
    for _ in $(seq 200); do
        curl -sf "$URL/readyz" >/dev/null 2>&1 && return
        kill -0 "$PID" 2>/dev/null || fail "the server did not start"
        sleep 0.05
    done
    fail "the server is not ready after 10 s"
}

# Sends SIGTERM and requires exit code 0.
stop() {
    local code=0
    kill -TERM "$PID"
    wait "$PID" || code=$?
    PID=
    [ "$code" = 0 ] || fail "exit code $code after SIGTERM"
}

# check NAME JSON EXPRESSION: the expression sees the JSON document as `d`.
check() {
    python3 -c 'import json,sys
d = json.loads(sys.argv[1])
sys.exit(0 if eval(sys.argv[2]) else 1)' "$2" "$3" || fail "$1: $2"
    ok "$1"
}
post() { curl -sS --fail-with-body --data-binary "$2" "${@:3}" "$URL$1"; }
query() { post /query "$1"; }

curl -s -o /dev/null "$URL/healthz" && fail "port $PORT is in use"

# ---- ingest and query ----
start
NOW=$(python3 -c 'import time; print(time.time_ns())')
TRACE=0af7651916cd43dd8448eb211c80319c
JSON='content-type: application/json'
RESOURCE='"resource":{"attributes":[{"key":"service.name","value":{"stringValue":"api"}}]}'

curl -sN -X POST "$URL/tail" -d '{"signal":"logs","filter":{"contains":["body","tail me"]}}' >"$WORK/tail" &
TAIL_PID=$!
sleep 0.5

R=$(post /v1/logs '{"resourceLogs":[{'"$RESOURCE"',"scopeLogs":[{"logRecords":[
  {"timeUnixNano":"'"$NOW"'","severityNumber":9,"severityText":"INFO","body":{"stringValue":"hello world"},"traceId":"'$TRACE'","spanId":"b7ad6b7169203331"},
  {"timeUnixNano":"'"$((NOW + 1))"'","severityNumber":17,"severityText":"ERROR","body":{"stringValue":"tail me please"},"attributes":[{"key":"code","value":{"intValue":"500"}}]}
]}]}]}' -H "$JSON")
check "OTLP logs are accepted" "$R" 'd == {}'
R=$(post /v1/traces '{"resourceSpans":[{'"$RESOURCE"',"scopeSpans":[{"spans":[
  {"traceId":"'$TRACE'","spanId":"b7ad6b7169203331","name":"GET /","kind":2,"startTimeUnixNano":"'"$NOW"'","endTimeUnixNano":"'"$((NOW + 5000))"'"}
]}]}]}' -H "$JSON")
check "OTLP traces are accepted" "$R" 'd == {}'
R=$(post /v1/ndjson "$(printf '{"ts":%s,"level":"info","service":"web","message":"line one"}\n{"ts":%s,"level":"warn","service":"web","message":"line two","code":7}\nnot json\n' "$((NOW + 2))" "$((NOW + 3))")")
check "NDJSON is accepted, a bad line is rejected" "$R" 'd["accepted"] == 2 and d["rejected"] == 1'

ROWS_QUERY='{"signal":"logs","order":"asc","limit":100}'
ROWS=$(query "$ROWS_QUERY")
check "rows come back in time order" "$ROWS" '[r["body"] for r in d["rows"]] == ["hello world", "tail me please", "line one", "line two"]'
R=$(query '{"signal":"logs","filter":{"eq":["code",500]}}')
check "a filter on an attribute" "$R" '[r["body"] for r in d["rows"]] == ["tail me please"]'
GROUPS_QUERY='{"signal":"logs","group_by":["service"],"aggs":[{"fn":"count"},{"fn":"max","field":"code"}]}'
GROUP_ROWS=$(query "$GROUPS_QUERY")
check "groups" "$GROUP_ROWS" '[(g["key"], g["values"]) for g in d["groups"]] == [(["api"], [2, 500]), (["web"], [2, 7])]'
SPANS=$(curl -sSf "$URL/trace/$TRACE")
check "/trace returns the span and its log" "$SPANS" 'len(d["spans"]) == 1 and d["spans"][0]["duration"] == 5000 and [r["body"] for r in d["logs"]] == ["hello world"]'
CODE=$(curl -s -o "$WORK/bad" -w '%{http_code}' -d '{"signal":"logs","filter":{"regex":["body","("]}}' "$URL/query")
[ "$CODE" = 400 ] || fail "a bad regex answered $CODE"
check "a bad regex is a bad query" "$(cat "$WORK/bad")" 'd["error"]["code"] == "bad_query"'

for _ in $(seq 40); do grep -q '^data:' "$WORK/tail" && break; sleep 0.05; done
EVENT=$(sed -n 's/^data: *//p' "$WORK/tail" | head -1)
check "/tail streams the matching row only" "${EVENT:-null}" 'd and d["body"] == "tail me please"'
[ "$(grep -c '^data:' "$WORK/tail")" = 1 ] || fail "/tail sent rows that do not match"

# ---- operations ----
R=$(curl -sSf "$URL/stats")
check "/stats" "$R" 'd["ingest_rows_logs"] == 4 and d["ingest_rows_traces"] == 1 and d["tail_subscribers"] == 1 and not d["read_only"]'
curl -sSf "$URL/metrics" >"$WORK/metrics"
grep -q '^olly_ingest_rows_logs_total 4$' "$WORK/metrics" || fail "/metrics does not count the log rows"
ok "/metrics"
[ "$(curl -sSf "$URL/readyz")" = ready ] || fail "/readyz"
ok "/readyz"

SECOND_CODE=0
"$BIN" --data-dir "$DATA" --listen "127.0.0.1:$((PORT + 1))" 2>"$WORK/second" || SECOND_CODE=$?
[ "$SECOND_CODE" = 1 ] && grep -q "another olly process" "$WORK/second" || fail "a second process on the same directory: exit $SECOND_CODE, $(cat "$WORK/second")"
ok "a second process on the same directory is refused"

# ---- restart ----
stop
ok "SIGTERM exits with 0 while a tail is open"
wait "$TAIL_PID" 2>/dev/null || true
TAIL_PID=
start
[ "$(query "$ROWS_QUERY")" = "$ROWS" ] || fail "rows differ after a restart"
[ "$(query "$GROUPS_QUERY")" = "$GROUP_ROWS" ] || fail "groups differ after a restart"
[ "$(curl -sSf "$URL/trace/$TRACE")" = "$SPANS" ] || fail "the trace differs after a restart"
ok "a restart brings the same rows and groups back"
python3 "$(dirname "$0")/smoke_e2e.py" proto-gzip "$PORT" || fail "proto/gzip ingest check failed"
python3 "$(dirname "$0")/smoke_e2e.py" http-contracts "$PORT" || fail "HTTP contracts check failed"
stop

# ---- flushed DurTable traces ----
SMALL=(--max-memory-bytes 4194304)
start "${SMALL[@]}"
python3 "$(dirname "$0")/smoke_e2e.py" traces-send "$PORT" "$NOW" || fail "flushed trace send failed"
ls "$DATA"/seg/traces-*.seg >/dev/null 2>&1 || fail "expected flushed traces-*.seg file"
ok "flushed trace segment created"
python3 "$(dirname "$0")/smoke_e2e.py" traces-check "$PORT" || fail "trace duration aggregation check failed before restart"
stop
start "${SMALL[@]}"
python3 "$(dirname "$0")/smoke_e2e.py" traces-check "$PORT" || fail "trace duration aggregation check failed after restart"
stop

# ---- kill -9 ----
# The memory ceiling makes memtables of 1 MiB, so the kill also hits flushes.
for i in $(seq "$BURSTS"); do
    start "${SMALL[@]}"
    python3 "$(dirname "$0")/burst.py" send "$PORT" "$i" "$WORK/acked" &
    BURST_PID=$!
    sleep "$(python3 -c 'import random; print(random.uniform(1, 2.5))')"
    kill -9 "$PID"
    wait "$PID" 2>/dev/null || true
    PID=
    wait "$BURST_PID" || fail "the burst client failed"
    start "${SMALL[@]}"
    python3 "$(dirname "$0")/burst.py" verify "$PORT" "$WORK/acked" || fail "rows are wrong after kill -9"
    check "no integrity errors after kill -9 (round $i)" "$(curl -sSf "$URL/stats")" 'd["integrity_errors"] == 0'
    stop
done
grep -v "listening on" "$WORK/log" >&2 && fail "the server printed errors"
echo "PASS"
