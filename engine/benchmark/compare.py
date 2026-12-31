#!/usr/bin/env python3
"""Compares Olly (bench/run.py) with ClickHouse (benchmark/ch_run.py), against Gate 3 of SPEC.md.

    benchmark/compare.py olly.json --stock stock.json --tuned tuned.json --name 100m

It writes results/<name>-<profile>-comparison.md for each ClickHouse profile and results/<name>-summary.md for both.
It refuses to score runs that cannot be compared: it says why and exits with 1.
"""

import argparse
import json
import math
import os
import sys

from chlib import HERE
from measure import FEW_SAMPLES, STATES, mb, table

LOADED = ("under_load", "under_load_half")
ITEMS = [
    # item, suite, states that count, the times Olly must be faster, the most ms Olly may take
    ("3C recent triage", "triage", ("hot", *LOADED), 10, None),
    ("3D full-text search", "search", ("cold", *LOADED), 3, None),
    ("3E trace lookup", "trace", ("hot", *LOADED), 5, 20),
    ("3F aggregation", "agg", ("hot", *LOADED), 0.85, None),
]
SAME_CONFIG = ["corpus_profile", "seed", "log_rows", "span_rows", "span_seconds", "start_ts", "cold_samples", "runs", "load_seconds", "background_rates"]
NEEDED = ["load_traces", "load_logs", "restart", *STATES]


# ---- may the runs be compared? ----

def queries(result, state):
    return {q["name"]: q for q in result.get(state, {}).get("client", {}).get("queries", [])}


def reasons_to_refuse(olly, ch, stock):
    """Everything that makes a score of these two runs worthless."""
    a, b = olly["config"], ch["config"]
    out = [f"{k} differs: Olly {a.get(k)}, ClickHouse {b.get(k)}" for k in SAME_CONFIG if a.get(k) != b.get(k)]
    for name, result in (("Olly", olly), ("ClickHouse", ch)):
        out += [f"the {name} run has no {k}" for k in NEEDED if k not in result]
        out += [f"problem in the {name} run: {p}" for p in result.get("problems", ["it did not finish"])]
    if "collector" not in stock:
        out.append("there is no run of the collector path. It belongs to the stock profile")
    if out:
        return out
    if olly["under_load"]["background_target_rows_per_sec"] != ch["under_load"]["background_target_rows_per_sec"]:
        out.append("the common background rate differs")
    every = {n for r in (olly, ch) for s in STATES for n in queries(r, s)}
    for name, result in (("Olly", olly), ("ClickHouse", ch)):
        out += [f"the {name} run has no {n}, {STATES[s]}" for s in STATES for n in sorted(every - queries(result, s).keys())]
    return out + different_answers(olly, ch)


def different_answers(olly, ch):
    """Both engines ran the same round numbers, so the number of results must be the same."""
    out = []
    for state in STATES:
        theirs = queries(ch, state)
        for name, q in queries(olly, state).items():
            found = {s[0]: s[2] for s in theirs.get(name, {"samples": []})["samples"] if s[3] == "ok"}
            wrong = [s[0] for s in q["samples"] if s[3] == "ok" and found.get(s[0], s[2]) != s[2]]
            if wrong:
                out.append(f"{name}, {STATES[state]}: the number of results differs in {len(wrong)} runs, first in run {wrong[0]}")
    return out


# ---- scoring ----

def verdict(ok):
    return "pass" if ok else "**FAIL**"


def times(x):
    return f"{x:,.2f}x" if x < 10 else f"{x:,.0f}x"


def flaws(q):
    """What keeps a query from passing."""
    return [f"{q[k]} {text}" for k, text in (("timeouts", "timeouts"), ("errors", "errors"), ("wrong_results", "wrong"), ("skipped", "left out")) if q[k]]


