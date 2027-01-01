import { For, Match, Show, Switch, createSignal } from "solid-js";
import type { JSX } from "@solidjs/web";
import { DEPLOY_BIN, services, total } from "../data";
import { Histogram, Lines, Rank, Spark } from "../charts";
import { ALL_SERVICES, MEASURES, buildTile, type PanelForm, type Tile } from "../panels";
import { Button, Dialog, Field, FilterBar, Glyph, IconButton, Input, Menu, MenuItem, PageHead, Segmented, Select, StatusBar } from "../shell";
import type { AppState } from "../state";

// Tailwind reads class names as whole words, so each width is written out.
const SPAN: Record<number, string> = { 3: "col-span-3", 4: "col-span-4", 6: "col-span-6", 8: "col-span-8", 12: "col-span-12" };

export default function Dashboards(props: { app: AppState }) {
  const app = props.app;
  const [text, setText] = createSignal("");
  const [adding, setAdding] = createSignal(false);
  const [naming, setNaming] = createSignal(false);
  const tiles = () => app.dashboard().tiles.filter((tile) => tile.name.toLowerCase().includes(text().toLowerCase()));

  return (
    <>
      <PageHead
        app={app}
        page="Dashboards"
        big={app.dashboard().name}
        right={
          <>
            <Button outline onClick={() => setAdding(true)}>
              <Glyph name="plus" />
              Add a panel
            </Button>
            <Menu
              button={(toggle, open) => (
                <Button quiet pressed={open() ? true : undefined} onClick={toggle}>
                  All dashboards
                  <Glyph name="down" class="opacity-60" />
                </Button>
              )}
            >
              {(close) => (
                <>
                  <For each={app.dashboards()}>
                    {(one) => (
                      <MenuItem
                        checked={one.id === app.dashboard().id}
                        onClick={() => {
                          app.setDashboardId(one.id);
                          close();
                        }}
                      >
                        {one.name}
                      </MenuItem>
                    )}
                  </For>
                  <div class="mt-1.5 border-t border-fg/15 pt-1.5">
                    <MenuItem
                      glyph="plus"
                      onClick={() => {
                        setNaming(true);
                        close();
                      }}
                    >
                      New dashboard
                    </MenuItem>
                  </div>
                </>
              )}
            </Menu>
          </>
        }
      >
        <FilterBar placeholder="Search panels by name" text={text()} onText={setText} />
      </PageHead>

      <main class="min-h-0 flex-1 overflow-y-auto">
        <Show
          when={app.dashboard().tiles.length > 0}
          fallback={
            <div class="grid h-full place-items-center px-7">
              <div class="max-w-sm text-center">
                <p class="loud text-2xl">No panels yet</p>
                <p class="mt-2 text-sm text-soft">A panel shows a number, a line or bars from your logs and spans.</p>
                <div class="mt-5 flex justify-center">
                  <Button onClick={() => setAdding(true)}>
                    <Glyph name="plus" />
                    Add a panel
                  </Button>
                </div>
              </div>
            </div>
          }
        >
          <div class="grid grid-cols-12">
            <For each={tiles()} fallback={<p class="col-span-12 px-7 py-10 text-sm text-soft">No panel has that name.</p>}>
              {(tile) => (
                <Panel
                  app={app}
                  tile={tile}
                  remove={() => {
                    app.removeTile(tile.id);
                    app.toast("Panel removed");
                  }}
                />
              )}
            </For>
          </div>
        </Show>
      </main>
      <StatusBar>
        {app.dashboard().tiles.length} {app.dashboard().tiles.length === 1 ? "panel" : "panels"}. Every panel shows the same range.
      </StatusBar>

      <Show when={adding()}>
        <NewPanel app={app} close={() => setAdding(false)} />
      </Show>
      <Show when={naming()}>
        <NewDashboard app={app} close={() => setNaming(false)} />
      </Show>
    </>
  );
}

// The panels share their edges, like the cells of a table.
function Frame(props: { span: number; name: string; source: string; remove?: () => void; children: JSX.Element }) {
  return (
    <section class={["group relative border-r border-b border-fg/15 px-7 pt-5 pb-6", SPAN[props.span]]}>
      <h2 class="label pr-8 text-sm">{props.name}</h2>
      <p class="mono mt-0.5 truncate pr-8 text-tick text-soft">{props.source}</p>
      <Show when={props.remove}>
        <div class="absolute top-3.5 right-4 opacity-0 group-focus-within:opacity-100 group-hover:opacity-100">
          <IconButton name="trash" label={`Remove the panel ${props.name}`} onClick={props.remove!} />
        </div>
      </Show>
      {props.children}
    </section>
  );
}

const usual = (values: number[]) => total(values.slice(0, DEPLOY_BIN)) / DEPLOY_BIN;

