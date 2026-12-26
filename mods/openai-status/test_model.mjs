import assert from "node:assert/strict";
import { badgeText, coreParts, pickStage, textWidth, STAGES } from "./model.js";

const badge = { name: "OpenCode Go", short: "Go", parts: ["5h 90%", "wk 60%", "mo 40%"], tight: "mo 40%", percent: 40, reset: " · resets in 2h", error: null, busy: false };
assert.deepEqual(STAGES.map((stage) => badgeText(badge, stage)), [
  "OpenCode Go 5h 90% · wk 60% · mo 40% · resets in 2h", "OpenCode Go 5h 90% · wk 60% · mo 40%",
  "OpenCode Go 5h 90% · wk 60% · mo 40%", "OpenCode Go 5h 90% · wk 60% · mo 40%",
  "Go 5h 90% · wk 60% · mo 40%", "Go mo 40%", "Go 40%"]);
assert.deepEqual(coreParts(["5h 90%", "wk 60%", "Fable 80%"], "wk 60%"), ["5h 90%", "wk 60%"]);
assert.deepEqual(coreParts(["mo 90%", "chat 100%"], "mo 90%"), ["mo 90%"]);
assert.equal(badgeText({ ...badge, error: "x" }, STAGES[5]), "Go mo 40% · stale");
assert.equal(badgeText({ ...badge, error: "x" }, STAGES[6]), "Go 40%?");
assert.equal(badgeText({ ...badge, percent: null, error: "x" }, STAGES[0]), "OpenCode Go · unavailable");
assert.equal(badgeText({ ...badge, percent: 0, tight: "wk 0%" }, STAGES[5]), "Go wk 0%");

const items = (stage) => Array.from({ length: 5 }, () => ({ text: badgeText(badge, stage) }));
const box = { gap: 16, padding: 14 };
let last = STAGES.length;
for (let width = 200; width < 2400; width += 50) {
  const stage = pickStage(width, items, box), index = STAGES.indexOf(stage);
  assert.ok(index <= last, "more room never shows less");
  last = index;
  if (index < STAGES.length - 1) {
    assert.ok(items(stage).reduce((sum, i) => sum + textWidth(i.text) + 16, 28) <= width);
  }
}
assert.equal(last, 0);
