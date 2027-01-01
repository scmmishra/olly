import { For, Show, createSignal, onSettled } from "solid-js";
import type { JSX } from "@solidjs/web";
import { engine, environments, noise, type Level } from "./data";
import { stateOf } from "./rules";
import { PAGES, RANGES, type AppState } from "./state";

// Every icon is drawn on a 16 px grid with a 1.5 px stroke.
function Icon(props: { path: string; size?: number; class?: string }) {
  return (
    <svg
      class={["shrink-0", props.class]}
      width={props.size ?? 16}
      height={props.size ?? 16}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      stroke-width="1.5"
      stroke-linecap="round"
      stroke-linejoin="round"
      aria-hidden="true"
    >
      <path d={props.path} />
    </svg>
  );
}

const PATH = {
  Logs: "M3 4.5h10M3 8h6.5M3 11.5h8.5",
  Traces: "M2.5 4.5h6M5.5 8h6M8 11.5h5.5",
  Services: "M3 3h4v4H3zM9 3h4v4H9zM3 9h4v4H3zM9 9h4v4H9z",
  Dashboards: "M3.5 13V8.5M8 13V3M12.5 13V6",
  Alerts: "M4.5 10.5V7.3a3.5 3.5 0 0 1 7 0v3.2l1 1.5h-9zM6.8 13.8h2.4",
  down: "M4 6.5l4 4 4-4",
  left: "M9.5 4L5.5 8l4 4",
  right: "M6.5 4l4 4-4 4",
  close: "M4 4l8 8M12 4l-8 8",
  search: "M7 11.25a4.25 4.25 0 1 0 0-8.5 4.25 4.25 0 0 0 0 8.5zM10.2 10.2l3.3 3.3",
  clock: "M8 13.5a5.5 5.5 0 1 0 0-11 5.5 5.5 0 0 0 0 11zM8 5v3l2 1.5",
  check: "M3.5 8.5l3 3 6-7",
  copy: "M5.5 5.5v-2h7v7h-2M3.5 5.5h7v7h-7z",
  only: "M2.5 4h11l-4.25 5v3.5l-2.5-1.5V9z",
  Settings: "M3 5h6M11.5 5H13M3 11h1.5M7 11h6M9.75 3.5v3M5.25 9.5v3",
  plus: "M8 3.5v9M3.5 8h9",
  minus: "M3.5 8h9",
  trash: "M3.5 4.5h9M6.5 4.5V3h3v1.5M4.6 4.5l.5 8.5h5.8l.5-8.5",
};

export function Glyph(props: { name: keyof typeof PATH; size?: number; class?: string }) {
  return <Icon path={PATH[props.name]} size={props.size} class={props.class} />;
}

export function Kbd(props: { children: JSX.Element }) {
  return <kbd class="mono rounded border border-fg/25 px-1 text-tick leading-4">{props.children}</kbd>;
}

// A list that opens from a button. It closes on a pick, a click outside or
// Escape. It is under another sky than the area it opens over.
export function Menu(props: {
  button: (toggle: () => void, open: () => boolean) => JSX.Element;
  children: (close: () => void) => JSX.Element;
  sky?: "night" | "bone";
  side?: "left" | "right";
  up?: boolean;
}) {
  const [open, setOpen] = createSignal(false);
  return (
    <div class="relative" onKeyDown={(event) => event.key === "Escape" && setOpen(false)}>
      {props.button(
        () => setOpen(!open()),
        () => open(),
      )}
      <Show when={open()}>
        <div class="fixed inset-0 z-40" onClick={() => setOpen(false)} />
        <div
          data-sky={props.sky ?? "night"}
          class={[
            "absolute z-50 w-60 rounded-xl p-1.5 shadow-[0_1rem_2.5rem_-0.5rem_rgb(13_12_14/0.5)] transition-[transform,opacity] duration-150 ease-(--ease-out) starting:scale-95 starting:opacity-0",
            props.up ? "bottom-full mb-1.5" : "top-full mt-1.5",
            props.side === "left" ? "left-0" : "right-0",
            props.up ? (props.side === "left" ? "origin-bottom-left" : "origin-bottom-right") : props.side === "left" ? "origin-top-left" : "origin-top-right",
          ]}
          role="menu"
        >
          {props.children(() => setOpen(false))}
        </div>
      </Show>
    </div>
  );
}