def ms(q, key="p95_ms"):
    if q["skipped"]:
        return "incomplete"
    if key not in q:
        return "-"
    return ("at least " if q["timeouts"] and q[key] >= max(s[1] for s in q["samples"] if s[3] == "timeout") else "") + f"{q[key]:,.1f}" + (" (few)" if q["runs"] < FEW_SAMPLES else "")


def judge(a, b, target, most_ms):
    """The ratio of the p95 values, or None when one of them is not known, and the result."""
    bad = [f"Olly: {x}" for x in flaws(a)] + [f"ClickHouse: {x}" for x in flaws(b)]
    if any(q["skipped"] or q["errors"] or "p95_ms" not in q for q in (a, b)):
        return None, f"**FAIL** ({', '.join(bad)})"
    ratio = b["p95_ms"] / max(a["p95_ms"], 0.001)
    if bad:
        return ratio, f"**FAIL** ({', '.join(bad)})"
    return ratio, verdict(ratio >= target and (most_ms is None or a["p95_ms"] < most_ms))


def gate_row(item, state, goal, results, ratios):
    passed = sum(r == "pass" for r in results)
    mean = times(math.exp(sum(map(math.log, ratios)) / len(ratios))) if ratios else "-"
    return [item, state, goal, mean, times(min(ratios)) if ratios else "-", f"{passed} of {len(results)}", verdict(passed == len(results))]


def latency_item(olly, ch, item, suite, counting, target, most_ms):
    goal = (f"{target}x faster" if target > 1 else f"at least {target}x the speed") + (f", and Olly below {most_ms} ms" if most_ms else "")
    gate, info, detail, every = [], [], [], ([], [])
    for state, label in STATES.items():
        ours, theirs = queries(olly, state), queries(ch, state)
        results, ratios = [], []
        for name, a in ours.items():
            if a["suite"] != suite:
                continue
            ratio, result = judge(a, theirs[name], target, most_ms)
            results.append(result)
            ratios += [ratio] if ratio else []
            detail.append([name, label, ms(a), ms(theirs[name]), times(ratio) if ratio else "-", result])
        (gate if state in counting else info).append(gate_row(item, label, goal, results, ratios))
        if state in counting:
            every[0].extend(results)
            every[1].extend(ratios)
    gate.append(gate_row(item, "**all that count**", goal, *every))
    return gate, info, [f"## {item}\n", f"Target: {goal}, at p95. The states that count: {', '.join(STATES[s] for s in counting)}.\n",
                        table(["query", "state", "Olly p95 ms", "ClickHouse p95 ms", "ClickHouse / Olly", "result"], detail)]


def ingest(olly, ch, stock):
    rows = []
    for signal in ("logs", "traces"):
        ours, through, direct = olly["load_" + signal], stock["collector"][signal], ch["load_" + signal]
        rate, cpu = ours["client"]["rows_per_sec"], ours["server_cpu_us_per_row"]
        faster, share = rate / through["rows_per_sec"], cpu / through["cpu_us_per_row"]
        rows.append([signal, "OTLP through the collector, stock schema", f"{rate:,.0f}", f"{through['rows_per_sec']:,.0f}", faster, cpu, through["cpu_us_per_row"],
                     f"{share:.0%}", "2.5x rows/s, or 40% of the CPU per row", verdict(faster >= 2.5 or share <= 0.4)])
        faster = rate / direct["client"]["rows_per_sec"]
        rows.append([signal, f"direct Native insert, {ch['config']['profile']} schema", f"{rate:,.0f}", f"{direct['client']['rows_per_sec']:,.0f}", faster, cpu,
                     direct["server_cpu_us_per_row"], f"{cpu / direct['server_cpu_us_per_row']:.0%}", "1.2x rows/s", verdict(faster >= 1.2)])
    gate = [gate_row("3A ingest", "load", "2.5x the collector path (or 40% of its CPU), 1.2x direct insert", [r[-1] for r in rows], [r[4] for r in rows])]
    settle = [f"{signal}: Olly {olly['load_' + signal]['settle_seconds']:,.0f} s, ClickHouse {ch['load_' + signal]['settle_seconds']:,.0f} s" for signal in ("logs", "traces")]
    return gate, [], ["## 3A ingest\n",
                      table(["signal", "ClickHouse path", "Olly rows/s", "ClickHouse rows/s", "Olly / ClickHouse", "Olly CPU us/row", "ClickHouse CPU us/row", "Olly CPU share", "target", "result"],
                            [r[:4] + [times(r[4])] + r[5:] for r in rows]),
                      "Olly takes OTLP itself in every row, and syncs its log before it acknowledges a batch. ClickHouse "
                      + ("syncs its inserts too in this run. " if ch["config"]["fsync"] else "does not sync an insert to disk, which is its default. ")
                      + "CPU per row includes the flush and the merges after the load, and the collector where there is one. The CPU of the load generator is in neither number, but it shares the cores.\n",
                      f"Time to flush and merge after the load: {'. '.join(settle)}.\n"]


