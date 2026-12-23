import type { Comparison } from "./comparisons";
import type { Marketplace } from "./api";

export interface PriceDifference {
  amount: number;
  percent: number;
  winner: Marketplace | null;
}

export function difference(row: Comparison): PriceDifference | null {
  if (row.kind !== "confirmed" || !row.ozon || !row.wildberries) return null;

  const ozon = Math.round(Number(row.ozon.price) * 100);
  const wildberries = Math.round(Number(row.wildberries.price) * 100);
  if (!Number.isSafeInteger(ozon) || !Number.isSafeInteger(wildberries) || ozon <= 0 || wildberries <= 0) {
    return null;
  }

  const delta = Math.abs(ozon - wildberries);
  return {
    amount: delta / 100,
    percent: Math.round(delta / Math.max(ozon, wildberries) * 10000) / 100,
    winner: ozon === wildberries ? null : ozon < wildberries ? "ozon" : "wildberries",
  };
}

export function summary(rows: Comparison[]) {
  const stats = { total: 0, ozon: 0, wildberries: 0, equal: 0, max: 0 };
  for (const row of rows) {
    const result = difference(row);
    if (!result) continue;
    stats.total++;
    if (result.winner) stats[result.winner]++;
    else stats.equal++;
    stats.max = Math.max(stats.max, result.amount);
  }
  return stats;
}
