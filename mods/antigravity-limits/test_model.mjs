import assert from "node:assert/strict";
import { windowLabel, remaining, resetLabel, tightest, shortLabel, badgeParts } from "./model.js";

assert.equal(windowLabel({ group: "Gemini", kind: "session" }), "Gemini · 5-hour");
assert.equal(windowLabel({ group: "Gemini", kind: "weekly" }), "Gemini · Weekly");
assert.equal(windowLabel({ group: "Claude & GPT", kind: "weekly" }), "Claude & GPT · Weekly");
assert.equal(windowLabel({ kind: "session" }), "5-hour");
assert.equal(windowLabel(null), "Usage");

assert.equal(remaining({ usedPercent: 17.3768 }), 83);
assert.equal(remaining({ usedPercent: 5.6919 }), 94);
assert.equal(remaining({ usedPercent: 0 }), 100);
assert.equal(remaining({ usedPercent: 101 }), 0);
assert.equal(remaining({ usedPercent: null }), null);
assert.equal(remaining(null), null);

assert.equal(resetLabel(null, 0, { usedPercent: 0 }), "Unused");
assert.equal(resetLabel(0, 1, { usedPercent: 0 }), "Unused");
assert.equal(resetLabel(null, 0, { usedPercent: 10 }), "Reset unknown");
assert.equal(resetLabel(10, 20), "Reset due; refresh");
assert.equal(resetLabel(3600 * 50, 0), "Resets in 2d 2h");
assert.equal(resetLabel(3600, 0), "Resets in 1h");

assert.equal(tightest([]), null);
assert.equal(tightest([{ usedPercent: null }]), null);
assert.equal(tightest([
  { groupKey: "gemini", kind: "weekly", usedPercent: 6 },
  { groupKey: "gemini", kind: "session", usedPercent: 17 },
]).kind, "session");
assert.equal(tightest([
  { groupKey: "gemini", kind: "weekly", usedPercent: 20 },
  { groupKey: "gemini", kind: "session", usedPercent: 20 },
]).kind, "session");

assert.equal(shortLabel({ kind: "session" }), "5h");
assert.equal(shortLabel({ kind: "weekly" }), "wk");
assert.equal(shortLabel({ window: "daily" }), "daily");

assert.deepEqual(badgeParts([
  { groupKey: "gemini", group: "Gemini", kind: "weekly", usedPercent: 5.6919 },
  { groupKey: "gemini", group: "Gemini", kind: "session", usedPercent: 17.3768 },
  { groupKey: "3p", group: "Claude & GPT", kind: "weekly", usedPercent: 0 },
  { groupKey: "3p", group: "Claude & GPT", kind: "session", usedPercent: 0 },
]), ["5h 83%", "wk 94%", "3P 100%"]);

assert.deepEqual(badgeParts([
  { groupKey: "gemini", group: "Gemini", kind: "session", usedPercent: 10 },
  { groupKey: "3p", group: "Claude & GPT", kind: "weekly", usedPercent: 5 },
  { groupKey: "3p", group: "Claude & GPT", kind: "session", usedPercent: 40 },
]), ["5h 90%", "3P 60%"]);

assert.deepEqual(badgeParts([{ kind: "session", usedPercent: null }]), []);
assert.deepEqual(badgeParts(), []);
console.log("26 model assertions passed");
