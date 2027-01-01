// Made-up data for the mock. Nothing here comes from a real Chatwoot system.

export const BINS = 60; // bins of 2 minutes, so every chart covers 2 hours
export const DEPLOY_BIN = 41; // the deploy went live 38 minutes ago
export const DEPLOY = { version: "v4.9.2", sha: "4f2a1c9", ago: "38 min" };
const NOW_MS = (14 * 60 + 40) * 60_000;

export function clock(ms: number, withSeconds = false): string {
  const two = (n: number) => String(n).padStart(2, "0");
  const base = `${Math.floor(ms / 3_600_000)}:${two(Math.floor(ms / 60_000) % 60)}`;
  return withSeconds ? `${base}:${two(Math.floor(ms / 1000) % 60)}.${String(ms % 1000).padStart(3, "0")}` : base;
}

export function binClock(bin: number): string {
  return clock(NOW_MS - (BINS - bin) * 120_000);
}

// Same number for the same input, so the mock looks the same on every load.
export function noise(seed: number, i: number): number {
  let x = (seed * 374761393 + i * 668265263) | 0;
  x = Math.imul(x ^ (x >>> 13), 1274126177);
  return ((x ^ (x >>> 16)) >>> 0) / 4294967296;
}

function series(seed: number, before: number, after: number, spread = 0.3): number[] {
  return Array.from({ length: BINS }, (_, i) => {
    const ramp = i < DEPLOY_BIN ? 0 : Math.min(1, (i - DEPLOY_BIN + 1) / 3);
    const level = before + (after - before) * ramp;
    return Math.max(0, Math.round(level * (1 + spread * (noise(seed, i) * 2 - 1))));
  });
}

export type Level = "error" | "warn" | "info";
export type Change = "new" | "rising" | "gone" | "same";

export interface Pattern {
  id: string;
  change: Change;
  factor: string; // how the rate after the deploy compares with the rate before
  service: string;
  level: Level;
  text: string; // {name} marks a part that varies
  series: number[]; // lines in each bin
  varies: { name: string; note?: string; values: { value: string; share: number }[] }[];
}

export const patterns: Pattern[] = [
  {
    id: "wa-failed",
    change: "new",
    factor: "New",
    service: "sidekiq",
    level: "error",
    text: "Channel::Whatsapp send failed: (#{code}) {reason} to={phone} inbox={inbox}",
    series: series(11, 0, 22),
    varies: [
      {
        name: "code",
        values: [
          { value: "131047", share: 96 },
          { value: "131026", share: 4 },
        ],
      },
      {
        name: "account",
        note: "37 accounts",
        values: [
          { value: "4412", share: 31 },
          { value: "2291", share: 12 },
          { value: "918", share: 9 },
          { value: "34 others", share: 48 },
        ],
      },
      { name: "inbox", note: "52 inboxes, none above 6%", values: [] },
    ],
  },
  {
    id: "fallback",
    change: "new",
    factor: "New",
    service: "sidekiq",
    level: "warn",
    text: "SendReplyJob saw template fallback disabled for inbox={inbox}",
    series: series(17, 0, 21),
    varies: [{ name: "inbox", note: "52 inboxes, none above 6%", values: [] }],
  },
  {
    id: "deadlock",
    change: "rising",
    factor: "6.2x",
    service: "sidekiq",
    level: "error",
    text: "PG::TRDeadlockDetected in Conversations::ResolutionJob jid={jid}",
    series: series(23, 0.8, 5),
    varies: [
      {
        name: "account",
        note: "9 accounts",
        values: [
          { value: "2291", share: 44 },
          { value: "67", share: 21 },
          { value: "7 others", share: 35 },
        ],
      },
      { name: "jid", note: "one value for each line", values: [] },
    ],
  },
  {
    id: "timeout",
    change: "rising",
    factor: "3.1x",
    service: "web",
    level: "warn",
    text: "Rack::Timeout: request ran longer than {limit} ms path={path}",
    series: series(41, 0.7, 2.2, 0.6),
    varies: [
      {
        name: "path",
        values: [
          { value: "/api/v1/accounts/:id/conversations/:id/messages", share: 83 },
          { value: "/api/v1/accounts/:id/reports", share: 17 },
        ],
      },
    ],
  },
  {
    id: "copilot",
    change: "new",
    factor: "New",
    service: "web",
    level: "info",
    text: "Captain::Copilot thread created account={account} assistant={id}",
    series: series(53, 0, 64, 0.2),
    varies: [{ name: "account", note: "318 accounts, none above 2%", values: [] }],
  },
  {
    id: "redis",
    change: "gone",
    factor: "Gone",
    service: "sidekiq",
    level: "error",
    text: "Redis::CannotConnectError: connecting to {host}:{port}",
    series: series(67, 6, 0, 0.5).map((v, i) => (i >= DEPLOY_BIN ? 0 : v)),
    varies: [{ name: "host", values: [{ value: "redis-cache-2.internal", share: 100 }] }],
  },
  ...(
    [
      ["completed", "Completed {status} in {time} (ActiveRecord: {time})", "web", 71, 8240],
      ["cable", "[ActionCable] Broadcasting to {channel}", "web", 73, 10000],
      ["performed", "Performed {job} (Job ID: {jid}) in {time}", "sidekiq", 79, 6600],
      ["proxy", "proxy {method} {path} upstream={host} {time}", "hub-proxy", 89, 1880],
      ["webhook", "Webhook received provider={provider} inbox={inbox}", "web", 83, 1450],
      ["push", "push relayed installation={id} device={token}", "hub-proxy", 97, 520],
    ] as const
  ).map(
    ([id, text, service, seed, rate]): Pattern => ({
      id,
      change: "same",
      factor: "",
      service,
      level: "info",
      text,
      series: series(seed, rate, rate, 0.08),
      varies: [],
    }),
  ),
];