export function MenuItem(props: { onClick: () => void; children: JSX.Element; checked?: boolean; glyph?: keyof typeof PATH }) {
  return (
    <button class="flex h-9 w-full items-center gap-2.5 rounded-lg px-3 text-left text-sm hover:bg-field" role="menuitem" onClick={() => props.onClick()}>
      <Show when={props.glyph}>
        <Glyph name={props.glyph!} class="text-soft" />
      </Show>
      <span class="truncate">{props.children}</span>
      <Show when={props.checked}>
        <Glyph name="check" class="ml-auto" />
      </Show>
    </button>
  );
}

// The frame of the app. It is under the night sky, so the data beside it is
// the only bright area.
export function Sidebar(props: { app: AppState }) {
  const app = props.app;
  const firing = () => app.rules().filter((rule) => !rule.muted && stateOf(rule).firing).length;
  const row = (on: boolean) => ["group label flex h-9 items-center gap-2.5 rounded-lg px-3 text-left text-sm", on ? "bg-fg text-sky" : "text-fg/80 hover:bg-field hover:text-fg"];

  return (
    <nav data-sky="night" class="flex w-56 shrink-0 flex-col p-3" aria-label="Main">
      <div class="flex h-9 items-center px-2">
        <span class="text-[1.375rem] font-[850]">Olly</span>
      </div>
      <div class="mt-3">
        <Menu
          sky="bone"
          side="left"
          button={(toggle) => (
            <button class="press label flex h-9 w-full items-center justify-between rounded-lg bg-field px-3 text-sm hover:bg-fg/15" onClick={toggle}>
              {app.environment()}
              <Glyph name="down" class="text-soft" />
            </button>
          )}
        >
          {(close) => (
            <>
              <For each={environments}>
                {(name) => (
                  <MenuItem
                    checked={app.environment() === name}
                    onClick={() => {
                      app.setEnvironment(name);
                      app.toast(`Now in ${name}`);
                      close();
                    }}
                  >
                    {name}
                  </MenuItem>
                )}
              </For>
              <div class="mt-1.5 border-t border-fg/15 pt-1.5">
                <MenuItem
                  glyph="Settings"
                  onClick={() => {
                    app.open("Settings");
                    close();
                  }}
                >
                  Set up sources
                </MenuItem>
              </div>
            </>
          )}
        </Menu>
      </div>

      <div class="mt-5 grid gap-0.5">
        <For each={PAGES}>
          {(page, i) => (
            <button class={row(app.page() === page)} aria-current={app.page() === page ? "page" : undefined} onClick={() => app.open(page)}>
              <Icon path={PATH[page as keyof typeof PATH]} />
              {page}
              <Show when={page === "Alerts" && firing() > 0} fallback={<span class="mono ml-auto text-tick opacity-0 group-hover:opacity-50">{i() + 1}</span>}>
                <span data-sky="red" class="mono ml-auto rounded px-1.5 text-tick font-semibold" aria-label={`${firing()} firing`}>
                  {firing()}
                </span>
              </Show>
            </button>
          )}
        </For>
      </div>

      <p class="label mt-7 px-3 text-xs text-soft">Saved views</p>
      <div class="mt-1.5 grid min-h-0 gap-0.5 overflow-y-auto">
        <For each={app.views()} fallback={<p class="px-3 py-1.5 text-xs text-soft">None yet. Save one from Logs.</p>}>
          {(view) => (
            <div class="group flex h-8 items-center rounded-lg pr-1 text-sm text-fg/80 hover:bg-field hover:text-fg">
              <button class="h-full min-w-0 flex-1 truncate px-3 text-left" onClick={() => app.openView(view)}>
                {view.name}
              </button>
              <span class="opacity-0 group-focus-within:opacity-100 group-hover:opacity-100">
                <IconButton
                  name="close"
                  label={`Remove the view ${view.name}`}
                  size="small"
                  onClick={() => {
                    app.removeView(view.name);
                    app.toast("View removed");
                  }}
                />
              </span>
            </div>
          )}
        </For>
      </div>

      <div class="mt-auto grid gap-2 pt-4">
        <Engine />
        <button class={row(app.page() === "Settings")} aria-current={app.page() === "Settings" ? "page" : undefined} onClick={() => app.open("Settings")}>
          <Glyph name="Settings" />
          Settings
        </button>
        <Menu
          sky="bone"
          side="left"
          up
          button={(toggle) => (
            <button class="flex h-10 w-full items-center gap-2.5 rounded-lg px-2 text-left text-sm hover:bg-field" onClick={toggle}>
              <span class="label grid size-6 shrink-0 place-items-center rounded-full bg-fg text-xs text-sky">{app.person()[0]}</span>
              <span class="min-w-0 flex-1 truncate">{app.person()}</span>
              <Glyph name="down" class="rotate-180 text-soft" />
            </button>
          )}
        >
          {(close) => (
            <>
              <p class="mono truncate px-3 py-2 text-xs text-soft">{app.email()}</p>
              <MenuItem
                glyph="Settings"
                onClick={() => {
                  app.open("Settings");
                  close();
                }}
              >
                Settings
              </MenuItem>
              <MenuItem onClick={app.signOut}>Sign out</MenuItem>
            </>
          )}
        </Menu>
      </div>
    </nav>
  );
}

