import assert from "node:assert/strict";
import { windowLabel, remaining, resetLabel, shortLabel, badgeParts, quotaDetail, tightest } from "./model.js";

const windows = [
  { kind: "premium", window: "premium_interactions", usedPercent: 8.5, remaining: 1373, entitlement: 1500, overageCount: 0, resetsAt: 200000 },
];

assert.equal(windowLabel(windows[0]), "Premium requests");
assert.equal(shortLabel(windows[0]), "mo");
assert.equal(remaining(windows[0]), 92);
assert.deepEqual(badgeParts(windows), ["mo 92%"]);
assert.equal(quotaDetail(windows[0]), "1373 / 1500 left");
assert.equal(quotaDetail({ ...windows[0], overageCount: 5 }), "1373 / 1500 left · +5 overage");
assert.equal(tightest(windows), windows[0]);
assert.equal(resetLabel(100000 + 25 * 3600, 100000), "Resets in 1d 1h");

console.log("ok");
