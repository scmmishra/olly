import { For, Match, Show, Switch, createSignal } from "solid-js";
import type { JSX } from "@solidjs/web";
import { channels as firstChannels, deploys, engine, members as firstMembers } from "../data";
import { Button, Field, Glyph, IconButton, Input, PageHead, Segmented, Select, StatusBar, TABLE_HEAD, TABLE_ROW } from "../shell";
import type { AppState } from "../state";

const TABS = ["Sources", "Retention", "Members", "Notifications", "Deploys"];
const HOST = "http://olly.internal:4318";
const ROLES = ["Admin", "Member"];
const KINDS = ["Slack", "Webhook", "Email"];

export default function Settings(props: { app: AppState }) {
  const [tab, setTab] = createSignal(TABS[0]);
  return (
    <>
      <PageHead app={props.app} page="Settings" big="Settings" note={props.app.environment()} noRange>
        <Segmented options={TABS} value={tab()} pick={setTab} />
      </PageHead>
      <main class="min-h-0 flex-1 overflow-y-auto pb-12">
        <Switch>
          <Match when={tab() === "Sources"}>
            <Sources app={props.app} />
          </Match>
          <Match when={tab() === "Retention"}>
            <Retention app={props.app} />
          </Match>
          <Match when={tab() === "Members"}>
            <Members app={props.app} />
          </Match>
          <Match when={tab() === "Notifications"}>
            <Notifications app={props.app} />
          </Match>
          <Match when={tab() === "Deploys"}>
            <Deploys app={props.app} />
          </Match>
        </Switch>
      </main>
      <StatusBar>The settings in this mock are proposals. The engine has none of them as a page today.</StatusBar>
    </>
  );
}

// One part of a settings page: what it is about on the left, the controls on the right.
function Part(props: { title: string; about: string; children: JSX.Element }) {
  return (
    <section class="grid grid-cols-[17rem_minmax(0,1fr)] gap-x-10 border-b border-fg/15 px-7 py-8">
      <div>
        <h2 class="loud text-xl">{props.title}</h2>
        <p class="mt-2 text-sm text-soft">{props.about}</p>
      </div>
      <div class="max-w-[44rem] min-w-0">{props.children}</div>
    </section>
  );
}

function Code(props: { app: AppState; text: string }) {
  const copy = () => {
    navigator.clipboard?.writeText(props.text);
    props.app.toast("Copied");
  };
  return (
    <div data-sky="night" class="relative rounded-xl">
      <pre class="mono overflow-x-auto p-4 pr-12 text-xs leading-relaxed">{props.text}</pre>
      <div class="absolute top-2 right-2">
        <IconButton name="copy" label="Copy" onClick={copy} />
      </div>
    </div>
  );
}

const SEEN = [
  { name: "web", last: "Now", perSecond: 22400 },
  { name: "sidekiq", last: "Now", perSecond: 12300 },
  { name: "hub-proxy", last: "2 s ago", perSecond: 6500 },
];

function Sources(props: { app: AppState }) {
  return (
    <>
      <Part title="Send data" about="Olly takes logs and traces as OTLP over HTTP. Set these in the service that sends them.">
        <Code
          app={props.app}
          text={`OTEL_EXPORTER_OTLP_ENDPOINT=${HOST}\nOTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf\nOTEL_SERVICE_NAME=web\nOTEL_RESOURCE_ATTRIBUTES=deployment.environment=chatwoot-prod`}
        />
        <div class="mt-5 grid grid-cols-[9rem_minmax(0,1fr)] gap-y-2 text-sm">
          <For
            each={[
              ["POST /v1/logs", "Logs, as OTLP"],
              ["POST /v1/traces", "Traces, as OTLP"],
              ["POST /v1/ndjson", "Lines, as one JSON object in each row"],
            ]}
          >
            {([route, takes]) => (
              <>
                <span class="mono text-xs leading-5">{route}</span>
                <span class="text-soft">{takes}</span>
              </>
            )}
          </For>
        </div>
      </Part>
      <Part title="Services seen" about="Every service that sent a line in the last day. The name comes from the data it sends.">
        <div class="-mx-7">
          <div class={["grid grid-cols-[minmax(0,1fr)_8rem_9rem]", TABLE_HEAD]}>
            <span>Service</span>
            <span>Last line</span>
            <span class="text-right">Lines a second</span>
          </div>
          <For each={SEEN}>
            {(source) => (
              <div class={["grid h-11 grid-cols-[minmax(0,1fr)_8rem_9rem] items-center", TABLE_ROW]}>
                <span class="label text-sm">{source.name}</span>
                <span class="text-soft">{source.last}</span>
                <span class="mono text-right">{source.perSecond.toLocaleString()}</span>
              </div>
            )}
          </For>
        </div>
      </Part>
    </>
  );
}

