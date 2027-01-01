import { For, Show, createMemo, createSignal } from "solid-js";
import { spansOf, traces, type Span, type Trace } from "../data";
import { Aside, Chip, Facts, FilterBar, Glyph, PageHead, ROW_HOVER, ROW_PICKED, STICKY_BAR, STICKY_HEAD, Section, Segmented, StatusBar, TABLE_HEAD, TABLE_ROW, Toggle } from "../shell";
import type { AppState } from "../state";

const TRACE_COLUMNS = "grid grid-cols-[11rem_minmax(0,1fr)_minmax(8rem,16rem)_3.5rem_3.5rem] gap-x-5";
const SPAN_COLUMNS = "grid grid-cols-[minmax(0,21rem)_minmax(0,1fr)] gap-x-5";
// A faint line at each quarter of the trace, behind the span bars.
const QUARTERS = "bg-[linear-gradient(to_right,rgb(20_5_7/0.1)_1px,transparent_1px)] bg-[length:25%_100%]";

const spanCount = (spans: Span[]) => spans.reduce((sum, span) => sum + (span.times ?? 1), 0);
const lengthOf = (spans: Span[]) => Math.max(...spans.map((span) => span.start + span.ms));
const servicesIn = (spans: Span[]) => new Set(spans.map((span) => span.service)).size;

export default function Traces(props: { app: AppState }) {
  const app = props.app;
  const [conversation, setConversation] = createSignal(false); // the filter "conversation.id is 88213"
  const [view, setView] = createSignal("List");
  const [text, setText] = createSignal("");
  const [failedOnly, setFailedOnly] = createSignal(false);

  // A search for one id covers all the time the engine keeps, not only the range.
  const shown = () =>
    traces.filter((trace) => {
      if (conversation() ? trace.conversation !== "88213" : trace.bin < app.range().from || trace.bin >= app.range().to) return false;
      if (failedOnly() && trace.errors === 0) return false;
      return `${trace.service} ${trace.name} ${trace.id}`.toLowerCase().includes(text().toLowerCase());
    });
  const slowest = () => Math.max(1, ...shown().map((trace) => trace.ms));
  const failed = () => shown().filter((trace) => trace.errors > 0).length;
  const open = createMemo(() => traces.find((trace) => trace.id === app.openTrace()));
  const openSpans = () => spansOf(open()!);

  return (
    <>
      <PageHead
        app={app}
        page="Traces"
        big={open() ? lengthOf(openSpans()).toLocaleString() : String(shown().length)}
        unit={open() ? "ms" : shown().length === 1 ? "trace" : "traces"}
        note={open() ? `${spanCount(openSpans())} spans in ${servicesIn(openSpans())} services, ${open()!.errors} failed` : `${failed()} with a failed span`}
      >
        <FilterBar placeholder="Search by service, span name or trace id" text={text()} onText={setText}>
          <Show when={conversation()}>
            <Chip
              name="conversation.id"
              value="88213"
              remove={() => {
                setConversation(false);
                setView("List");
              }}
            />
          </Show>
        </FilterBar>
      </PageHead>

      <Show
        when={open()}
        fallback={
          <>
            <main class="min-h-0 flex-1 overflow-y-auto pb-10">
              <div class={STICKY_BAR}>
                <Segmented options={["List", "Timeline"]} value={view()} pick={setView} disabled={conversation() ? undefined : "Timeline"} />
                <Show when={view() === "List"}>
                  <Toggle on={failedOnly()} set={setFailedOnly}>
                    Only with a failed span
                  </Toggle>
                </Show>
                <Show when={!conversation()}>
                  <p class="ml-auto text-sm text-soft">
                    A timeline needs a search for one id.{" "}
                    <button class="label text-fg underline decoration-fg/40 underline-offset-4 hover:decoration-fg" onClick={() => setConversation(true)}>
                      Try conversation.id 88213
                    </button>
                  </p>
                </Show>
              </div>

              <Show when={view() === "List"} fallback={<Timeline open={app.setOpenTrace} />}>
                <div class={[TRACE_COLUMNS, TABLE_HEAD, STICKY_HEAD]}>
                  <span>Started, newest first</span>
                  <span>First span</span>
                  <span>Duration</span>
                  <span class="text-right">Spans</span>
                  <span class="text-right">Failed</span>
                </div>
                <For each={shown()} fallback={<p class="px-7 py-10 text-sm text-soft">No trace matches. Remove a filter, or pick a longer range.</p>}>
                  {(trace) => (
                    <button class={[TRACE_COLUMNS, TABLE_ROW, "h-13 items-center", ROW_HOVER]} onClick={() => app.setOpenTrace(trace.id)}>
                      <span class="mono text-soft">{trace.at}</span>
                      <span class="min-w-0">
                        <span class="mono block truncate">{trace.name}</span>
                        <span class="text-soft">{trace.service}</span>
                      </span>
                      <span class="flex items-center gap-3">
                        <span class="h-1.5 flex-1 rounded-full bg-fg/12">
                          <span class="block h-full rounded-full bg-fg" style={{ width: `max(3px, ${(trace.ms / slowest()) * 100}%)` }} />
                        </span>
                        <span class="mono w-16 text-right">{trace.ms.toLocaleString()} ms</span>
                      </span>
                      <span class="mono text-right">{trace.spans}</span>
                      <span class="mono flex items-center justify-end gap-1.5">
                        <Show when={trace.errors > 0} fallback={<span class="text-soft">0</span>}>
                          <span class="size-2 rounded-[2px] bg-dead" />
                          <span class="font-semibold">{trace.errors}</span>
                        </Show>
                      </span>
                    </button>
                  )}
                </For>
              </Show>
            </main>
            <StatusBar>
              <Show when={view() === "List"} fallback="3 traces, 38 spans and 9 lines with conversation.id 88213. Click a step to open its trace.">
                Click a trace to see its spans.
              </Show>
            </StatusBar>
          </>
        }
      >
        {(trace) => <Waterfall trace={trace()} back={() => app.setOpenTrace(null)} />}
      </Show>
    </>
  );
}