// What the engine says about itself. The bars move while it takes lines in.
function Engine() {
  const [beat, setBeat] = createSignal(0);
  onSettled(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timer = setInterval(() => setBeat((n) => n + 1), 900);
    return () => clearInterval(timer);
  });
  return (
    <div class="grid gap-2.5 rounded-lg bg-field p-3 text-xs">
      <div class="flex items-center justify-between">
        <span class="text-soft">Taking in</span>
        <span class="flex h-3 items-end gap-0.5" aria-hidden="true">
          <For each={Array.from({ length: 12 }, (_, i) => i)}>
            {(i) => (
              <span
                class="h-full w-0.5 origin-bottom rounded-full bg-fg transition-transform duration-700 ease-linear"
                style={{ transform: `scaleY(${0.35 + noise(i + 1, beat()) * 0.65})` }}
              />
            )}
          </For>
        </span>
      </div>
      <p class="mono -mt-1.5 text-sm">{engine.linesPerSecond.toLocaleString()} lines/s</p>
      <div>
        <div class="flex justify-between">
          <span class="text-soft">Disk</span>
          <span class="mono">
            {engine.diskUsedGb} of {engine.diskGb} GB
          </span>
        </div>
        <span class="mt-1.5 block h-1 rounded-full bg-fg/15">
          <span class="block h-full rounded-full bg-fg" style={{ width: `${(engine.diskUsedGb / engine.diskGb) * 100}%` }} />
        </span>
      </div>
      <div class="flex justify-between">
        <span class="text-soft">Keeps</span>
        <span class="mono">{engine.keptDays} days</span>
      </div>
    </div>
  );
}

// The top of a page. One large number or name states what the page holds now.
export function PageHead(props: { app: AppState; page: string; big: string; unit?: string; note?: JSX.Element; right?: JSX.Element; children?: JSX.Element; noRange?: boolean }) {
  return (
    <header class="shrink-0 border-b border-fg/15 px-7 pt-6 pb-4">
      <div class="flex min-h-11 items-end justify-between gap-6">
        <h1 class="flex min-w-0 items-baseline gap-2.5">
          <span class="sr-only">{props.page}: </span>
          <span class="giant truncate text-[2.75rem]">{props.big}</span>
          <span class="loud text-xl whitespace-nowrap">{props.unit}</span>
          <span class="ml-1.5 truncate text-sm font-normal text-soft">{props.note}</span>
        </h1>
        <div class="flex shrink-0 items-center gap-2">
          {props.right}
          <Show when={!props.noRange}>
            <RangePicker app={props.app} />
          </Show>
        </div>
      </div>
      <Show when={props.children}>
        <div class="mt-5">{props.children}</div>
      </Show>
    </header>
  );
}

