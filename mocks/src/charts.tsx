import { For, Show, createSignal } from "solid-js";
import type { JSX } from "@solidjs/web";
import { DEPLOY, DEPLOY_BIN, againstUsual, binClock, type Pattern } from "./data";
import { useRange, type Range } from "./state";

// What a chart needs to draw only the part of the 2 hours that is in range.
function useWindow() {
  const range = useRange();
  const size = () => range().to - range().from;
  return {
    size,
    first: () => range().from,
    cut: <T,>(values: T[]) => values.slice(range().from, range().to),
    clock: (i: number) => binClock(range().from + i),
    beforeDeploy: (i: number) => range().from + i < DEPLOY_BIN,
    // Where the deploy is, from 0 at the left edge to 1 at the right edge.
    deploy: () => (DEPLOY_BIN - range().from) / size(),
  };
}

// The bar under the pointer, or -1. A range can shrink while the pointer is on
// the chart, so a bar that is no longer there counts as none.
function useHover(size: () => number) {
  const [at, setAt] = createSignal(-1);
  return [() => (at() < size() ? at() : -1), setAt] as const;
}

function Tip(props: { at: number; of: number; children: JSX.Element }) {
  const where = () => (props.at + 0.5) / props.of;
  return (
    <div
      class={[
        "mono pointer-events-none absolute bottom-full z-20 mb-2 rounded-lg bg-fg px-2.5 py-1.5 text-tick whitespace-nowrap text-sky",
        where() < 0.15 ? "" : where() > 0.85 ? "-translate-x-full" : "-translate-x-1/2",
      ]}
      style={{ left: `${where() * 100}%` }}
    >
      {props.children}
    </div>
  );
}

function TimeAxis() {
  const win = useWindow();
  return (
    <div class="mono relative mt-1.5 h-4 text-tick text-soft">
      <For each={[0, 1, 2, 3, 4]}>
        {(step) => (
          <span class={["absolute", { "-translate-x-1/2": step > 0 && step < 4, "-translate-x-full": step === 4 }]} style={{ left: `${step * 25}%` }}>
            {win.clock(Math.round((win.size() * step) / 4))}
          </span>
        )}
      </For>
    </div>
  );
}

// A thin line at the moment of the deploy. A deploy is an event, not a
// failure, so it is not red. With `named`, a flag above the plot names it.
function DeployFlag(props: { named?: boolean }) {
  const win = useWindow();
  return (
    <Show when={win.deploy() >= 0 && win.deploy() < 1}>
      <div class="pointer-events-none absolute inset-y-0 w-px bg-fg" style={{ left: `${win.deploy() * 100}%` }}>
        <Show when={props.named}>
          <span class={["mono absolute bottom-full rounded-t bg-fg px-1.5 text-tick whitespace-nowrap text-sky", win.deploy() < 0.06 ? "left-0" : "left-1/2 -translate-x-1/2"]}>
            {DEPLOY.version}
          </span>
        </Show>
      </div>
    </Show>
  );
}

// The next round number above a value, so the top grid line has a short label.
function roundUp(value: number): number {
  const unit = 10 ** Math.floor(Math.log10(Math.max(1, value)));
  return [1, 2, 5, 10].map((step) => step * unit).find((top) => top >= value)!;
}

const short = (value: number) => (value >= 1000 ? `${value / 1000}k` : String(value));

function GridLines(props: { top: number; side: "left" | "right" }) {
  return (
    <For each={[1, 0.5]}>
      {(part) => (
        <div class="absolute inset-x-0 border-t border-fg/10" style={{ top: `${(1 - part) * 100}%` }}>
          <span class={["mono absolute -translate-y-1/2 text-tick text-soft", props.side === "right" ? "left-full pl-2" : "right-full pr-2"]}>{short(props.top * part)}</span>
        </div>
      )}
    </For>
  );
}

export interface Stack {
  name: string;
  tone: string; // the class that fills its bars
  values: number[];
}

