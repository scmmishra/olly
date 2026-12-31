#!/usr/bin/env bash
# Benchmarks Olly Engine alone on a Linux or macOS machine: installs Blood, builds the server and the
# load tool, loads generated logs and spans, runs every query cold, hot and under load, and prints
# the report.
#
#   curl -fsSL https://raw.githubusercontent.com/scmmishra/olly/main/engine/benchmark/olly_vm.sh | bash
#
# or, in a checkout: engine/benchmark/olly_vm.sh. It then benchmarks that checkout as it is.
#
# Settings, all optional environment variables:
#   LOG_ROWS    log rows to load                       default 10000000
#   SPAN_ROWS   spans to load                          default LOG_ROWS / 5
#   DAYS        time range of the data in days         default 3
#   SEED        seed of the generated data             default 1
#   NAME        name of the result files               default <host>-<date>-<time>
#   START_TS    start of the data, unix nanoseconds. Give both engines the same value to get
#               exactly the same rows                  default: the data end 10 minutes ago
#   CORPUS      standard or hard                       default standard
#   BACKGROUND_ROWS_PER_SEC  logs per second that arrive during the queries under load. `half` is half of the
#               engine's own peak. `115000,half` measures both, which compare.py needs   default half
#   LOAD_SECONDS  length of each phase under load      default 300
#   OLLY_WORK   folder for the clone, data and results default $HOME/olly-bench
#   OLLY_REPO   repository to clone                    default https://github.com/scmmishra/olly.git
#   OLLY_REF    branch, tag or commit to benchmark     default main
#   BLOOD_VERSION  Blood release to install            default 0.0.28
#   MACHINE     description of the machine for the report
#   RUN_ARGS    more arguments for bench/run.py, for example "--states hot"
#
# As root on Linux it drops the page cache before the cold run. It needs git, curl, python3, clang
# and lld, and installs them with apt-get when it runs as root and they are missing.
set -euo pipefail

LOG_ROWS=${LOG_ROWS:-10000000}
SPAN_ROWS=${SPAN_ROWS:-$((LOG_ROWS / 5))}
DAYS=${DAYS:-3}
SEED=${SEED:-1}
NAME=${NAME:-$(hostname -s)-$(date +%Y%m%d-%H%M%S)}
START_TS=${START_TS:-0}
CORPUS=${CORPUS:-standard}
BACKGROUND_ROWS_PER_SEC=${BACKGROUND_ROWS_PER_SEC:-half}
LOAD_SECONDS=${LOAD_SECONDS:-300}
OLLY_WORK=${OLLY_WORK:-$HOME/olly-bench}
OLLY_REPO=${OLLY_REPO:-https://github.com/scmmishra/olly.git}
OLLY_REF=${OLLY_REF:-main}
export BLOOD_VERSION=${BLOOD_VERSION:-0.0.28}

say() { printf '\n== %s\n' "$*"; }
die() { printf 'olly_vm: %s\n' "$*" >&2; exit 1; }

need_tools() {
    # Blood compiles through Clang 16 or newer and links with lld. The package of `ld.lld` is `lld`.
    local missing=()
    for tool in git curl python3 clang ld.lld; do
        command -v "$tool" >/dev/null || missing+=("${tool#ld.}")
    done
    [ ${#missing[@]} -eq 0 ] && return
    if [ "$(id -u)" = 0 ] && command -v apt-get >/dev/null; then
        say "installing ${missing[*]}"
        apt-get update -qq
        DEBIAN_FRONTEND=noninteractive apt-get install -y -qq ca-certificates "${missing[@]}"
    else
        die "missing tools: ${missing[*]}"
    fi
}

need_blood() {
    export PATH="$HOME/.blood/bin:$PATH"
    if command -v blood >/dev/null; then return; fi
    say "installing Blood $BLOOD_VERSION"
    curl -fsSL https://blood-lang.org/install.sh | sh
    command -v blood >/dev/null || die "Blood is not on PATH after the install"
}

# Prints the engine folder to benchmark: this checkout, or a fresh clone of OLLY_REF.
engine_dir() {
    local here
    here=$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)
    if [ -n "$here" ] && [ -f "$here/../package.blood" ]; then
        (cd "$here/.." && pwd)
        return
    fi
    local clone=$OLLY_WORK/olly
    if [ -d "$clone/.git" ]; then
        git -C "$clone" fetch --quiet origin
    else
        git clone --quiet "$OLLY_REPO" "$clone"
    fi
    git -C "$clone" checkout --quiet --detach "$(git -C "$clone" rev-parse --verify --quiet "origin/$OLLY_REF" || echo "$OLLY_REF")"
    echo "$clone/engine"
}

machine() {
    echo "host: $(hostname -s)"
    echo "os: $(uname -srm)"
    if [ "$(uname -s)" = Linux ]; then
        echo "cpu: $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2- | sed 's/^ //') x $(nproc)"
        echo "memory: $(awk '/MemTotal/ {printf "%.1f GB", $2 / 1048576}' /proc/meminfo)"
    else
        echo "cpu: $(sysctl -n machdep.cpu.brand_string) x $(sysctl -n hw.ncpu)"
        echo "memory: $(sysctl -n hw.memsize | awk '{printf "%.1f GB", $1 / 1073741824}')"
    fi
    echo "disk of the data folder: $(df -h "$OLLY_WORK" | awk 'NR == 2 {print $2 " total, " $4 " free, " $1}')"
}

mkdir -p "$OLLY_WORK"
need_tools
need_blood
ENGINE=$(engine_dir)
COMMIT=$(git -C "$ENGINE" rev-parse --short HEAD 2>/dev/null || echo unknown)
MACHINE=${MACHINE:-$(machine | sed 's/^[a-z ]*: //' | paste -sd ',' - | sed 's/,/, /g')}
RESULTS=$OLLY_WORK/results
DATA=$OLLY_WORK/data
mkdir -p "$RESULTS"

say "machine"
machine | tee "$RESULTS/$NAME.machine.txt"
echo "commit: $COMMIT, $(blood --version)" | tee -a "$RESULTS/$NAME.machine.txt"

say "building $ENGINE at $COMMIT"
cd "$ENGINE"
blood build -o build/olly
blood build olly.bench.main -o build/ollybench

say "benchmark: $LOG_ROWS log rows, $SPAN_ROWS spans, $DAYS days"
# The runner needs an empty data folder. This one holds only data of earlier runs of this script.
rm -rf "$DATA"
status=0
# RUN_ARGS holds several arguments, so it is split on purpose.
# shellcheck disable=SC2086
python3 bench/run.py --server build/olly --tool build/ollybench --data-dir "$DATA" \
    --results-dir "$RESULTS" --name "$NAME" \
    --log-rows "$LOG_ROWS" --span-rows "$SPAN_ROWS" --days "$DAYS" --seed "$SEED" \
    --start-ts "$START_TS" --corpus "$CORPUS" --background-rates "$BACKGROUND_ROWS_PER_SEC" --load-seconds "$LOAD_SECONDS" \
    --machine "$MACHINE" --commit "$COMMIT" ${RUN_ARGS:-} || status=$?
rm -rf "$DATA"

if [ -f "$RESULTS/$NAME.md" ]; then say "report"; cat "$RESULTS/$NAME.md"; fi
[ "$status" = 0 ] || die "the benchmark reported problems, see above"
say "saved: $RESULTS/$NAME.md, $NAME.json and $NAME.machine.txt"
