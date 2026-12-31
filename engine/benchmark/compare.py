#!/usr/bin/env python3
"""Compares a result of bench/run.py (Olly) with one of benchmark/ch_run.py (ClickHouse), against Gate 3 of SPEC.md.

    benchmark/compare.py olly.json clickhouse.json --name 100m

It writes results/<name>-comparison.md. It exits with 1 when the two runs did not use the same corpus.
"""

import argparse
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STEPS = {"cold": "cold", "hot": "hot", "under_load": "under load"}


def table(head, rows):
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return "\n".join(lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]) + "\n"


def verdict(ok):
    return "pass" if ok else "**FAIL**"


def queries(result, step):
    return {q["name"]: q for q in result.get(step, {}).get("client", {}).get("queries", [])}


def usable(q):
    return q is not None and q["runs"] > q["errors"] and not q.get("wrong_results")


def pairs(olly, ch, step, suite):
    """(name, Olly's query, ClickHouse's query) of a suite, for the queries that both engines answered."""
    ours, theirs = queries(olly, step), queries(ch, step)
    return [(n, q, theirs[n]) for n, q in ours.items() if q["suite"] == suite and usable(q) and usable(theirs.get(n))]


def times(x):
    return f"{x:,.2f}x" if x < 10 else f"{x:,.0f}x"


def latency_gate(olly, ch, suite, steps, target, keep=lambda q: True):
    """One row per query and step: how many times faster Olly is at p95. Returns the rows and the ratios."""
    rows, ratios = [], []
    for step in steps:
        for name, a, b in pairs(olly, ch, step, suite):
            ratio = b["p95_ms"] / max(a["p95_ms"], 0.001)
            ratios.append(ratio)
            rows.append([name, STEPS[step], f"{a['p95_ms']:,.1f}", f"{b['p95_ms']:,.1f}", times(ratio), verdict(ratio >= target and keep(a))])
    return rows, ratios


def section(title, target, rows, ratios, want):
    out = [f"## {title}\n", f"Target: {target}\n"]
    if not ratios:
        return out + ["No data.\n"], None
    mean = math.exp(sum(map(math.log, ratios)) / len(ratios))
    good = sum(r[-1] == "pass" for r in rows)
    out += [table(["query", "state", "Olly p95 ms", "ClickHouse p95 ms", "ClickHouse / Olly", "result"], rows),
            f"{good} of {len(rows)} rows pass. Geometric mean of the ratios: {times(mean)}, lowest {times(min(ratios))}. The item passes when every row passes.\n"]
    return out, [f"{want}, every query and state", f"geometric mean {times(mean)}, lowest {times(min(ratios))}", verdict(good == len(rows))]


def corpus_differences(a, b):
    return [f"{k}: Olly {a.get(k)}, ClickHouse {b.get(k)}" for k in ("seed", "log_rows", "span_rows", "span_seconds") if a.get(k) != b.get(k)]


def added_rows(olly, ch):
    """The queries under load read the rows that the background load has added, so a slow engine reads more of them."""
    if not ("under_load" in olly and "under_load" in ch):
        return ""
    ours, theirs = (r["under_load"]["background"]["rows_acked"] for r in (olly, ch))
    return (f" The phase lasts as long as the queries take. It added {ours:,} logs to Olly and {theirs:,} to ClickHouse, so the slower engine read more rows."
            " For a comparison on equal data, use the hot times.")