// Counts over time, stacked. The first stack lies on the base line. With
// `zoom`, a drag across the plot picks a shorter range.
export function Histogram(props: { stacks: Stack[]; unit: string; zoom?: (range: Range) => void }) {
  const win = useWindow();
  const [hover, setHover] = useHover(win.size);
  const [drag, setDrag] = createSignal<{ from: number; to: number } | null>(null);
  const sums = () => win.cut(props.stacks[0]?.values ?? []).map((_, i) => props.stacks.reduce((sum, s) => sum + s.values[win.first() + i], 0));
  const top = () => roundUp(Math.max(1, ...sums()));
  const picked = () => {
    const one = drag();
    return one ? { from: Math.min(one.from, one.to), to: Math.max(one.from, one.to) } : null;
  };

  const binAt = (event: PointerEvent) => {
    const box = (event.currentTarget as HTMLElement).getBoundingClientRect();
    return Math.min(win.size() - 1, Math.max(0, Math.floor(((event.clientX - box.left) / box.width) * win.size())));
  };
  const onDown = (event: PointerEvent) => {
    if (!props.zoom) return;
    (event.currentTarget as HTMLElement).setPointerCapture(event.pointerId);
    setDrag({ from: binAt(event), to: binAt(event) });
  };
  const onMove = (event: PointerEvent) => {
    setHover(binAt(event));
    if (drag()) setDrag({ from: drag()!.from, to: binAt(event) });
  };
  const onUp = () => {
    const one = picked();
    setDrag(null);
    setHover(-1);
    // A click, or a drag over less than 6 minutes, is not a zoom.
    if (one && one.to - one.from >= 2) props.zoom?.({ from: win.first() + one.from, to: win.first() + one.to + 1 });
  };

  return (
    <div>
      <div class="flex h-5 items-center gap-4 text-xs text-soft">
        <For each={props.stacks}>
          {(stack) => (
            <span class="flex items-center gap-1.5">
              <span class={["size-2 rounded-[2px]", stack.tone]} />
              {stack.name}
            </span>
          )}
        </For>
        <span class="ml-auto">
          {props.unit}
          <Show when={props.zoom}>. Drag to zoom.</Show>
        </span>
      </div>

      <div class="mt-7 pr-10">
        <div
          class={["relative h-32 touch-none border-b border-fg/30 select-none", { "cursor-crosshair": !!props.zoom }]}
          onPointerDown={onDown}
          onPointerMove={onMove}
          onPointerUp={onUp}
          onPointerCancel={() => setDrag(null)}
          onPointerLeave={() => setHover(-1)}
        >
          <GridLines top={top()} side="right" />
          <Show when={hover() >= 0 && !drag()}>
            <div class="absolute inset-y-0 bg-fg/8" style={{ left: `${(hover() / win.size()) * 100}%`, width: `${100 / win.size()}%` }} />
          </Show>
          <div class="absolute inset-0 flex items-end gap-0.5">
            <For each={sums()}>
              {(_, i) => (
                <div class="flex h-full flex-1 flex-col-reverse gap-px">
                  <For each={props.stacks}>
                    {(stack) => (
                      <Show when={stack.values[win.first() + i()] > 0}>
                        <div class={["w-full last:rounded-t-[2px]", stack.tone]} style={{ height: `max(1px, ${(stack.values[win.first() + i()] / top()) * 100}%)` }} />
                      </Show>
                    )}
                  </For>
                </div>
              )}
            </For>
          </div>
          <DeployFlag named />
          <Show when={picked()}>
            {(one) => (
              <div
                class="absolute inset-y-0 border-x border-fg bg-fg/15"
                style={{ left: `${(one().from / win.size()) * 100}%`, width: `${((one().to - one().from + 1) / win.size()) * 100}%` }}
              >
                <span class="mono absolute bottom-full left-1/2 mb-2 -translate-x-1/2 rounded-lg bg-fg px-2.5 py-1.5 text-tick whitespace-nowrap text-sky">
                  {win.clock(one().from)} to {win.clock(one().to + 1)}
                </span>
              </div>
            )}
          </Show>
          <Show when={hover() >= 0 && !drag()}>
            <Tip at={hover()} of={win.size()}>
              <span class="text-sky/60">
                {win.clock(hover())} to {win.clock(hover() + 1)}
              </span>
              <For each={props.stacks}>
                {(stack) => (
                  <span class="mt-1 flex items-center gap-1.5">
                    <span class={["size-2 rounded-[2px] outline outline-sky/30", stack.tone]} />
                    {stack.name}
                    <span class="ml-auto pl-5">{stack.values[win.first() + hover()].toLocaleString()}</span>
                  </span>
                )}
              </For>
            </Tip>
          </Show>
        </div>
        <TimeAxis />
      </div>
    </div>
  );
}

