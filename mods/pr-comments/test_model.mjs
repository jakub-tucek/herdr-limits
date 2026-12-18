import assert from "node:assert/strict";
import { totalUnresolved, branchUnresolved, orderedPrs, badgeText, threadLocation } from "./model.js";

const data = {
  totalUnresolved: 5,
  prs: [
    { number: 101, branch: "feat/a", unresolvedCount: 3 },
    { number: 102, branch: "feat/b", unresolvedCount: 2 },
  ],
};

assert.equal(totalUnresolved(data), 5);
assert.equal(branchUnresolved(data, "feat/b"), 2);
assert.equal(branchUnresolved(data, "main"), 0);
assert.deepEqual(orderedPrs(data, "feat/b").map((p) => p.number), [102, 101]);

assert.equal(badgeText(data, "feat/b", null, false), "PRs 5 (2 here)");
assert.equal(badgeText(data, "main", null, false), "PRs 5 unresolved");
assert.equal(badgeText({ totalUnresolved: 2, prs: [{ number: 1, branch: "feat/b", unresolvedCount: 2 }] }, "feat/b", null, false), "PRs 2 here");
assert.equal(badgeText({ totalUnresolved: 0, prs: [] }, "main", null, false), "PRs 0");
assert.equal(badgeText(data, "main", "rate-limited", false), "PRs 5 unresolved · stale");
assert.equal(badgeText(null, "main", "auth error", false), "PRs · unavailable");
assert.equal(threadLocation({ path: "src/foo/bar.ts", line: 12 }), "bar.ts:12");

console.log("ok");