export function Button(props: { children: JSX.Element; onClick?: () => void; quiet?: boolean; outline?: boolean; pressed?: boolean }) {
  const tone = () => {
    if (props.pressed) return "bg-fg text-sky";
    if (props.quiet) return "bg-field hover:bg-fg/15";
    if (props.outline) return "shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--fg)_30%,transparent)] hover:bg-fg/8";
    return "bg-fg text-sky hover:bg-fg/85";
  };
  return (
    <button
      type="button"
      class={["press label flex h-9 shrink-0 items-center gap-2 rounded-lg px-3.5 text-sm whitespace-nowrap", tone()]}
      aria-pressed={props.pressed === undefined ? undefined : props.pressed ? "true" : "false"}
      onClick={() => props.onClick?.()}
    >
      {props.children}
    </button>
  );
}

export function IconButton(props: { name: keyof typeof PATH; label: string; onClick: () => void; size?: "small" }) {
  return (
    <button
      class={["press grid shrink-0 place-items-center rounded-md text-soft hover:bg-fg/12 hover:text-fg", props.size === "small" ? "size-6" : "size-8"]}
      aria-label={props.label}
      title={props.label}
      onClick={(event) => {
        event.stopPropagation();
        props.onClick();
      }}
    >
      <Glyph name={props.name} size={props.size === "small" ? 12 : 14} />
    </button>
  );
}

// The time range every page shows.
function RangePicker(props: { app: AppState }) {
  return (
    <Menu
      button={(toggle, open) => (
        <Button quiet pressed={open() ? true : undefined} onClick={toggle}>
          <Glyph name="clock" />
          {props.app.rangeName()}
          <Glyph name="down" class="opacity-60" />
        </Button>
      )}
    >
      {(close) => (
        <>
          <For each={RANGES}>
            {(one) => (
              <MenuItem
                checked={props.app.rangeName() === one.name}
                onClick={() => {
                  props.app.setRange(one.range);
                  close();
                }}
              >
                {one.name}
              </MenuItem>
            )}
          </For>
          <Show when={!props.app.isPreset()}>
            <p class="mono mt-1.5 flex h-9 items-center justify-between border-t border-fg/15 px-3 text-xs">
              {props.app.rangeName()}
              <Glyph name="check" />
            </p>
          </Show>
        </>
      )}
    </Menu>
  );
}

export function FilterBar(props: { children?: JSX.Element; text?: string; onText?: (text: string) => void; placeholder: string }) {
  let input!: HTMLInputElement;
  onSettled(() => {
    // The slash key moves to the filter, as in most tools of this kind.
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "/" || event.target instanceof HTMLInputElement) return;
      event.preventDefault();
      input.focus();
    };
    addEventListener("keydown", onKey);
    return () => removeEventListener("keydown", onKey);
  });
  return (
    <label class="flex min-h-10 flex-wrap items-center gap-1.5 rounded-xl bg-field py-1 pr-2.5 pl-3 transition-shadow duration-150 focus-within:shadow-[inset_0_0_0_1.5px_var(--fg)]">
      <span class="sr-only">Filter</span>
      <Glyph name="search" class="mr-1 text-soft" />
      {props.children}
      <input
        ref={(el) => (input = el)}
        class="mono h-8 min-w-40 flex-1 bg-transparent px-1 text-xs outline-none placeholder:text-soft"
        placeholder={props.placeholder}
        value={props.text ?? ""}
        onInput={(event) => props.onText?.(event.currentTarget.value)}
        onKeyDown={(event) => event.key === "Escape" && event.currentTarget.blur()}
      />
      <span class="text-soft">
        <Kbd>/</Kbd>
      </span>
    </label>
  );
}

export function Chip(props: { name: string; value: string; remove: () => void }) {
  return (
    <span class="mono flex h-7 items-center gap-1.5 rounded-md bg-sky pr-0.5 pl-2.5 text-xs">
      <span class="text-soft">{props.name}</span>
      <span class="max-w-72 truncate">{props.value}</span>
      <IconButton name="close" label={`Remove the filter ${props.name}`} size="small" onClick={props.remove} />
    </span>
  );
}