function Panel(props: { app: AppState; tile: Tile; remove?: () => void; span?: number }) {
  return (
    <Frame span={props.span ?? props.tile.span} name={props.tile.name} source={props.tile.source} remove={props.remove}>
      <Switch>
        <Match when={props.tile.kind === "stat" && props.tile}>{(tile) => <Stat app={props.app} tile={tile()} />}</Match>
        <Match when={props.tile.kind === "lines" && props.tile}>{(tile) => <Lines series={tile().series} unit={tile().unit} />}</Match>
        <Match when={props.tile.kind === "bars" && props.tile}>
          {(tile) => (
            <div class="mt-5">
              <Histogram stacks={tile().stacks} unit={tile().unit} />
            </div>
          )}
        </Match>
        <Match when={props.tile.kind === "rank" && props.tile}>
          {(tile) => (
            <div class="mt-4">
              <For each={tile().rows}>{(row) => <Rank name={row.name} amount={row.amount} part={row.part} />}</For>
            </div>
          )}
        </Match>
      </Switch>
    </Frame>
  );
}

// One number. A count is the sum over the range. A measure is its newest
// value, with how it compares with the time before the deploy.
function Stat(props: { app: AppState; tile: Extract<Tile, { kind: "stat" }> }) {
  const show = (value: number) => value.toLocaleString(undefined, { minimumFractionDigits: props.tile.digits, maximumFractionDigits: props.tile.digits });
  const value = () => (props.tile.sum ? props.app.sum(props.tile.values) : props.tile.values[props.app.range().to - 1]);
  const times = () => props.tile.values[props.app.range().to - 1] / usual(props.tile.values);
  const note = () => {
    if (props.tile.sum) return "In the range";
    return times() > 1.25 ? `${times().toFixed(1)} times the ${show(usual(props.tile.values))} before the deploy` : "About the same as before the deploy";
  };
  return (
    <>
      <p class="mt-5 flex items-baseline gap-2">
        <span class="giant text-[3.25rem]">{show(value())}</span>
        <span class="loud text-base">{props.tile.unit}</span>
      </p>
      <p class="mt-2 h-4 truncate text-xs text-soft">{note()}</p>
      <div class="mt-3 h-12">
        <Spark values={props.tile.values} compare unit={props.tile.unit} />
      </div>
    </>
  );
}

// The form for a new panel. The panel shows beside the form while it is written.
function NewPanel(props: { app: AppState; close: () => void }) {
  const [form, setForm] = createSignal<PanelForm>({ name: "", source: "Logs", measure: MEASURES.Logs[1], service: ALL_SERVICES, show: "Bars" });
  const set = (change: Partial<PanelForm>) => setForm((now) => ({ ...now, ...change }));
  const names = services.map((service) => service.name);
  // Spans are measured for one service, so "All services" is for logs only.
  const setSource = (source: string) =>
    set(source === "Logs" ? { source: "Logs", measure: MEASURES.Logs[1], service: ALL_SERVICES } : { source: "Spans", measure: MEASURES.Spans[0], service: form().service === ALL_SERVICES ? names[0] : form().service });

  const add = () => {
    props.app.addTile(buildTile(form()));
    props.app.toast("Panel added");
    props.close();
  };

  return (
    <Dialog title="Add a panel" close={props.close} wide>
      <div class="grid grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] gap-x-8">
        <div class="grid content-start gap-4">
          <Field label="Read from">
            <Segmented options={["Logs", "Spans"]} value={form().source} pick={setSource} />
          </Field>
          <Field label="Measure">
            <Select value={form().measure} options={MEASURES[form().source]} onChange={(measure) => set({ measure })} />
          </Field>
          <Field label="Of the service">
            <Select value={form().service} options={form().source === "Logs" ? [ALL_SERVICES, ...names] : names} onChange={(service) => set({ service })} />
          </Field>
          <Field label="Show as">
            <Segmented options={["Number", "Line", "Bars"]} value={form().show} pick={(show) => set({ show: show as PanelForm["show"] })} />
          </Field>
          <Field label="Name" hint="Leave it empty to use the measure and the service.">
            <Input value={form().name} onInput={(name) => set({ name })} />
          </Field>
        </div>
        <div class="grid grid-cols-12 content-start overflow-hidden rounded-xl bg-field [&>section]:border-0">
          <Panel app={props.app} tile={buildTile(form())} span={12} />
        </div>
      </div>
      <div class="mt-7 flex justify-end gap-2">
        <Button outline onClick={props.close}>
          Cancel
        </Button>
        <Button onClick={add}>Add the panel</Button>
      </div>
    </Dialog>
  );
}

function NewDashboard(props: { app: AppState; close: () => void }) {
  const [name, setName] = createSignal("");
  const [tried, setTried] = createSignal(false);
  const add = (event: SubmitEvent) => {
    event.preventDefault();
    setTried(true);
    if (name().trim() === "") return;
    props.app.addDashboard(name().trim());
    props.app.toast("Dashboard made");
    props.close();
  };
  return (
    <Dialog title="New dashboard" close={props.close}>
      <form onSubmit={add} novalidate>
        <Field label="Name" error={tried() && name().trim() === "" ? "Enter a name." : ""}>
          <Input value={name()} onInput={setName} placeholder="Payments" invalid={tried() && name().trim() === ""} focus />
        </Field>
        <div class="mt-7 flex justify-end gap-2">
          <Button outline onClick={props.close}>
            Cancel
          </Button>
          <button class="press label flex h-9 items-center rounded-lg bg-fg px-3.5 text-sm text-sky hover:bg-fg/85" type="submit">
            Make the dashboard
          </button>
        </div>
      </form>
    </Dialog>
  );
}
