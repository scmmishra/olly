# Olly UI mock

This is a reference mock for the future Olly app. It shows how the app could look and behave. It is not the app.

Nothing here talks to the engine. All data is made up and lives in `src/data.ts`. It is one fixed set of 2 hours, for a Chatwoot setup with three services.

## Run it

```sh
pnpm install
pnpm dev
```

Open http://localhost:4410. The mock starts signed out. Any email and password work.

`pnpm build` type-checks the code and builds it.

## What it covers

- **Sign in:** sign in, forgot password, set a new password, accept an invite.
- **Logs:** a histogram over a table of lines, with facets for level and service. The table can switch to patterns, and compare them with the time before a deploy.
- **Traces:** a list, a waterfall for each trace, and a timeline of one id across services.
- **Services:** rate, failures and p95 for each service, with its log patterns against their usual rate.
- **Dashboards:** three dashboards, and a form to add a panel.
- **Alerts:** rules with their charts, a form for a new rule, and mute.
- **Settings:** sources, retention, members, notifications and deploys.

The time range applies to every page. Drag across the Logs histogram to pick a shorter range.

## What is not real

- The engine has no login, no members, no alert rules and no dashboards today. These pages are proposals.
- The engine has no endpoint for deploys. The deploy flag on the charts needs one.
- The environment picker changes the name only. The data stays the same.
- Text search in Logs looks at the 160 loaded lines, not at all lines.
- The layout is made for screens of 1280 px and wider.

## The look

The colors and the two typefaces come from olly.shivam.dev. The rules behind the look are in `src/index.css`:

- The background of an area is its sky. Bone is for reading data. Night is for the frame of the app and for one record. Red is for something that fails.
- Red marks a failure and nothing else: an error line, a failed span, a firing alert.
- Anybody has a width axis. Narrow and heavy names a thing or states a number. The normal width is for sentences.
- Martian Mono is for anything the machine wrote.

## Code

The mock uses Solid 2, Vite and Tailwind 4. Solid 2 needs `vite-plugin-solid` 3, which is a pre-release.

| File | What it holds |
|---|---|
| `src/data.ts` | The made-up data |
| `src/state.ts` | The state that pages share: sign-in, time range, filters, rules, dashboards |
| `src/rules.ts` | What a rule can watch, and when it fires |
| `src/panels.ts` | The panels of a dashboard |
| `src/shell.tsx` | The sidebar, page head, and controls |
| `src/charts.tsx` | The charts |
| `src/text.tsx` | How a pattern and a line are shown |
| `src/pages/` | One file for each page |