// A choice between a few views. The dark block slides to the picked one.
export function Segmented(props: { options: string[]; value: string; pick: (value: string) => void; disabled?: string }) {
  const index = () => Math.max(0, props.options.indexOf(props.value));
  return (
    <div class="label relative inline-grid h-9 rounded-lg bg-field p-1 text-sm" style={{ "grid-template-columns": `repeat(${props.options.length}, minmax(0, 1fr))` }} role="group">
      <span
        class="absolute inset-y-1 left-1 rounded-md bg-fg transition-transform duration-200 ease-(--ease-out)"
        style={{ width: `calc((100% - 0.5rem) / ${props.options.length})`, transform: `translateX(${index() * 100}%)` }}
        aria-hidden="true"
      />
      <For each={props.options}>
        {(option) => (
          <button
            class={[
              "relative rounded-md px-4 transition-colors duration-200",
              props.value === option ? "text-sky" : props.disabled === option ? "cursor-not-allowed text-soft/60" : "hover:text-fg/70",
            ]}
            aria-pressed={props.value === option ? "true" : "false"}
            disabled={props.disabled === option}
            onClick={() => props.pick(option)}
          >
            {option}
          </button>
        )}
      </For>
    </div>
  );
}

export function Toggle(props: { on: boolean; set: (on: boolean) => void; children: JSX.Element }) {
  return (
    <button class="flex h-9 items-center gap-2.5 text-sm" role="switch" aria-checked={props.on ? "true" : "false"} onClick={() => props.set(!props.on)}>
      <span class={["relative h-5 w-9 shrink-0 rounded-full transition-colors duration-200", props.on ? "bg-fg" : "bg-fg/25"]}>
        <span class="absolute top-0.5 left-0.5 size-4 rounded-full bg-sky transition-transform duration-200 ease-(--ease-out)" style={{ transform: `translateX(${props.on ? "1rem" : "0"})` }} />
      </span>
      {props.children}
    </button>
  );
}

// One group of values to filter by, with how many lines each value has.
export function Facet(props: { title: string; rows: { name: string; count: number; on: boolean; tone?: string }[]; toggle: (name: string) => void }) {
  return (
    <section>
      <h2 class="label px-2 text-xs text-soft">{props.title}</h2>
      <div class="mt-1.5 grid gap-px">
        <For each={props.rows}>
          {(row) => (
            <button class="flex h-8 items-center gap-2 rounded-md px-2 text-left text-xs hover:bg-field" role="checkbox" aria-checked={row.on ? "true" : "false"} onClick={() => props.toggle(row.name)}>
              <span class={["grid size-3.5 shrink-0 place-items-center rounded-[4px] transition-colors duration-150", row.on ? "bg-fg text-sky" : "shadow-[inset_0_0_0_1.5px_color-mix(in_oklab,var(--fg)_35%,transparent)]"]}>
                <Show when={row.on}>
                  <Glyph name="check" size={10} />
                </Show>
              </span>
              <Show when={row.tone}>
                <span class={["size-2 shrink-0 rounded-[2px]", row.tone]} />
              </Show>
              <span class="truncate">{row.name}</span>
              <span class="mono ml-auto text-tick text-soft">{row.count.toLocaleString()}</span>
            </button>
          )}
        </For>
      </div>
    </section>
  );
}

// Details that stay beside the page.
export function Aside(props: { children: JSX.Element }) {
  return (
    <aside data-sky="night" class="w-[26rem] shrink-0 overflow-y-auto px-6 pt-6 pb-12">
      {props.children}
    </aside>
  );
}

// One record, under the night sky. It lies over the right side of the page,
// so the table under it keeps its width. Escape closes it.
export function Drawer(props: { close: () => void; children: JSX.Element }) {
  onSettled(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && props.close();
    addEventListener("keydown", onKey);
    return () => removeEventListener("keydown", onKey);
  });
  return (
    <aside
      data-sky="night"
      class="absolute inset-y-0 right-0 z-30 w-[26rem] overflow-y-auto px-6 pt-6 pb-12 shadow-[-1.5rem_0_3rem_-1rem_rgb(20_5_7/0.35)] transition-[transform,opacity] duration-200 ease-(--ease-out) starting:translate-x-4 starting:opacity-0"
    >
      <div class="absolute top-4 right-4">
        <IconButton name="close" label="Close" onClick={props.close} />
      </div>
      {props.children}
    </aside>
  );
}

