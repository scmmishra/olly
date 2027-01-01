import { createContext, createSignal, useContext } from "solid-js";
import { BINS, DEPLOY, DEPLOY_BIN, FAILED_TRACE, binClock, environments, patterns, type Level, type Pattern } from "./data";
import { firstRules, type Rule } from "./rules";
import { firstDashboards, type Dashboard, type Tile } from "./panels";

export const PAGES = ["Logs", "Traces", "Services", "Dashboards", "Alerts"];
const APP_PAGES = [...PAGES, "Settings"];
// The pages a person sees before they are signed in.
export const AUTH_PAGES = ["signin", "forgot", "reset", "join"];
const SIGNED_IN = "olly-mock-signed-in";

// A part of the 2 hours, as a first bin and the bin after the last one.
export interface Range {
  from: number;
  to: number;
}

export const RANGES: { name: string; range: Range }[] = [
  { name: "Last 30 min", range: { from: BINS - 15, to: BINS } },
  { name: "Last hour", range: { from: BINS - 30, to: BINS } },
  { name: "Last 2 hours", range: { from: 0, to: BINS } },
  { name: `Since deploy ${DEPLOY.version}`, range: { from: DEPLOY_BIN, to: BINS } },
];

// Every chart reads the range from here, so all of them show the same time.
const RangeContext = createContext<() => Range>(() => RANGES[2].range);
export const RangeProvider = RangeContext;
export const useRange = () => useContext(RangeContext);

export interface Filters {
  levels?: Level[];
  services?: string[];
  pattern?: string | null;
}

export interface SavedView {
  name: string;
  filters: Filters;
}

// What one page needs to open another page in the right state.
export function createAppState() {
  const [route, setRoute] = createSignal(location.hash.slice(1));
  const go = (to: string) => {
    location.hash = to;
  };

  const [email, setEmail] = createSignal(sessionStorage.getItem(SIGNED_IN) ?? "");
  const [environment, setEnvironment] = createSignal(environments[0]);
  const [range, setRange] = createSignal<Range>(RANGES[2].range);

  // The filters of the Logs page. An empty list means every value.
  const [levels, setLevels] = createSignal<Level[]>(["error", "warn"]);
  const [services, setServices] = createSignal<string[]>([]);
  const [onlyPattern, setOnlyPattern] = createSignal<string | null>(null);
  const [text, setText] = createSignal("");
  const [logsView, setLogsView] = createSignal("Lines");
  const [compare, setCompare] = createSignal(false);
  const [views, setViews] = createSignal<SavedView[]>([
    { name: "Errors and warnings", filters: { levels: ["error", "warn"] } },
    { name: "WhatsApp send failures", filters: { pattern: "wa-failed" } },
    { name: "Sidekiq deadlocks", filters: { pattern: "deadlock" } },
  ]);

  const [openTrace, setOpenTrace] = createSignal<string | null>(null);
  const [rules, setRules] = createSignal<Rule[]>(firstRules);
  const [dashboards, setDashboards] = createSignal<Dashboard[]>(firstDashboards);
  const [dashboardId, setDashboardId] = createSignal(firstDashboards[0].id);
  const [toasts, setToasts] = createSignal<{ id: number; text: string }[]>([]);
  let toastId = 0;

  const preset = () => RANGES.find((one) => one.range.from === range().from && one.range.to === range().to);
  const showOnly = (filters: Filters) => {
    setLevels(filters.levels ?? []);
    setServices(filters.services ?? []);
    setOnlyPattern(filters.pattern ?? null);
    setText("");
  };

  return {
    // A person who is not signed in sees only the sign-in pages.
    sync: () => {
      const to = location.hash.slice(1);
      if (!email() && !AUTH_PAGES.includes(to)) return go("signin");
      setRoute(to);
    },
    authPage: () => (AUTH_PAGES.includes(route()) ? route() : null),
    page: () => APP_PAGES.find((page) => page.toLowerCase() === route()) ?? PAGES[0],
    open: (name: string) => go(name.toLowerCase()),

    email,
    // The name a person goes by, from the part of the email before the "@".
    person: () => {
      const name = email().split("@")[0] || "you";
      return name[0].toUpperCase() + name.slice(1);
    },
    signIn: (as: string) => {
      sessionStorage.setItem(SIGNED_IN, as);
      setEmail(as);
      go("logs");
    },
    signOut: () => {
      sessionStorage.removeItem(SIGNED_IN);
      setEmail("");
      go("signin");
    },

    environment,
    setEnvironment,

    range,
    setRange,
    rangeName: () => preset()?.name ?? `${binClock(range().from)} to ${binClock(range().to)}`,
    isPreset: () => preset() !== undefined,
    // The sum of a series inside the range.
    sum: (values: number[]) => values.slice(range().from, range().to).reduce((sum, v) => sum + v, 0),

    levels,
    setLevels,
    services,
    setServices,
    onlyPattern,
    setOnlyPattern,
    text,
    setText,
    logsView,
    setLogsView,
    compare,
    setCompare,
    // The patterns that pass the filters, apart from the one named in `skip`.
    // A facet counts its own values without its own filter.
    patterns: (skip?: "level" | "service"): Pattern[] =>
      patterns.filter((p) => {
        if (onlyPattern()) return p.id === onlyPattern();
        if (skip !== "level" && levels().length > 0 && !levels().includes(p.level)) return false;
        if (skip !== "service" && services().length > 0 && !services().includes(p.service)) return false;
        return true;
      }),
    showOnly,
    filters: (): Filters => ({ levels: levels(), services: services(), pattern: onlyPattern() }),

    views,
    saveView: (name: string) => setViews((all) => [...all.filter((view) => view.name !== name), { name, filters: { levels: levels(), services: services(), pattern: onlyPattern() } }]),
    removeView: (name: string) => setViews((all) => all.filter((view) => view.name !== name)),
    openView: (view: SavedView) => {
      showOnly(view.filters);
      setLogsView("Lines");
      go("logs");
    },

    openTrace,
    setOpenTrace,
    openFailedTrace: () => {
      setOpenTrace(FAILED_TRACE);
      go("traces");
    },

    rules,
    addRule: (rule: Rule) => setRules((all) => [rule, ...all]),
    removeRule: (id: string) => setRules((all) => all.filter((rule) => rule.id !== id)),
    toggleMute: (id: string) => setRules((all) => all.map((rule) => (rule.id === id ? { ...rule, muted: !rule.muted } : rule))),

    dashboards,
    dashboard: () => dashboards().find((one) => one.id === dashboardId()) ?? dashboards()[0],
    setDashboardId,
    addDashboard: (name: string) => {
      const id = `made-${dashboards().length}`;
      setDashboards((all) => [...all, { id, name, tiles: [] }]);
      setDashboardId(id);
    },
    addTile: (tile: Tile) => setDashboards((all) => all.map((one) => (one.id === dashboardId() ? { ...one, tiles: [...one.tiles, tile] } : one))),
    removeTile: (id: string) => setDashboards((all) => all.map((one) => (one.id === dashboardId() ? { ...one, tiles: one.tiles.filter((tile) => tile.id !== id) } : one))),

    toasts,
    toast: (text: string) => {
      const id = toastId++;
      setToasts((all) => [...all, { id, text }]);
      setTimeout(() => setToasts((all) => all.filter((toast) => toast.id !== id)), 2600);
    },
  };
}

export type AppState = ReturnType<typeof createAppState>;
