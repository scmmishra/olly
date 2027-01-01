import { BINS, dashboard, patterns, services, type Level } from "./data";
import type { Stack } from "./charts";

// One panel of a dashboard. `span` is how many of the 12 columns it takes.
interface Base {
  id: string;
  name: string;
  source: string; // the query behind it
  span: number;
}
export type Tile =
  | (Base & { kind: "stat"; values: number[]; digits: number; unit: string; sum?: boolean })
  | (Base & { kind: "lines"; series: { name: string; values: number[] }[]; unit: string })
  | (Base & { kind: "bars"; stacks: Stack[]; unit: string })
  | (Base & { kind: "rank"; rows: { name: string; amount: string; part: number }[] });

export interface Dashboard {
  id: string;
  name: string;
  tiles: Tile[];
}

// Lines in each bin, from the patterns that pass.
const lines = (pass: (level: Level, service: string, id: string) => boolean) =>
  Array.from({ length: BINS }, (_, i) => patterns.reduce((sum, p) => sum + (pass(p.level, p.service, p.id) ? p.series[i] : 0), 0));

const ranked = <T,>(rows: T[], name: (row: T) => string, size: (row: T) => number, amount: (row: T) => string) => {
  const most = Math.max(...rows.map(size));
  return rows.map((row) => ({ name: name(row), amount: amount(row), part: size(row) / most }));
};

const SERVICE_TONE: Record<string, string> = { sidekiq: "bg-fg", web: "bg-fg/55", "hub-proxy": "bg-fg/15" };
const [web, sidekiq] = services;
const queues = ranked(dashboard.queues, (q) => q.name, (q) => q.perMin, (q) => `${q.perMin.toLocaleString()} a minute`);

export const firstDashboards: Dashboard[] = [
  {
    id: "overview",
    name: "Chatwoot overview",
    tiles: [
      { id: "o1", kind: "stat", span: 3, name: "Requests, web", source: "spans, service:web", values: web.rate, digits: 0, unit: "a minute" },
      { id: "o2", kind: "stat", span: 3, name: "Failed requests, web", source: "spans, service:web, status:error", values: web.errors, digits: 1, unit: "%" },
      { id: "o3", kind: "stat", span: 3, name: "p95, web", source: "spans, service:web", values: web.p95, digits: 0, unit: "ms" },
      { id: "o4", kind: "stat", span: 3, name: "Failed jobs, sidekiq", source: "spans, service:sidekiq, status:error", values: sidekiq.errors, digits: 1, unit: "%" },
      { id: "o5", kind: "lines", span: 8, name: "p95 by service", source: "spans, p95(duration) by service", series: services.map((s) => ({ name: s.name, values: s.p95 })), unit: "ms" },
      { id: "o6", kind: "rank", span: 4, name: "Slowest endpoints", source: "spans, service:web, p95(duration) by name", rows: ranked(dashboard.endpoints, (e) => e.name, (e) => e.ms, (e) => `${e.ms.toLocaleString()} ms`) },
      {
        id: "o7",
        kind: "bars",
        span: 6,
        name: "Error and warn lines by service",
        source: "logs, level:error,warn by service",
        stacks: Object.keys(SERVICE_TONE).map((service) => ({ name: service, tone: SERVICE_TONE[service], values: lines((level, of) => of === service && level !== "info") })),
        unit: "Lines in each 2 min",
      },
      { id: "o8", kind: "rank", span: 3, name: "Accounts with the most error lines", source: "logs, level:error by account.id", rows: ranked(dashboard.accounts, (a) => a.name, (a) => a.lines, (a) => `${a.lines} lines`) },
      { id: "o9", kind: "rank", span: 3, name: "Jobs by queue", source: "spans, service:sidekiq by queue", rows: queues },
    ],
  },
  {
    id: "sidekiq",
    name: "Sidekiq",
    tiles: [
      { id: "s1", kind: "stat", span: 4, name: "Jobs", source: "spans, service:sidekiq", values: sidekiq.rate, digits: 0, unit: "a minute" },
      { id: "s2", kind: "stat", span: 4, name: "Failed jobs", source: "spans, service:sidekiq, status:error", values: sidekiq.errors, digits: 1, unit: "%" },
      { id: "s3", kind: "stat", span: 4, name: "p95", source: "spans, service:sidekiq", values: sidekiq.p95, digits: 0, unit: "ms" },
      {
        id: "s4",
        kind: "bars",
        span: 8,
        name: "Error and warn lines",
        source: "logs, service:sidekiq, level:error,warn by level",
        stacks: [
          { name: "error", tone: "bg-dead", values: lines((level, service) => service === "sidekiq" && level === "error") },
          { name: "warn", tone: "bg-fg/55", values: lines((level, service) => service === "sidekiq" && level === "warn") },
        ],
        unit: "Lines in each 2 min",
      },
      { id: "s5", kind: "rank", span: 4, name: "Jobs by queue", source: "spans, service:sidekiq by queue", rows: queues },
    ],
  },
  {
    id: "whatsapp",
    name: "WhatsApp channel",
    tiles: [
      { id: "w1", kind: "stat", span: 4, name: "Send failures", source: "logs, pattern:Channel::Whatsapp send failed", values: lines((_, __, id) => id === "wa-failed"), digits: 0, unit: "lines", sum: true },
      { id: "w2", kind: "stat", span: 4, name: "Template fallback disabled", source: "logs, pattern:SendReplyJob saw template fallback", values: lines((_, __, id) => id === "fallback"), digits: 0, unit: "lines", sum: true },
      { id: "w3", kind: "stat", span: 4, name: "Webhooks received", source: "logs, pattern:Webhook received", values: lines((_, __, id) => id === "webhook"), digits: 0, unit: "lines", sum: true },
      {
        id: "w4",
        kind: "bars",
        span: 8,
        name: "Send failures over time",
        source: "logs, pattern:Channel::Whatsapp send failed",
        stacks: [{ name: "send failed", tone: "bg-dead", values: lines((_, __, id) => id === "wa-failed") }],
        unit: "Lines in each 2 min",
      },
      {
        id: "w5",
        kind: "rank",
        span: 4,
        name: "Send failures by code",
        source: "logs, pattern:Channel::Whatsapp send failed by code",
        rows: [
          { name: "131047", amount: "96%", part: 1 },
          { name: "131026", amount: "4%", part: 0.04 },
        ],
      },
    ],
  },
];