export const total = (values: number[]) => values.reduce((sum, v) => sum + v, 0);

// How many times its rate before the deploy a pattern runs at, in one bin.
export function againstUsual(pattern: Pattern, bin: number): number {
  const usual = total(pattern.series.slice(0, DEPLOY_BIN)) / DEPLOY_BIN;
  if (usual === 0) return pattern.series[bin] > 0 ? Infinity : 1;
  return pattern.series[bin] / usual;
}

export interface Line {
  ms: number;
  pattern: string;
  text: string;
  trace?: string;
  fields: [string, string][];
}

const pick = <T,>(list: readonly T[], seed: number, i: number): T => list[Math.floor(noise(seed, i) * list.length)];
const hex = (seed: number, i: number, length: number) =>
  Array.from({ length }, (_, k) => Math.floor(noise(seed + k, i) * 16).toString(16)).join("");
const ACCOUNTS = ["4412", "2291", "918", "67", "1503"];
const INBOXES = ["771", "1290", "402", "88"];

const write: Record<string, (i: number) => Omit<Line, "ms" | "pattern">> = {
  "wa-failed": (i) => {
    const inbox = pick(INBOXES, 3, i);
    return {
      text: `Channel::Whatsapp send failed: (#131047) Re-engagement message to=+1415•••${1000 + Math.floor(noise(5, i) * 9000)} inbox=${inbox}`,
      trace: "c71e05ab33f9d210",
      fields: [
        ["account.id", pick(ACCOUNTS, 7, i)],
        ["inbox.id", inbox],
        ["error.code", "131047"],
        ["job", "SendReplyJob"],
      ],
    };
  },
  fallback: (i) => ({
    text: `SendReplyJob saw template fallback disabled for inbox=${pick(INBOXES, 3, i)}`,
    trace: "c71e05ab33f9d210",
    fields: [
      ["account.id", pick(ACCOUNTS, 7, i)],
      ["job", "SendReplyJob"],
    ],
  }),
  deadlock: (i) => ({
    text: `PG::TRDeadlockDetected in Conversations::ResolutionJob jid=${hex(9, i, 12)}`,
    fields: [
      ["account.id", pick(["2291", "67"], 11, i)],
      ["job", "Conversations::ResolutionJob"],
      ["queue", "low"],
    ],
  }),
  timeout: (i) => ({
    text: `Rack::Timeout: request ran longer than 15000 ms path=/api/v1/accounts/${pick(ACCOUNTS, 13, i)}/conversations/${40000 + Math.floor(noise(15, i) * 9000)}/messages`,
    fields: [
      ["http.method", "POST"],
      ["http.status_code", "503"],
    ],
  }),
  copilot: (i) => ({
    text: `Captain::Copilot thread created account=${pick(ACCOUNTS, 17, i)} assistant=${1 + Math.floor(noise(19, i) * 30)}`,
    fields: [["account.id", pick(ACCOUNTS, 17, i)]],
  }),
  completed: (i) => ({
    text: `Completed 200 OK in ${12 + Math.floor(noise(21, i) * 180)}ms (ActiveRecord: ${(2 + noise(23, i) * 60).toFixed(1)}ms)`,
    fields: [
      ["http.method", pick(["GET", "GET", "POST"], 25, i)],
      ["http.status_code", "200"],
    ],
  }),
  cable: (i) => ({
    text: `[ActionCable] Broadcasting to account_${pick(ACCOUNTS, 27, i)}`,
    fields: [["account.id", pick(ACCOUNTS, 27, i)]],
  }),
  performed: (i) => ({
    text: `Performed ${pick(["SendReplyJob", "WebhookJob", "EventDispatcherJob"], 29, i)} (Job ID: ${hex(31, i, 8)}) in ${(20 + noise(33, i) * 400).toFixed(1)}ms`,
    fields: [["queue", pick(["high", "default", "low"], 35, i)]],
  }),
  proxy: (i) => ({
    text: `proxy POST /push upstream=fcm.googleapis.com ${40 + Math.floor(noise(37, i) * 120)}ms`,
    fields: [["upstream", "fcm.googleapis.com"]],
  }),
};

