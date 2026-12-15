const KINDS = { session: "5-hour", weekly: "Weekly" };

export function windowLabel(window) {
  const base = KINDS[window?.kind] ?? (window?.window || "Usage");
  return window?.group ? `${window.group} · ${base}` : base;
}

export function remaining(window) {
  return typeof window?.usedPercent === "number" && Number.isFinite(window.usedPercent)
    ? Math.max(0, Math.min(100, Math.round(100 - window.usedPercent))) : null;
}

export function resetLabel(timestamp, now = Date.now() / 1000, window = null) {
  if (typeof timestamp !== "number" || !Number.isFinite(timestamp) || timestamp <= 0) {
    return remaining(window) === 100 ? "Unused" : "Reset unknown";
  }
  const hours = Math.ceil((timestamp - now) / 3600);
  if (hours <= 0) return "Reset due; refresh";
  return hours >= 24 ? `Resets in ${Math.floor(hours / 24)}d ${hours % 24}h` : `Resets in ${hours}h`;
}

export function shortLabel(window) {
  return window?.kind === "session" ? "5h" : window?.kind === "weekly" ? "wk" : (window?.window || "use");
}

const kindOrder = (window) => (window?.kind === "session" ? 0 : window?.kind === "weekly" ? 1 : 2);

export function badgeParts(windows = []) {
  const valid = windows.filter((w) => remaining(w) !== null);
  const gemini = valid.filter((w) => w.groupKey === "gemini").sort((a, b) => kindOrder(a) - kindOrder(b));
  if (!gemini.length) {
    return [...valid].sort((a, b) => kindOrder(a) - kindOrder(b)).map((w) => `${shortLabel(w)} ${remaining(w)}%`);
  }
  const parts = gemini.map((w) => `${shortLabel(w)} ${remaining(w)}%`);
  const others = new Map();
  for (const w of valid) {
    if (w.groupKey === "gemini") continue;
    const key = w.groupKey || w.group || "other";
    const prev = others.get(key);
    if (!prev || remaining(w) < remaining(prev) || (remaining(w) === remaining(prev) && kindOrder(w) < kindOrder(prev))) {
      others.set(key, w);
    }
  }
  for (const [key, w] of others) {
    parts.push(`${key === "3p" ? "3P" : (w.group || key)} ${remaining(w)}%`);
  }
  return parts;
}

export function tightest(windows = []) {
  const ranked = windows.filter((w) => remaining(w) !== null);
  if (!ranked.length) return null;
  return ranked.reduce((lowest, w) => {
    const a = remaining(w), b = remaining(lowest);
    return a < b || (a === b && kindOrder(w) < kindOrder(lowest)) ? w : lowest;
  });
}
