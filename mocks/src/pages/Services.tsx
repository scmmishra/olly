import { For, Show, createSignal } from "solid-js";
import { patterns, services } from "../data";
import { Heat, HeatLegend, Trend } from "../charts";
import { PatternText } from "../text";
import { FilterBar, Firing, Glyph, LevelTag, PageHead, ROW_HOVER, StatusBar, TABLE_HEAD, TABLE_ROW } from "../shell";
import type { AppState } from "../state";

const COLUMNS = "grid grid-cols-[minmax(0,1fr)_12.5rem_8.5rem_9.5rem_minmax(14rem,24rem)] items-center gap-x-6";

export default function Services(props: { app: AppState }) {
  const app = props.app;
  const [open, setOpen] = createSignal<string[]>(["sidekiq"]);
  const toggle = (name: string) => setOpen((all) => (all.includes(name) ? all.filter((n) => n !== name) : [...all, name]));
  const [text, setText] = createSignal("");
  const shown = () => services.filter((service) => service.name.includes(text().trim().toLowerCase()));
  const of = (service: string) => patterns.filter((p) => p.service === service).sort((a, b) => app.sum(b.series) - app.sum(a.series));
  const newest = (values: number[]) => values[app.range().to - 1];
  const firing = services.filter((service) => service.firing).length;

  const showPattern = (id: string) => {
    app.showOnly({ pattern: id });
    app.setLogsView("Lines");
    app.open("Logs");
  };

  return (
    <>
      <PageHead app={app} page="Services" big={String(shown().length)} unit={shown().length === 1 ? "service" : "services"} note={<Show when={firing > 0}>{firing} with a firing alert</Show>}>
        <FilterBar placeholder="Search by service name" text={text()} onText={setText} />
      </PageHead>

      <main class="min-h-0 flex-1 overflow-y-auto pb-10">
        <div class="sticky top-0 z-10 bg-sky">
          <div class="flex h-12 items-end justify-end px-7 pb-1">
            <HeatLegend />
          </div>
          <div class={[COLUMNS, TABLE_HEAD]}>
            <span>Service</span>
            <span>Handled a minute</span>
            <span>Failed</span>
            <span>p95</span>
            <span>Lines against the usual rate</span>
          </div>
        </div>

        <For each={shown()} fallback={<p class="px-7 py-10 text-sm text-soft">No service has that name.</p>}>
          {(service) => (
            <section class="border-b border-fg/15">
              <button class={[COLUMNS, "h-18 w-full px-7 text-left text-sm", ROW_HOVER]} aria-expanded={open().includes(service.name) ? "true" : "false"} onClick={() => toggle(service.name)}>
                <span class="flex items-center gap-2">
                  <Glyph name="right" class={["text-soft transition-transform duration-150 ease-(--ease-out)", open().includes(service.name) ? "rotate-90" : ""].join(" ")} />
                  <span class="loud text-2xl">{service.name}</span>
                  <Show when={service.firing}>
                    <span class="ml-1.5">
                      <Firing>Alert firing</Firing>
                    </span>
                  </Show>
                </span>
                <Measure values={service.rate} text={`${newest(service.rate).toLocaleString()} ${service.unit}`} />
                <Measure values={service.errors} text={`${newest(service.errors).toFixed(1)}%`} />
                <Measure values={service.p95} text={`${newest(service.p95).toLocaleString()} ms`} />
                <Heat patterns={of(service.name).filter((p) => p.level !== "info")} tall />
              </button>

              <Show when={open().includes(service.name)}>
                <div class="pb-3">
                  <For each={of(service.name)}>
                    {(p) => (
                      <button class={[COLUMNS, TABLE_ROW, "h-8 border-b-0", ROW_HOVER]} onClick={() => showPattern(p.id)}>
                        <span class="col-span-2 truncate pl-6">
                          <PatternText text={p.text} />
                        </span>
                        <LevelTag level={p.level} />
                        <span class="mono">{app.sum(p.series).toLocaleString()} lines</span>
                        <Heat patterns={[p]} />
                      </button>
                    )}
                  </For>
                </div>
              </Show>
            </section>
          )}
        </For>
      </main>
      <StatusBar>Each cell is 2 minutes. The top row of a service covers its error and warn lines. Click a pattern to see its lines.</StatusBar>
    </>
  );
}

// A number with the small line of how it got there.
function Measure(props: { values: number[]; text: string }) {
  return (
    <span class="flex items-center justify-between gap-3">
      <span class="mono text-xs font-semibold whitespace-nowrap">{props.text}</span>
      <Trend values={props.values} />
    </span>
  );
}