// Rare patterns appear more often here than they would in real logs, so that
// one screen shows each kind.
const MIX = ["completed", "wa-failed", "cable", "fallback", "performed", "completed", "deadlock", "wa-failed", "copilot", "proxy", "timeout", "completed"];

const START_MS = NOW_MS - BINS * 120_000;
export const binOf = (ms: number) => Math.min(BINS - 1, Math.max(0, Math.floor((ms - START_MS) / 120_000)));
export const binEnd = (bin: number) => START_MS + bin * 120_000;

function lineOf(pattern: string, i: number, ms: number): Line {
  return { ms, pattern, ...write[pattern](i) };
}

// A line that arrives while Live is on. These go through the mix in order, so
// every filter sees a new line within a few seconds.
export function liveLine(i: number, ms: number): Line {
  return lineOf(MIX[i % MIX.length], i, ms);
}

const loaded = new Map<number, Line[]>();

// The newest 160 lines before a moment, newest first. A pattern appears only
// where its chart has lines.
export function linesBefore(endMs: number): Line[] {
  if (!loaded.has(endMs)) {
    let ms = endMs - 1588;
    const found: Line[] = [];
    for (let i = 0; found.length < 160 && i < 2000; i++) {
      ms -= 40 + Math.floor(noise(47, i + endMs) * 900);
      const pattern = MIX[Math.floor(noise(43, i + endMs) * MIX.length)];
      if (patternById(pattern).series[binOf(ms)] > 0) found.push(lineOf(pattern, i, ms));
    }
    loaded.set(endMs, found);
  }
  return loaded.get(endMs)!;
}

export const patternById = (id: string) => patterns.find((p) => p.id === id)!;

export interface Trace {
  id: string;
  bin: number; // where it starts in the 2 hours, or -1 when it is older
  at: string;
  service: string;
  name: string;
  ms: number;
  spans: number;
  errors: number;
  conversation?: string;
}

export const FAILED_TRACE = "c71e05ab33f9d210";

