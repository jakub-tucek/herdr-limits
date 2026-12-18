import { View, div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { appHome, exec, theme, openOverlay, spaces, props as hostProps } from "herdr";
import { totalUnresolved, branchUnresolved, orderedPrs, badgeText, threadLocation } from "./model.js";

export default class PrComments extends View {
  init(given = {}, cx) {
    const props = { ...(hostProps() || {}), ...(given || {}) };
    this.details = props.details === true;
    this.branch = props.branch || null;
    this.data = props.data || null;
    this.error = props.error || null;
    this.busy = false;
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
        const result = await exec("/usr/bin/python3", [`${appHome()}/mods/pr-comments/probe.py`]);
        const data = JSON.parse(result.stdout);
        this.error = data.error || null;
        this.data = this.error ? (data.retryable ? this.data : null) : data;
      } catch (_) {
        this.data = null;
        this.error = "Unable to read GitHub PR comments";
      } finally {
        this.busy = false;
        cx.notify();
      }
    });
  }

  openUrl(url, cx) {
    if (!url || (!url.startsWith("https://") && !url.startsWith("http://"))) return;
    cx.spawn(async () => {
      try {
        await exec("/usr/bin/open", [url]);
      } catch (_) {}
    });
  }

  render() {
    const t = theme();
    const activeBranch = this.branch || spaces().find((s) => s.active)?.branch || null;
    const total = totalUnresolved(this.data);
    const here = branchUnresolved(this.data, activeBranch);
    const stale = Boolean(this.error) && total !== null;
    if (!this.details) {
      const label = badgeText(this.data, activeBranch, this.error, this.busy);
      return h_flex().size_full().items_center().px(12).text_size(11)
        .text_color(here > 0 ? t.blocked : t.muted)
        .child(div().id("pr-comments-badge").cursor_pointer().child(label)
          .on_click(() => openOverlay({ mod: "pr-comments", kind: "popup", width: 420, height: 360,
            props: { details: true, data: this.data, error: this.error, branch: activeBranch } })));
    }
    const summary = stale ? `${total} unresolved · stale`
      : this.error ? "Unavailable"
      : total !== null ? `${total} unresolved`
      : this.busy ? "Loading…" : "—";
    const body = v_flex().gap(8);
    if (this.error && !stale) {
      body.child(div().text_color(t.muted).child(this.error));
    } else {
      if (this.error) body.child(div().text_color(t.muted).child(`${this.error}; showing last reading`));
      const prs = orderedPrs(this.data, activeBranch);
      if (!prs.length) {
        const openCount = this.data?.openPrCount ?? 0;
        body.child(div().text_color(t.muted).child(
          openCount > 0 ? `All clear across ${openCount} open PRs` : "No open PRs"
        ));
      }
      for (const pr of prs) {
        const isHere = Boolean(activeBranch && pr.branch === activeBranch);
        const prBox = v_flex().gap(4)
          .child(h_flex().justify_between().gap(8)
            .child(div().id(`pr-${pr.number}`).cursor_pointer().font_semibold()
              .text_color(isHere ? t.accent : t.foreground)
              .child(`#${pr.number} ${pr.title}`)
              .on_click((_e, cx) => this.openUrl(pr.url, cx)))
            .child(div().text_color(isHere ? t.blocked : t.muted)
              .child(isHere ? `${pr.unresolvedCount} · here` : `${pr.unresolvedCount}`)));
        for (let i = 0; i < (pr.threads || []).length; i++) {
          const thread = pr.threads[i];
          const meta = [threadLocation(thread), thread.author ? `@${thread.author}` : null, thread.outdated ? "outdated" : null]
            .filter(Boolean).join(" · ");
          prBox.child(v_flex().id(`pr-${pr.number}-t-${i}`).cursor_pointer().pl(8).gap(1)
            .on_click((_e, cx) => this.openUrl(thread.url || pr.url, cx))
            .child(div().text_size(10).text_color(t.muted).child(meta))
            .when(Boolean(thread.snippet), (el) => el.child(div().text_color(t.foreground).child(thread.snippet))));
        }
        body.child(prBox);
      }
      if (this.data?.fetchedAt) {
        body.child(div().text_color(t.muted).child(`Updated ${new Date(this.data.fetchedAt * 1000).toLocaleTimeString()}`));
      }
      body.child(div().text_color(t.dim).child("GitHub PRs (gh) · 1 GraphQL call · every 5 min"));
    }
    return v_flex().size_full().px(12).py(8).gap(7).text_size(11).text_color(t.foreground)
      .overflow_y_scrollbar()
      .child(h_flex().items_center().justify_between().gap(5)
        .child(div().font_semibold().child(`PR comments · ${summary}`))
        .child(div().id("pr-comments-refresh").cursor_pointer().text_color(t.muted).child(this.busy ? "…" : "↻")
          .on_click((_event, cx) => this.refresh(cx))))
      .child(body);
  }
}