function Waterfall(props: { trace: Trace; back: () => void }) {
  const spans = () => spansOf(props.trace);
  const length = () => lengthOf(spans());
  const [pickedAt, setPickedAt] = createSignal(-1);
  // Without a pick, the failed span shows, or the first span.
  const picked = () => spans()[pickedAt()] ?? spans().find((span) => span.failed) ?? spans()[0];
  return (
    <div class="flex min-h-0 flex-1">
      <main class="min-w-0 flex-1 overflow-y-auto pb-10">
        <div class="flex h-15 items-center gap-4 px-7">
          <button class="press label -ml-2 flex h-8 items-center gap-1 rounded-lg pr-3 pl-1.5 text-sm hover:bg-field" onClick={() => props.back()}>
            <Glyph name="left" />
            Traces
          </button>
          <span class="mono min-w-0 truncate text-xs">{props.trace.name}</span>
          <span class="mono ml-auto shrink-0 text-xs text-soft">
            {props.trace.at}, id {props.trace.id}
          </span>
        </div>

        <div class={[SPAN_COLUMNS, TABLE_HEAD, "sticky top-0 z-10 bg-sky"]}>
          <span>Span</span>
          <span class="mono flex justify-between text-tick">
            <span>0 ms</span>
            <span>{Math.round(length() / 2).toLocaleString()} ms</span>
            <span>{length().toLocaleString()} ms</span>
          </span>
        </div>

        <For each={spans()}>
          {(span, i) => (
            <>
              <button class={[SPAN_COLUMNS, TABLE_ROW, "h-12 items-center", picked() === span ? ROW_PICKED : ROW_HOVER]} onClick={() => setPickedAt(i())}>
                <span class="min-w-0" style={{ "padding-left": `${span.depth * 1.25}rem` }}>
                  <span class="flex items-center gap-2">
                    <span class="mono truncate">{span.name}</span>
                    <Show when={span.times}>
                      <span class="label shrink-0 rounded bg-fg px-1.5 text-tick text-sky">{span.times} times</span>
                    </Show>
                  </span>
                  <span class="text-soft">{span.service}</span>
                </span>
                <span class={["relative h-full", QUARTERS]}>
                  <Show when={span.usual}>
                    <span class="absolute inset-y-3 rounded-[3px] border border-dashed border-fg/70" style={{ left: `${(span.start / length()) * 100}%`, width: `${(span.usual! / length()) * 100}%` }} />
                  </Show>
                  <span
                    class={["absolute inset-y-4 rounded-[3px]", span.failed ? "bg-dead" : "bg-fg", { "opacity-50": !!span.usual }]}
                    style={{ left: `${(span.start / length()) * 100}%`, width: `max(3px, ${(span.ms / length()) * 100}%)` }}
                  />
                  <span
                    class="mono absolute top-1/2 -translate-y-1/2 text-tick whitespace-nowrap"
                    style={
                      span.start + span.ms > length() * 0.7
                        ? { right: `calc(${100 - (span.start / length()) * 100}% + 0.5rem)` }
                        : { left: `calc(${((span.start + span.ms) / length()) * 100}% + 0.5rem)` }
                    }
                  >
                    <Show when={span.status}>
                      <span class={{ "font-semibold": span.failed }}>{span.status} </span>
                    </Show>
                    {span.ms.toLocaleString()} ms
                    <Show when={span.usual}>
                      <span class="ml-2 text-soft">usually {span.usual} ms</span>
                    </Show>
                  </span>
                </span>
              </button>
              <Show when={span.line}>
                <p class={[SPAN_COLUMNS, "items-center border-b border-fg/10 px-7 py-2.5 text-xs"]}>
                  <span class="text-right text-soft">1 line in this span</span>
                  <span class="mono border-l-2 border-dead pl-3 leading-relaxed break-words">{span.line}</span>
                </p>
              </Show>
            </>
          )}
        </For>
      </main>

      <Aside>
        <p class="text-xs text-soft">{picked().service}</p>
        <p class="mono mt-2 text-sm font-semibold break-words">{picked().name}</p>
        <p class="mt-4 flex items-baseline gap-2.5">
          <span class="giant text-[2.75rem]">{picked().ms.toLocaleString()}</span>
          <span class="loud text-xl">ms</span>
          <span class="ml-1.5 text-sm text-soft">starts at {picked().start.toLocaleString()} ms</span>
        </p>
        <Show when={picked().usual}>
          <p class="mt-4 rounded-lg border border-dashed border-fg/40 p-3 text-sm">
            This span usually takes {picked().usual} ms in this endpoint. The dashed box in the chart shows that length.
          </p>
        </Show>
        <Show when={picked().times}>
          <p class="mt-4 rounded-lg bg-field p-3 text-sm">
            {picked().times} spans with the same statement, shown as one row. Together they took {picked().ms.toLocaleString()} ms.
          </p>
        </Show>
        <Section title="Fields">
          <Facts facts={picked().facts} />
        </Section>
        <Show when={picked().line}>
          <Section title="Lines in this span">
            <p class="mono border-l-2 border-dead pl-3 text-xs leading-relaxed break-words">{picked().line}</p>
          </Section>
        </Show>
      </Aside>
    </div>
  );
}