// One small bar chart for a table row. Every row shares the same range, so
// the deploy falls at the same place in each of them.
export function Spark(props: { values: number[]; compare: boolean; unit?: string }) {
  const win = useWindow();
  const [hover, setHover] = useHover(win.size);
  const max = () => Math.max(1, ...win.cut(props.values));
  return (
    <div class="relative h-full min-h-8" onMouseLeave={() => setHover(-1)}>
      <div class="absolute inset-x-0 inset-y-2 flex items-end gap-px">
        <For each={win.cut(props.values)}>
          {(value, i) => (
            <div class="flex h-full flex-1 items-end" onMouseEnter={() => setHover(i())}>
              <div
                class={["w-full rounded-t-[1px]", props.compare && win.beforeDeploy(i()) ? "bg-fg/30" : "bg-fg", { "opacity-35": hover() >= 0 && hover() !== i() }]}
                style={{ height: value === 0 ? "0" : `max(2px, ${(value / max()) * 100}%)` }}
              />
            </div>
          )}
        </For>
      </div>
      <Show when={props.compare}>
        <DeployFlag />
      </Show>
      <Show when={hover() >= 0}>
        <Tip at={hover()} of={win.size()}>
          <span class="text-sky/60">{win.clock(hover())}</span> {win.cut(props.values)[hover()].toLocaleString()} {props.unit ?? "lines"}
        </Tip>
      </Show>
    </div>
  );
}

