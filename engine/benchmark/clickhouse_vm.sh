#!/usr/bin/env bash
# Benchmarks ClickHouse on a fresh Ubuntu machine, as root: installs ClickHouse, the OpenTelemetry
# Collector and Blood, builds `ollybench`, loads the generated logs and spans, runs every query cold,
# hot and under load, and prints the report. The data and the questions are those of benchmark/olly_vm.sh.
#
#   engine/benchmark/clickhouse_vm.sh
#
# It uses the engine folder it lies in, with or without git. So a copy of `engine/` on the machine is enough.
# Without a checkout it clones OLLY_REF:
#   curl -fsSL https://raw.githubusercontent.com/scmmishra/olly/main/engine/benchmark/clickhouse_vm.sh | bash
#
# It drops the ClickHouse databases `otel`, `otel_collector` and `stage`. Use a machine that has no other job.
#
# Settings, all optional environment variables. The first eight mean the same as in benchmark/olly_vm.sh:
#   LOG_ROWS    log rows to load                       default 10000000
#   SPAN_ROWS   spans to load                          default LOG_ROWS / 5
#   DAYS        time range of the data in days         default 3
#   SEED        seed of the generated data             default 1
#   NAME        name of the result files               default <host>-<date>-<time>
#   OLLY_WORK   folder for the clone and the results   default $HOME/olly-bench
#   OLLY_REPO, OLLY_REF, BLOOD_VERSION                 as there
#   START_TS    start of the data, unix nanoseconds. Take config.start_ts of the Olly result to get
#               exactly the same rows                  default: the data end at the last midnight UTC
#   MACHINE     description of the machine for the report
#   CORPUS      standard or hard                       default standard
#   BACKGROUND_ROWS_PER_SEC  logs per second that arrive during the queries under load. `half` is half of the
#               engine's own peak. `115000,half` measures both, which compare.py needs   default half
#   LOAD_ROUNDS, LOAD_INTERVAL  rounds of all queries in each phase under load, and seconds from the start of
#               one round to the next                  default 30 and 20
#   CH_PROFILE  stock or tuned, see README.md          default stock
#   CLICKHOUSE_VERSION, OTELCOL_VERSION                default 26.12.13.5 and 0.167.0
#   ONLY_INSTALL=1   install and build, then stop
#   EQUIVALENCE=1    first check on 1M logs and 200k spans that ClickHouse and Olly answer alike
#   RUN_ARGS    more arguments for ch_run.py, for example "--states hot"
set -euo pipefail

LOG_ROWS=${LOG_ROWS:-10000000}
SPAN_ROWS=${SPAN_ROWS:-$((LOG_ROWS / 5))}
DAYS=${DAYS:-3}
SEED=${SEED:-1}
NAME=${NAME:-$(hostname -s)-$(date +%Y%m%d-%H%M%S)}
OLLY_WORK=${OLLY_WORK:-$HOME/olly-bench}
OLLY_REPO=${OLLY_REPO:-https://github.com/scmmishra/olly.git}
OLLY_REF=${OLLY_REF:-main}
START_TS=${START_TS:-0}
CORPUS=${CORPUS:-standard}
BACKGROUND_ROWS_PER_SEC=${BACKGROUND_ROWS_PER_SEC:-half}
LOAD_ROUNDS=${LOAD_ROUNDS:-30}
LOAD_INTERVAL=${LOAD_INTERVAL:-20}
CH_PROFILE=${CH_PROFILE:-stock}
export BLOOD_VERSION=${BLOOD_VERSION:-0.0.28}
CLICKHOUSE_VERSION=${CLICKHOUSE_VERSION:-26.12.13.5}
OTELCOL_VERSION=${OTELCOL_VERSION:-0.167.0}
export DEBIAN_FRONTEND=noninteractive

say() { printf '\n== %s\n' "$*"; }
die() { printf 'clickhouse_vm: %s\n' "$*" >&2; exit 1; }

[ "$CH_PROFILE" = stock ] || [ "$CH_PROFILE" = tuned ] || die "CH_PROFILE must be stock or tuned"
[ "$(id -u)" = 0 ] || die "run it as root"
command -v apt-get >/dev/null && command -v systemctl >/dev/null || die "it needs Ubuntu or Debian with systemd"
ARCH=$(dpkg --print-architecture)
mkdir -p "$OLLY_WORK/results"

say "installing tools"
apt-get update -qq
apt-get install -y -qq ca-certificates curl git python3 clang lld gnupg >/dev/null

if [ "$(dpkg-query -W -f '${Version}' clickhouse-server 2>/dev/null || true)" != "$CLICKHOUSE_VERSION" ]; then
    say "installing ClickHouse $CLICKHOUSE_VERSION"
    curl -fsSL https://packages.clickhouse.com/rpm/lts/repodata/repomd.xml.key | gpg --dearmor --yes -o /usr/share/keyrings/clickhouse-keyring.gpg
    echo "deb [signed-by=/usr/share/keyrings/clickhouse-keyring.gpg arch=$ARCH] https://packages.clickhouse.com/deb stable main" > /etc/apt/sources.list.d/clickhouse.list
    apt-get update -qq
    apt-get install -y -qq --allow-downgrades "clickhouse-common-static=$CLICKHOUSE_VERSION" "clickhouse-server=$CLICKHOUSE_VERSION" "clickhouse-client=$CLICKHOUSE_VERSION" >/dev/null
fi

if [ "$(dpkg-query -W -f '${Version}' otelcol-contrib 2>/dev/null || true)" != "$OTELCOL_VERSION" ]; then
    say "installing the OpenTelemetry Collector $OTELCOL_VERSION"
    deb=$(mktemp --suffix=.deb)
    curl -fsSL -o "$deb" "https://github.com/open-telemetry/opentelemetry-collector-releases/releases/download/v$OTELCOL_VERSION/otelcol-contrib_${OTELCOL_VERSION}_linux_$ARCH.deb"
    dpkg -i "$deb" >/dev/null
    rm -f "$deb"
fi
# The package starts a collector with a sample config on the port the benchmark needs.
systemctl disable --now otelcol-contrib

export PATH="$HOME/.blood/bin:$PATH"
if ! command -v blood >/dev/null; then
    say "installing Blood $BLOOD_VERSION"
    curl -fsSL https://blood-lang.org/install.sh | sh
fi

HERE=$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)
if [ -n "$HERE" ] && [ -f "$HERE/ch_run.py" ] && [ -f "$HERE/../package.blood" ]; then
    ENGINE=$(cd "$HERE/.." && pwd)
