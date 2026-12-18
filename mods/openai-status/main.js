import { View, div, svg } from "gpui-kit";
import { h_flex } from "gpui-base";
import { spaces, agents, theme, run, window, keys, exec, appHome, openOverlay, readTextFile } from "herdr";

// One badge per subscription. Each mod's probe reads only its own local account.
const left = (w) => Math.max(0, Math.min(100, Math.round(100 - w.usedPercent)));
// Claude reports several windows at once; a single number would hide the weekly
// and per-model scopes, so the badge names each one.
const claudeShort = (w) => w.model ?? (w.kind === "session" ? "5h" : "wk");
const openaiShort = (w) => {
  const m = w.windowDurationMins;
  if (m === 10080) return "wk";
  if (typeof m !== "number" || m <= 0) return "use";
  return m % 1440 === 0 ? `${m / 1440}d` : `${Math.round(m / 60)}h`;
};
const agyShort = (w) => (w.kind === "session" ? "5h" : w.kind === "weekly" ? "wk" : (w.window || "use"));
const agyOrder = (w) => (w.kind === "session" ? 0 : w.kind === "weekly" ? 1 : 2);
const opencodeGoShort = (w) => (w.kind === "session" ? "5h" : w.kind === "weekly" ? "wk" : w.kind === "monthly" ? "mo" : (w.window || "use"));
const opencodeGoOrder = (w) => (w.kind === "session" ? 0 : w.kind === "weekly" ? 1 : w.kind === "monthly" ? 2 : 3);
const copilotShort = (w) => (w.kind === "premium" ? "mo" : w.kind === "chat" ? "chat" : w.kind === "completions" ? "comp" : (w.window || "use"));
const copilotOrder = (w) => (w.kind === "premium" ? 0 : w.kind === "chat" ? 1 : w.kind === "completions" ? 2 : 3);
const prBadge = (state, branch, t) => {
  const data = state.data;
  const total = typeof data?.totalUnresolved === "number" && Number.isFinite(data.totalUnresolved)
    ? Math.max(0, Math.round(data.totalUnresolved)) : null;
  const stale = Boolean(state.error) && total !== null;
  const here = branch && Array.isArray(data?.prs)
    ? data.prs.filter((pr) => pr?.branch === branch).reduce((s, pr) => s + (pr.unresolvedCount || 0), 0)
    : 0;
  let label = state.error && !stale ? "PRs · unavailable"
    : total === null ? (state.busy ? "PRs …" : "PRs —")
    : total === 0 ? "PRs 0"
    : here > 0 && here < total ? `PRs ${total} (${here} here)`
    : here > 0 ? `PRs ${here} here`
    : `PRs ${total} unresolved`;
  if (stale) label = `${label} · stale`;
  return { label, color: here > 0 ? t.blocked : null };
};
const agyParts = (windows) => {
  const gemini = windows.filter((w) => w.groupKey === "gemini").sort((a, b) => agyOrder(a) - agyOrder(b));
  if (!gemini.length) return [...windows].sort((a, b) => agyOrder(a) - agyOrder(b)).map((w) => `${agyShort(w)} ${left(w)}%`);
  const parts = gemini.map((w) => `${agyShort(w)} ${left(w)}%`);
  const others = new Map();
  for (const w of windows) {
    if (w.groupKey === "gemini") continue;
    const key = w.groupKey || w.group || "other";
    const prev = others.get(key);
    if (!prev || left(w) < left(prev) || (left(w) === left(prev) && agyOrder(w) < agyOrder(prev))) others.set(key, w);
  }
  for (const [key, w] of others) parts.push(`${key === "3p" ? "3P" : (w.group || key)} ${left(w)}%`);
  return parts;
};

const PROVIDERS = [
  { id: "openai", name: "OpenAI", mod: "openai-limits", fallback: "Unable to read Codex limits",
    windows: (data) => (data?.buckets || []).flatMap((b) => b.windows),
    parts: (windows) => [...windows]
      .sort((a, b) => (a.windowDurationMins ?? Infinity) - (b.windowDurationMins ?? Infinity))
      .map((w) => `${openaiShort(w)} ${left(w)}%`) },
  { id: "claude", name: "Claude", mod: "claude-limits", fallback: "Unable to read Claude limits",
    windows: (data) => data?.windows || [],
    parts: (windows) => [...windows]
      .sort((a, b) => (a.kind === "session" ? 0 : 1) - (b.kind === "session" ? 0 : 1))
      .map((w) => `${claudeShort(w)} ${left(w)}%`) },
  { id: "antigravity", name: "Gemini", mod: "antigravity-limits", height: 300,
    fallback: "Unable to read Antigravity limits",
    windows: (data) => data?.windows || [],
    parts: agyParts },
  { id: "opencode-go", name: "OpenCode Go", mod: "opencode-go-limits", height: 260,
    fallback: "Unable to read OpenCode Go limits",
    windows: (data) => data?.windows || [],
    parts: (windows) => [...windows]
      .sort((a, b) => opencodeGoOrder(a) - opencodeGoOrder(b))
      .map((w) => `${opencodeGoShort(w)} ${left(w)}%`) },
  { id: "copilot", name: "Copilot", mod: "copilot-limits", height: 240,
    fallback: "Unable to read GitHub Copilot limits",
    windows: (data) => data?.windows || [],
    parts: (windows) => [...windows]
      .sort((a, b) => copilotOrder(a) - copilotOrder(b))
      .map((w) => `${copilotShort(w)} ${left(w)}%`) },
  { id: "pr-comments", name: "PRs", mod: "pr-comments", width: 420, height: 360,
    fallback: "Unable to read GitHub PR comments",
    badge: prBadge },
];