function Stepper(props: { value: number; set: (value: number) => void; step: number; min: number; unit: string }) {
  const by = (step: number) => props.set(Math.max(props.min, props.value + step));
  return (
    <div class="flex items-center gap-2">
      <Button quiet onClick={() => by(-props.step)}>
        <Glyph name="minus" />
        <span class="sr-only">Less</span>
      </Button>
      <span class="w-24">
        <Input mono value={String(props.value)} onInput={(text) => props.set(Math.max(props.min, Number(text.replace(/\D/g, "")) || props.min))} />
      </span>
      <Button quiet onClick={() => by(props.step)}>
        <Glyph name="plus" />
        <span class="sr-only">More</span>
      </Button>
      <span class="ml-1 text-sm text-soft">{props.unit}</span>
    </div>
  );
}

const FULL = ["Remove the oldest data", "Refuse new data"];

function Retention(props: { app: AppState }) {
  const [days, setDays] = createSignal(engine.keptDays);
  const [disk, setDisk] = createSignal(engine.diskGb);
  const [whenFull, setWhenFull] = createSignal(FULL[0]);
  const [saved, setSaved] = createSignal({ days: engine.keptDays, disk: engine.diskGb, whenFull: FULL[0] });
  // What the days would take, at the size a day takes now.
  const needed = () => Math.round((engine.diskUsedGb / engine.keptDays) * days());
  const fits = () => Math.floor(disk() / (engine.diskUsedGb / engine.keptDays));
  const changed = () => days() !== saved().days || disk() !== saved().disk || whenFull() !== saved().whenFull;

  return (
    <>
      <Part title="How long" about="Olly removes data that is older than this.">
        <Field label="Keep data for">
          <Stepper value={days()} set={setDays} step={1} min={1} unit="days" />
        </Field>
      </Part>
      <Part title="How much disk" about="Olly stops growing at this size, even when the days are not over.">
        <div class="grid gap-6">
          <Field label="Use at most">
            <Stepper value={disk()} set={setDisk} step={20} min={20} unit="GB" />
          </Field>
          <Field label="When the disk is full">
            <span class="block max-w-xs">
              <Select value={whenFull()} options={FULL} onChange={setWhenFull} />
            </span>
          </Field>
          <div>
            <p class="flex justify-between text-sm">
              <span class="label">In use now</span>
              <span class="mono text-xs">
                {engine.diskUsedGb} of {disk()} GB
              </span>
            </p>
            <span class="mt-2 block h-2 overflow-hidden rounded-full bg-fg/12">
              <span class="block h-full rounded-full bg-fg" style={{ width: `${Math.min(100, (engine.diskUsedGb / disk()) * 100)}%` }} />
            </span>
            <p class="mt-3 flex items-start gap-2 text-sm">
              <Show when={needed() > disk()} fallback={<span class="text-soft">{days()} days take about {needed()} GB at the size of a day now.</span>}>
                <span class="mt-1.5 size-2 shrink-0 rounded-[2px] bg-dead" />
                <span>
                  {days()} days take about {needed()} GB. The limit is {disk()} GB, which holds about {fits()} days.
                </span>
              </Show>
            </p>
          </div>
        </div>
      </Part>
      <div class="flex items-center gap-4 px-7 pt-6">
        <span class={{ "pointer-events-none opacity-40": !changed() }}>
          <Button
            onClick={() => {
              setSaved({ days: days(), disk: disk(), whenFull: whenFull() });
              props.app.toast("Retention saved");
            }}
          >
            Save
          </Button>
        </span>
        <Show when={changed()}>
          <span class="text-sm text-soft">You have changes that are not saved.</span>
        </Show>
      </div>
    </>
  );
}

function Members(props: { app: AppState }) {
  const [list, setList] = createSignal(firstMembers);
  const [email, setEmail] = createSignal("");
  const [role, setRole] = createSignal(ROLES[1]);
  const [problem, setProblem] = createSignal("");
  const columns = "grid grid-cols-[minmax(0,1fr)_9rem_9rem_6.5rem] items-center gap-x-4";

  const invite = () => {
    const to = email().trim();
    if (!/^\S+@\S+\.\S+$/.test(to)) return setProblem("Enter an email address.");
    if (list().some((member) => member.email === to)) return setProblem("This person is a member already.");
    setList((all) => [...all, { name: to, email: to, role: role(), seen: "Invited" }]);
    setEmail("");
    setProblem("");
    props.app.toast(`Invite sent to ${to}`);
  };

  return (
    <>
      <Part title="Invite a person" about="They get a link by email. Admins can change settings and members.">
        <div class="grid grid-cols-[minmax(0,1fr)_9rem_auto] items-start gap-3">
          <Field label="Email" error={problem()}>
            <Input type="email" value={email()} onInput={setEmail} placeholder="name@chatwoot.example" invalid={!!problem()} />
          </Field>
          <Field label="Role">
            <Select value={role()} options={ROLES} onChange={setRole} />
          </Field>
          <div class="pt-[1.625rem]">
            <Button onClick={invite}>Send the invite</Button>
          </div>
        </div>
      </Part>
      <div class={[columns, TABLE_HEAD, "pt-6"]}>
        <span>Person</span>
        <span>Role</span>
        <span>Last seen</span>
        <span />
      </div>
      <For each={list()}>
        {(member) => (
          <div class={[columns, TABLE_ROW, "h-14"]}>
            <span class="min-w-0">
              <span class="label block truncate text-sm">{member.name}</span>
              <span class="mono block truncate text-soft">{member.email}</span>
            </span>
            <Select value={member.role} options={ROLES} onChange={(next) => setList((all) => all.map((one) => (one === member ? { ...one, role: next } : one)))} />
            <span class={member.seen === "Invited" ? "label" : "text-soft"}>{member.seen}</span>
            <span class="flex justify-end gap-1">
              <Show when={member.seen === "Invited"}>
                <IconButton
                  name="copy"
                  label="Copy the invite link"
                  onClick={() => {
                    navigator.clipboard?.writeText(`${location.origin}/#join`);
                    props.app.toast("Invite link copied");
                  }}
                />
              </Show>
              <Show when={member.email !== firstMembers[0].email}>
                <IconButton
                  name="trash"
                  label={`Remove ${member.name}`}
                  onClick={() => {
                    setList((all) => all.filter((one) => one !== member));
                    props.app.toast(`${member.name} removed`);
                  }}
                />
              </Show>
            </span>
          </div>
        )}
      </For>
    </>
  );
}

