import assert from "node:assert/strict";
import { windowLabel, remaining, resetLabel, shortLabel, badgeParts, tightest } from "./model.js";

const windows = [
  { kind: "monthly", window: "monthly", usedPercent: 25, resetsAt: 200000 },
  { kind: "session", window: "rolling", usedPercent: 100, resetsAt: 103600 },
  { kind: "weekly", window: "weekly", usedPercent: 51, resetsAt: 180000 },
];

assert.equal(windowLabel(windows[1]), "5-hour");
assert.equal(windowLabel(windows[2]), "Weekly");
assert.equal(windowLabel(windows[0]), "Monthly");

assert.equal(shortLabel(windows[1]), "5h");
assert.equal(shortLabel(windows[2]), "wk");
assert.equal(shortLabel(windows[0]), "mo");

assert.equal(remaining(windows[1]), 0);
assert.equal(remaining(windows[2]), 49);
assert.equal(remaining(windows[0]), 75);

assert.deepEqual(badgeParts(windows), ["5h 0%", "wk 49%", "mo 75%"]);
assert.equal(tightest(windows), windows[1]);
assert.equal(resetLabel(103600, 100000), "Resets in 1h");
assert.equal(resetLabel(100000 + 25 * 3600, 100000), "Resets in 1d 1h");
assert.equal(resetLabel(null, 100000, { usedPercent: 0 }), "Unused");

console.log("ok");
