import type { Comparison } from "./comparisons";

export function difference(row: Comparison) {
  const { ozon, wildberries } = row;
  if (
    row.kind !== "confirmed" ||
    !ozon ||
    !wildberries ||
    ozon.currency !== "RUB" ||
    wildberries.currency !== "RUB"
  )
    return null;
  const left = Math.round(Number(ozon.price) * 100);
  const right = Math.round(Number(wildberries.price) * 100);
  if (!(left > 0 && right > 0 && Number.isFinite(left + right))) return null;
  const gap = Math.abs(left - right);
  return {
    amount: gap / 100,
    percent: (100 * gap) / Math.max(left, right),
    winner: left < right ? "ozon" : left > right ? "wildberries" : "equal",
  } as const;
}
export function summary(rows: Comparison[]) {
  const result = { total: 0, ozon: 0, wildberries: 0, equal: 0, max: 0 };
  for (const row of rows) {
    const diff = difference(row);
    if (!diff) continue;
    result.total++;
    result[diff.winner]++;
    result.max = Math.max(diff.amount, result.max);
  }
  return result;
}
export type Point = { date: string; price: string | number; id: string };
export function trend(records: Point[]) {
  const points = records
    .map((r) => ({ ...r, ts: Date.parse(r.date), price: Number(r.price) }))
    .filter((r) => Number.isFinite(r.ts) && Number.isFinite(r.price) && r.price > 0)
    .sort((a, b) => a.ts - b.ts);
  if (!points.length) return null;
  const prices = points.map((p) => p.price);
  const min = Math.min(...prices),
    max = Math.max(...prices);
  const first = points[0],
    last = points[points.length - 1];
  const change = (Math.round(last.price * 100) - Math.round(first.price * 100)) / 100;
  const positions = points.map((p, i) => {
    const x =
      last.ts === first.ts ? i / Math.max(1, points.length - 1) : (p.ts - first.ts) / (last.ts - first.ts);
    const y = max === min ? 0.5 : (max - p.price) / (max - min);
    return { x: x * 396 + 2, y: y * 56 + 8 };
  });
  const line = positions.map((p) => [p.x, p.y].join(",")).join(" ");
  return { min, max, first, last, change, line, points, positions };
}
