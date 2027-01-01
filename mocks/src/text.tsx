import { For } from "solid-js";

const VARIABLE = /\{[^}]+\}/;

// Shows a pattern. The parts that vary get a dotted underline.
export function PatternText(props: { text: string }) {
  const parts = () => props.text.split(/(\{[^}]+\})/).filter((part) => part !== "");
  return (
    <span class="mono">
      <For each={parts()}>
        {(part) =>
          part.startsWith("{") ? (
            <span class="text-soft underline decoration-fg/30 decoration-dotted underline-offset-4">{part.slice(1, -1)}</span>
          ) : (
            <>{part}</>
          )
        }
      </For>
    </span>
  );
}

const matchers = new Map<string, RegExp>();

// Splits a line into the text its pattern fixes and the values that vary.
function split(line: string, pattern: string): { text: string; varies: boolean }[] {
  if (!matchers.has(pattern)) {
    const fixed = pattern.split(VARIABLE).map((part) => part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
    matchers.set(pattern, new RegExp(`^${fixed.join("(.+?)")}$`));
  }
  const found = matchers.get(pattern)!.exec(line);
  if (!found) return [{ text: line, varies: false }];
  return pattern
    .split(VARIABLE)
    .flatMap((fixed, i) => [
      { text: fixed, varies: false },
      { text: found[i + 1] ?? "", varies: true },
    ])
    .filter((part) => part.text !== "");
}

// Shows a line. The values that vary are at full strength and the fixed text
// is quieter, so the eye lands on what is different in this line.
export function LineText(props: { text: string; pattern: string }) {
  return (
    <span class="mono">
      <For each={split(props.text, props.pattern)}>{(part) => <span class={part.varies ? "text-fg" : "text-fg/65"}>{part.text}</span>}</For>
    </span>
  );
}