else
    CLONE=$OLLY_WORK/olly
    if [ -d "$CLONE/.git" ]; then git -C "$CLONE" fetch --quiet origin; else git clone --quiet "$OLLY_REPO" "$CLONE"; fi
    git -C "$CLONE" checkout --quiet --detach "$(git -C "$CLONE" rev-parse --verify --quiet "origin/$OLLY_REF" || echo "$OLLY_REF")"
    ENGINE=$CLONE/engine
    HERE=$ENGINE/benchmark
fi

COMMIT=$(git -C "$ENGINE" rev-parse --short HEAD 2>/dev/null || true)
say "building ollybench in $ENGINE at ${COMMIT:-an unknown commit}"
(cd "$ENGINE" && blood build olly.bench.main -o build/ollybench)

say "starting ClickHouse"
# Only our settings, whatever an earlier use of the machine left. Both profiles get the same.
rm -f /etc/clickhouse-server/config.d/*
cp "$HERE/clickhouse-config.xml" /etc/clickhouse-server/config.d/olly-bench.xml
systemctl restart clickhouse-server
for _ in $(seq 100); do clickhouse-client -q 'SELECT 1' >/dev/null 2>&1 && break; sleep 0.2; done
clickhouse-client -q 'SELECT version()'

MACHINE=${MACHINE:-$(hostname -s), $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2- | sed 's/^ //') x $(nproc), $(awk '/MemTotal/ {printf "%.1f GB", $2 / 1048576}' /proc/meminfo), $(uname -sr)}
say "machine: $MACHINE"
[ "${ONLY_INSTALL:-0}" = 1 ] && exit 0

if [ "${EQUIVALENCE:-0}" = 1 ]; then
    say "checking that both engines answer alike"
    (cd "$ENGINE" && blood build -o build/olly)
    python3 "$HERE/equivalence.py" --profile "$CH_PROFILE" --corpus "$CORPUS" --server "$ENGINE/build/olly" --tool "$ENGINE/build/ollybench" --seed "$SEED" \
        --results-dir "$OLLY_WORK/results" --name "$NAME-equivalence"
fi

say "benchmark, profile $CH_PROFILE: $LOG_ROWS log rows, $SPAN_ROWS spans, $DAYS days"
status=0
# RUN_ARGS holds several arguments, so it is split on purpose.
# shellcheck disable=SC2086
python3 "$HERE/ch_run.py" --profile "$CH_PROFILE" --commit "$COMMIT" --tool "$ENGINE/build/ollybench" --results-dir "$OLLY_WORK/results" --name "$NAME" --machine "$MACHINE" \
    --log-rows "$LOG_ROWS" --span-rows "$SPAN_ROWS" --days "$DAYS" --seed "$SEED" --start-ts "$START_TS" \
    --corpus "$CORPUS" --background-rates "$BACKGROUND_ROWS_PER_SEC" --load-rounds "$LOAD_ROUNDS" --load-interval "$LOAD_INTERVAL" ${RUN_ARGS:-} || status=$?

if [ -f "$OLLY_WORK/results/$NAME.md" ]; then say "report"; cat "$OLLY_WORK/results/$NAME.md"; fi
[ "$status" = 0 ] || die "the benchmark reported problems, see above"
say "saved: $OLLY_WORK/results/$NAME.json, .md and .schema.sql"
