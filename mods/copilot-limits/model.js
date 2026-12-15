const KINDS = { premium: "Premium requests", chat: "Chat", completions: "Completions" };
const SHORTS = { premium: "mo", chat: "chat", completions: "comp" };
const ORDER = { premium: 0, chat: 1, completions: 2 };

const kindOrder = (window) => ORDER[window?.kind] ?? 3;

export function windowLabel(window) {
  return KINDS[window?.kind] ?? (window?.window || "Usage");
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
  return SHORTS[window?.kind] ?? (window?.window || "use");
}

export function badgeParts(windows = []) {
  return [...windows].filter((w) => remaining(w) !== null)
    .sort((a, b) => kindOrder(a) - kindOrder(b))
    .map((w) => `${shortLabel(w)} ${remaining(w)}%`);
}

export function quotaDetail(window) {
  if (typeof window?.remaining !== "number" || typeof window?.entitlement !== "number" || window.entitlement <= 0) {
    return null;
  }
  const base = `${window.remaining} / ${window.entitlement} left`;
  return window.overageCount > 0 ? `${base} · +${window.overageCount} overage` : base;
}

export function tightest(windows = []) {
  const ranked = windows.filter((w) => remaining(w) !== null);
  if (!ranked.length) return null;
  return ranked.reduce((lowest, w) => {
    const a = remaining(w), b = remaining(lowest);
    return a < b || (a === b && kindOrder(w) < kindOrder(lowest)) ? w : lowest;
  });
}
