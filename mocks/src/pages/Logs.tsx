import { For, Show, createMemo, createSignal, onSettled } from "solid-js";
import { BINS, DEPLOY, binEnd, binOf, clock, fields, linesBefore, liveLine, patternById, type Level, type Line, type Pattern } from "../data";
import { Histogram, Share, Spark } from "../charts";
import { LineText, PatternText } from "../text";
import {
  Button,
  Chip,
  Drawer,
  Facet,
  Facts,
  FilterBar,
  Input,
  LEVEL_TONE,
  LevelTag,
  Menu,
  PageHead,
  ROW_HOVER,
  ROW_PICKED,
  STICKY_BAR,
  STICKY_HEAD,
  Section,
  Segmented,
  StatusBar,
  TABLE_HEAD,
  TABLE_ROW,
  Toggle,
} from "../shell";
import type { AppState } from "../state";

const LINE_COLUMNS = "grid grid-cols-[6.5rem_4.5rem_4rem_minmax(0,1fr)] gap-x-4";
const CHANGE_ORDER = { new: 0, rising: 1, gone: 2, same: 3 };
const LEVELS: Level[] = ["error", "warn", "info"];
const SERVICES = ["web", "sidekiq", "hub-proxy"];

const flip = <T,>(list: T[], value: T) => (list.includes(value) ? list.filter((one) => one !== value) : [...list, value]);

