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

from chlib import HERE, QUERY_SECONDS, measured

STATES = {"cold": "cold", "hot": "hot", "under_load": "under load"}
# The latency that a state is judged by. A cold query has one run per round, so there it is the median of the rounds.
JUDGED = {"cold": "p50_ms", "hot": "p95_ms", "under_load": "p95_ms"}
ITEMS = [
    # item, suite, the times Olly must be faster, the most ms Olly may take
    ("3C recent triage", "triage", 10, None),
    ("3D full-text search", "search", 3, None),
    ("3E trace lookup", "trace", 5, 20),
    ("3F aggregation", "agg", 0.85, None),
]


def table(head, rows):
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return "\n".join(lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]) + "\n"


def verdict(ok):
    return "pass" if ok else "**FAIL**"


def usable(q):
    return q is not None and measured(q) and not q.get("wrong_results")


def all_forms(result, state):
    return result.get(state, {}).get("client", {}).get("queries", [])


def queries(result, state):
    """The queries of a state by name. Of a query with several forms, the one with the best judged latency."""
    found = {}
    for q in all_forms(result, state):
        best = found.get(q["name"])
        if best is None or (usable(q) and (not usable(best) or q[JUDGED[state]] < best[JUDGED[state]])):
            found[q["name"]] = q
    return found


def times(x):
    return f"{x:,.2f}x" if x < 10 else f"{x:,.0f}x"


def ms(q, key):
    if not usable(q) or q.get(key) is None:
        return "-"
    return f"over {QUERY_SECONDS} s" if q[key] >= QUERY_SECONDS * 1e3 else f"{q[key]:,.1f}"


def geometric_mean(ratios):
    return math.exp(sum(map(math.log, ratios)) / len(ratios))


def latency_item(olly, ch, item, suite, target, most_ms):
    """The rows of the Gate 3 table and the detail section of one item."""
    goal = f"{target}x faster" if target > 1 else f"at least {target}x the speed"
    goal += f", and Olly below {most_ms} ms" if most_ms else ""
    gate, detail, everything = [], [], []
    for state, label in STATES.items():
        ours, theirs = queries(olly, state), queries(ch, state)
        # A state that only one engine ran has nothing to compare.
        names = [n for n, q in {**theirs, **ours}.items() if q["suite"] == suite] if ours and theirs else []
        ratios, passed = [], 0
        for name in names:
            a, b = ours.get(name), theirs.get(name)
            if not (usable(a) and usable(b)):
                detail.append([name, label, ms(a, JUDGED[state]), ms(b, JUDGED[state]), "-", "**no valid answer**"])
                continue
            ratio = b[JUDGED[state]] / max(a[JUDGED[state]], 0.001)
            good = ratio >= target and (most_ms is None or a[JUDGED[state]] < most_ms)
            ratios.append(ratio)
            passed += good
            detail.append([name, label, ms(a, JUDGED[state]), ms(b, JUDGED[state]), times(ratio), verdict(good)])
        everything.append((len(names), passed, ratios))
        gate.append(gate_row(item, label, goal, *everything[-1]))
    total = (sum(n for n, _, _ in everything), sum(p for _, p, _ in everything), [r for _, _, rs in everything for r in rs])
    gate.append(gate_row(item, "all states", goal, *total))
    if total[0] == total[1] and not all(n for n, _, _ in everything):
        gate[-1][-1] = "incomplete"
    return gate, [f"## {item}\n", f"Target: {goal}. Cold is the median of the rounds. Hot and under load are the p95.\n",
                  table(["query", "state", "Olly ms", "ClickHouse ms", "ClickHouse / Olly", "result"], detail)]


def gate_row(item, state, goal, count, passed, ratios):
    if not ratios:
        return [item, state, goal, "no data", "-", "-", "-"]
    return [item, state, goal, times(geometric_mean(ratios)), times(min(ratios)), f"{passed} of {count}", verdict(passed == count)]


def corpus_differences(a, b):
    return [f"{k}: Olly {a.get(k)}, ClickHouse {b.get(k)}" for k in ("seed", "log_rows", "span_rows", "span_seconds") if a.get(k) != b.get(k)]


def background(olly, ch):
    """What arrived during the phase under load, and the rows that each engine held after each phase."""
    out = []
    if "under_load" in olly and "under_load" in ch:
        a, b = olly["under_load"], ch["under_load"]
        out += ["## Background load\n",
                table(["engine", "rows/s wanted", "rows/s reached", "rows added", "seconds"],
                      [[n, f"{x['background_target_rows_per_sec']:,}", f"{x['background']['rows_per_sec']:,.0f}", f"{x['background']['rows_acked']:,}",
                        f"{x['background']['seconds']:,.0f}"] for n, x in (("Olly", a), ("ClickHouse", b))])]
        if a["background_target_rows_per_sec"] != b["background_target_rows_per_sec"]:
            out.append("**The two background rates differ.**\n")
    rows = []
    for state, label in STATES.items():
        for engine, result in (("Olly", olly), ("ClickHouse", ch)):
            held = result.get(state, {}).get("rows_held")
            if held:
                rows.append([label, engine] + [f"{held[s][k]:,}" for s in ("logs", "traces") for k in ("rows", "rows_in_range")])
    if rows:
        out += ["## Rows held at the end of each phase\n", table(["phase", "engine", "logs", "logs in the queried range", "spans", "spans in the queried range"], rows)]
    return out


