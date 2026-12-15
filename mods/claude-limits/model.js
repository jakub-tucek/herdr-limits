const KINDS = { session: "5-hour", weekly_all: "Weekly", weekly_scoped: "Weekly" };

export function windowLabel(window) {
  const base = KINDS[window?.kind] ?? (window?.group === "weekly" ? "Weekly" : "Usage");
  return window?.model ? `${base} · ${window.model}` : base;
}

export function remaining(window) {
  return typeof window?.usedPercent === "number" && Number.isFinite(window.usedPercent)
    ? Math.max(0, Math.min(100, Math.round(100 - window.usedPercent))) : null;
}

export function resetLabel(timestamp, now = Date.now() / 1000) {
  if (typeof timestamp !== "number" || !Number.isFinite(timestamp)) return "Reset unknown";
  const hours = Math.ceil((timestamp - now) / 3600);
  if (hours <= 0) return "Reset due; refresh";
  return hours >= 24 ? `Resets in ${Math.floor(hours / 24)}d ${hours % 24}h` : `Resets in ${hours}h`;
}

// A badge has room for a word per window: the model scope names itself, the
// account-wide ones are the 5-hour session and the week.
export function shortLabel(window) {
  return window?.model ?? (window?.kind === "session" ? "5h" : "wk");
}

// Every window the account reports, session first: one number would hide the
// weekly total and the per-model scopes.
export function badgeParts(windows = []) {
  return [...windows].filter((w) => remaining(w) !== null)
    .sort((a, b) => (a.kind === "session" ? 0 : 1) - (b.kind === "session" ? 0 : 1))
    .map((w) => `${shortLabel(w)} ${remaining(w)}%`);
}

// The window that will stop work first: lowest remaining, session before weekly.
export function tightest(windows = []) {
  const ranked = windows.filter((w) => remaining(w) !== null);
  if (!ranked.length) return null;
  return ranked.reduce((lowest, w) => (remaining(w) < remaining(lowest) ? w : lowest));
}