// A small line for a number in a table. The dot is the newest value. The
// bottom of the box is zero, so a steady series looks steady.
export function Trend(props: { values: number[] }) {
  const win = useWindow();
  const points = () => {
    const values = win.cut(props.values);
    const high = Math.max(...values);
    return values.map((v, i) => ({ x: (i / (values.length - 1)) * 100, y: 92 - (v / high) * 80 }));
  };
  return (
    <span class="relative block h-6 w-16 shrink-0">
      <svg class="absolute inset-0 size-full overflow-visible" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        <path
          d={points()
            .map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)} ${p.y.toFixed(1)}`)
            .join(" ")}
          fill="none"
          stroke="currentColor"
          stroke-width="1.5"
          stroke-linejoin="round"
          vector-effect="non-scaling-stroke"
        />
      </svg>
      <span class="absolute right-0 size-1.5 translate-x-1/2 -translate-y-1/2 rounded-full bg-fg" style={{ top: `${points()[points().length - 1].y}%` }} />
    </span>
  );
}

const HEAT_STEPS = [
  { upTo: 1.5, mix: 0, name: "usual" },
  { upTo: 3, mix: 30, name: "2x" },
  { upTo: 5, mix: 55, name: "4x" },
  { upTo: 8, mix: 78, name: "6x" },
  { upTo: Infinity, mix: 100, name: "8x or more" },
];

const heatTint = (mix: number) => `color-mix(in oklab, var(--field), var(--fg) ${mix}%)`;
const heatStep = (ratio: number) => HEAT_STEPS.find((step) => ratio < step.upTo) ?? HEAT_STEPS[HEAT_STEPS.length - 1];

function heatText(patterns: Pattern[], ratio: number): string {
  if (patterns.length === 0) return "no lines";
  return Number.isFinite(ratio) ? `${ratio.toFixed(1)}x usual` : "new, no usual rate";
}

export function HeatLegend() {
  return (
    <span class="flex items-center gap-3 text-xs text-soft">
      <For each={HEAT_STEPS}>
        {(step) => (
          <span class="flex items-center gap-1.5">
            <span class="size-2.5 rounded-[2px]" style={{ background: heatTint(step.mix) }} />
            {step.name}
          </span>
        )}
      </For>
    </span>
  );
}

// One cell for each 2 minutes. A darker cell is further above the usual rate.
export function Heat(props: { patterns: Pattern[]; tall?: boolean }) {
  const win = useWindow();
  const [hover, setHover] = useHover(win.size);
  const ratio = (i: number) => Math.max(0, ...props.patterns.map((p) => againstUsual(p, win.first() + i)));
  return (
    <div
      class={["relative grid gap-0.5", props.tall ? "h-6" : "h-3.5"]}
      style={{ "grid-template-columns": `repeat(${win.size()}, minmax(0, 1fr))` }}
      onMouseLeave={() => setHover(-1)}
    >
      <For each={Array.from({ length: win.size() }, (_, i) => ratio(i))}>
        {(value, i) => (
          <span
            class={["rounded-[2px]", { "outline-2 outline-offset-1 outline-fg": hover() === i() }]}
            style={{ background: heatTint(heatStep(value).mix) }}
            onMouseEnter={() => setHover(i())}
          />
        )}
      </For>
      <Show when={hover() >= 0}>
        <Tip at={hover()} of={win.size()}>
          <span class="text-sky/60">{win.clock(hover())}</span> {heatText(props.patterns, ratio(hover()))}
        </Tip>
      </Show>
    </div>
  );
}

// A share of the whole, as a thin bar with its number.
export function Share(props: { value: string; share: number }) {
  return (
    <div class="grid h-6 grid-cols-[minmax(0,1fr)_5rem_2.25rem] items-center gap-3 text-xs">
      <span class="mono truncate" title={props.value}>
        {props.value}
      </span>
      <span class="h-1.5 rounded-full bg-fg/12">
        <span class="block h-full rounded-full bg-fg" style={{ width: `${props.share}%` }} />
      </span>
      <span class="mono text-right">{props.share}%</span>
    </div>
  );
}

// One row of a ranked list: the name and its amount, over a bar of its size
// against the largest row.
export function Rank(props: { name: string; amount: string; part: number }) {
  return (
    <div class="py-2 text-xs">
      <p class="mono flex justify-between gap-4">
        <span class="truncate" title={props.name}>
          {props.name}
        </span>
        <span class="shrink-0">{props.amount}</span>
      </p>
      <span class="mt-1.5 block h-1.5 rounded-full bg-fg/12">
        <span class="block h-full rounded-full bg-fg" style={{ width: `max(3px, ${props.part * 100}%)` }} />
      </span>
    </div>
  );
}

const line = (points: { x: number; y: number }[]) => points.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(2)} ${p.y.toFixed(2)}`).join(" ");

// One value over time against a fixed limit. The shaded part is the time the
// rule has been firing.
export function LimitChart(props: { values: number[]; limit: number; unit: string; firedAt: number }) {
  const show = (value: number) => (props.unit === " ms" ? Math.round(value).toLocaleString() : value.toFixed(1));
  const win = useWindow();
  const [hover, setHover] = useHover(win.size);
  const values = () => win.cut(props.values);
  const top = () => Math.max(props.limit * 1.3, ...values()) * 1.08;
  const x = (i: number) => ((i + 0.5) / win.size()) * 100;
  const y = (v: number) => 100 - (v / top()) * 100;
  // A rule that is not firing has no shaded part.
  const fired = () => (props.firedAt < 0 ? 1 : Math.max(0, (props.firedAt - win.first()) / win.size()));
  return (
    <div class="mt-8">
      <div class="relative h-36 border-b border-fg/30" onMouseLeave={() => setHover(-1)}>
        <Show when={fired() < 1}>
          <div class="absolute inset-y-0 right-0 bg-fg/10" style={{ left: `${fired() * 100}%` }} />
        </Show>
        <svg class="absolute inset-0 size-full" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          <line x1="0" x2="100" y1={y(props.limit)} y2={y(props.limit)} stroke="currentColor" stroke-width="1" stroke-dasharray="3 3" vector-effect="non-scaling-stroke" />
          <path d={line(values().map((v, i) => ({ x: x(i), y: y(v) })))} fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" vector-effect="non-scaling-stroke" />
        </svg>
        <span class="mono absolute left-0 -translate-y-full pb-0.5 text-tick" style={{ top: `${y(props.limit)}%` }}>
          limit {props.limit.toLocaleString()}
          {props.unit}
        </span>
        <DeployFlag named />
        <div class="absolute inset-0 flex">
          <For each={values()}>{(_, i) => <div class="h-full flex-1" onMouseEnter={() => setHover(i())} />}</For>
        </div>
        <Show when={hover() >= 0}>
          <div class="pointer-events-none absolute inset-y-0 w-px bg-fg/50" style={{ left: `${x(hover())}%` }} />
          <div class="pointer-events-none absolute size-2.5 -translate-1/2 rounded-full bg-fg outline-2 outline-sky" style={{ left: `${x(hover())}%`, top: `${y(values()[hover()])}%` }} />
          <Tip at={hover()} of={win.size()}>
            <span class="text-sky/60">{win.clock(hover())}</span> {show(values()[hover()])}
            {props.unit}
          </Tip>
        </Show>
      </div>
      <div class="[&_span]:text-fg/70">
        <TimeAxis />
      </div>
    </div>
  );
}

