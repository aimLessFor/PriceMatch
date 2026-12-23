import test from "node:test";
import assert from "node:assert/strict";
import { comparisons } from "../src/comparisons.ts";

function offer(id, title, price = 1000) {
  return {
    id,
    external_id: id,
    marketplace: id[0] === "o" ? "ozon" : "wildberries",
    title,
    price: String(price),
  };
}
const single = (...items) =>
  items.map((item) => ({ status: "unmatched", offers: [item], [item.marketplace]: item }));
const pair = (ozon, wildberries) => ({
  status: "exact",
  ozon,
  wildberries,
  offers: [ozon, wildberries],
  reason: "GTIN",
});

test("Память и модель важнее цены и порядка выдачи", () => {
  const results = comparisons(
    single(
      offer("o1", "Смартфон Apple iPhone 17 Pro 12/512 ГБ", 177737),
      offer("o2", "iPhone 17 Pro 256 GB", 134244),
      offer("w1", "iPhone 17 Pro 256 ГБ", 176500),
      offer("w2", "iPhone 17 Pro 512GB", 131000),
    ),
  );
  assert.equal(results.length, 2);
  for (const row of results) {
    assert.equal(row.wildberries.id, row.ozon.id === "o1" ? "w2" : "w1");
    assert.equal(row.kind, "similar");
  }
});
test("Различающиеся версии со скриншота не дают ложной экономии", () => {
  const rows = comparisons(
    single(
      offer("o1", "Apple iPhone 17 Pro 512 GB Deep Blue Nano-SIM", 177737),
      offer("o2", "Apple iPhone 18 Pro Max 256 ГБ eSIM", 134244),
      offer("w1", "iPhone 17 Pro 256 GB Deep Blue eSim", 114100),
      offer("w2", "iPhone 17 Pro 256 GB Cosmic Orange", 108000),
      offer("w3", "iPhone 17 Pro 256GB eSIM", 109999),
    ),
  );
  assert.deepEqual(
    rows.map((x) => x.kind),
    ["variant", "different", "single"],
  );
  assert.equal(rows[0].wildberries.id, "w1");
});
test("Подтверждённое совпадение идёт первым и не используется дважды", () => {
  const left = offer("o1", "Logitech G502"),
    right = offer("w1", "Logitech G502");
  const data = comparisons([pair(left, right), ...single(left, right, offer("w2", "Logitech G502"))]);
  assert.deepEqual(
    data.map((x) => x.kind),
    ["confirmed", "single"],
  );
  assert.equal(data[0].wildberries.id, "w1");
});
test("Явное отличие важнее общего GTIN в некорректной карточке", () => {
  const data = comparisons([
    pair(offer("o1", "iPhone 17 Pro 256 ГБ"), offer("w1", "iPhone 17 Pro Max 256 ГБ")),
  ]);
  assert.equal(data[0].kind, "variant");
});
test("Близкие цены для одинаковых заголовков", () => {
  const rows = comparisons(
    single(
      offer("o1", "Чайник", 1000),
      offer("o2", "Чайник", 2000),
      offer("w1", "Чайник", 1999),
      offer("w2", "Чайник", 1100),
    ),
  );
  assert.equal(rows.find((r) => r.ozon.id === "o1").wildberries.id, "w2");
});
test("Без потерь и повторов при разном количестве товаров", () => {
  for (const [a, b] of [
    [0, 0],
    [1, 0],
    [0, 20],
    [2, 11],
    [20, 5],
    [20, 20],
  ]) {
    const group = (n, prefix) => Array.from({ length: n }, (_, i) => offer(prefix + i, "Товар", 100 + i));
    const data = comparisons(single(...group(a, "o"), ...group(b, "w")));
    assert.equal(data.length, Math.max(a, b));
    assert.equal(data.filter((x) => x.ozon && x.wildberries).length, Math.min(a, b));
    assert.equal(new Set(data.flatMap((x) => [x.ozon?.id, x.wildberries?.id]).filter(Boolean)).size, a + b);
  }
});
