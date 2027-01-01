import { For, Show, createSignal } from "solid-js";
import { DEPLOY, channels, patterns, services } from "../data";
import { LimitChart, Spark } from "../charts";
import { PatternText } from "../text";
import { WATCHES, stateOf, watchOf, watched, type Rule, type Watch } from "../rules";
import { Button, Dialog, Field, FilterBar, Firing, IconButton, Input, PageHead, ROW_HOVER, ROW_PICKED, Select, StatusBar, TABLE_HEAD, TABLE_ROW } from "../shell";
import type { AppState } from "../state";

const COLUMNS = "grid grid-cols-[4.5rem_minmax(0,1fr)_7rem_8.5rem] items-center gap-x-5";
const MINUTES = ["2", "5", "10", "30"];

export default function Alerts(props: { app: AppState }) {
  const app = props.app;
  const [pickedId, setPickedId] = createSignal(app.rules()[0].id);
  const [text, setText] = createSignal("");
  const [adding, setAdding] = createSignal(false);

  const picked = () => app.rules().find((rule) => rule.id === pickedId()) ?? app.rules()[0];
  const state = () => stateOf(picked());
  const loud = () => state().firing && !picked().muted;
  const shown = () => app.rules().filter((rule) => `${rule.title} ${rule.service}`.toLowerCase().includes(text().toLowerCase()));
  const firing = () => app.rules().filter((rule) => !rule.muted && stateOf(rule).firing).length;
  // What changed in the logs of the service the rule is on.
  const changed = () => patterns.filter((p) => p.change !== "same" && p.level !== "info" && (picked().service === "any service" ? p.change === "new" : p.service === picked().service));

  const openLogs = () => {
    app.showOnly({ levels: ["error", "warn"], services: picked().service === "any service" ? [] : [picked().service] });
    app.setCompare(true);
    app.setLogsView("Patterns");
    app.open("Logs");
  };

  return (
    <>
      <PageHead app={app} page="Alerts" big={String(firing())} unit="firing" note={`of ${app.rules().length} rules`} right={<Button outline onClick={() => setAdding(true)}>New rule</Button>}>
        <FilterBar placeholder="Search by rule or service" text={text()} onText={setText} />
      </PageHead>

      <div class="flex min-h-0 flex-1">
        <main class="min-w-0 flex-1 overflow-y-auto pt-3 pb-10">
          <div class={[COLUMNS, TABLE_HEAD]}>
            <span>State</span>
            <span>Rule</span>
            <span>Now</span>
            <span>Since</span>
          </div>
          <For each={shown()} fallback={<p class="px-7 py-10 text-sm text-soft">No rule matches the search.</p>}>
            {(rule) => (
              <button class={[COLUMNS, TABLE_ROW, "min-h-16 py-3", picked().id === rule.id ? ROW_PICKED : ROW_HOVER]} onClick={() => setPickedId(rule.id)}>
                <span>
                  <Show when={!rule.muted} fallback={<span class="label text-soft">Muted</span>}>
                    <Show when={stateOf(rule).firing} fallback={<span class="text-soft">OK</span>}>
                      <Firing>Firing</Firing>
                    </Show>
                  </Show>
                </span>
                <span class="min-w-0">
                  <span class="label block text-sm">{rule.title}</span>
                  <span class="text-soft">
                    {rule.service}, to {rule.notify}
                  </span>
                </span>
                <span class="mono">{stateOf(rule).now}</span>
                <span class="text-soft">{stateOf(rule).since}</span>
              </button>
            )}
          </For>
        </main>

        <aside class="w-[32rem] shrink-0 overflow-y-auto border-l border-fg/15">
          <div data-sky={loud() ? "red" : "bone"} class="px-7 pt-6 pb-7 transition-colors duration-200">
            <div class="flex items-center justify-between">
              <p class="label text-sm">{picked().muted ? `Muted for 1 hour. ${state().since}.` : state().since}</p>
              <IconButton
                name="trash"
                label="Remove this rule"
                onClick={() => {
                  app.removeRule(picked().id);
                  app.toast("Rule removed");
                }}
              />
            </div>
            <h2 class="giant mt-2 text-[2.5rem]">{picked().title}</h2>
            <p class="mt-3 text-sm">
              On {picked().service}. It tells {picked().notify}.
            </p>

            <Show when={picked().watch}>
              {(watch) => (
                <>
                  <p class="label mt-7 text-sm">{watchOf(watch()).name}</p>
                  <LimitChart values={watched(watch(), picked().service)} limit={picked().limit!} unit={watchOf(watch()).unit} firedAt={state().firedAt} />
                </>
              )}
            </Show>
          </div>

          <div class="px-7 pt-6 pb-12">
            <Show when={state().firing && changed().length > 0} fallback={<p class="text-sm text-soft">{state().firing ? "No pattern changed with it." : "This rule is not firing."}</p>}>
              <h3 class="label text-sm">Changed since deploy {DEPLOY.version}</h3>
              <div class="mt-2">
                <For each={changed()}>
                  {(p) => (
                    <div class="grid min-h-12 grid-cols-[3.5rem_minmax(0,1fr)_9rem_3rem] items-stretch gap-x-4 border-b border-fg/15 text-xs">
                      <span class="label self-center text-sm">{p.factor}</span>
                      <span class="self-center truncate">
                        <PatternText text={p.text} />
                      </span>
                      <Spark values={p.series} compare />
                      <span class="mono self-center text-right font-semibold">{app.sum(p.series).toLocaleString()}</span>
                    </div>
                  )}
                </For>
              </div>
            </Show>
            <div class="mt-6 flex flex-wrap gap-2">
              <Show when={state().firing}>
                <Button onClick={openLogs}>Compare patterns in Logs</Button>
              </Show>
              <Button
                outline
                onClick={() => {
                  app.toast(picked().muted ? "Rule is on again" : "Muted for 1 hour");
                  app.toggleMute(picked().id);
                }}
              >
                {picked().muted ? "Stop the mute" : "Mute for 1 hour"}
              </Button>
            </div>
          </div>
        </aside>
      </div>
      <StatusBar>Click a rule to see its chart and what changed with it.</StatusBar>

      <Show when={adding()}>
        <NewRule
          app={app}
          close={() => setAdding(false)}
          added={(id) => {
            setPickedId(id);
            setAdding(false);
          }}
        />
      </Show>
    </>
  );
}