export const traces: Trace[] = [
  { id: "5be01c77a09d34f2", bin: 59, at: "14:39:51.207", service: "web", name: "GET /api/v1/accounts/:id/conversations", ms: 142, spans: 18, errors: 0 },
  { id: "19d4aa2c6e8b7f03", bin: 59, at: "14:39:50.880", service: "sidekiq", name: "Conversations::ResolutionJob", ms: 5012, spans: 31, errors: 1 },
  { id: "e2077b91c4d5a6f8", bin: 59, at: "14:39:50.411", service: "web", name: "POST /api/v1/accounts/:id/conversations/:id/messages", ms: 912, spans: 24, errors: 0 },
  { id: "a90c33e17f2b6d45", bin: 59, at: "14:39:49.973", service: "hub-proxy", name: "POST /push", ms: 88, spans: 3, errors: 0 },
  { id: "7730fd5ba1c29e64", bin: 59, at: "14:39:49.120", service: "web", name: "GET /api/v1/accounts/:id/reports", ms: 2304, spans: 47, errors: 0 },
  { id: "c4e81b0d92a7f536", bin: 59, at: "14:39:48.655", service: "sidekiq", name: "SendReplyJob", ms: 244, spans: 6, errors: 1 },
  { id: "02ab9d7710cc4e58", bin: 41, at: "14:02:40.902", service: "web", name: "POST /api/v1/accounts/:id/conversations/:id/messages/:id/retry", ms: 256, spans: 9, errors: 1, conversation: "88213" },
  { id: FAILED_TRACE, bin: 41, at: "14:02:11.204", service: "web", name: "POST /api/v1/accounts/:id/conversations/:id/messages", ms: 337, spans: 22, errors: 1, conversation: "88213" },
  { id: "8f2c41d09a7be6c1", bin: -1, at: "Yesterday 13:58:02.118", service: "web", name: "POST /webhooks/whatsapp/:phone", ms: 62, spans: 7, errors: 0, conversation: "88213" },
];

export interface Span {
  depth: number;
  service: string;
  name: string;
  start: number;
  ms: number;
  status?: string;
  failed?: boolean;
  times?: number; // this many spans of the same kind, shown as one row
  usual?: number; // the usual duration of this span in this endpoint
  line?: string;
  facts: [string, string][];
}

const failedSpans: Span[] = [
  {
    depth: 0,
    service: "web",
    name: "POST /api/v1/accounts/:id/conversations/:id/messages",
    start: 0,
    ms: 84,
    status: "201",
    facts: [
      ["http.method", "POST"],
      ["http.status_code", "201"],
      ["account.id", "4412"],
      ["conversation.id", "88213"],
      ["user.id", "3107"],
    ],
  },
  {
    depth: 1,
    service: "web",
    name: "Message#save",
    start: 6,
    ms: 42,
    usual: 14,
    facts: [["code.namespace", "Message"]],
  },
  {
    depth: 2,
    service: "postgres",
    name: "SELECT messages",
    start: 8,
    ms: 31,
    times: 14,
    facts: [
      ["db.system", "postgresql"],
      ["db.statement", 'SELECT "messages".* FROM "messages" WHERE "messages"."conversation_id" = $1 AND …'],
    ],
  },
  { depth: 2, service: "postgres", name: "INSERT messages", start: 41, ms: 5, facts: [["db.system", "postgresql"]] },
  { depth: 1, service: "web", name: "ActionCable broadcast", start: 52, ms: 9, facts: [["channel", "account_4412"]] },
  {
    depth: 0,
    service: "sidekiq",
    name: "SendReplyJob",
    start: 106,
    ms: 231,
    facts: [
      ["queue", "high"],
      ["jid", "7d1c09e2b4a6"],
      ["message.id", "5124410"],
    ],
  },
  { depth: 1, service: "sidekiq", name: "Channel::Whatsapp#send_message", start: 112, ms: 219, facts: [["inbox.id", "771"]] },
  {
    depth: 2,
    service: "graph.facebook.com",
    name: "POST /v19.0/104552/messages",
    start: 114,
    ms: 212,
    status: "400",
    failed: true,
    line: "14:02:11.531 ERROR Channel::Whatsapp send failed: (#131047) Re-engagement message to=+1415•••0142 inbox=771",
    facts: [
      ["http.method", "POST"],
      ["http.status_code", "400"],
      ["error.code", "131047"],
      ["peer.service", "graph.facebook.com"],
    ],
  },
  { depth: 1, service: "postgres", name: "UPDATE messages", start: 331, ms: 4, facts: [["db.system", "postgresql"]] },
];

// A series that ends at a fixed newest value.
const endingAt = (values: number[], newest: number) => [...values.slice(0, -1), newest];
const percent = (values: number[]) => values.map((v) => v / 100);