// What the "Add a panel" form holds.
export interface PanelForm {
  name: string;
  source: "Logs" | "Spans";
  measure: string;
  service: string;
  show: "Number" | "Line" | "Bars";
}

export const MEASURES = {
  Logs: ["All lines", "Error and warn lines", "Error lines"],
  Spans: ["p95, in ms", "Handled a minute", "Failed, in percent"],
};
export const ALL_SERVICES = "All services";

let made = 0;

export function buildTile(form: PanelForm): Tile {
  const base = { id: `made-${made++}`, name: form.name.trim() || `${form.measure}, ${form.service}`, span: form.show === "Number" ? 3 : 6 };
  const in_ = form.service === ALL_SERVICES ? "" : `, service:${form.service}`;

  if (form.source === "Logs") {
    const level = form.measure === "Error lines" ? ", level:error" : form.measure === "Error and warn lines" ? ", level:error,warn" : "";
    const values = lines(
      (of, service) => (form.service === ALL_SERVICES || service === form.service) && (form.measure === "All lines" || of === "error" || (of === "warn" && form.measure !== "Error lines")),
    );
    const source = `logs${in_}${level}`;
    if (form.show === "Number") return { ...base, kind: "stat", source, values, digits: 0, unit: "lines", sum: true };
    if (form.show === "Line") return { ...base, kind: "lines", source, series: [{ name: "lines", values }], unit: "lines" };
    return { ...base, kind: "bars", source, stacks: [{ name: form.measure.toLowerCase(), tone: form.measure === "All lines" ? "bg-fg" : "bg-dead", values }], unit: "Lines in each 2 min" };
  }

  const measured = services.find((service) => service.name === form.service) ?? services[0];
  const [values, unit, digits, call] =
    form.measure === "p95, in ms"
      ? ([measured.p95, "ms", 0, "p95(duration)"] as const)
      : form.measure === "Handled a minute"
        ? ([measured.rate, "a minute", 0, "count"] as const)
        : ([measured.errors, "%", 1, "status:error"] as const);
  const source = `spans, service:${measured.name}, ${call}`;
  if (form.show === "Number") return { ...base, kind: "stat", source, values, digits, unit };
  if (form.show === "Line") return { ...base, kind: "lines", source, series: [{ name: measured.name, values }], unit };
  return { ...base, kind: "bars", source, stacks: [{ name: form.measure.toLowerCase(), tone: "bg-fg", values }], unit: `${form.measure} in each 2 min` };
}
