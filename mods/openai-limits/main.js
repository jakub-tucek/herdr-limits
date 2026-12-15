import { View, div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { appHome, exec, theme, openOverlay, props as hostProps } from "herdr";
import { windowLabel, remaining, resetLabel } from "./model.js";

export default class OpenAILimits extends View {
  init(given = {}, cx) {
    // Overlays pass props as the argument, layout blocks through props().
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
        const result = await exec("/usr/bin/python3", [`${appHome()}/mods/openai-limits/probe.py`]);
        const data = JSON.parse(result.stdout);
        this.error = data.error || null;
        // Clear old account data on failure rather than misrepresent another account.
        this.data = this.error ? null : data;
      } catch (_) {
        this.data = null;
        this.error = "Unable to read Codex limits";
      } finally {
        this.busy = false;
        cx.notify();
      }
    });
  }

  render() {
    const t = theme();
    const buckets = this.data?.buckets || [];
    const windows = buckets.flatMap((bucket) => bucket.windows.map((window) => ({ bucket, window })));
    const left = windows.map(({ window }) => remaining(window)).filter((n) => n !== null);
    const summary = this.error ? "Unavailable" : left.length ? `${Math.min(...left)}% left` : this.busy ? "Loading…" : "No limits reported";
    if (!this.details) {
      const label = this.error ? "OpenAI · unavailable" : left.length ? `OpenAI ${Math.min(...left)}%` : this.busy ? "OpenAI …" : "OpenAI —";
      return h_flex().size_full().items_center().px(12).text_size(11).text_color(t.muted)
        .child(div().id("openai-limits-badge").cursor_pointer().child(label)
          .on_click(() => openOverlay({ mod: "openai-limits", kind: "popup", width: 320, height: 240,
            props: { details: true, data: this.data, error: this.error } })));
    }
    const body = v_flex().gap(5);
    if (this.error) {
      body.child(div().text_color(t.muted).child(this.error));
    } else {
      for (const { bucket, window } of windows) {
        const percent = remaining(window);
        const color = percent !== null && percent <= 10 ? t.blocked : t.accent;
        body.child(v_flex().gap(3)
          .child(h_flex().justify_between()
            .child(div().child(`${bucket.id === "codex" ? "" : `${bucket.name} · `}${windowLabel(window.windowDurationMins)}`))
            .child(div().text_color(color).child(percent === null ? "Unknown" : `${percent}% left`)))
          .child(div().h(3).w_full().bg(t.border).rounded(2)
            .child(div().h(3).w(`${percent ?? 0}%`).bg(color).rounded(2)))
          .child(div().text_size(10).text_color(t.muted).child(resetLabel(window.resetsAt))));
      }
      if (!windows.length) body.child(div().text_color(t.muted).child("No limits reported"));
      if (this.expanded) {
        for (const bucket of buckets) {
          if (bucket.plan) body.child(div().child(`Plan: ${bucket.plan}`));
          if (bucket.credits?.unlimited) body.child(div().child("Credits: unlimited"));
          else if (bucket.credits?.balance != null) body.child(div().child(`Credits: ${String(bucket.credits.balance).replace(/\.0+$/, "")}`));
        }
        if (this.data?.fetchedAt) body.child(div().text_color(t.muted).child(`Updated ${new Date(this.data.fetchedAt * 1000).toLocaleTimeString()}`));
        body.child(div().text_color(t.dim).child("Local ChatGPT account · read-only · every 5 min"));
      }
    }
    return v_flex().size_full().px(12).py(8).gap(7).text_size(11).text_color(t.foreground)
      .overflow_y_scrollbar()
      .child(h_flex().items_center().justify_between().gap(5)
        .child(div().id("openai-details").cursor_pointer().font_semibold().child(`OpenAI · ${summary}`)
          .on_click((_event, cx) => { this.expanded = !this.expanded; cx.notify(); }))
        .child(div().id("openai-refresh").cursor_pointer().text_color(t.muted).child(this.busy ? "…" : "↻")
          .on_click((_event, cx) => this.refresh(cx))))
      .child(body);
  }
}