def answers(olly, ch):
    """Compares the mean number of results. The two engines ran the same queries with the same parameters."""
    same_start = olly["config"].get("start_ts") == ch["config"].get("start_ts")
    different, count = [], 0
    for state, label in STATES.items():
        ours = queries(olly, state)
        for name, q in queries(ch, state).items():
            a = ours.get(name)
            # After an error the means are over other runs.
            if a and not a["errors"] and not q["errors"] and a["runs"] == q["runs"]:
                count += 1
                if abs(a["mean_results"] - q["mean_results"]) > 0.0011:
                    different.append(f"- {name}, {label}: Olly {a['mean_results']:,}, ClickHouse {q['mean_results']:,}")
    out = ["## Number of results\n", f"The mean number of results per query is equal for {count - len(different)} of {count} pairs of query and state.\n"]
    if different:
        out += different + ["" if same_start else "\nThe start times differ, so the number of minute groups can differ.\n"]
    return out


def left_out(olly, ch):
    out = []
    for engine, result in (("Olly", olly), ("ClickHouse", ch)):
        for state, label in STATES.items():
            for q in all_forms(result, state):
                bad = {k: q.get(k, 0) for k in ("timeouts", "errors", "wrong_results", "skipped")}
                if any(bad.values()):
                    out.append([engine, q["name"], q.get("form") or "-", label, q["runs"], bad["timeouts"], bad["errors"] - bad["timeouts"], bad["wrong_results"], bad["skipped"]])
    if not out:
        return ["## Timeouts and errors\n", "None.\n"]
    return ["## Timeouts and errors\n", f"A query is stopped after {QUERY_SECONDS} s. It counts with that time in the latencies.\n",
            table(["engine", "query", "form", "state", "runs", "timeouts", "other errors", "wrong results", "runs left out"], out)]


def forms_section(ch):
    rows = []
    for state, label in STATES.items():
        best = queries(ch, state)
        for q in all_forms(ch, state):
            if q.get("form"):
                rows.append([q["name"], label, q["form"], ms(q, "p50_ms"), ms(q, "p95_ms"), "yes" if best[q["name"]] is q else ""])
    if not rows:
        return []
    rows.sort(key=lambda r: r[0])
    return ["## Forms of the ClickHouse queries\n", "Two queries have two reasonable forms in SQL. ClickHouse ran both. This comparison uses the faster one of each state.\n",
            table(["query", "state", "form", "p50 ms", "p95 ms", "used"], rows)]


def every_query(olly, ch):
    rows = []
    ours, theirs = ({s: queries(r, s) for s in STATES} for r in (olly, ch))
    for name in dict.fromkeys(n for side in (ours, theirs) for s in STATES for n in side[s]):
        row = [name]
        for state, keys in (("cold", ("p50_ms",)), ("hot", ("p50_ms", "p95_ms")), ("under_load", ("p50_ms", "p95_ms"))):
            p, q = ours[state].get(name), theirs[state].get(name)
            for key in keys:
                row += [ms(p, key), ms(q, key)]
        for state in STATES:
            p, q = ours[state].get(name), theirs[state].get(name)
            row.append(times(q["p50_ms"] / max(p["p50_ms"], 0.001)) if usable(p) and usable(q) else "-")
        rows.append(row)
    first = []
    for name in ours["cold"]:
        p, q = ours["cold"][name], theirs["cold"].get(name)
        if q and "rounds_ms" in p and "rounds_ms" in q:
            first.append([name] + [" / ".join("-" if v is None else f"{v:,.1f}" for v in x["rounds_ms"]) for x in (p, q)])
    out = ["## Every query, in ms\n", "O is Olly and C is ClickHouse. Cold is the median of the rounds.\n",
           table(["query", "cold O", "cold C", "hot p50 O", "hot p50 C", "hot p95 O", "hot p95 C", "load p50 O", "load p50 C", "load p95 O", "load p95 C",
                  "cold C / O", "hot p50 C / O", "load p50 C / O"], rows)]
    if first:
        out += ["## Every cold round, in ms\n", "The first value is the first round. The first query after a start also pays the one-off costs of the start.\n",
                table(["query", "Olly", "ClickHouse"], first)]
    return out


