#!/usr/bin/env python3
"""Checks that ClickHouse and Olly give the same answers, and that both ClickHouse load paths store the same rows.

    benchmark/equivalence.py --profile stock --server build/olly --tool build/ollybench

It loads a small corpus into an Olly server, into ClickHouse by direct insert, and into ClickHouse through the
collector (stock profile only, because the exporter knows no other schema). Then it asks every query of `ollybench query` in both engines and compares the answers. It drops the
ClickHouse databases `otel` and `otel_collector` first. It writes results/<name>.md and exits with 1 on a difference.
"""

import argparse
import datetime
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

import ch_queries
import chlib
from measure import DAY, Failed, say

# docs/SEMANTICS.md allows Olly an estimate within 2% for large distinct counts and 1% for large quantiles.
# The ClickHouse functions estimate too, and the two can lie on different sides of the truth.
TOLERANCE = {"distinct_users_by_service": 0.04, "span_duration_by_service": 0.02}
EXACT = 1e-9
SPAN_KINDS = ["Unspecified", "Internal", "Server", "Client", "Producer", "Consumer"]
MINUTE_TEXT = re.compile(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d")
STATUS = ["Unset", "Ok", "Error"]


class Olly:
    """A server with its data in a temporary folder."""

    def __init__(self, binary, lookback):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        self.folder = tempfile.mkdtemp(prefix="olly-equivalence-")
        cmd = [binary, "--data-dir", self.folder, "--listen", f"127.0.0.1:{port}", "--lookback", str(lookback)]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def __enter__(self):
        for _ in range(600):
            try:
                if self.proc.poll() is None:
                    urllib.request.urlopen(self.url + "/readyz", timeout=5).read()
                    return self
            except (urllib.error.URLError, OSError):
                time.sleep(0.1)
        self.__exit__()
        raise Failed("the Olly server did not get ready")

    def __exit__(self, *_):
        self.proc.terminate()
        try:
            self.proc.wait(90)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        shutil.rmtree(self.folder, ignore_errors=True)

    def answer(self, asked):
        body = None if asked.body is None else json.dumps(asked.body).encode()
        req = urllib.request.Request(self.url + asked.path, body, {"Content-Type": "application/json"}, method=asked.method)
        with urllib.request.urlopen(req, timeout=120) as reply:
            return json.load(reply)


# ---- answers in one common form ----

def nanos(text):
    """Unix nanoseconds of a DateTime64(9) that ClickHouse printed in UTC."""
    whole, _, part = text.partition(".")
    at = datetime.datetime.strptime(whole, "%Y-%m-%d %H:%M:%S").replace(tzinfo=datetime.timezone.utc)
    return int(at.timestamp()) * 10**9 + int(part.ljust(9, "0"))


def plain(v):
    """An attribute value as the exporter writes it: as text."""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def flat(attrs, prefix=""):
    """The nested objects of a JSON column as one level of dotted keys."""
    out = {}
    for k, v in attrs.items():
        out.update(flat(v, f"{prefix}{k}.") if isinstance(v, dict) else {prefix + k: plain(v)})
    return out


def attributes(resource, scope_name, scope_version, own):
    resource, own = (flat(json.loads(a) if isinstance(a, str) else a) for a in (resource, own))
    out = {f"resource.{k}": v for k, v in resource.items() if k != "service.name"}
    out.update({"scope.name": scope_name, "scope.version": scope_version})
    out.update(own)
    return tuple(sorted((k, v) for k, v in out.items()))


def olly_row(signal, r):
    attrs = tuple(sorted((k, plain(v)) for k, v in r.get("attributes", {}).items()))
    common = (r["ts"], r.get("trace_id", ""), r.get("span_id", ""), r.get("service", ""))
    if signal == "logs":
        return common + (r.get("severity_text", ""), str(r["severity_number"]), r.get("body", ""), attrs)
    return common + (r.get("parent_span_id", ""), r.get("name", ""), SPAN_KINDS[r["kind"]], r["duration"], STATUS[r["status_code"]],
                     r.get("status_message", ""), attrs)


def ch_row(signal, r):
    if signal == "logs":
        ts, trace, span, sev, num, service, body, resource, scope, version, own = r
        return nanos(ts), trace, span, service, sev, str(num), body, attributes(resource, scope, version, own)
    ts, trace, span, parent, name, kind, service, dur, status, message, resource, scope, version, own = r
    return nanos(ts), trace, span, service, parent, name, kind, int(dur), status, message, attributes(resource, scope, version, own)


def endpoint_rows(answer):
    """The rows of /trace/{id}."""
    return [("span",) + olly_row("traces", r) for r in answer["spans"]] + [("log",) + olly_row("logs", r) for r in answer["logs"]]


def ch_endpoint_rows(found):
    out = []
    for kind, ts, trace, span, parent, name, typ, service, dur, status, text, scope, version, resource, own in found:
        attrs = attributes(resource, scope, version, own)
        if kind == "span":
            out.append((kind, nanos(ts), trace, span, service, parent, name, typ, int(dur), status, text, attrs))
        else:
            out.append((kind, nanos(ts), trace, span, service, name, typ, text, attrs))
    return out


def compare_rows(ours, theirs, limit):
    """None when equal. Rows with the same timestamp may come in any order, and at a full limit the last timestamp may be cut."""
    if [r[0] for r in ours] != [r[0] for r in theirs]:
        return f"{len(ours)} and {len(theirs)} rows, or other timestamps"
    if len(ours) == limit:
        last = ours[-1][0]
        ours, theirs = ([r for r in rs if r[0] != last] for rs in (ours, theirs))
    for a, b in zip(sorted(ours), sorted(theirs)):
        if a != b:
            return f"different rows: {a} and {b}"
    return None


def compare_groups(ours, theirs, tolerance):
    """Returns the difference, or None, and the largest relative difference of a value."""
    if ours.keys() != theirs.keys():
        return f"{len(ours)} and {len(theirs)} groups, not in both: {sorted(map(str, ours.keys() ^ theirs.keys()))[:3]}", 0.0
    worst = 0.0
    for key, values in ours.items():
        for a, b in zip(values, theirs[key], strict=True):
            gap = abs(float(a) - float(b)) / max(abs(float(a)), abs(float(b)), 1e-300)
            worst = max(worst, gap)
    return (f"values differ by {worst:.3%}" if worst > tolerance else None), worst


def compare(asked, answer, found):
    """Returns a difference or None, the size of the answer, and the largest relative difference."""
    if asked.method == "GET":
        ours, theirs = endpoint_rows(answer), ch_endpoint_rows(found)
        same = sorted(ours) == sorted(theirs)
        return None if same else f"{len(ours)} and {len(theirs)} rows, or other contents", len(ours), 0.0
    if "rows" in answer:
        signal = asked.body["signal"]
        ours = [olly_row(signal, r) for r in answer["rows"]]
        return compare_rows(ours, [ch_row(signal, r) for r in found], asked.body["limit"]), len(ours), 0.0
    keys = len(asked.body.get("group_by", []))
    ours = {tuple(k // 10**9 if isinstance(k, int) else k for k in g["key"]): g["values"] for g in answer["groups"]}
    # ClickHouse gives a minute as text.
    theirs = {tuple(nanos(k) // 10**9 if MINUTE_TEXT.fullmatch(k or "") else k for k in r[:keys]): r[keys:] for r in found}
    why, worst = compare_groups(ours, theirs, TOLERANCE.get(asked.name, EXACT))
    return why, len(ours), worst


def checksum(database, signal):
    """Row count and an order-independent hash of all columns the exporter fills."""
    cols = ", ".join(f"mapSort({c})" if chlib.TYPES.get(c) == chlib.MAP_TYPE else c for c in chlib.COLUMNS[signal])
    return chlib.rows(f"SELECT count(), toString(sum(cityHash64({cols}))) FROM {database}.{chlib.TABLES[signal]}")[0]


def run(o):
    os.makedirs(o.results_dir, exist_ok=True)
    log = os.path.join(o.results_dir, o.name + ".collector.log")
    span_seconds = o.days * DAY
    corpus = chlib.Corpus(os.path.abspath(o.tool), o.seed, o.log_rows, o.span_rows, (int(time.time()) - 600 - span_seconds) * 10**9, span_seconds, o.corpus)
    out = [f"# Equivalence, profile {o.profile}\n", f"{o.log_rows:,} log lines and {o.span_rows:,} spans over {o.days} days, seed {o.seed}, {o.runs} runs of each query. "
           f"ClickHouse {chlib.value('SELECT version()')}.\n"]
    problems = 0
    sizes = {"logs": o.log_rows, "traces": o.span_rows}
    chlib.create_tables(chlib.DB, o.profile, log)
    for signal in sizes:
        say(f"direct insert of {signal}")
        chlib.insert_files(chlib.DB, signal, o.profile, chlib.stage(corpus, signal, signal, 250_000, o.profile), 4)
    if o.profile == "stock":
        say("load through the collector")
        chlib.create_tables(chlib.COLLECTOR_DB, "stock", log)
        with chlib.Collector(chlib.COLLECTOR_DB, log):
            for signal, n in sizes.items():
                corpus.load("http://" + chlib.OTLP_ENDPOINT, signal, 0, n)
        out += ["## The two ClickHouse load paths\n", "| signal | rows, direct | rows, collector | same content |", "|---|---|---|---|"]
        for signal, n in sizes.items():
            direct, through = checksum(chlib.DB, signal), checksum(chlib.COLLECTOR_DB, signal)
            same = direct == through and int(direct[0]) == n
            problems += not same
            out.append(f"| {signal} | {direct[0]} | {through[0]} | {'yes' if same else 'NO'} |")
    say("load Olly and compare")
    out += ["\n## Queries\n", "| query | runs | equal | answer sizes | largest relative difference | first difference |", "|---|---|---|---|---|---|"]
    with Olly(os.path.abspath(o.server), span_seconds + 2 * DAY) as olly:
        for signal, n in sizes.items():
            corpus.load(olly.url, signal, 0, n)
        client = chlib.Client(chlib.DB)
        results = {}
        writer = ch_queries.Writer(o.profile)
        for asked in (a for one_round in ch_queries.ask(corpus, o.runs, 0) for a in one_round):
            found = [json.loads(line) for line in client.run(writer.write(asked)).splitlines()]
            results.setdefault(asked.name, []).append(compare(asked, olly.answer(asked), found))
    for name, checks in results.items():
        wrong = [c[0] for c in checks if c[0]]
        problems += bool(wrong)
        counts = sorted({c[1] for c in checks})
        sized = f"{counts[0]:,}" if len(counts) == 1 else f"{counts[0]:,} to {counts[-1]:,}"
        out.append(f"| {name} | {len(checks)} | {len(checks) - len(wrong)} | {sized} | {max(c[2] for c in checks):.4%} | {(wrong[0][:300] if wrong else '-')} |")
    out.append("\nAllowed relative difference: 4% for the distinct count and 2% for the p99, because each engine may use an estimate. "
               "Every other value must be equal to 9 digits. Rows are compared with all their fields.")
    for database in (chlib.DB, chlib.COLLECTOR_DB, "stage"):
        chlib.sql(f"DROP DATABASE IF EXISTS {database} SYNC")
    shutil.rmtree(os.path.join(chlib.USER_FILES, chlib.STAGE_DIR), ignore_errors=True)
    path = os.path.join(o.results_dir, o.name + ".md")
    with open(path, "w") as f:
        f.write("\n".join(out) + "\n")
    print("\n".join(out))
    say(f"{'all equal' if not problems else f'{problems} differences'}. Results in {path}")
    return 1 if problems else 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--profile", default="stock", choices=chlib.PROFILES)
    p.add_argument("--corpus", default="standard", choices=["standard", "hard"])
    p.add_argument("--server", required=True, help="path of the olly binary")
    p.add_argument("--tool", required=True, help="path of the ollybench binary")
    p.add_argument("--name", default="", help="name of the results file. By default equivalence-<profile>")
    p.add_argument("--results-dir", default=os.path.join(chlib.HERE, "results"))
    p.add_argument("--log-rows", type=int, default=1_000_000)
    p.add_argument("--span-rows", type=int, default=200_000)
    p.add_argument("--days", type=int, default=3)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--runs", type=int, default=10, help="runs of each query, each with other parameters")
    o = p.parse_args()
    o.name = o.name or f"equivalence-{o.profile}"
    try:
        return run(o)
    except (Failed, OSError, subprocess.SubprocessError) as e:
        print(f"equivalence.py: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