def disk(olly, ch):
    x, y = olly["restart"], ch["restart"]
    rows = [["everything", x["disk_bytes"], y["disk_bytes"], x["disk_bytes_per_row"], y["disk_bytes_per_row"]]]
    for signal in ("logs", "traces"):
        p, q = x["signals"][signal], y["signals"][signal]
        rows.append([signal, p["segment_bytes"], q["segment_bytes"], p["segment_bytes_per_row"], q["segment_bytes_per_row"]])
    plain = sum(t["bytes"] - t["secondary_index_bytes"] for t in y["tables"].values())
    share = rows[0][1] / rows[0][2]
    gate = [["3B disk", "after the load", "at most 50% of ClickHouse", f"{share:.0%}", "-", "-", verdict(share <= 0.5)]]
    return gate, [], ["## 3B disk\n", "Target: at most 50% of ClickHouse.\n",
                      table(["data", "Olly MB", "ClickHouse MB", "Olly bytes/row", "ClickHouse bytes/row", "Olly / ClickHouse"],
                            [[n, mb(a), mb(b), c, d, f"{a / b:.0%}"] for n, a, b, c, d in rows]),
                      f"Olly: its whole data folder. ClickHouse: the active parts of the data tables. Its whole data folder, with the system tables, holds {mb(y['data_folder_bytes'])} MB. "
                      f"Without its secondary indexes ClickHouse uses {mb(plain)} MB.\n"]


def memory(olly, ch):
    gate, info, rows = [], [], []
    for phase in ("load_traces", "load_logs", *STATES):
        p, q = olly[phase]["server"], ch[phase]["server"]
        share = p["high_water_bytes"] / q["high_water_bytes"]
        rows.append([STATES.get(phase, phase)] + [mb(v) for v in (p["high_water_bytes"], q["high_water_bytes"], p["mean_rss_bytes"], q["mean_rss_bytes"])] + [f"{share:.0%}"])
        if phase in STATES:
            (gate if phase in LOADED else info).append(["3G memory", STATES[phase], "at most 50% of the highest RSS", f"{share:.0%}", "-", "-", verdict(share <= 0.5)])
    return gate, info, ["## 3G memory\n", "Target: at most 50% of ClickHouse during ingest with queries. The highest RSS is the one the kernel saw (`VmHWM`), set back at the start of each phase.\n",
                        table(["phase", "Olly highest RSS MB", "ClickHouse highest RSS MB", "Olly mean RSS MB", "ClickHouse mean RSS MB", "Olly / ClickHouse, highest"], rows)]


def score(olly, ch, stock):
    return [ingest(olly, ch, stock), disk(olly, ch)] + [latency_item(olly, ch, *item) for item in ITEMS] + [memory(olly, ch)]


# ---- reports ----

GATE_HEAD = ["item", "state", "target", "measured (geometric mean)", "lowest", "passed", "result"]