let made = 0;

// The form for a new rule. The chart shows the rule against the last 2 hours
// while it is written.
function NewRule(props: { app: AppState; close: () => void; added: (id: string) => void }) {
  const [watch, setWatch] = createSignal<Watch>("errors");
  const [service, setService] = createSignal("sidekiq");
  const [limit, setLimit] = createSignal(String(watchOf("errors").limit));
  const [minutes, setMinutes] = createSignal("5");
  const [notify, setNotify] = createSignal(channels[0].name);

  const limitNumber = () => Number(limit());
  const valid = () => limit().trim() !== "" && Number.isFinite(limitNumber()) && limitNumber() > 0;
  const rule = (): Rule => ({
    id: `made-${made}`,
    title: watchOf(watch()).title(limitNumber(), Number(minutes())),
    service: service(),
    notify: notify(),
    muted: false,
    watch: watch(),
    limit: limitNumber(),
    minutes: Number(minutes()),
  });
  const preview = () => stateOf(rule());

  const pickWatch = (name: string) => {
    const next = WATCHES.find((one) => one.name === name)!;
    setWatch(next.id);
    setLimit(String(next.limit));
  };
  const save = () => {
    if (!valid()) return;
    const next = rule();
    made++;
    props.app.addRule(next);
    props.app.toast("Rule added");
    props.added(next.id);
  };

  return (
    <Dialog title="New rule" close={props.close} wide>
      <div class="grid grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] gap-x-8">
        <div class="grid content-start gap-4">
          <Field label="Watch">
            <Select value={watchOf(watch()).name} options={WATCHES.map((one) => one.name)} onChange={pickWatch} />
          </Field>
          <Field label="On the service">
            <Select value={service()} options={services.map((one) => one.name)} onChange={setService} />
          </Field>
          <div class="grid grid-cols-2 gap-3">
            <Field label={`Fire above, in${watchOf(watch()).unit === "x" ? " times the usual" : watchOf(watch()).unit}`} error={valid() ? "" : "Enter a number above 0."}>
              <Input mono value={limit()} onInput={setLimit} invalid={!valid()} />
            </Field>
            <Field label="For this many minutes">
              <Select value={minutes()} options={MINUTES} onChange={setMinutes} />
            </Field>
          </div>
          <Field label="Tell">
            <Select value={notify()} options={channels.map((channel) => channel.name)} onChange={setNotify} />
          </Field>
        </div>

        <div data-sky={valid() && preview().firing ? "red" : "bone"} class={["rounded-xl px-5 pt-4 pb-5 transition-colors duration-200", { "bg-field": !(valid() && preview().firing) }]}>
          <Show when={valid()} fallback={<p class="text-sm text-soft">The chart shows when the limit is a number.</p>}>
            <p class="label text-sm">{preview().firing ? `It would be firing now. ${preview().since}.` : `It would not be firing now. ${preview().since}.`}</p>
            <p class="loud mt-1.5 text-lg">{rule().title}</p>
            <LimitChart values={watched(watch(), service())} limit={limitNumber()} unit={watchOf(watch()).unit} firedAt={preview().firedAt} />
          </Show>
        </div>
      </div>
      <div class="mt-7 flex justify-end gap-2">
        <Button outline onClick={props.close}>
          Cancel
        </Button>
        <Button onClick={save}>Add the rule</Button>
      </div>
    </Dialog>
  );
}
