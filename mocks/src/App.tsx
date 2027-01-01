import { Match, Show, Switch, onSettled } from "solid-js";
import { Sidebar, Toasts } from "./shell";
import { PAGES, RangeProvider, createAppState } from "./state";
import Auth from "./pages/Auth";
import Logs from "./pages/Logs";
import Traces from "./pages/Traces";
import Services from "./pages/Services";
import Dashboards from "./pages/Dashboards";
import Alerts from "./pages/Alerts";
import Settings from "./pages/Settings";

export default function App() {
  const app = createAppState();

  onSettled(() => {
    // The number keys open the pages, in the order of the sidebar.
    const onKey = (event: KeyboardEvent) => {
      const typing = event.target instanceof HTMLInputElement || event.target instanceof HTMLSelectElement;
      const page = PAGES[Number(event.key) - 1];
      if (page && !typing && !app.authPage() && !event.metaKey && !event.ctrlKey) app.open(page);
    };
    app.sync();
    addEventListener("hashchange", app.sync);
    addEventListener("keydown", onKey);
    return () => {
      removeEventListener("hashchange", app.sync);
      removeEventListener("keydown", onKey);
    };
  });

  return (
    <RangeProvider value={app.range}>
      <Show when={!app.authPage()} fallback={<Auth app={app} />}>
        <Show when={app.email()}>
          <div data-sky="night" class="flex h-dvh">
            <Sidebar app={app} />
            <div data-sky="bone" class="my-2 mr-2 flex min-w-0 flex-1 flex-col overflow-hidden rounded-xl">
              <Switch>
                <Match when={app.page() === "Logs"}>
                  <Logs app={app} />
                </Match>
                <Match when={app.page() === "Traces"}>
                  <Traces app={app} />
                </Match>
                <Match when={app.page() === "Services"}>
                  <Services app={app} />
                </Match>
                <Match when={app.page() === "Dashboards"}>
                  <Dashboards app={app} />
                </Match>
                <Match when={app.page() === "Alerts"}>
                  <Alerts app={app} />
                </Match>
                <Match when={app.page() === "Settings"}>
                  <Settings app={app} />
                </Match>
              </Switch>
            </div>
          </div>
        </Show>
      </Show>
      <Toasts app={app} />
    </RangeProvider>
  );
}
