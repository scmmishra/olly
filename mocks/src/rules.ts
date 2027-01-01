import { BINS, DEPLOY_BIN, patterns, services, total } from "./data";

// What a rule can watch. Each has one value for each 2 minutes.
export type Watch = "errors" | "p95" | "failed";

export const WATCHES: { id: Watch; name: string; unit: string; limit: number; title: (limit: number, minutes: number) => string }[] = [
  { id: "errors", name: "Error lines, against the usual rate", unit: "x", limit: 3, title: (limit, minutes) => `Error lines above ${limit}x the usual rate for ${minutes} min` },
  { id: "p95", name: "p95 of spans, in ms", unit: " ms", limit: 1500, title: (limit, minutes) => `p95 above ${limit.toLocaleString()} ms for ${minutes} min` },
  { id: "failed", name: "Failed spans, in percent", unit: "%", limit: 2, title: (limit, minutes) => `Failed spans above ${limit}% for ${minutes} min` },
];

export const watchOf = (id: Watch) => WATCHES.find((watch) => watch.id === id)!;

export function watched(watch: Watch, service: string): number[] {
  const measured = services.find((one) => one.name === service)!;
  if (watch === "p95") return measured.p95;
  if (watch === "failed") return measured.errors;
  const lines = Array.from({ length: BINS }, (_, i) => patterns.reduce((sum, p) => sum + (p.service === service && p.level === "error" ? p.series[i] : 0), 0));
  const usual = total(lines.slice(0, DEPLOY_BIN)) / DEPLOY_BIN;
  return lines.map((count) => (usual === 0 ? 0 : count / usual));
}

export interface Rule {
  id: string;
  title: string;
  service: string;
  notify: string;
  muted: boolean;
  // A rule on a series has these. Its state comes from the series.
  watch?: Watch;
  limit?: number;
  minutes?: number;
  // A rule of another kind has a fixed state in this mock.
  fixed?: { firing: boolean; now: string; since: string };
}

export interface RuleState {
  firing: boolean;
  firedAt: number; // the bin where it started to fire, or -1
  now: string;
  since: string;
}

// A rule fires when every 2 minutes of its last `minutes` are above the limit.
export function stateOf(rule: Rule): RuleState {
  if (!rule.watch) return { ...rule.fixed!, firedAt: -1 };
  const values = watched(rule.watch, rule.service);
  const unit = watchOf(rule.watch).unit;
  const needed = Math.max(1, Math.ceil(rule.minutes! / 2));
  let run = 0; // how many of the newest bins are above the limit
  while (run < BINS && values[BINS - 1 - run] > rule.limit!) run++;
  const firing = run >= needed;
  const newest = values[BINS - 1];
  const now = `${unit === " ms" ? Math.round(newest).toLocaleString() : newest.toFixed(1)}${unit}`;
  if (firing) return { firing, firedAt: BINS - run + needed - 1, now, since: `Firing for ${(run - needed + 1) * 2} min` };
  const lastAbove = values.findLastIndex((value) => value > rule.limit!);
  return { firing, firedAt: -1, now, since: lastAbove < 0 ? "OK for over 2 hours" : `OK for ${(BINS - 1 - lastAbove) * 2} min` };
}

export const firstRules: Rule[] = [
  { id: "sidekiq-errors", title: watchOf("errors").title(3, 5), service: "sidekiq", notify: "#eng-alerts", muted: false, watch: "errors", limit: 3, minutes: 5 },
  { id: "new-error", title: "A new error pattern appears", service: "any service", notify: "#eng-alerts", muted: false, fixed: { firing: true, now: "1 new pattern", since: "Firing for 36 min" } },
  { id: "web-p95", title: watchOf("p95").title(1500, 10), service: "web", notify: "On-call", muted: false, watch: "p95", limit: 1500, minutes: 10 },
  { id: "hub-silent", title: "No lines for 5 min", service: "hub-proxy", notify: "On-call", muted: false, fixed: { firing: false, now: "940 lines/min", since: "OK for 23 days" } },
];