def background(olly, ch):
    rows = []
    for state in LOADED:
        for engine, result in (("Olly", olly), ("ClickHouse", ch)):
            x = result[state]
            rows.append([STATES[state], engine, f"{x['background_target_rows_per_sec']:,}", f"{x['background']['rows_per_sec']:,.0f}", f"{x['background']['rows_acked']:,}",
                         f"{x['client']['seconds']:,.0f}", f"{x['rows_held']['logs']['rows']:,}", f"{x['rows_held']['logs']['rows_in_range']:,}"])
    return ["## Background load\n", table(["state", "engine", "rows/s wanted", "rows/s reached", "rows added", "seconds of queries", "logs held at the end", "logs in the queried range"], rows)]


def every_query(olly, ch):
    out = ["## Every query, in ms\n", "O is Olly and C is ClickHouse. The p95 of the 5 cold samples is the worst one.\n"]
    for state, label in STATES.items():
        ours, theirs = queries(olly, state), queries(ch, state)
        rows = []
        for name, a in ours.items():
            b = theirs[name]
            known = "p50_ms" in a and "p50_ms" in b and not a["skipped"] and not b["skipped"]
            rows.append([name, a["runs"], b["runs"], ms(a, "p50_ms"), ms(b, "p50_ms"), ms(a), ms(b), times(b["p50_ms"] / max(a["p50_ms"], 0.001)) if known else "-",
                         ", ".join([f"O: {x}" for x in flaws(a)] + [f"C: {x}" for x in flaws(b)]) or "-"])
        out += [f"### {label}\n", table(["query", "samples O", "samples C", "p50 O", "p50 C", "p95 O", "p95 C", "p50, C / O", "flaws"], rows)]
    return out


def header(olly, runs):
    a = olly["config"]
    out = [f"{a['log_rows']:,} log lines and {a['span_rows']:,} spans over {a['days']} days, seed {a['seed']}, corpus `{a['corpus_profile']}`. The rows are identical in all runs.\n",
           f"- Olly Engine: {a['machine']['description'] or a['machine']['platform']}. Result `{a['name']}`, commit {a['commit'] or 'unknown'}, started {a['started']}."]
    for ch in runs:
        b = ch["config"]
        out.append(f"- ClickHouse {b['clickhouse_version']}, profile `{b['profile']}`: {b['machine']['description'] or b['machine']['platform']}. Result `{b['name']}`, started {b['started']}.")
    return out


RULE = ("The rule is strict: every query must reach the target at p95 in every state that counts, and a query with a timeout or an error does not pass. "
        "The ratios say how many times faster Olly is. The disk and memory rows show Olly's share of ClickHouse.\n")


def comparison(olly, ch, parts, o):
    out = [f"# Olly and ClickHouse, profile {ch['config']['profile']}: {o.name}\n"] + header(olly, [ch]) + [f"- {o.machines}", "- See README.md for the method and the known differences in fairness.\n"]
    for _, _, detail in parts:
        out += detail
    gate, info = [row for g, _, _ in parts for row in g], [row for _, i, _ in parts for row in i]
    head = ["## Gate 3\n", table(GATE_HEAD, gate), RULE, "The other states, for information:\n", table(GATE_HEAD, info)]
    split = len(out) - sum(len(d) for _, _, d in parts)
    notes = [f"- {n}" for n in ch.get("notes", [])]
    return "\n".join(out[:split] + (["Notes of the ClickHouse run:\n"] + notes + [""] if notes else []) + out[split:] + head + background(olly, ch) + every_query(olly, ch))