def ingest(olly, ch):
    rows = []
    for signal in ("logs", "traces"):
        ours = olly.get("load_" + signal)
        if not ours:
            continue
        rate, cpu = ours["client"]["rows_per_sec"], ours["server_cpu_us_per_row"]
        through = ch.get("collector", {}).get(signal)
        if through:
            faster, share = rate / through["rows_per_sec"], cpu / through["cpu_us_per_row"]
            rows.append([signal, "OTLP through the collector", f"{rate:,.0f}", f"{through['rows_per_sec']:,.0f}", faster, cpu, through["cpu_us_per_row"],
                         f"{share:.0%}", "2.5x rows/s, or 40% of the CPU per row", faster >= 2.5 or share <= 0.4])
        direct = ch.get("load_" + signal)
        if direct:
            faster = rate / direct["client"]["rows_per_sec"]
            rows.append([signal, "direct Native insert", f"{rate:,.0f}", f"{direct['client']['rows_per_sec']:,.0f}", faster, cpu, direct["server_cpu_us_per_row"],
                         f"{cpu / direct['server_cpu_us_per_row']:.0%}", "1.2x rows/s", faster >= 1.2])
    if not rows:
        return [], []
    gate = [gate_row("3A ingest", "load", "2.5x the collector path (or 40% of its CPU), 1.2x direct insert", len(rows), sum(r[-1] for r in rows), [r[4] for r in rows])]
    return gate, ["## 3A ingest\n",
                  table(["signal", "ClickHouse path", "Olly rows/s", "ClickHouse rows/s", "Olly / ClickHouse", "Olly CPU us/row", "ClickHouse CPU us/row", "Olly CPU share", "target", "result"],
                        [r[:4] + [times(r[4])] + r[5:9] + [verdict(r[9])] for r in rows]),
                  "Olly takes OTLP itself in every row. CPU per row includes the work after the load, and the collector where there is one. "
                  "The CPU of the load generator is in neither number, but it shares the cores.\n"]


def disk(olly, ch):
    if "restart" not in olly or "restart" not in ch:
        return [], []
    x, y = olly["restart"], ch["restart"]
    rows = [["everything", x["disk_bytes"], y["disk_bytes"], x["disk_bytes_per_row"], y["disk_bytes_per_row"]]]
    for signal in ("logs", "traces"):
        p, q = x["signals"][signal], y["signals"][signal]
        rows.append([signal, p["segment_bytes"], q["segment_bytes"], p["segment_bytes_per_row"], q["segment_bytes_per_row"]])
    plain = sum(t["bytes"] - t["secondary_index_bytes"] for t in y["tables"].values())
    share = rows[0][1] / rows[0][2]
    gate = [["3B disk", "after the load", "at most 50% of ClickHouse", f"{share:.0%}", "-", "-", verdict(share <= 0.5)]]
    return gate, ["## 3B disk\n", "Target: at most 50% of ClickHouse.\n",
                  table(["data", "Olly MB", "ClickHouse MB", "Olly bytes/row", "ClickHouse bytes/row", "Olly / ClickHouse", "result"],
                        [[n, f"{a / 1e6:,.0f}", f"{b / 1e6:,.0f}", c, d, f"{a / b:.0%}", verdict(a / b <= 0.5)] for n, a, b, c, d in rows]),
                  f"Olly: the whole data folder. ClickHouse: active parts of the data tables, without its system tables. Without its secondary indexes ClickHouse uses {plain / 1e6:,.0f} MB.\n"]


def memory(olly, ch):
    gate, rows = [], []
    for phase in ("load_traces", "load_logs", *STATES):
        if phase in olly and phase in ch:
            p, q = olly[phase]["server"], ch[phase]["server"]
            share = p["peak_rss_bytes"] / q["peak_rss_bytes"]
            rows.append([STATES.get(phase, phase), f"{p['peak_rss_bytes'] / 1e6:,.0f}", f"{q['peak_rss_bytes'] / 1e6:,.0f}", f"{p['mean_rss_bytes'] / 1e6:,.0f}",
                         f"{q['mean_rss_bytes'] / 1e6:,.0f}", f"{share:.0%}", verdict(share <= 0.5)])
            if phase in STATES:
                gate.append(["3G memory", STATES[phase], "at most 50% of the peak RSS", f"{share:.0%}", "-", "-", verdict(share <= 0.5)])
    return gate, ["## 3G memory\n", "Target: peak RSS at most 50% of ClickHouse. The spec asks for it during ingest with queries, which is the state under load.\n",
                  table(["phase", "Olly peak RSS MB", "ClickHouse peak RSS MB", "Olly mean RSS MB", "ClickHouse mean RSS MB", "Olly / ClickHouse, peak", "result"], rows)]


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
            "- See README.md for the known differences in fairness.\n"]
    for name, result in (("Olly", olly), ("ClickHouse", ch)):
        out += [f"- Problem in the {name} run: {p}" for p in result.get("problems", [])]
    parts = [ingest(olly, ch), disk(olly, ch)] + [latency_item(olly, ch, *item) for item in ITEMS] + [memory(olly, ch)]
    out += ["", "## Gate 3\n",
            table(["item", "state", "target", "measured (geometric mean)", "lowest", "passed", "result"], [row for gate, _ in parts for row in gate]),
            "The rule is strict: every query must reach the target. The ratios say how many times faster Olly is. The disk and memory rows show Olly's share of ClickHouse.\n"]
    out += background(olly, ch) + left_out(olly, ch) + every_query(olly, ch) + forms_section(ch) + answers(olly, ch)
    for _, detail in parts:
        out += detail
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
