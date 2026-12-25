import test from "node:test";
import assert from "node:assert/strict";
import { summary, difference, trend } from "../src/analytics.ts";
const pair = (a, b, kind = "confirmed") => ({
  kind,
  ozon: { currency: "RUB", price: a },
  wildberries: { currency: "RUB", price: b },
});
test("Разница считается в копейках, процент от более высокой цены", () => {
  assert.deepEqual(difference(pair(100, 80)), { amount: 20, percent: 20, winner: "wildberries" });
  assert.equal(difference(pair(110.01, 110.02)).amount, 0.01);
});
test("Спорные пары, разные валюты и неполные данные не влияют на вывод", () => {
  const other = pair(1, 9);
  other.ozon.currency = "USD";
  assert.deepEqual(
    summary([
      other,
      {},
      pair(0, 200),
      pair(1, 2000, "variant"),
      pair(5, 6),
      pair(8, 3),
      pair(7, 7),
      pair(20, 2, "similar"),
    ]),
    { total: 3, ozon: 1, wildberries: 1, equal: 1, max: 5 },
  );
});
test("Хронология измерений и устойчивость графика к пропускам", () => {
  const points = [3, 1, 2].map((n) => ({ date: "2026-03-0" + n, price: 11 - n }));
  const t = trend([...points, { price: 1, date: "invalid" }]);
  assert.equal(t.min, 8);
  assert.equal(t.max, 10);
  assert.equal(t.change, -2);
  assert.equal(t.line, "2,8 200,36 398,64");
  assert.equal(trend([]), null);
  assert.ok(!trend([points[0], points[0]]).line.includes("NaN"));
  assert.equal(trend([points[0]]).change, 0);
});