function activeProviders(config) {
  if (!config || typeof config !== "object") return PROVIDERS;
  const enabled = Array.isArray(config.enabled) ? new Set(config.enabled) : null;
  const disabled = Array.isArray(config.disabled) ? new Set(config.disabled) : new Set();
  return PROVIDERS.filter((p) => (!enabled || enabled.has(p.id)) && !disabled.has(p.id));
}

export default class WorkspaceStatus extends View {
  init(_props, cx) {
    this.providers = PROVIDERS;
    this.limits = {};
    for (const provider of PROVIDERS) this.limits[provider.id] = { data: null, error: null, busy: false, retries: 0 };
    this.refresh(cx);
    cx.timer.every(300000, (cx) => this.refresh(cx));
  }

  refresh(cx) {
    cx.spawn(async (cx) => {
      try {
        const raw = await readTextFile(`${appHome()}/limits.json`);
        this.providers = activeProviders(raw ? JSON.parse(raw) : null);
      } catch (_) {
        this.providers = PROVIDERS;
      }
      cx.notify();
      for (const provider of this.providers) {
        this.limits[provider.id].retries = 0;
        this.refreshOne(provider, cx);
      }
    });
  }

  refreshOne(provider, cx) {
    const state = this.limits[provider.id];
    if (state.busy) return;
    state.busy = true;
    cx.spawn(async (cx) => {
      let retry = false;
      try {
        const result = await exec("/usr/bin/python3", [`${appHome()}/mods/${provider.mod}/probe.py`]);
        const data = JSON.parse(result.stdout);
        state.error = data.error || null;
        // A transient failure keeps the last reading, shown as stale; any other
        // failure clears it rather than misrepresent another account.
        state.data = state.error ? (data.retryable ? state.data : null) : data;
        if (!state.error) state.retries = 0;
        else if (data.retryable && !state.data && state.retries < 2) {
          state.retries += 1;
          retry = true;
        }
      } catch (_) {
        state.data = null;
        state.error = provider.fallback;
      } finally {
        state.busy = false;
        cx.notify();
        if (retry) cx.timer.after(15000, (cx) => this.refreshOne(provider, cx));
      }
    });
  }

  badge(provider, branch, t) {
    const state = this.limits[provider.id];
    let label;
    let color = null;
    if (provider.badge) {
      ({ label, color } = provider.badge(state, branch, t));
    } else {
      const windows = provider.windows(state.data)
        .filter(w => typeof w.usedPercent === "number" && Number.isFinite(w.usedPercent))
        .sort((a, b) => b.usedPercent - a.usedPercent);
      const window = windows[0];
      let reset = "";
      if (window && typeof window.resetsAt === "number" && Number.isFinite(window.resetsAt)) {
        const hours = Math.ceil((window.resetsAt - Date.now() / 1000) / 3600);
        reset = hours <= 0 ? " · reset due" : hours >= 24
          ? ` · resets in ${Math.floor(hours / 24)}d ${hours % 24}h`
          : ` · resets in ${hours}h`;
      }
      const parts = provider.parts(windows).join(" · ");
      label = state.error && window ? `${provider.name} ${parts} · stale`
        : state.error ? `${provider.name} · unavailable`
        : window ? `${provider.name} ${parts}${reset}`
        : state.busy ? `${provider.name} …` : `${provider.name} —`;
    }
    const el = div().id(`${provider.id}-limits-badge`).cursor_pointer().child(label);
    if (color) el.text_color(color);
    return el.on_click((_e, cx) => {
      if (state.error) this.refreshOne(provider, cx);
      openOverlay({ mod: provider.mod, kind: "popup", width: provider.width ?? 320, height: provider.height ?? 240,
        props: { details: true, data: state.data, error: state.error, branch } });
    });
  }
  // The palette key as actually bound, not a hardcoded one; without a
  // binding the hint stays useful ("commands") instead of lying.
  hint(t) {
    const mac = window()?.platform === "macos";
    const mod = { cmd: mac ? "⌘" : "Ctrl+", ctrl: mac ? "⌃" : "Ctrl+", shift: mac ? "⇧" : "Shift+", alt: mac ? "⌥" : "Alt+", option: mac ? "⌥" : "Alt+" };
    const b = keys().find((k) => k.section === "global" && k.action === "app.palette");
    const parts = b && b.keys.endsWith("--") ? [...b.keys.slice(0, -2).split("-"), "-"] : b?.keys.split("-");
    const key = parts && parts.map((p) => mod[p.toLowerCase()] ?? p.toUpperCase()).join("");
    return key ? `${key}  commands` : "commands";
  }

  render() {
    const t = theme();
    const space = spaces().find(s => s.active);
    const list = agents();
    const needs = list.filter(a => a.status === "blocked").length;
    const label = (icon, text) => h_flex().gap(6).items_center().child(svg(`mods/workspace-chrome/${icon}.svg`).size(13)).child(text);
    return h_flex().size_full().px(14).gap(16).items_center().bg(t.chrome).border_t(1).border_color(t.border).text_size(11.8).text_color(t.muted)
      .child(label(space?.machine ? "server" : "monitor", space?.machine ?? "This computer"))
      .when(Boolean(space?.branch), el => el.child(label("branch", space.branch)))
      .child(h_flex().gap(6).items_center().child(div().size(6).rounded(3).bg(t.dim)).child(`${list.length} agents`)
        .when(needs > 0, el => el.child(div().text_color(t.blocked).child(`· ${needs} needs you`))))
      .children(this.providers.map((provider) => this.badge(provider, space?.branch || null, t)))
      .child(div().flex_1())
      .child(div().id("palette").text_color(t.dim).on_click(() => run("app.palette")).child(this.hint(t)));
  }
}