const LANES = ["web", "sidekiq", "cable", "graph.facebook.com"];
const LANE_COLUMNS = "grid grid-cols-[6.5rem_minmax(0,1fr)] px-7";

interface Step {
  trace: string;
  at: string;
  lane: number;
  from?: number; // the lane that caused this step
  name: string;
  note: string;
  status?: string;
  ms?: number;
  failed?: boolean;
}

type Entry = { day: string } | { gap: string } | Step;

const entries: Entry[] = [
  { day: "Yesterday" },
  { trace: "8f2c41d09a7be6c1", at: "13:58:02.118", lane: 0, name: "POST /webhooks/whatsapp", note: "Message 5120931 comes in", status: "200", ms: 12 },
  { trace: "8f2c41d09a7be6c1", at: "13:58:02.131", lane: 1, from: 0, name: "WhatsappEventsJob", note: "Saves the message", ms: 48 },
  { trace: "8f2c41d09a7be6c1", at: "13:58:02.180", lane: 2, from: 1, name: "message.created", note: "Sent to 3 agents" },
  { gap: "24 h 4 min with no spans and no lines" },
  { day: "Today" },
  { trace: "c71e05ab33f9d210", at: "14:02:11.204", lane: 0, name: "POST …/88213/messages", note: "User 3107 sends message 5124410", status: "201", ms: 84 },
  { trace: "c71e05ab33f9d210", at: "14:02:11.310", lane: 1, from: 0, name: "SendReplyJob", note: "Try 1", ms: 231 },
  { trace: "c71e05ab33f9d210", at: "14:02:11.318", lane: 3, from: 1, name: "POST …/104552/messages", note: "(#131047) Re-engagement message", status: "400", ms: 212, failed: true },
  { trace: "c71e05ab33f9d210", at: "14:02:11.540", lane: 2, from: 1, name: "message.updated", note: "status=failed" },
  { trace: "02ab9d7710cc4e58", at: "14:02:40.902", lane: 0, name: "POST …/5124410/retry", note: "User 3107 retries", status: "200", ms: 31 },
  { trace: "02ab9d7710cc4e58", at: "14:02:40.951", lane: 1, from: 0, name: "SendReplyJob", note: "Try 2", ms: 205 },
  { trace: "02ab9d7710cc4e58", at: "14:02:40.960", lane: 3, from: 1, name: "POST …/104552/messages", note: "(#131047) Re-engagement message", status: "400", ms: 198, failed: true },
];

