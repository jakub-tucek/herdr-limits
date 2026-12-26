import { View, div, svg } from "gpui-kit";
import { h_flex } from "gpui-base";
import { spaces, agents, theme, run, window, keys, exec, appHome, openOverlay, readTextFile, settings } from "herdr";
import { STAGES, badgeText, pickStage } from "./model.js";

const BRANCH_MAX = 220;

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
    parts: agyParts,
    tight: (w) => `${w.groupKey === "3p" ? "3P" : agyShort(w)} ${left(w)}%` },
  { id: "opencode-go", name: "OpenCode Go", short: "Go", mod: "opencode-go-limits", height: 260,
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
    this.width = 0;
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

  reading(provider) {
    const state = this.limits[provider.id];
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
    return { name: provider.name, short: provider.short, reset, error: state.error, busy: state.busy,
      parts: provider.parts(windows),
      tight: window ? provider.tight?.(window) ?? provider.parts([window])[0] : "",
      percent: window ? left(window) : null };
  }

  badge(provider, reading, stage) {
    const state = this.limits[provider.id];
    return div().id(`${provider.id}-limits-badge`).flex_none().cursor_pointer()
      .child(badgeText(reading, stage)).tooltip(badgeText(reading, STAGES[0]))
      .on_click((_e, cx) => {
        if (state.error) this.refreshOne(provider, cx);
        openOverlay({ mod: provider.mod, kind: "popup", width: 320, height: provider.height ?? 240,
          props: { details: true, data: state.data, error: state.error } });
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
    const needs = agents().filter(a => a.status === "blocked").length;
    const machine = space?.machine ?? "This computer";
    const needsText = needs > 0 ? `${needs} needs you` : null;
    const hint = this.hint(t);
    const readings = this.providers.map((provider) => [provider, this.reading(provider)]);
    const stage = pickStage(this.width, (s) => [
      { text: machine, extra: 19 },
      ...(space?.branch && s.branch ? [{ text: space.branch, extra: 19, max: BRANCH_MAX }] : []),
      ...(needsText ? [{ text: needsText }] : []),
      ...readings.map(([, reading]) => ({ text: badgeText(reading, s) })),
      { text: hint },
    ], { gap: 16, padding: 14 });
    const label = (icon, text) => h_flex().gap(6).items_center().min_w(0)
      .child(svg(`mods/workspace-chrome/${icon}.svg`).size(13).flex_none()).child(div().min_w(0).truncate().child(text));
    return h_flex().id("workspace-status").size_full().px(14).gap(16).items_center().bg(t.chrome).border_t(1).border_color(t.border).text_size(11.8).text_color(t.muted)
      .on_size_change((size, cx) => {
        const width = size.width / (settings().zoom || 1);
        if (width === this.width) return;
        this.width = width;
        cx.notify();
      })
      .child(label(space?.machine ? "server" : "monitor", machine).flex_none())
      .when(Boolean(space?.branch) && stage.branch, el => el.child(label("branch", space.branch).max_w(BRANCH_MAX)))
      .when(Boolean(needsText), el => el.child(div().flex_none().text_color(t.blocked).child(needsText)))
      .child(h_flex().flex_1().min_w(0).overflow_hidden().gap(16).items_center()
        .children(readings.map(([provider, reading]) => this.badge(provider, reading, stage))))
      .child(div().id("palette").flex_none().text_color(t.dim).on_click(() => run("app.palette")).child(hint));
  }
}
