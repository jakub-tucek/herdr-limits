// Widest first. The branch goes before any limit does; the sidebar shows it too.
export const STAGES = [
  { windows: "all", reset: true, branch: true },
  { windows: "all", branch: true },
  { windows: "all" },
  { windows: "core" },
  { windows: "core", short: true },
  { windows: "tight", short: true },
  { windows: "percent", short: true },
];
const FALLBACK = STAGES[4];

// 5-hour and weekly, plus the tightest window when that is another one.
export function coreParts(parts, tight) {
  const core = parts.filter((part) => /^(5h|wk) /.test(part));
  return !tight || core.includes(tight) ? core : [...core, tight];
}

export function badgeText({ name, short, parts, tight, percent, reset, error, busy }, stage) {
  const label = stage.short ? short ?? name : name;
  if (percent === null) {
    if (error) return stage.short ? `${label} !` : `${label} · unavailable`;
    return busy ? `${label} …` : `${label} —`;
  }
  const value = {
    all: () => parts.join(" · "),
    core: () => coreParts(parts, tight).join(" · "),
    tight: () => tight,
    percent: () => `${percent}%`,
  }[stage.windows]();
  if (error) return stage.windows === "percent" ? `${label} ${value}?` : `${label} ${value} · stale`;
  return `${label} ${value}${stage.reset ? reset : ""}`;
}

// Text can't be measured from a mod, so widths are estimated for the bar's 11.8px font.
const CHAR = 6.4;
export const textWidth = (text) => [...text].length * CHAR;

/** First stage whose items fit; `items(stage)` returns [{ text, extra }]. */
export function pickStage(width, items, { gap, padding }) {
  if (!width) return FALLBACK;
  return STAGES.find((stage) => {
    const list = items(stage);
    const used = list.reduce((sum, item) => sum + Math.min(item.max ?? Infinity, textWidth(item.text) + (item.extra ?? 0)), 0);
    return used + gap * list.length + padding * 2 <= width;
  }) ?? STAGES.at(-1);
}