export function Section(props: { title: string; note?: string; children: JSX.Element }) {
  return (
    <section class="mt-6 border-t border-fg/15 pt-4">
      <h2 class="flex items-baseline justify-between text-sm">
        <span class="label">{props.title}</span>
        <span class="text-xs text-soft">{props.note}</span>
      </h2>
      <div class="mt-3">{props.children}</div>
    </section>
  );
}

// The fields of one record. A row shows its actions when the pointer is on it.
export function Facts(props: { facts: [string, string][]; only?: (name: string, value: string) => void; canOnly?: string[] }) {
  const [copied, setCopied] = createSignal("");
  const copy = (name: string, value: string) => {
    navigator.clipboard?.writeText(value);
    setCopied(name);
    setTimeout(() => setCopied(""), 1200);
  };
  return (
    <dl class="mono -mx-2 text-xs">
      <For each={props.facts}>
        {([name, value]) => (
          <div class="group relative grid min-h-7 grid-cols-[8rem_minmax(0,1fr)] items-center gap-x-3 rounded-md px-2 hover:bg-field">
            <dt class="truncate text-soft">{name}</dt>
            <dd class="py-1 break-words">{value}</dd>
            <span class="absolute inset-y-0 right-1 flex items-center bg-field pl-1 opacity-0 group-focus-within:opacity-100 group-hover:opacity-100">
              <Show when={props.canOnly?.includes(name)}>
                <IconButton name="only" label={`Show only ${name} ${value}`} size="small" onClick={() => props.only?.(name, value)} />
              </Show>
              <IconButton name={copied() === name ? "check" : "copy"} label={copied() === name ? "Copied" : `Copy ${name}`} size="small" onClick={() => copy(name, value)} />
            </span>
          </div>
        )}
      </For>
    </dl>
  );
}

// The line at the bottom of a page: what is loaded, and the keys that work.
export function StatusBar(props: { children: JSX.Element; keys?: [string, string][] }) {
  return (
    <footer class="flex h-8 shrink-0 items-center justify-between gap-6 border-t border-fg/15 px-7 text-tick text-soft">
      <p class="truncate">{props.children}</p>
      <p class="flex shrink-0 items-center gap-4">
        <For each={props.keys ?? []}>
          {([key, does]) => (
            <span class="flex items-center gap-1.5">
              <Kbd>{key}</Kbd>
              {does}
            </span>
          )}
        </For>
      </p>
    </footer>
  );
}

// Tables run from edge to edge of the page area. Every row uses these.
export const TABLE_HEAD = "label border-b border-fg/20 px-7 py-2 text-xs text-soft";
export const TABLE_ROW = "w-full border-b border-fg/10 px-7 text-left text-xs";
export const ROW_HOVER = "hover:bg-field/55";
export const ROW_PICKED = "bg-field shadow-[inset_3px_0_0_var(--fg)]";
// The bar is above the table head, so a list that opens from it is not cut.
export const STICKY_BAR = "sticky top-0 z-20 flex h-15 items-center gap-5 bg-sky px-7";
export const STICKY_HEAD = "sticky top-15 z-10 bg-sky";

export const LEVEL_TONE: Record<Level, string> = { error: "bg-dead", warn: "bg-fg/55", info: "bg-fg/15" };

// The level of a line, with the same mark the histogram uses for it.
export function LevelTag(props: { level: Level }) {
  return (
    <span class={["flex items-center gap-1.5", { label: props.level === "error", "text-soft": props.level === "info" }]}>
      <span class={["size-2 shrink-0 rounded-[2px]", LEVEL_TONE[props.level]]} />
      {props.level}
    </span>
  );
}

// A red tag for something that is firing.
export function Firing(props: { children: JSX.Element }) {
  return (
    <span data-sky="red" class="label rounded px-1.5 py-0.5 text-xs whitespace-nowrap">
      {props.children}
    </span>
  );
}


