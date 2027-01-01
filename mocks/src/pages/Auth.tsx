import { For, Match, Show, Switch, createSignal } from "solid-js";
import type { JSX } from "@solidjs/web";
import { binEnd, BINS, clock, linesBefore, patternById } from "../data";
import { Field, Input } from "../shell";
import type { AppState } from "../state";

const INVITED = "sam@chatwoot.example";
const looksLikeEmail = (text: string) => /^\S+@\S+\.\S+$/.test(text);

function emailProblem(email: string): string {
  if (email.trim() === "") return "Enter your email.";
  return looksLikeEmail(email.trim()) ? "" : "This is not an email address.";
}

// The pages before the app: sign in, ask for a reset, set a password, join.
export default function Auth(props: { app: AppState }) {
  return (
    <div data-sky="night" class="grid h-dvh grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] gap-2 p-2">
      <Poster />
      <section data-sky="bone" class="grid overflow-y-auto rounded-xl px-10 py-12">
        <div class="m-auto w-full max-w-[22rem]">
          <Switch>
            <Match when={props.app.authPage() === "signin"}>
              <SignIn app={props.app} />
            </Match>
            <Match when={props.app.authPage() === "forgot"}>
              <Forgot />
            </Match>
            <Match when={props.app.authPage() === "reset"}>
              <Reset app={props.app} />
            </Match>
            <Match when={props.app.authPage() === "join"}>
              <Join app={props.app} />
            </Match>
          </Switch>
          <p class="mt-10 text-xs text-soft">This is a mock. Any email and password work.</p>
        </div>
      </section>
    </div>
  );
}

// The red half. The rows of lines run past, as on olly.shivam.dev.
function Poster() {
  const rows = [0, 1, 2].map((row) =>
    linesBefore(binEnd(BINS))
      .slice(row * 12, row * 12 + 12)
      .map((line) => `${clock(line.ms, true)} ${patternById(line.pattern).service} ${line.text}`)
      .join("     "),
  );
  return (
    <section data-sky="red" class="relative flex flex-col overflow-hidden rounded-xl p-10">
      <span class="text-[1.375rem] font-[850]">Olly</span>
      <h1 class="giant mt-[12vh] text-[clamp(3.5rem,8.4vw,9rem)]">
        <span class="block">Dead servers</span>
        <span class="block">tell tales.</span>
      </h1>
      <p class="mt-8 max-w-[26rem] text-xl leading-snug font-medium">Olly keeps every line your software writes, and finds the one you need in milliseconds.</p>
      <div class="mono absolute inset-x-0 bottom-10 grid gap-5 text-[1.0625rem] font-semibold whitespace-pre" aria-hidden="true">
        <For each={rows}>
          {(row, i) => (
            <p class="flex w-max" style={{ animation: `runs ${150 + i() * 40}s linear infinite` }}>
              <span class="pr-10">{row}</span>
              <span class="pr-10">{row}</span>
            </p>
          )}
        </For>
      </div>
    </section>
  );
}

function Title(props: { children: JSX.Element; note?: JSX.Element }) {
  return (
    <>
      <h2 class="giant text-[2.75rem]">{props.children}</h2>
      <Show when={props.note}>
        <p class="mt-3 text-sm text-soft">{props.note}</p>
      </Show>
    </>
  );
}

function Submit(props: { children: JSX.Element; busy?: boolean }) {
  return (
    <button class="press label mt-2 flex h-12 w-full items-center justify-center rounded-lg bg-fg text-base text-sky hover:bg-fg/85 disabled:opacity-60" type="submit" disabled={props.busy}>
      {props.children}
    </button>
  );
}

function Go(props: { to: string; children: JSX.Element }) {
  return (
    <a class="label text-sm underline decoration-fg/35 underline-offset-4 hover:decoration-fg" href={`#${props.to}`}>
      {props.children}
    </a>
  );
}

// A password, with a button that shows what was typed.
function Password(props: { label: string; value: string; onInput: (value: string) => void; error?: string; hint?: string; autocomplete: string }) {
  const [shown, setShown] = createSignal(false);
  return (
    <Field label={props.label} error={props.error} hint={props.hint}>
      <span class="relative block">
        <Input tall type={shown() ? "text" : "password"} value={props.value} onInput={props.onInput} invalid={!!props.error} autocomplete={props.autocomplete} />
        <button class="label absolute inset-y-0 right-1 my-1 rounded-md px-3 text-xs text-soft hover:bg-fg/10 hover:text-fg" type="button" onClick={() => setShown(!shown())}>
          {shown() ? "Hide" : "Show"}
        </button>
      </span>
    </Field>
  );
}

