export function windowLabel(minutes) {
  if (minutes === 10080) return "Weekly";
  if (minutes === 300) return "5-hour";
  if (typeof minutes !== "number" || minutes <= 0) return "Usage";
  return minutes % 1440 === 0 ? `${minutes / 1440}-day` : `${minutes / 60}-hour`;
}

export function remaining(window) {
  return typeof window.usedPercent === "number" && Number.isFinite(window.usedPercent)
    ? Math.max(0, Math.min(100, 100 - window.usedPercent)) : null;
}

export function resetLabel(timestamp, now = Date.now() / 1000) {
  if (typeof timestamp !== "number" || !Number.isFinite(timestamp)) return "Reset unknown";
  const hours = Math.ceil((timestamp - now) / 3600);
  if (hours <= 0) return "Reset due; refresh";
  return hours >= 24 ? `Resets in ${Math.floor(hours / 24)}d ${hours % 24}h` : `Resets in ${hours}h`;
}