// Every span and line with the id, in time order, with one lane for each service.
function Timeline(props: { open: (trace: string) => void }) {
  return (
    <>
      <div class={[LANE_COLUMNS, STICKY_HEAD, "label border-b border-fg/20 py-2 text-xs text-soft"]}>
        <span>Time</span>
        <div class="grid grid-cols-4">
          <For each={LANES}>{(lane) => <span class="pl-3">{lane}</span>}</For>
        </div>
      </div>

      <For each={entries}>
        {(entry) => (
          <div class={LANE_COLUMNS}>
            <Show when={"at" in entry} fallback={<span class="label pt-5 pb-1 text-sm">{"day" in entry ? entry.day : ""}</span>}>
              <span class="mono self-center text-xs text-soft">{(entry as Step).at}</span>
            </Show>

            <div class="relative grid grid-cols-4">
              <For each={LANES}>{(_, lane) => <span class="row-start-1 border-l border-fg/15" style={{ "grid-column-start": lane() + 1 }} />}</For>
              <Show when={"gap" in entry}>
                <p class="col-span-4 col-start-1 row-start-1 my-3 border-y border-dashed border-fg/30 bg-sky py-2.5 pl-3 text-xs text-soft">{(entry as { gap: string }).gap}</p>
              </Show>
              <Show when={"at" in entry}>
                <StepBlock step={entry as Step} open={() => props.open((entry as Step).trace)} />
              </Show>
            </div>
          </div>
        )}
      </For>
    </>
  );
}

function StepBlock(props: { step: Step; open: () => void }) {
  const from = () => props.step.from ?? props.step.lane;
  const left = () => Math.min(from(), props.step.lane);
  const width = () => Math.abs(from() - props.step.lane);
  return (
    <>
      <Show when={width() > 0}>
        <span class="absolute top-1/2 h-px bg-fg/40" style={{ left: `${left() * 25}%`, width: `${width() * 25}%` }} aria-hidden="true" />
      </Show>
      <button
        class={[
          "press relative row-start-1 my-1 -ml-px rounded-r-lg border-l-2 py-2 pr-3 pl-3 text-left text-xs",
          props.step.failed ? "border-dead bg-dead/15 hover:bg-dead/25" : "border-fg bg-field hover:bg-fg/15",
        ]}
        style={{ "grid-column-start": props.step.lane + 1 }}
        onClick={() => props.open()}
      >
        <span class="mono flex items-baseline justify-between gap-3">
          <span class="truncate">{props.step.name}</span>
          <span class="shrink-0 text-tick">
            <Show when={props.step.status}>
              <span class={{ "font-semibold": props.step.failed }}>{props.step.status} </span>
            </Show>
            <Show when={props.step.ms}>{props.step.ms} ms</Show>
          </span>
        </span>
        <span class={["mt-1 block", { "text-soft": !props.step.failed }]}>{props.step.note}</span>
      </button>
    </>
  );
}