def compare(olly, ch, o):
    a, b = olly["config"], ch["config"]
    different = corpus_differences(a, b)
    olly_vm = o.olly_machine or a.get("machine", {}).get("platform", "unknown")
    ch_vm = o.clickhouse_machine or b["machine"]["description"] or b["machine"]["platform"]
    out = [f"# Olly and ClickHouse: {o.name}\n"]
    if different:
        out.append("**The two runs did not use the same corpus, so the numbers cannot be compared.** " + ". ".join(different) + ".\n")
    out += [f"{a['log_rows']:,} log lines and {a['span_rows']:,} spans over {a['days']} days, seed {a['seed']}.\n",
            f"- Olly Engine ran on this VM: {olly_vm}. Result `{a['name']}`, started {a['started']}.",
            f"- ClickHouse {b['clickhouse_version']} ran on this VM: {ch_vm}. Result `{b['name']}`, started {b['started']}.",
            f"- {o.machines}",
            "- " + ("Both runs used the same start time, so the rows are identical." if a.get("start_ts") == b.get("start_ts") else
                    "The start times differ, so the same rows lie at other wall clock times. The number of minute groups can differ a little."),
            "- Under load, each engine takes half of its own measured peak insert rate, so the background rates differ." + added_rows(olly, ch),
            "- See README.md for the known differences in fairness.\n"]
    for name, result in (("Olly", olly), ("ClickHouse", ch)):
        out += [f"- Problem in the {name} run: {p}" for p in result.get("problems", [])]
    gates, body = [], []

    # 3A
    rows, results = [], []
    for signal in ("logs", "traces"):
        ours = olly.get("load_" + signal)
        if not ours:
            continue
        rate, cpu = ours["client"]["rows_per_sec"], ours["server_cpu_us_per_row"]
        through = ch.get("collector", {}).get(signal)
        if through:
            faster, share = rate / through["rows_per_sec"], cpu / through["cpu_us_per_row"]
            results.append(faster >= 2.5 or share <= 0.4)
            rows.append([signal, "OTLP through the collector", f"{rate:,.0f}", f"{through['rows_per_sec']:,.0f}", times(faster), cpu, through["cpu_us_per_row"],
                         f"{share:.0%}", "2.5x rows/s, or 40% of the CPU per row", verdict(results[-1])])
        direct = ch.get("load_" + signal)
        if direct:
            faster = rate / direct["client"]["rows_per_sec"]
            results.append(faster >= 1.2)
            rows.append([signal, "direct Native insert", f"{rate:,.0f}", f"{direct['client']['rows_per_sec']:,.0f}", times(faster), cpu, direct["server_cpu_us_per_row"],
                         f"{cpu / direct['server_cpu_us_per_row']:.0%}", "1.2x rows/s", verdict(results[-1])])
    if rows:
        body += ["## 3A. Ingest\n", table(["signal", "ClickHouse path", "Olly rows/s", "ClickHouse rows/s", "Olly / ClickHouse", "Olly CPU us/row", "ClickHouse CPU us/row",
                                             "Olly CPU share", "target", "result"], rows),
                 "Olly takes OTLP itself in every row. CPU per row includes the work after the load, and the collector where there is one. "
                 "The CPU of the load generator is in neither number, but it shares the 4 cores.\n"]
        gates.append(["3A ingest", "2.5x the collector path (or 40% of its CPU) and 1.2x direct insert", ", ".join(r[4] for r in rows), verdict(all(results))])

    # 3B
    if "restart" in olly and "restart" in ch:
        x, y = olly["restart"], ch["restart"]
        rows = [["everything", f"{x['disk_bytes'] / 1e6:,.0f}", f"{y['disk_bytes'] / 1e6:,.0f}", x["disk_bytes_per_row"], y["disk_bytes_per_row"], x["disk_bytes"] / y["disk_bytes"]]]
        for signal in ("logs", "traces"):
            p, q = x["signals"][signal], y["signals"][signal]
            rows.append([signal, f"{p['segment_bytes'] / 1e6:,.0f}", f"{q['segment_bytes'] / 1e6:,.0f}", p["segment_bytes_per_row"], q["segment_bytes_per_row"], p["segment_bytes"] / q["segment_bytes"]])
        plain = sum(t["bytes"] - t["secondary_index_bytes"] for t in y["tables"].values())
        body += ["## 3B. Disk\n", "Target: at most 50% of ClickHouse.\n",
                 table(["data", "Olly MB", "ClickHouse MB", "Olly bytes/row", "ClickHouse bytes/row", "Olly / ClickHouse", "result"], [r[:-1] + [f"{r[-1]:.0%}", verdict(r[-1] <= 0.5)] for r in rows]),
                 f"Olly: the whole data folder. ClickHouse: active parts of the data tables, without its system tables. Without its secondary indexes ClickHouse uses {plain / 1e6:,.0f} MB.\n"]
        gates.append(["3B disk", "at most 50%", f"{rows[0][-1]:.0%}", verdict(rows[0][-1] <= 0.5)])

    # 3C to 3F
    for title, target, want, suite, steps, ratio, keep in (
            ("3C. Recent triage", "p95 at least 10x faster.", "10x faster p95", "triage", ("hot", "under_load"), 10, lambda q: True),
            ("3D. Full-text search", "p95 at least 3x faster, on uncached data and under load. Cold is one run per query. The hot times are in the last table.", "3x faster p95",
             "search", ("cold", "under_load"), 3, lambda q: True),
            ("3E. Trace lookup", "p95 at least 5x faster, and Olly below 20 ms.", "5x faster p95 and below 20 ms", "trace", ("hot", "under_load"), 5, lambda q: q["p95_ms"] < 20),
            ("3F. Aggregation", "at least 0.85x the speed of ClickHouse at p95. Faster than the 1.2x of the spec also passes.", "0.85x p95 or better", "agg", ("hot", "under_load"), 0.85, lambda q: True)):
        rows, ratios = latency_gate(olly, ch, suite, steps, ratio, keep)
        text, gate = section(title, target, rows, ratios, want)
        body += text
        gates.append([title.replace(". ", " ").lower().replace(title[:2].lower(), title[:2], 1)] + gate if gate else [title, want, "no data", "-"])

    # 3G
    rows = []
    for phase in ("load_traces", "load_logs", "cold", "hot", "under_load"):
        if phase in olly and phase in ch:
            p, q = olly[phase]["server"], ch[phase]["server"]
            rows.append([phase, f"{p['peak_rss_bytes'] / 1e6:,.0f}", f"{q['peak_rss_bytes'] / 1e6:,.0f}", f"{p['mean_rss_bytes'] / 1e6:,.0f}", f"{q['mean_rss_bytes'] / 1e6:,.0f}",
                         f"{p['peak_rss_bytes'] / q['peak_rss_bytes']:.0%}"])
    if rows:
        body += ["## 3G. Memory\n", "Target: peak RSS during ingest with queries (`under_load`) at most 50% of ClickHouse.\n",
                 table(["phase", "Olly peak RSS MB", "ClickHouse peak RSS MB", "Olly mean RSS MB", "ClickHouse mean RSS MB", "Olly / ClickHouse, peak"], rows)]
    if "under_load" in olly and "under_load" in ch:
        share = olly["under_load"]["server"]["peak_rss_bytes"] / ch["under_load"]["server"]["peak_rss_bytes"]
        body.append(f"Background load: Olly {olly['under_load']['background']['rows_per_sec']:,.0f} rows/s, ClickHouse {ch['under_load']['background']['rows_per_sec']:,.0f} rows/s.\n")
        gates.append(["3G memory", "at most 50% of peak RSS under load", f"{share:.0%}", verdict(share <= 0.5)])

    # every query
    rows, skipped = [], []
    ours, theirs = ({s: queries(r, s) for s in STEPS} for r in (olly, ch))
    for name in dict.fromkeys(n for side in (ours, theirs) for s in STEPS for n in side[s]):
        row = [name]
        for step, keys in (("cold", ("p50_ms",)), ("hot", ("p50_ms", "p95_ms")), ("under_load", ("p50_ms", "p95_ms"))):
            p, q = ours[step].get(name), theirs[step].get(name)
            for key in keys:
                row += [f"{p[key]:,.1f}" if usable(p) else "-", f"{q[key]:,.1f}" if usable(q) else "-"]
            if not (usable(p) and usable(q)):
                skipped.append(f"{name}, {STEPS[step]}: " + ("Olly" if not usable(p) else "ClickHouse") + " has no valid answer")
        p, q = ours["hot"].get(name), theirs["hot"].get(name)
        if p and q:
            row += [f"{q['p50_ms'] / max(p['p50_ms'], 0.001):,.1f}x", f"{p['mean_results']:,.1f}", f"{q['mean_results']:,.1f}"]
        else:
            row += ["-"] * 3
        rows.append(row)
    body += ["## Every query, in ms\n", "O is Olly and C is ClickHouse. The mean number of results of the hot runs is a check that both engines answered the same question.\n",
             table(["query", "cold O", "cold C", "hot p50 O", "hot p50 C", "hot p95 O", "hot p95 C", "load p50 O", "load p50 C", "load p95 O", "load p95 C",
                    "hot p50, C / O", "results O", "results C"], rows)]
    if skipped:
        body += ["Queries left out:\n"] + [f"- {s}" for s in skipped] + [""]
    out += ["## Gate 3\n", table(["item", "target", "measured", "result"], gates)] + body
    return "\n".join(out), bool(different)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("olly", help="JSON of bench/run.py")
    p.add_argument("clickhouse", help="JSON of benchmark/ch_run.py")
    p.add_argument("--name", required=True)
    p.add_argument("--results-dir", default=os.path.join(HERE, "results"))
    p.add_argument("--olly-machine", default="", help="description of the machine that ran Olly")
    p.add_argument("--clickhouse-machine", default="", help="description of the machine that ran ClickHouse")
    p.add_argument("--machines", default="These are two separate machines of the same type, so some of a small difference can come from the machines.",
                   help="the sentence about the two machines. Change it when they are not of the same type")
    o = p.parse_args()
    results = []
    for path in (o.olly, o.clickhouse):
        with open(path) as f:
            results.append(json.load(f))
    if results[0]["config"].get("engine") == "clickhouse" or results[1]["config"].get("engine") != "clickhouse":
        p.error("give the Olly result first and the ClickHouse result second")
    text, bad = compare(*results, o)
    path = os.path.join(o.results_dir, o.name + "-comparison.md")
    os.makedirs(o.results_dir, exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    print(path)
    if bad:
        print("compare.py: the two runs did not use the same corpus", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
