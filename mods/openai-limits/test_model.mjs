import assert from "node:assert/strict";
import { windowLabel, remaining, resetLabel } from "./model.js";

assert.equal(windowLabel(10080), "Weekly");
assert.equal(windowLabel(300), "5-hour");
assert.equal(windowLabel(null), "Usage");
assert.equal(windowLabel(1440), "1-day");
assert.equal(remaining({ usedPercent: 3 }), 97);
assert.equal(remaining({ usedPercent: 101 }), 0);
assert.equal(remaining({ usedPercent: -1 }), 100);
assert.equal(remaining({ usedPercent: null }), null);
assert.equal(resetLabel(null, 0), "Reset unknown");
assert.equal(resetLabel(0, 1), "Reset due; refresh");
assert.equal(resetLabel(3600 * 50, 0), "Resets in 2d 2h");
assert.equal(resetLabel(3600, 0), "Resets in 1h");
console.log("12 model assertions passed");
