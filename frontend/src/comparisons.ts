// Эти пары существуют только в выдаче. Идентификаторы товаров в БД не меняются.
import type { SearchGroup, SearchOffer } from "./api";

export type PairKind = "confirmed" | "similar" | "variant" | "different" | "single";
export type Comparison = {
  key: string;
  ozon?: SearchOffer;
  wildberries?: SearchOffer;
  kind: PairKind;
  reason: string;
};

function normalize(text: string) {
  return text
    .toLowerCase()
    .replace(/ё/g, "е")
    .replace(/(\d+)\s*(?:гб|gb)/giu, "$1gb")
    .replace(/(\d+)\s*(?:тб|tb)/giu, "$1tb")
    .replace(/айфон/g, "iphone")
    .replace(/е[- ]?сим|e[- ]sim/g, "esim")
    .replace(/нано[- ]?сим|nano[- ]sim/g, "nanosim")
    .replace(/[^\p{L}\d]+/gu, " ")
    .trim();
}

function features(item: SearchOffer) {
  const a = item.attributes || {};
  const name = normalize([item.title, item.model, a.storage, a.color, a.version].filter(Boolean).join(" "));
  const tokens = new Set(
    name.split(" ").filter((t) => !["apple", "смартфон", "телефон", "новый", "global", "для"].includes(t)),
  );
  const get = (pattern: RegExp) =>
    Array.from(new Set(name.match(pattern) || []))
      .sort()
      .join(" ");
  const colors = [
    /blue|сини|голуб/,
    /black|черн/,
    /orange|оранж/,
    /white|белы/,
    /silver|серебр/,
    /gray|grey|серы/,
    /green|зелен/,
    /pink|розов/,
  ];
  const storage = [...name.matchAll(/\b(\d+)(gb|tb)\b/g)].map(
    (m) => Number(m[1]) * (m[2] === "tb" ? 1024 : 1),
  );
  const attrStorage = Number(a.storage);
  if (attrStorage > 0) storage.push(attrStorage);
  return {
    name,
    tokens,
    price: Number(item.price),
    memory: Math.max(0, ...storage),
    generation: name.match(/\biphone\s*(\d{1,2})/u)?.[1],
    versions: get(/\b(?:pro|max|mini|plus|ultra|lite|air|se)\b/g),
    codes: get(/\b[a-z]{1,9}\d{2,}[a-z0-9]*\b/g),
    sim: get(/\b(?:esim|nanosim)\b/g),
    color: colors.findIndex((re) => re.test(name)),
    accessory: /чехол|чехлы|стекло|защитн|кабель|пленка|\bcase\b|\bcover\b/.test(name),
    model: normalize(item.model || ""),
    brand: normalize(item.brand || ""),
    category: normalize(item.category || ""),
  };
}

type Features = ReturnType<typeof features>;
function assess(a: Features, b: Features) {
  let common = 0;
  for (const word of a.tokens) if (b.tokens.has(word)) common++;
  const likeness = (2 * common) / Math.max(1, a.tokens.size + b.tokens.size);
  const close = Math.min(a.price, b.price) / Math.max(a.price, b.price, 1);
  const conflict = (one: string | undefined, two: string | undefined) => Boolean(one && two && one !== two);
  const modelMismatch =
    conflict(a.generation, b.generation) ||
    conflict(a.codes, b.codes) ||
    conflict(a.model, b.model) ||
    conflict(a.brand, b.brand) ||
    a.accessory !== b.accessory;
  const differences = [
    modelMismatch && "модель",
    a.memory && b.memory && a.memory !== b.memory && "память",
    a.versions !== b.versions && "версия",
    conflict(a.sim, b.sim) && "SIM",
    a.color >= 0 && b.color >= 0 && a.color !== b.color && "цвет",
  ].filter(Boolean);
  const kind: PairKind =
    modelMismatch || likeness < 0.38 || conflict(a.category, b.category)
      ? "different"
      : differences.length
        ? "variant"
        : "similar";
  const reason = differences.length
    ? "Проверьте характеристики — " + differences.join(", ") + "."
    : kind === "similar"
      ? "Похожее название. Сверьте модель и комплектацию перед покупкой."
      : "Показаны рядом для просмотра. Совпадение товаров не подтверждено.";
  const score =
    (a.name === b.name ? 140 : 0) +
    likeness * 85 +
    close * 15 -
    (modelMismatch ? 150 : 0) -
    (a.memory && b.memory && a.memory !== b.memory ? 55 : 0) -
    (a.versions !== b.versions ? 45 : 0) -
    (conflict(a.sim, b.sim) ? 14 : 0) -
    (conflict(a.category, b.category) ? 55 : 0) -
    (a.color >= 0 && b.color >= 0 && a.color !== b.color ? 12 : 0);
  return { kind, reason, score, conflict: differences.length > 0 };
}