// A window over the page for one task. Escape or a click outside closes it.
export function Dialog(props: { title: string; close: () => void; children: JSX.Element; wide?: boolean }) {
  onSettled(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && props.close();
    addEventListener("keydown", onKey);
    return () => removeEventListener("keydown", onKey);
  });
  return (
    <div class="fixed inset-0 z-50 grid place-items-center bg-[rgb(13_12_14/0.6)] p-6 transition-opacity duration-200 starting:opacity-0" onClick={() => props.close()}>
      <div
        data-sky="bone"
        class={["max-h-full w-full overflow-y-auto rounded-2xl transition-[transform,opacity] duration-200 ease-(--ease-out) starting:scale-[0.97] starting:opacity-0", props.wide ? "max-w-[54rem]" : "max-w-[34rem]"]}
        role="dialog"
        aria-label={props.title}
        onClick={(event) => event.stopPropagation()}
      >
        <div class="flex items-center justify-between px-7 pt-6">
          <h2 class="giant text-[2rem]">{props.title}</h2>
          <IconButton name="close" label="Close" onClick={props.close} />
        </div>
        <div class="px-7 pt-5 pb-7">{props.children}</div>
      </div>
    </div>
  );
}

// A short message after an action. It leaves by itself.
export function Toasts(props: { app: AppState }) {
  return (
    <div class="pointer-events-none fixed inset-x-0 bottom-14 z-[60] grid justify-items-center gap-2" aria-live="polite">
      <For each={props.app.toasts()}>
        {(toast) => (
          <p
            data-sky="night"
            class="label flex items-center gap-2 rounded-full py-2.5 pr-5 pl-4 text-sm shadow-[0_0.75rem_2rem_-0.5rem_rgb(13_12_14/0.5)] transition-[transform,opacity] duration-300 ease-(--ease-out) starting:translate-y-3 starting:opacity-0"
          >
            <Glyph name="check" />
            {toast.text}
          </p>
        )}
      </For>
    </div>
  );
}

// One control of a form, with its name above and a problem below.
export function Field(props: { label: string; hint?: string; error?: string; children: JSX.Element }) {
  return (
    <label class="block">
      <span class="label text-sm">{props.label}</span>
      <div class="mt-1.5">{props.children}</div>
      <Show when={props.error} fallback={<Show when={props.hint}>{(hint) => <p class="mt-1.5 text-xs text-soft">{hint()}</p>}</Show>}>
        <p class="mt-1.5 flex items-center gap-1.5 text-xs" role="alert">
          <span class="size-2 shrink-0 rounded-[2px] bg-dead" />
          {props.error}
        </p>
      </Show>
    </label>
  );
}

const CONTROL = "w-full rounded-lg bg-field text-sm outline-none transition-shadow duration-150 focus:shadow-[inset_0_0_0_1.5px_var(--fg)]";

export function Input(props: { value: string; onInput: (value: string) => void; type?: string; placeholder?: string; invalid?: boolean; mono?: boolean; tall?: boolean; autocomplete?: string; focus?: boolean }) {
  return (
    <input
      // A ref runs before the input is on the page, so the focus waits a frame.
      ref={(el) => props.focus && requestAnimationFrame(() => el.focus())}
      class={[CONTROL, "px-3 placeholder:text-soft", props.tall ? "h-12" : "h-10", { mono: !!props.mono, "shadow-[inset_0_0_0_1.5px_var(--dead)]": !!props.invalid }]}
      type={props.type ?? "text"}
      placeholder={props.placeholder}
      autocomplete={props.autocomplete}
      aria-invalid={props.invalid ? "true" : undefined}
      value={props.value}
      onInput={(event) => props.onInput(event.currentTarget.value)}
    />
  );
}

export function Select(props: { value: string; options: string[]; onChange: (value: string) => void }) {
  return (
    <span class="relative block">
      <select class={[CONTROL, "h-10 cursor-pointer appearance-none pr-9 pl-3"]} value={props.value} onChange={(event) => props.onChange(event.currentTarget.value)}>
        <For each={props.options}>{(option) => <option selected={option === props.value}>{option}</option>}</For>
      </select>
      <Glyph name="down" class="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-soft" />
    </span>
  );
}
