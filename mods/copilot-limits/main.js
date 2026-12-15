import { View, div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { appHome, exec, theme, openOverlay, props as hostProps } from "herdr";
import { windowLabel, remaining, resetLabel, tightest, badgeParts, quotaDetail } from "./model.js";

export default class CopilotLimits extends View {
  init(given = {}, cx) {
    const props = { ...(hostProps() || {}), ...(given || {}) };
    this.details = props.details === true;
    this.data = props.data || null;
    this.error = props.error || null;
    this.busy = false;
    this.expanded = true;
    if (this.details) return;
    this.refresh(cx);
    cx.timer.every(300000, (cx) => this.refresh(cx));
  }

  refresh(cx) {
    if (this.busy) return;
    this.busy = true;
    cx.notify();
    cx.spawn(async (cx) => {
      try {
        const result = await exec("/usr/bin/python3", [`${appHome()}/mods/copilot-limits/probe.py`]);
        const data = JSON.parse(result.stdout);
        this.error = data.error || null;
        this.data = this.error ? (data.retryable ? this.data : null) : data;
      } catch (_) {
        this.data = null;
        this.error = "Unable to read GitHub Copilot limits";
      } finally {
        this.busy = false;
        cx.notify();
      }
    });
  }

  render() {
    const t = theme();
    const windows = this.data?.windows || [];
    const unlimited = this.data?.unlimited || [];
    const lowest = remaining(tightest(windows));
    const stale = Boolean(this.error) && lowest !== null;
    const summary = stale ? `${lowest}% left · stale` : this.error ? "Unavailable"
      : lowest !== null ? `${lowest}% left` : this.busy ? "Loading…" : "No limits reported";
    if (!this.details) {
      const parts = badgeParts(windows).join(" · ");
      const label = stale ? `Copilot ${parts} · stale` : this.error ? "Copilot · unavailable"
        : lowest !== null ? `Copilot ${parts}` : this.busy ? "Copilot …" : "Copilot —";
      return h_flex().size_full().items_center().px(12).text_size(11).text_color(t.muted)
        .child(div().id("copilot-limits-badge").cursor_pointer().child(label)
          .on_click(() => openOverlay({ mod: "copilot-limits", kind: "popup", width: 320, height: 240,
            props: { details: true, data: this.data, error: this.error } })));
    }
    const body = v_flex().gap(5);
    if (this.error && !stale) {
      body.child(div().text_color(t.muted).child(this.error));
    } else {
      if (this.error) body.child(div().text_color(t.muted).child(`${this.error}; showing last reading`));
      for (const window of windows) {
        const percent = remaining(window);
        const color = percent !== null && percent <= 10 ? t.blocked : t.accent;
        const detail = quotaDetail(window);
        const reset = resetLabel(window.resetsAt, undefined, window);
        const sub = detail ? `${detail} · ${reset}` : reset;
        body.child(v_flex().gap(3)
          .child(h_flex().justify_between()
            .child(div().text_color(window.active ? t.foreground : t.muted).child(windowLabel(window)))
            .child(div().text_color(color).child(percent === null ? "Unknown" : `${percent}% left`)))
          .child(div().h(3).w_full().bg(t.border).rounded(2)
            .child(div().h(3).w(`${percent ?? 0}%`).bg(color).rounded(2)))
          .child(div().text_size(10).text_color(t.muted).child(sub)));
      }
      if (!windows.length) body.child(div().text_color(t.muted).child("No limits reported"));
      if (this.expanded) {
        if (unlimited.length) {
          body.child(div().text_color(t.muted).child(`Unlimited: ${unlimited.join(", ")}`));
        }
        if (this.data?.fetchedAt) body.child(div().text_color(t.muted).child(`Updated ${new Date(this.data.fetchedAt * 1000).toLocaleTimeString()}`));
        body.child(div().text_color(t.dim).child("Local GitHub Copilot account · read-only · every 5 min"));
      }
    }
    return v_flex().size_full().px(12).py(8).gap(7).text_size(11).text_color(t.foreground)
      .overflow_y_scrollbar()
      .child(h_flex().items_center().justify_between().gap(5)
        .child(div().id("copilot-details").cursor_pointer().font_semibold().child(`Copilot · ${summary}`)
          .on_click((_event, cx) => { this.expanded = !this.expanded; cx.notify(); }))
        .child(div().id("copilot-refresh").cursor_pointer().text_color(t.muted).child(this.busy ? "…" : "↻")
          .on_click((_event, cx) => this.refresh(cx))))
      .child(body);
  }
}