export default function Logs(props: { app: AppState }) {
  const app = props.app;
  const [pickedLine, setPickedLine] = createSignal<Line | null>(null);
  const [pickedPattern, setPickedPattern] = createSignal<string | null>(null);
  const [live, setLive] = createSignal(false);
  const [arrived, setArrived] = createSignal<Line[]>([]);

  // A search like "account.id:4412" looks in one field. Other text looks in the message.
  const matches = (line: Line) => {
    const text = app.text().trim().toLowerCase();
    const field = /^([\w.]+):(.*)$/.exec(text);
    if (!field) return line.text.toLowerCase().includes(text);
    const pattern = patternById(line.pattern);
    const all: [string, string][] = [["service", pattern.service], ["level", pattern.level], ["trace_id", line.trace ?? ""], ...line.fields];
    const value = all.find(([name]) => name === field[1])?.[1];
    return value !== undefined && value.toLowerCase().includes(field[2]);
  };
  const atNow = () => app.range().to === BINS;
  // The lines the table has loaded: the newest ones before the end of the range.
  const loaded = createMemo(() => [...(atNow() ? arrived() : []), ...linesBefore(binEnd(app.range().to))].filter((line) => binOf(line.ms) >= app.range().from));
  const matched = createMemo(() => loaded().filter(matches));
  // With a search, only the patterns of the lines that match stay.
  const shown = createMemo(() => {
    if (app.text().trim() === "") return app.patterns();
    const found = new Set(matched().map((line) => line.pattern));
    return app.patterns().filter((p) => found.has(p.id));
  });
  const shownIds = createMemo(() => new Set(shown().map((p) => p.id)));
  const shownLines = createMemo(() => matched().filter((line) => shownIds().has(line.pattern)));
  const stacks = createMemo(() =>
    LEVELS.map((level) => ({
      name: level,
      tone: LEVEL_TONE[level],
      values: Array.from({ length: BINS }, (_, i) => shown().reduce((sum, p) => sum + (p.level === level ? p.series[i] : 0), 0)),
    })).filter((stack) => app.sum(stack.values) > 0),
  );
  const ranked = createMemo(() =>
    [...shown()]
      .filter((p) => app.sum(p.series) > 0 || (app.compare() && p.change === "gone"))
      .sort((a, b) => (app.compare() && a.change !== b.change ? CHANGE_ORDER[a.change] - CHANGE_ORDER[b.change] : app.sum(b.series) - app.sum(a.series))),
  );
  const lineCount = () => shown().reduce((sum, p) => sum + app.sum(p.series), 0);
  // A facet counts the patterns the search leaves, without its own filter.
  const countBy = (skip: "level" | "service", pick: (p: Pattern) => boolean) => {
    const found = new Set(matched().map((line) => line.pattern));
    const left = app.patterns(skip).filter((p) => app.text().trim() === "" || found.has(p.id));
    return left.reduce((sum, p) => sum + (pick(p) ? app.sum(p.series) : 0), 0);
  };
  const patternColumns = () => ({
    "grid-template-columns": `${app.compare() ? "3.75rem " : ""}minmax(0,1fr) 4.5rem 4rem minmax(7rem,11rem) 4.5rem`,
  });

  const showLinesOf = (id: string) => {
    app.showOnly({ pattern: id });
    app.setLogsView("Lines");
    setPickedPattern(null);
    setPickedLine(null);
  };

  // J and K move through the rows. The panel follows the picked row.
  const move = (step: number) => {
    if (app.logsView() === "Lines") {
      const at = pickedLine() ? shownLines().indexOf(pickedLine()!) : -1;
      setPickedLine(shownLines()[Math.min(shownLines().length - 1, Math.max(0, at + step))] ?? null);
    } else {
      const at = ranked().findIndex((p) => p.id === pickedPattern());
      setPickedPattern(ranked()[Math.min(ranked().length - 1, Math.max(0, at + step))]?.id ?? null);
    }
    requestAnimationFrame(() => document.querySelector("[data-picked]")?.scrollIntoView({ block: "nearest" }));
  };

  onSettled(() => {
    let i = 1000;
    let ms = binEnd(BINS);
    const timer = setInterval(() => {
      if (!live()) return;
      ms += 300 + (i % 7) * 170;
      setArrived((all) => [liveLine(i++, ms), ...all].slice(0, 60));
    }, 1100);
    const onKey = (event: KeyboardEvent) => {
      if (event.target instanceof HTMLInputElement || event.metaKey || event.ctrlKey) return;
      if (event.key === "j" || event.key === "ArrowDown") move(1);
      else if (event.key === "k" || event.key === "ArrowUp") move(-1);
      else return;
      event.preventDefault();
    };
    addEventListener("keydown", onKey);
    return () => {
      clearInterval(timer);
      removeEventListener("keydown", onKey);
    };
  });

  return (
    <>
      <PageHead
        app={app}
        page="Logs"
        big={(app.text() ? shownLines().length : lineCount()).toLocaleString()}
        unit={app.text() ? "loaded lines match" : "lines"}
        note={app.text() ? `of ${loaded().length} loaded` : shown().length === 1 ? "in 1 pattern" : `in ${shown().length} patterns`}
        right={
          <Button quiet pressed={live()} onClick={() => setLive(!live())}>
            <span class={["size-2 rounded-full", live() ? "animate-pulse bg-dead" : "bg-soft"]} />
            Live
          </Button>
        }
      >
        <FilterBar placeholder="Search the text of lines, or one field like account.id:4412" text={app.text()} onText={app.setText}>
          <Show when={app.onlyPattern()}>
            <Chip name="pattern" value={patternById(app.onlyPattern()!).text} remove={() => app.setOnlyPattern(null)} />
          </Show>
          <Show when={!app.onlyPattern() && app.levels().length > 0}>
            <Chip name="level" value={app.levels().join(", ")} remove={() => app.setLevels([])} />
          </Show>
          <Show when={!app.onlyPattern() && app.services().length > 0}>
            <Chip name="service" value={app.services().join(", ")} remove={() => app.setServices([])} />
          </Show>
        </FilterBar>
      </PageHead>

      <div class="relative flex min-h-0 flex-1">
        <aside class="grid w-52 shrink-0 content-start gap-6 overflow-y-auto border-r border-fg/15 px-3 py-5">
          <Facet
            title="Level"
            rows={LEVELS.map((level) => ({ name: level, tone: LEVEL_TONE[level], on: app.levels().includes(level), count: countBy("level", (p) => p.level === level) }))}
            toggle={(level) => {
              app.setOnlyPattern(null);
              app.setLevels(flip(app.levels(), level as Level));
            }}
          />
          <Facet
            title="Service"
            rows={SERVICES.map((service) => ({ name: service, on: app.services().includes(service), count: countBy("service", (p) => p.service === service) }))}
            toggle={(service) => {
              app.setOnlyPattern(null);
              app.setServices(flip(app.services(), service));
            }}
          />
          <section>
            <h2 class="label px-2 text-xs text-soft">Fields</h2>
            <div class="mt-1.5 grid gap-px">
              <For each={fields}>
                {(field) => (
                  <button class="mono flex h-7 items-center justify-between rounded-md px-2 text-left text-xs hover:bg-field" title={`Search in ${field.name}`} onClick={() => app.setText(`${field.name}:`)}>
                    <span class="truncate">{field.name}</span>
                    <span class="text-tick text-soft">{field.values.toLocaleString()}</span>
                  </button>
                )}
              </For>
            </div>
          </section>
        </aside>

        <main class="min-w-0 flex-1 overflow-y-auto pb-10">
          <div class="px-7 pt-5 pb-1">
            <Histogram stacks={stacks()} unit="Lines in each 2 min" zoom={app.setRange} />
          </div>

          <div class={STICKY_BAR}>
            <Segmented options={["Lines", "Patterns"]} value={app.logsView()} pick={app.setLogsView} />
            <Show when={app.logsView() === "Patterns"}>
              <Toggle on={app.compare()} set={app.setCompare}>
                Compare with before deploy {DEPLOY.version}
              </Toggle>
            </Show>
            <div class="ml-auto">
              <SaveView app={app} />
            </div>
          </div>

          <Show when={app.logsView() === "Lines"}>
            <div class={[LINE_COLUMNS, TABLE_HEAD, STICKY_HEAD]}>
              <span>Time, newest first</span>
              <span>Service</span>
              <span>Level</span>
              <span>Message</span>
            </div>
            <For each={shownLines()} fallback={<Empty>No loaded line matches. Remove a filter, or pick a longer range.</Empty>}>
              {(line) => (
                <button
                  class={[LINE_COLUMNS, TABLE_ROW, "h-8 items-center", pickedLine() === line ? ROW_PICKED : ROW_HOVER]}
                  data-picked={pickedLine() === line ? "" : undefined}
                  onClick={() => setPickedLine(line)}
                >
                  <span class="mono text-soft">{clock(line.ms, true)}</span>
                  <span>{patternById(line.pattern).service}</span>
                  <LevelTag level={patternById(line.pattern).level} />
                  <span class="truncate">
                    <LineText text={line.text} pattern={patternById(line.pattern).text} />
                  </span>
                </button>
              )}
            </For>
          </Show>

          <Show when={app.logsView() === "Patterns"}>
            <div class={["grid gap-x-4", TABLE_HEAD, STICKY_HEAD]} style={patternColumns()}>
              <Show when={app.compare()}>
                <span>Change</span>
              </Show>
              <span>Pattern</span>
              <span>Service</span>
              <span>Level</span>
              <span>Over the range</span>
              <span class="text-right">Lines</span>
            </div>
            <For each={ranked()} fallback={<Empty>No pattern has lines in this range.</Empty>}>
              {(p) => (
                <button
                  class={["grid min-h-12 gap-x-4", TABLE_ROW, pickedPattern() === p.id ? ROW_PICKED : ROW_HOVER]}
                  style={patternColumns()}
                  data-picked={pickedPattern() === p.id ? "" : undefined}
                  onClick={() => setPickedPattern(p.id)}
                >
                  <Show when={app.compare()}>
                    <span class="self-center">
                      <ChangeTag pattern={p} />
                    </span>
                  </Show>
                  <span class="line-clamp-2 self-center py-2 break-words">
                    <PatternText text={p.text} />
                  </span>
                  <span class="self-center">{p.service}</span>
                  <span class="self-center">
                    <LevelTag level={p.level} />
                  </span>
                  <Spark values={p.series} compare={app.compare()} />
                  <span class="mono self-center text-right font-semibold">{app.sum(p.series).toLocaleString()}</span>
                </button>
              )}
            </For>
          </Show>
        </main>

        <Show when={app.logsView() === "Lines" && pickedLine()}>
          {(line) => (
            <LineDrawer
              app={app}
              line={line()}
              around={loaded()}
              close={() => setPickedLine(null)}
              pick={setPickedLine}
              showLines={() => showLinesOf(line().pattern)}
            />
          )}
        </Show>
        <Show when={app.logsView() === "Patterns" && pickedPattern()}>
          {(id) => <PatternDrawer app={app} pattern={patternById(id())} samples={loaded()} close={() => setPickedPattern(null)} showLines={() => showLinesOf(id())} />}
        </Show>
      </div>

      <StatusBar
        keys={[
          ["J", "next"],
          ["K", "previous"],
          ["/", "filter"],
          ["Esc", "close"],
        ]}
      >
        <Show when={app.logsView() === "Lines"} fallback={`${ranked().length} patterns, from ${lineCount().toLocaleString()} lines`}>
          {shownLines().length} lines loaded, newest first. Older lines load as you scroll.
        </Show>
      </StatusBar>
    </>
  );
}

