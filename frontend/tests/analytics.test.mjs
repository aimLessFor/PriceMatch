import test from "node:test";
import assert from "node:assert/strict";
import { difference, summary } from "../src/analytics.ts";

const comparison = (ozon, wildberries, kind = "confirmed") => ({
  kind, ozon: { price: ozon }, wildberries: { price: wildberries },
});

test("Разница и процент от большей цены с округлением до копеек", () => {
  assert.deepEqual(difference(comparison("100.01", "90.00")), {
    amount: 10.01, percent: 10.01, winner: "wildberries",
  });
  assert.deepEqual(difference(comparison("90", "100")), {
    amount: 10, percent: 10, winner: "ozon",
  });
  assert.deepEqual(difference(comparison("90", "90")), {
    amount: 0, percent: 0, winner: null,
  });
});

test("Статистика использует только подтверждённые пары с корректными ценами", () => {
  const rows = [comparison("100", "90"), comparison("100", "120"), comparison("50", "50"),
    comparison("1000", "1", "similar"), comparison("100", "0"), comparison("NaN", "100"),
    { kind: "single", ozon: { price: "50" } }];
  assert.deepEqual(summary(rows), { total: 3, ozon: 1, wildberries: 1, equal: 1, max: 20 });
});