function SignIn(props: { app: AppState }) {
  const [email, setEmail] = createSignal("");
  const [password, setPassword] = createSignal("");
  const [tried, setTried] = createSignal(false);
  const [busy, setBusy] = createSignal(false);
  const passwordProblem = () => (password() === "" ? "Enter your password." : "");

  const submit = (event: SubmitEvent) => {
    event.preventDefault();
    setTried(true);
    if (emailProblem(email()) || passwordProblem()) return;
    setBusy(true);
    setTimeout(() => props.app.signIn(email().trim()), 450);
  };

  return (
    <form class="grid gap-5" onSubmit={submit} novalidate>
      <Title>Sign in</Title>
      <Field label="Email" error={tried() ? emailProblem(email()) : ""}>
        <Input tall type="email" value={email()} onInput={setEmail} placeholder="you@chatwoot.example" invalid={tried() && !!emailProblem(email())} autocomplete="username" focus />
      </Field>
      <Password label="Password" value={password()} onInput={setPassword} error={tried() ? passwordProblem() : ""} autocomplete="current-password" />
      <Submit busy={busy()}>{busy() ? "Signing in" : "Sign in"}</Submit>
      <p class="flex justify-between">
        <Go to="forgot">Forgot your password?</Go>
        <Go to="join">Accept an invite</Go>
      </p>
    </form>
  );
}

function Forgot() {
  const [email, setEmail] = createSignal("");
  const [tried, setTried] = createSignal(false);
  const [sent, setSent] = createSignal(false);

  const submit = (event: SubmitEvent) => {
    event.preventDefault();
    setTried(true);
    if (!emailProblem(email())) setSent(true);
  };

  return (
    <Show
      when={sent()}
      fallback={
        <form class="grid gap-5" onSubmit={submit} novalidate>
          <Title note="Enter your email. Olly sends you a link to set a new password.">Forgot your password?</Title>
          <Field label="Email" error={tried() ? emailProblem(email()) : ""}>
            <Input tall type="email" value={email()} onInput={setEmail} placeholder="you@chatwoot.example" invalid={tried() && !!emailProblem(email())} autocomplete="username" />
          </Field>
          <Submit>Send the link</Submit>
          <p>
            <Go to="signin">Back to sign in</Go>
          </p>
        </form>
      }
    >
      <div class="grid gap-5">
        <Title
          note={
            <>
              If <span class="mono text-fg">{email().trim()}</span> has an account, a link is on its way. The link works for 1 hour.
            </>
          }
        >
          Check your email
        </Title>
        <p class="flex justify-between">
          <Go to="signin">Back to sign in</Go>
          <Go to="reset">Open the link, in this mock</Go>
        </p>
      </div>
    </Show>
  );
}

const MIN_LENGTH = 10;

function passwordProblem(password: string): string {
  if (password === "") return "Enter a password.";
  return password.length < MIN_LENGTH ? `Use ${MIN_LENGTH} characters or more. This one has ${password.length}.` : "";
}

function Reset(props: { app: AppState }) {
  const [password, setPassword] = createSignal("");
  const [again, setAgain] = createSignal("");
  const [tried, setTried] = createSignal(false);
  const againProblem = () => (again() === password() ? "" : "The two passwords are not the same.");

  const submit = (event: SubmitEvent) => {
    event.preventDefault();
    setTried(true);
    if (passwordProblem(password()) || againProblem()) return;
    props.app.toast("Password changed. Sign in with it.");
    location.hash = "signin";
  };

  return (
    <form class="grid gap-5" onSubmit={submit} novalidate>
      <Title>Set a new password</Title>
      <Password label="New password" value={password()} onInput={setPassword} error={tried() ? passwordProblem(password()) : ""} hint={`${MIN_LENGTH} characters or more.`} autocomplete="new-password" />
      <Password label="The same password again" value={again()} onInput={setAgain} error={tried() ? againProblem() : ""} autocomplete="new-password" />
      <Submit>Change the password</Submit>
      <p>
        <Go to="signin">Back to sign in</Go>
      </p>
    </form>
  );
}

function Join(props: { app: AppState }) {
  const [name, setName] = createSignal("");
  const [password, setPassword] = createSignal("");
  const [tried, setTried] = createSignal(false);
  const nameProblem = () => (name().trim() === "" ? "Enter your name." : "");

  const submit = (event: SubmitEvent) => {
    event.preventDefault();
    setTried(true);
    if (nameProblem() || passwordProblem(password())) return;
    props.app.signIn(INVITED);
  };

  return (
    <form class="grid gap-5" onSubmit={submit} novalidate>
      <Title
        note={
          <>
            Shivam invited <span class="mono text-fg">{INVITED}</span> as a member.
          </>
        }
      >
        Join Chatwoot on Olly
      </Title>
      <Field label="Your name" error={tried() ? nameProblem() : ""}>
        <Input tall value={name()} onInput={setName} invalid={tried() && !!nameProblem()} autocomplete="name" />
      </Field>
      <Password label="Password" value={password()} onInput={setPassword} error={tried() ? passwordProblem(password()) : ""} hint={`${MIN_LENGTH} characters or more.`} autocomplete="new-password" />
      <Submit>Create the account</Submit>
      <p>
        <Go to="signin">Sign in with another account</Go>
      </p>
    </form>
  );
}