function Notifications(props: { app: AppState }) {
  const [list, setList] = createSignal(firstChannels);
  const [kind, setKind] = createSignal(KINDS[0]);
  const [name, setName] = createSignal("");
  const [target, setTarget] = createSignal("");
  const [tried, setTried] = createSignal(false);
  const columns = "grid grid-cols-[11rem_6rem_minmax(0,1fr)_5rem_11rem] items-center gap-x-4";
  const used = (channel: string) => props.app.rules().filter((rule) => rule.notify === channel).length;

  const add = () => {
    setTried(true);
    if (name().trim() === "" || target().trim() === "") return;
    setList((all) => [...all, { name: name().trim(), kind: kind(), target: target().trim() }]);
    setName("");
    setTarget("");
    setTried(false);
    props.app.toast("Channel added");
  };

  return (
    <>
      <Part title="Add a channel" about="A firing rule sends its message to one channel.">
        <div class="grid grid-cols-[8rem_minmax(0,1fr)] gap-3">
          <Field label="Kind">
            <Select value={kind()} options={KINDS} onChange={setKind} />
          </Field>
          <Field label="Name" error={tried() && name().trim() === "" ? "Enter a name." : ""}>
            <Input value={name()} onInput={setName} placeholder="#eng-alerts" invalid={tried() && name().trim() === ""} />
          </Field>
          <div class="col-span-2">
            <Field label={kind() === "Email" ? "Address" : "URL"} error={tried() && target().trim() === "" ? (kind() === "Email" ? "Enter an address." : "Enter a URL.") : ""}>
              <Input mono value={target()} onInput={setTarget} placeholder={kind() === "Email" ? "oncall@chatwoot.example" : "https://"} invalid={tried() && target().trim() === ""} />
            </Field>
          </div>
        </div>
        <div class="mt-4">
          <Button onClick={add}>Add the channel</Button>
        </div>
      </Part>
      <div class={[columns, TABLE_HEAD, "pt-6"]}>
        <span>Channel</span>
        <span>Kind</span>
        <span>Goes to</span>
        <span>Rules</span>
        <span />
      </div>
      <For each={list()}>
        {(channel) => (
          <div class={[columns, TABLE_ROW, "h-12"]}>
            <span class="label truncate text-sm">{channel.name}</span>
            <span class="text-soft">{channel.kind}</span>
            <span class="mono truncate">{channel.target}</span>
            <span class="mono">{used(channel.name)}</span>
            <span class="flex items-center justify-end gap-1">
              <button class="press label h-8 rounded-lg px-2.5 text-sm hover:bg-field" onClick={() => props.app.toast(`Test sent to ${channel.name}`)}>
                Send a test
              </button>
              <IconButton
                name="trash"
                label={`Remove ${channel.name}`}
                onClick={() => {
                  setList((all) => all.filter((one) => one !== channel));
                  props.app.toast("Channel removed");
                }}
              />
            </span>
          </div>
        )}
      </For>
    </>
  );
}

function Deploys(props: { app: AppState }) {
  const columns = "grid grid-cols-[12rem_7rem_minmax(0,1fr)_10rem] items-center gap-x-4";
  return (
    <>
      <Part title="Mark a deploy" about="A deploy shows as a flag on every chart. Logs can compare the time before it with the time after. Call this from the job that deploys.">
        <Code app={props.app} text={`curl -X POST ${HOST}/deploys \\\n  -d '{"version":"v4.9.3","commit":"$GIT_SHA","services":["web","sidekiq"]}'`} />
      </Part>
      <div class={[columns, TABLE_HEAD, "pt-6"]}>
        <span>Version</span>
        <span>Commit</span>
        <span>Services</span>
        <span>When</span>
      </div>
      <For each={deploys}>
        {(deploy) => (
          <div class={[columns, TABLE_ROW, "h-11"]}>
            <span class="label text-sm">{deploy.version}</span>
            <span class="mono">{deploy.sha}</span>
            <span class="text-soft">{deploy.service}</span>
            <span class="text-soft">{deploy.at}</span>
          </div>
        )}
      </For>
    </>
  );
}
