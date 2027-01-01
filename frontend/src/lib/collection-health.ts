export type Status = "ok" | "late" | "missing" | "partial" | "failed";

export function parseTime(value: unknown): number | null {
  if (value == null) return null;
  const s = String(value).trim();
  if (!s) return null;
  const iso = /^\d{4}-\d{2}-\d{2}$/.test(s) ? s + "T00:00:00Z" :
    /[zZ]|[+-]\d{2}:?\d{2}$/.test(s) ? s.replace(" ", "T") : s.replace(" ", "T") + "Z";
  const t = Date.parse(iso);
  return Number.isFinite(t) ? t : null;
}

export function assessRun(row: unknown[] | undefined, now: number, okDays: number,
                          stored?: number | null) {
  const t = parseTime(row?.[0]);
  const age = t == null ? null : (now - t) / 86_400_000;
  const basis = row?.[2] == null ? null : String(row[2]);
  const expected = row?.[3] == null ? null : Number(row[3]);
  const processed = row?.[4] == null ? null : Number(row[4]);
  let detail: Record<string, unknown> = {};
  let detailValid = true;
  try {
    const decoded = JSON.parse(String(row?.[5] ?? "{}"));
    if (!decoded || typeof decoded !== "object" || Array.isArray(decoded)) detailValid = false;
    else detail = decoded;
  } catch { detailValid = false; }
  let status: Status = "missing";
  if (t != null) {
    const value = row?.[1];
    status = value === "failed" || value === "partial" || value === "ok" ? value : "failed";
    if (!detailValid || age! < -0.1 || (expected != null && (!Number.isSafeInteger(expected) || expected < 0)) ||
        (processed != null && (!Number.isSafeInteger(processed) || processed < 0 || (expected != null && processed > expected))))
      status = "failed";
    else if (stored !== undefined && (stored == null || stored !== processed)) status = "failed";
    else if (status === "ok" && expected != null && processed !== expected) status = "partial";
    else if (status === "ok" && age! > okDays) status = "late";
  }
  return { last: t == null ? null : new Date(t).toISOString(), age_days: age == null ? null : Math.round(age * 10) / 10,
    basis, expected, processed, detail, status, stored: stored ?? null };
}

export function summarize(items: {status: Status}[]) {
  return { total: items.length, ok: items.filter(x => x.status === "ok").length,
    late: items.filter(x => x.status === "late").length, missing: items.filter(x => x.status === "missing").length,
    partial: items.filter(x => x.status === "partial").length, failed: items.filter(x => x.status === "failed").length };
}