// Keeps the filters of now under a name, in the sidebar.
function SaveView(props: { app: AppState }) {
  const [name, setName] = createSignal("");
  const suggested = () => {
    const filters = props.app.filters();
    if (filters.pattern) return patternById(filters.pattern).text.split(/[:{(]/)[0].trim();
    const levels = filters.levels?.length ? filters.levels.join(" and ") : "All levels";
    return filters.services?.length ? `${levels} in ${filters.services.join(", ")}` : levels;
  };
  return (
    <Menu
      button={(toggle, open) => (
        <Button
          quiet
          pressed={open() ? true : undefined}
          onClick={() => {
            setName(suggested());
            toggle();
          }}
        >
          Save this view
        </Button>
      )}
    >
      {(close) => (
        <form
          class="grid gap-2 p-1.5"
          onSubmit={(event) => {
            event.preventDefault();
            if (name().trim() === "") return;
            props.app.saveView(name().trim());
            props.app.toast("View saved");
            close();
          }}
        >
          <span class="label text-xs text-soft">Name of the view</span>
          <Input value={name()} onInput={setName} focus />
          <button class="press label h-9 rounded-lg bg-fg text-sm text-sky hover:bg-fg/85" type="submit">
            Save
          </button>
        </form>
      )}
    </Menu>
  );
}

function Empty(props: { children: string }) {
  return <p class="px-7 py-10 text-sm text-soft">{props.children}</p>;
}

function ChangeTag(props: { pattern: Pattern }) {
  return (
    <Show when={props.pattern.change !== "same"}>
      <span class={["label rounded px-1.5 py-0.5 text-xs", props.pattern.change === "gone" ? "text-soft shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--fg)_25%,transparent)]" : "bg-fg text-sky"]}>
        {props.pattern.factor}
      </span>
    </Show>
  );
}

function LineDrawer(props: { app: AppState; line: Line; around: Line[]; close: () => void; pick: (line: Line) => void; showLines: () => void }) {
  const pattern = () => patternById(props.line.pattern);
  // Two lines before and two after, from the same service.
  const near = () => {
    const same = props.around.filter((line) => patternById(line.pattern).service === pattern().service);
    const at = same.indexOf(props.line);
    return same.slice(Math.max(0, at - 2), at + 3);
  };
  const only = (name: string, value: string) => (name === "level" ? props.app.showOnly({ levels: [value as Level] }) : props.app.showOnly({ services: [value] }));

  return (
    <Drawer close={props.close}>
      <p class="mono flex items-center gap-3 pr-10 text-xs text-soft">
        {clock(props.line.ms, true)}
        <span class="text-fg">
          <LevelTag level={pattern().level} />
        </span>
      </p>
      <p class="mt-4 text-[0.8125rem] leading-relaxed break-words">
        <LineText text={props.line.text} pattern={pattern().text} />
      </p>

      <Section title="Fields">
        <Facts
          facts={[["service", pattern().service], ["level", pattern().level], ...props.line.fields, ...(props.line.trace ? [["trace_id", props.line.trace] as [string, string]] : [])]}
          canOnly={["service", "level"]}
          only={only}
        />
      </Section>

      <Section title="Pattern" note={`${props.app.sum(pattern().series).toLocaleString()} lines in the range`}>
        <p class="text-xs leading-relaxed break-words">
          <PatternText text={pattern().text} />
        </p>
        <div class="mt-2 h-12">
          <Spark values={pattern().series} compare />
        </div>
        <div class="mt-4 flex flex-wrap gap-2">
          <Button onClick={props.showLines}>Show lines like this</Button>
          <Show when={props.line.trace}>
            <Button
              outline
              onClick={() => {
                props.app.openFailedTrace();
              }}
            >
              Open the trace
            </Button>
          </Show>
        </div>
      </Section>

      <Section title={`Around it in ${pattern().service}`}>
        <div class="-mx-2 grid gap-px">
          <For each={near()}>
            {(line) => (
              <button class={["mono grid grid-cols-[5.5rem_minmax(0,1fr)] gap-x-3 rounded-md px-2 py-1.5 text-left text-xs", line === props.line ? "bg-field" : "hover:bg-field/60"]} onClick={() => props.pick(line)}>
                <span class="text-soft">{clock(line.ms, true).slice(-9)}</span>
                <span class="truncate">
                  <LineText text={line.text} pattern={patternById(line.pattern).text} />
                </span>
              </button>
            )}
          </For>
        </div>
      </Section>
    </Drawer>
  );
}

const CHANGE_TEXT = {
  new: "New since the deploy",
  rising: "Rising since the deploy",
  gone: "Gone since the deploy",
  same: "Same rate as before the deploy",
};

function PatternDrawer(props: { app: AppState; pattern: Pattern; samples: Line[]; close: () => void; showLines: () => void }) {
  const samples = () => props.samples.filter((line) => line.pattern === props.pattern.id).slice(0, 3);
  return (
    <Drawer close={props.close}>
      <p class="flex items-center gap-3 pr-10 text-xs text-soft">
        {props.pattern.service}
        <span class="text-fg">
          <LevelTag level={props.pattern.level} />
        </span>
      </p>
      <p class="mt-4 flex items-baseline gap-2.5">
        <span class="giant text-[2.75rem]">{props.app.sum(props.pattern.series).toLocaleString()}</span>
        <span class="loud text-xl">lines</span>
      </p>
      <p class="mt-1 text-sm text-soft">{CHANGE_TEXT[props.pattern.change]}</p>
      <div class="mt-3 h-16">
        <Spark values={props.pattern.series} compare />
      </div>

      <Section title="Pattern">
        <p class="text-xs leading-relaxed break-words">
          <PatternText text={props.pattern.text} />
        </p>
      </Section>

      <Show when={props.pattern.varies.length > 0}>
        <Section title="What varies">
          <div class="grid gap-4">
            <For each={props.pattern.varies}>
              {(part) => (
                <div>
                  <p class="flex items-baseline justify-between text-xs">
                    <span class="mono">{part.name}</span>
                    <span class="text-soft">{part.note}</span>
                  </p>
                  <For each={part.values}>{(v) => <Share value={v.value} share={v.share} />}</For>
                </div>
              )}
            </For>
          </div>
        </Section>
      </Show>

      <Show when={samples().length > 0}>
        <Section title="Newest lines">
          <div class="grid gap-3">
            <For each={samples()}>
              {(line) => (
                <p class="text-xs leading-relaxed break-words">
                  <span class="mono text-soft">{clock(line.ms, true)}</span> <LineText text={line.text} pattern={props.pattern.text} />
                </p>
              )}
            </For>
          </div>
        </Section>
      </Show>

      <div class="mt-6">
        <Button onClick={props.showLines}>Show the lines</Button>
      </div>
    </Drawer>
  );
}