def summary(olly, runs, scored, o):
    profiles = [ch["config"]["profile"] for ch in runs]
    out = [f"# Olly and ClickHouse: {o.name}\n"] + header(olly, runs) + [f"- {o.machines}\n"]
    for item, suite, *_ in ITEMS:
        rows = []
        for state, label in STATES.items():
            for name, a in queries(olly, state).items():
                if a["suite"] == suite:
                    rows.append([name, label, ms(a, "p50_ms")] + [ms(queries(ch, state)[name], "p50_ms") for ch in runs] + [ms(a)] + [ms(queries(ch, state)[name]) for ch in runs])
        out += [f"## {item}, ms\n", table(["query", "state", "Olly p50"] + [f"{p} p50" for p in profiles] + ["Olly p95"] + [f"{p} p95" for p in profiles], rows)]
    loads = [["logs rows/s", *(f"{r['load_logs']['client']['rows_per_sec']:,.0f}" for r in (olly, *runs))], ["spans rows/s", *(f"{r['load_traces']['client']['rows_per_sec']:,.0f}" for r in (olly, *runs))],
             ["logs CPU us/row", *(r["load_logs"]["server_cpu_us_per_row"] for r in (olly, *runs))], ["spans CPU us/row", *(r["load_traces"]["server_cpu_us_per_row"] for r in (olly, *runs))],
             ["bytes per row", *(r["restart"]["disk_bytes_per_row"] for r in (olly, *runs))], ["log bytes per row", *(r["restart"]["signals"]["logs"]["segment_bytes_per_row"] for r in (olly, *runs))],
             ["span bytes per row", *(r["restart"]["signals"]["traces"]["segment_bytes_per_row"] for r in (olly, *runs))]]
    loads += [[f"highest RSS MB, {STATES.get(p, p)}", *(mb(r[p]["server"]["high_water_bytes"]) for r in (olly, *runs))] for p in ("load_traces", "load_logs", *STATES)]
    out += ["## Load, disk and memory\n", table(["", "Olly"] + [f"ClickHouse {p}" for p in profiles], loads), "ClickHouse loads by direct insert here. The collector path is in the comparison files.\n"]
    rows = []
    for lines in zip(*([row for g, _, _ in parts for row in g] for parts in scored)):
        rows.append(lines[0][:3] + [x for line in lines for x in (f"{line[3]}, lowest {line[4]}" if line[4] != "-" else line[3], line[5], line[6])])
    out += ["## Gate 3\n", table(["item", "state", "target"] + [f"{p}: {x}" for p in profiles for x in ("measured", "passed", "result")], rows), RULE]
    return "\n".join(out)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("olly", help="JSON of bench/run.py")
    p.add_argument("--stock", required=True, help="JSON of benchmark/ch_run.py with the stock profile. It also holds the collector path")
    p.add_argument("--tuned", help="JSON of benchmark/ch_run.py with the tuned profile")
    p.add_argument("--name", required=True)
    p.add_argument("--results-dir", default=os.path.join(HERE, "results"))
    p.add_argument("--machines", default="Each run had a machine of its own, all of the same type. A small difference can come from the machines.", help="the sentence about the machines")
    o = p.parse_args()

    def read(path, engine, profile=None):
        with open(path) as f:
            result = json.load(f)
        c = result.get("config", {})
        if c.get("engine") != engine or c.get("profile") != profile:
            p.error(f"{path} is not a result of {engine}{f', profile {profile}' if profile else ''}, made by this version of the benchmark")
        return result

    olly, stock = read(o.olly, "olly"), read(o.stock, "clickhouse", "stock")
    runs = [stock] + ([read(o.tuned, "clickhouse", "tuned")] if o.tuned else [])
    refused = {ch["config"]["profile"]: reasons_to_refuse(olly, ch, stock) for ch in runs}
    if any(refused.values()):
        for profile, reasons in refused.items():
            for reason in reasons:
                print(f"compare.py: not scored, profile {profile}: {reason}", file=sys.stderr)
        return 1
    scored = [score(olly, ch, stock) for ch in runs]
    os.makedirs(o.results_dir, exist_ok=True)
    texts = {f"{o.name}-{ch['config']['profile']}-comparison.md": comparison(olly, ch, parts, o) for ch, parts in zip(runs, scored)}
    texts[f"{o.name}-summary.md"] = summary(olly, runs, scored, o)
    for name, text in texts.items():
        path = os.path.join(o.results_dir, name)
        with open(path, "w") as f:
            f.write(text)
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