// Минимальная стоимость назначения (венгерский алгоритм). Каждое предложение
// попадает ровно в одну строку. Матрица содержит максимум 20 × 20 цен.
function assignment(cost: number[][]): number[] {
  const n = cost.length;
  const u = Array(n + 1).fill(0),
    v = Array(n + 1).fill(0);
  const p = Array(n + 1).fill(0),
    via = Array(n + 1).fill(0);
  for (let i = 1; i <= n; i++) {
    p[0] = i;
    let j = 0;
    const min = Array(n + 1).fill(Infinity),
      used = Array(n + 1).fill(false);
    do {
      used[j] = true;
      const row = p[j];
      let delta = Infinity,
        next = 0;
      for (let k = 1; k <= n; k++)
        if (!used[k]) {
          const d = cost[row - 1][k - 1] - u[row] - v[k];
          if (d < min[k]) {
            min[k] = d;
            via[k] = j;
          }
          if (min[k] < delta) {
            delta = min[k];
            next = k;
          }
        }
      for (let k = 0; k <= n; k++) {
        if (used[k]) {
          u[p[k]] += delta;
          v[k] -= delta;
        } else min[k] -= delta;
      }
      j = next;
    } while (p[j] !== 0);
    do {
      const prev = via[j];
      p[j] = p[prev];
      j = prev;
    } while (j !== 0);
  }
  return p.slice(1).map((row) => row - 1);
}

export function comparisons(groups: SearchGroup[]): Comparison[] {
  const used = new Set<string>();
  const pool = new Map<string, SearchOffer>();
  const rows: Comparison[] = [];
  const keyOf = (o: SearchOffer) => o.marketplace + "/" + (o.external_id || o.id);
  for (const group of groups) {
    for (const o of group.offers)
      if (Number.isFinite(Number(o.price)) && Number(o.price) > 0) pool.set(keyOf(o), o);
    const l = group.ozon,
      r = group.wildberries;
    if (!l || !r || !["exact", "fuzzy"].includes(group.status) || used.has(keyOf(l)) || used.has(keyOf(r)))
      continue;
    const check = assess(features(l), features(r));
    // Не показываем выгоду при конфликте вариантов даже при общей группе.
    if (check.conflict) continue;
    used.add(keyOf(l));
    used.add(keyOf(r));
    rows.push({ key: l.id + ":" + r.id, ozon: l, wildberries: r, kind: "confirmed", reason: group.reason });
  }
  const rest = [...pool].filter(([key]) => !used.has(key)).map(([, item]) => item);
  const left = rest.filter((o) => o.marketplace === "ozon"),
    right = rest.filter((o) => o.marketplace === "wildberries");
  const a = left.map(features),
    b = right.map(features);
  const n = Math.max(a.length, b.length);
  const candidates = a.map((l) => b.map((r) => assess(l, r)));
  const cost = Array.from({ length: n }, (_, i) =>
    Array.from({ length: n }, (_, j) => -(candidates[i]?.[j]?.score ?? 0)),
  );
  const remaining = assignment(cost).map((i, j) => {
    const l = left[i],
      r = right[j],
      match = candidates[i]?.[j];
    const row: Comparison = {
      key: (l?.id || "") + ":" + (r?.id || ""),
      ozon: l,
      wildberries: r,
      kind: match?.kind ?? "single",
      reason: match?.reason ?? "Предложение есть только на одной площадке.",
    };
    return { row, score: match?.score ?? -Infinity };
  });
  const rank = { confirmed: 0, similar: 1, variant: 2, different: 3, single: 4 };
  remaining.sort((x, y) => rank[x.row.kind] - rank[y.row.kind] || y.score - x.score);
  return [...rows, ...remaining.map((x) => x.row)];
}
