import assert from "node:assert/strict";
import { windowLabel, remaining, resetLabel, tightest, shortLabel, badgeParts } from "./model.js";

assert.equal(windowLabel({ kind: "session" }), "5-hour");
assert.equal(windowLabel({ kind: "weekly_all" }), "Weekly");
assert.equal(windowLabel({ kind: "weekly_scoped", model: "Fable" }), "Weekly · Fable");
assert.equal(windowLabel({ group: "weekly" }), "Weekly");
assert.equal(windowLabel(null), "Usage");
assert.equal(remaining({ usedPercent: 49 }), 51);
assert.equal(remaining({ usedPercent: 0.4 }), 100);
assert.equal(remaining({ usedPercent: 101 }), 0);
assert.equal(remaining({ usedPercent: null }), null);
assert.equal(remaining(null), null);
assert.equal(resetLabel(null, 0), "Reset unknown");
assert.equal(resetLabel(0, 1), "Reset due; refresh");
assert.equal(resetLabel(3600 * 50, 0), "Resets in 2d 2h");
assert.equal(resetLabel(3600, 0), "Resets in 1h");
assert.equal(tightest([]), null);
assert.equal(tightest([{ usedPercent: null }]), null);
assert.equal(tightest([{ kind: "session", usedPercent: 49 }, { kind: "weekly_all", usedPercent: 93 }]).kind,
  "weekly_all");
assert.equal(shortLabel({ kind: "session" }), "5h");
assert.equal(shortLabel({ kind: "weekly_all" }), "wk");
assert.equal(shortLabel({ kind: "weekly_scoped", model: "Fable" }), "Fable");
assert.deepEqual(badgeParts([
  { kind: "weekly_all", usedPercent: 22 },
  { kind: "weekly_scoped", model: "Fable", usedPercent: 0 },
  { kind: "session", usedPercent: 25 },
]), ["5h 75%", "wk 78%", "Fable 100%"]);
assert.deepEqual(badgeParts([{ kind: "session", usedPercent: null }]), []);
assert.deepEqual(badgeParts(), []);
console.log("24 model assertions passed");