const STROKE = [
  { dash: undefined, tone: "text-fg" },
  { dash: "5 4", tone: "text-fg" },
  { dash: undefined, tone: "text-fg/40" },
];

// A few series over time. Each line has its name at its right end and a
// stroke of its own, so no series depends on color.
export function Lines(props: { series: { name: string; values: number[] }[]; unit: string }) {
  const win = useWindow();
  const [hover, setHover] = useHover(win.size);
  const cut = () => props.series.map((one) => ({ name: one.name, values: win.cut(one.values) }));
  const top = () => roundUp(Math.max(...cut().flatMap((one) => one.values)));
  const x = (i: number) => ((i + 0.5) / win.size()) * 100;
  const y = (v: number) => 100 - (v / top()) * 100;
  return (
    <div class="mt-8 pr-20 pl-9">
      <div class="relative h-44 border-b border-fg/30" onMouseLeave={() => setHover(-1)}>
        <GridLines top={top()} side="left" />
        <svg class="absolute inset-0 size-full" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          <For each={cut()}>
            {(one, i) => (
              <path
                class={STROKE[i()].tone}
                d={line(one.values.map((v, k) => ({ x: x(k), y: y(v) })))}
                fill="none"
                stroke="currentColor"
                stroke-width="2"
                stroke-linejoin="round"
                stroke-dasharray={STROKE[i()].dash}
                vector-effect="non-scaling-stroke"
              />
            )}
          </For>
        </svg>
        <For each={cut()}>
          {(one) => (
            <span class="label absolute left-full -translate-y-1/2 pl-2 text-xs whitespace-nowrap" style={{ top: `${y(one.values[one.values.length - 1])}%` }}>
              {one.name}
            </span>
          )}
        </For>
        <DeployFlag named />
        <div class="absolute inset-0 flex">
          <For each={cut()[0].values}>{(_, i) => <div class="h-full flex-1" onMouseEnter={() => setHover(i())} />}</For>
        </div>
        <Show when={hover() >= 0}>
          <div class="pointer-events-none absolute inset-y-0 w-px bg-fg/50" style={{ left: `${x(hover())}%` }} />
          <For each={cut()}>
            {(one) => <div class="pointer-events-none absolute size-2.5 -translate-1/2 rounded-full bg-fg outline-2 outline-sky" style={{ left: `${x(hover())}%`, top: `${y(one.values[hover()])}%` }} />}
          </For>
          <Tip at={hover()} of={win.size()}>
            <span class="text-sky/60">{win.clock(hover())}</span>
            <For each={cut()}>
              {(one) => (
                <span class="mt-1 flex gap-5">
                  {one.name}
                  <span class="ml-auto">
                    {one.values[hover()].toLocaleString()} {props.unit}
                  </span>
                </span>
              )}
            </For>
          </Tip>
        </Show>
      </div>
      <TimeAxis />
    </div>
  );
}
