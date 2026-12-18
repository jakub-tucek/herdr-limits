export function totalUnresolved(data) {
  return typeof data?.totalUnresolved === "number" && Number.isFinite(data.totalUnresolved)
    ? Math.max(0, Math.round(data.totalUnresolved)) : null;
}

export function branchUnresolved(data, branch) {
  if (!branch || !Array.isArray(data?.prs)) return 0;
  return data.prs
    .filter((pr) => pr?.branch === branch)
    .reduce((sum, pr) => sum + (typeof pr.unresolvedCount === "number" ? pr.unresolvedCount : 0), 0);
}

export function orderedPrs(data, branch) {
  const prs = Array.isArray(data?.prs) ? [...data.prs] : [];
  return prs.sort((a, b) => {
    const aHere = branch && a.branch === branch ? 0 : 1;
    const bHere = branch && b.branch === branch ? 0 : 1;
    if (aHere !== bHere) return aHere - bHere;
    return (b.unresolvedCount || 0) - (a.unresolvedCount || 0) || (b.number || 0) - (a.number || 0);
  });
}

export function badgeText(data, branch, error, busy) {
  const total = totalUnresolved(data);
  const stale = Boolean(error) && total !== null;
  if (error && !stale) return "PRs · unavailable";
  if (total === null) return busy ? "PRs …" : "PRs —";
  const here = branchUnresolved(data, branch);
  let text = total === 0 ? "PRs 0"
    : here > 0 && here < total ? `PRs ${total} (${here} here)`
    : here > 0 ? `PRs ${here} here`
    : `PRs ${total} unresolved`;
  return stale ? `${text} · stale` : text;
}

export function threadLocation(thread) {
  if (!thread?.path) return "PR comment";
  const parts = thread.path.split("/");
  const base = parts[parts.length - 1] || thread.path;
  return typeof thread.line === "number" ? `${base}:${thread.line}` : base;
}