export interface Service {
  name: string;
  unit: string; // what it handles
  rate: number[]; // handled each minute
  errors: number[]; // percent that failed
  p95: number[]; // ms
  firing?: boolean;
}

export const services: Service[] = [
  {
    name: "web",
    unit: "requests",
    rate: endingAt(series(71, 4120, 4120, 0.08), 4120),
    errors: endingAt(percent(series(101, 40, 40, 0.35)), 0.4),
    p95: endingAt(series(37, 410, 870, 0.1), 870),
  },
  {
    name: "sidekiq",
    unit: "jobs",
    rate: endingAt(series(105, 3380, 3380, 0.08), 3380),
    errors: endingAt(percent(series(103, 30, 290, 0.2)), 2.9),
    p95: endingAt(series(59, 400, 412, 0.1), 412),
    firing: true,
  },
  {
    name: "hub-proxy",
    unit: "requests",
    rate: endingAt(series(107, 940, 940, 0.1), 940),
    errors: endingAt(percent(series(109, 10, 10, 0.5)), 0.1),
    p95: endingAt(series(61, 88, 88, 0.12), 88),
  },
];

// What the dashboard shows, apart from the series of the services.
export const dashboard = {
  endpoints: [
    { name: "GET /api/v1/accounts/:id/reports", ms: 2304 },
    { name: "POST /api/v1/accounts/:id/conversations/:id/messages", ms: 870 },
    { name: "GET /api/v1/accounts/:id/contacts/search", ms: 612 },
    { name: "GET /api/v1/accounts/:id/conversations", ms: 142 },
    { name: "POST /webhooks/whatsapp/:phone", ms: 62 },
  ],
  accounts: [
    { name: "4412", lines: 131 },
    { name: "2291", lines: 108 },
    { name: "918", lines: 38 },
    { name: "67", lines: 27 },
    { name: "1503", lines: 19 },
  ],
  queues: [
    { name: "high", perMin: 1410 },
    { name: "default", perMin: 1290 },
    { name: "low", perMin: 680 },
  ],
};

// The fields the engine has seen, with how many different values each has.
export const fields = [
  { name: "account.id", values: 1204 },
  { name: "inbox.id", values: 318 },
  { name: "trace_id", values: 86114 },
  { name: "job", values: 41 },
  { name: "queue", values: 3 },
  { name: "http.method", values: 5 },
  { name: "http.status_code", values: 14 },
  { name: "error.code", values: 9 },
];

// What the engine reports about itself.
export const engine = { linesPerSecond: 41200, diskUsedGb: 61, diskGb: 160, keptDays: 14 };

const WA_LINE = "ERROR Channel::Whatsapp send failed: (#131047) Re-engagement message to=+1415•••0142 inbox=771";
const DEADLOCK_LINE = "ERROR PG::TRDeadlockDetected in Conversations::ResolutionJob jid=9c1e44b07a2d";

// The spans of a trace. One trace is written by hand. The others are built
// from what the list shows: the first span, the duration and the span count.
export function spansOf(trace: Trace): Span[] {
  if (trace.id === FAILED_TRACE) return failedSpans;
  const at = (part: number, of = trace.ms) => Math.max(1, Math.round(of * part));
  const clockOf = trace.at.slice(-12);
  const table = ["reports", "contacts", "messages"].find((name) => trace.name.includes(name)) ?? "conversations";
  const select = (start: number, ms: number, depth = 1): Span => ({ depth, service: "postgres", name: `SELECT ${table}`, start, ms, times: 2, facts: [["db.system", "postgresql"]] });
  const failed = trace.errors > 0;
  const rows: Span[] = [];

  if (trace.service === "hub-proxy") {
    rows.push({ depth: 0, service: "hub-proxy", name: trace.name, start: 0, ms: trace.ms, status: "200", facts: [["http.method", "POST"]] });
    rows.push({ depth: 1, service: "hub-proxy", name: "read installation", start: at(0.02), ms: at(0.05), facts: [["installation.id", "4471"]] });
    rows.push({ depth: 1, service: "fcm.googleapis.com", name: "POST /v1/projects/:id/messages:send", start: at(0.1), ms: at(0.82), status: "200", facts: [["peer.service", "fcm.googleapis.com"]] });
    return rows;
  }

  const sendReply = (start: number, ms: number) => {
    rows.push({ depth: 0, service: "sidekiq", name: "SendReplyJob", start, ms, facts: [["queue", "high"]] });
    rows.push({ depth: 1, service: "sidekiq", name: "Channel::Whatsapp#send_message", start: start + at(0.04, ms), ms: at(0.92, ms), facts: [["inbox.id", "771"]] });
    rows.push({
      depth: 2,
      service: "graph.facebook.com",
      name: "POST /v19.0/104552/messages",
      start: start + at(0.06, ms),
      ms: at(0.86, ms),
      status: failed ? "400" : "200",
      failed,
      line: failed ? `${clockOf} ${WA_LINE}` : undefined,
      facts: [
        ["peer.service", "graph.facebook.com"],
        ["http.status_code", failed ? "400" : "200"],
      ],
    });
  };

  if (trace.service === "web") {
    // A request that fails later fails in the job it started.
    const ms = failed ? at(0.12) : trace.ms;
    const post = trace.name.startsWith("POST");
    rows.push({ depth: 0, service: "web", name: trace.name, start: 0, ms, status: post ? "201" : "200", facts: [["http.method", post ? "POST" : "GET"]] });
    rows.push({ depth: 1, service: "web", name: "authenticate_user!", start: at(0.02, ms), ms: at(0.05, ms), facts: [["user.id", "3107"]] });
    rows.push(select(at(0.08, ms), at(0.5, ms)));
    if (post) rows.push({ depth: 1, service: "postgres", name: `INSERT ${table}`, start: at(0.6, ms), ms: at(0.06, ms), facts: [["db.system", "postgresql"]] });
    rows.push({ depth: 1, service: "web", name: "render json", start: at(0.7, ms), ms: at(0.26, ms), facts: [["view", `${table}/index`]] });
    if (failed) sendReply(at(0.2), at(0.8));
  } else if (trace.name.includes("Reply")) {
    sendReply(0, trace.ms);
    rows.splice(1, 0, select(at(0.01), at(0.03)));
  } else {
    rows.push({ depth: 0, service: "sidekiq", name: trace.name, start: 0, ms: trace.ms, facts: [["queue", "low"]] });
    rows.push(select(at(0.01), at(0.3)));
    rows.push({
      depth: 1,
      service: "postgres",
      name: `UPDATE ${table}`,
      start: at(0.32),
      ms: at(0.67),
      status: failed ? "error" : undefined,
      failed,
      line: failed ? `${clockOf} ${DEADLOCK_LINE}` : undefined,
      facts: [
        ["db.system", "postgresql"],
        ["db.lock_wait_ms", String(at(0.6))],
      ],
    });
  }

  // The repeated query stands for as many spans as the list counts.
  const query = rows.find((row) => row.times)!;
  query.times = Math.max(2, trace.spans - (rows.length - 1));
  return rows;
}

export const members = [
  { name: "Shivam Mishra", email: "shivam@chatwoot.example", role: "Admin", seen: "Active now" },
  { name: "Priya Nair", email: "priya@chatwoot.example", role: "Member", seen: "2 hours ago" },
  { name: "Dev Kapoor", email: "dev@chatwoot.example", role: "Member", seen: "Yesterday" },
];

// Where a firing rule sends its message.
export const channels = [
  { name: "#eng-alerts", kind: "Slack", target: "hooks.slack.com/services/T0••••/B0••••" },
  { name: "On-call", kind: "Webhook", target: "https://oncall.chatwoot.example/hooks/olly" },
  { name: "Admins", kind: "Email", target: "shivam@chatwoot.example" },
];

export const deploys = [
  { version: DEPLOY.version, sha: DEPLOY.sha, at: "Today 14:02", service: "web, sidekiq" },
  { version: "v4.9.1", sha: "9d03be1", at: "Yesterday 11:26", service: "web, sidekiq" },
  { version: "v4.9.0", sha: "77a1c42", at: "3 days ago", service: "web, sidekiq" },
  { version: "hub-proxy 1.3.0", sha: "c0a81fe", at: "6 days ago", service: "hub-proxy" },
];

export const environments = ["Chatwoot Prod", "Chatwoot Staging", "Hub Proxy"];
