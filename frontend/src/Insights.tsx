import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { apiFetch, detectMarketplace, type Marketplace } from "./api";
import { Icon } from "./Icons";
import "./insights.css";

const names = { ozon: "Ozon", wildberries: "Wildberries" };
const labels = {
  few: "Мало данных",
  good: "Выгодная цена",
  normal: "Обычная цена",
  high: "Выше средней",
  stale: "Обновите цену",
  unavailable: "Нет в наличии",
};
type Value = number | null;
type Item = {
  market: Marketplace;
  title: string;
  sku: string | null;
  url: string | null;
  source: string;
  current: Value;
  average: Value;
  minimum: Value;
  maximum: Value;
  deviation: Value;
  days: number;
  checks: number;
  values: Value[];
  observed: string | null;
  verdict: keyof typeof labels;
};
type Data = {
  matched: boolean;
  reason: string;
  demo: boolean;
  dates: string[];
  offers: Item[];
  difference: Value;
};
const money = new Intl.NumberFormat("ru-RU", {
  style: "currency",
  currency: "RUB",
  minimumFractionDigits: 0,
  maximumFractionDigits: 2,
});
const rub = (v: Value) => (v === null ? "—" : money.format(v));
const deviation = (v: Value) =>
  v === null
    ? "—"
    : v.toLocaleString("ru-RU", { signDisplay: "exceptZero", maximumFractionDigits: 1 }).replace("-", "−") +
      "%";
const day = (d: string) =>
  new Date(d + "T12:00Z").toLocaleDateString("ru-RU", {
    day: "numeric",
    month: "short",
    timeZone: "Europe/Moscow",
  });
const when = (d: string) =>
  new Date(d).toLocaleString("ru-RU", { dateStyle: "short", timeStyle: "short", timeZone: "Europe/Moscow" });

function Market({ market }: { market: Marketplace }) {
  return <span className={"legend " + market}>{names[market]}</span>;
}
function Card({ item: o }: { item: Item }) {
  const safe = o.url?.startsWith("https://") && detectMarketplace(o.url) === o.market;
  return (
    <article className="offer-stat buyer-panel">
      <header>
        <Market market={o.market} />
        <span className={"rating " + o.verdict}>{labels[o.verdict]}</span>
      </header>
      <h2>
        {safe ? (
          <a href={o.url!} target="_blank" rel="noopener noreferrer">
            {o.title} <Icon name="link" size={15} />
          </a>
        ) : (
          o.title
        )}
      </h2>
      <div className="current-price">
        <b>{rub(o.current)}</b>
        {o.deviation !== null && (
          <span className={o.deviation < 0 ? "drop" : o.deviation > 0 ? "rise" : ""}>
            {deviation(o.deviation)} от средней
          </span>
        )}
      </div>
      <small>
        {o.observed ? "Последняя цена · " + when(o.observed) + " МСК" : "Нет проверок за период"}
        {o.sku ? " · № " + o.sku : ""}
      </small>
      <dl>
        {(
          [
            ["Средняя", o.average],
            ["Минимум", o.minimum],
            ["Максимум", o.maximum],
          ] as const
        ).map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{rub(v)}</dd>
          </div>
        ))}
      </dl>
    </article>
  );
}

function MonthChart({ data }: { data: Data }) {
  const { offers, dates } = data;
  const [cursor, go] = useState<number | null>(null);
  const values = offers.flatMap((o) => o.values.filter((n): n is number => n !== null));
  if (!values.length)
    return (
      <p className="empty-plot">
        Нет цен за этот период. Выполните новый поиск с включённым фильтром «Обновить цены».
      </p>
    );
  const min = Math.min(...values),
    max = Math.max(...values);
  // Choose round ruble ticks at the correct scale without clipping the data.
  const span = Math.max((max - min) * 1.08, max * 0.02, 0.04);
  const unit = 10 ** Math.floor(Math.log10(span / 4));
  const step = Math.max(0.01, Math.ceil(span / 4 / unit) * unit);
  const floor = Math.max(0, Math.floor(((min + max) / 2 - 2 * step) / step) * step);
  const count = Math.max(4, Math.ceil((max - floor) / step));
  const ceil = floor + count * step;
  const tickLabels = Array.from({ length: count + 1 }, (_, i) => Math.round((ceil - i * step) * 100) / 100);
  const x = (i: number) => (i * 100) / (dates.length - 1);
  const y = (v: number) => (100 * (ceil - v)) / (ceil - floor);
  const current = cursor ?? (dates.length - 1);
  const tooltip =
    day(dates[current]) +
    " · " +
    offers.map((o) => names[o.market] + " " + rub(o.values[current])).join(" · ");
  function move(e: React.PointerEvent<HTMLDivElement>) {
    const box = e.currentTarget.getBoundingClientRect();
    go(Math.max(0, Math.min((dates.length - 1), Math.round(((e.clientX - box.left) * (dates.length - 1)) / box.width))));
  }
  return (
    <div className="month-chart">
      <div
        className="plot-area"
        tabIndex={0}
        role="slider"
        aria-label="История по дням"
        aria-valuemin={1}
        aria-valuemax={dates.length}
        aria-valuenow={current + 1}
        aria-valuetext={tooltip}
        onPointerMove={move}
        onPointerDown={move}
        onPointerLeave={(e) => {
          if (e.pointerType === "mouse") go(null);
        }}
        onFocus={() => go((p) => p ?? (dates.length - 1))}
        onBlur={() => go(null)}
        onKeyDown={(e) => {
          if (e.key === "Escape") go(null);
          const step: Record<string, number> = {
            ArrowLeft: current - 1,
            ArrowDown: current - 1,
            ArrowRight: current + 1,
            ArrowUp: current + 1,
            Home: 0,
            End: (dates.length - 1),
          };
          if (Object.hasOwn(step, e.key)) {
            e.preventDefault();
            go(Math.min((dates.length - 1), Math.max(0, step[e.key])));
          }
        }}
      >
        {tickLabels.map((label, i) => (
          <div className="tick" key={i} style={{ top: (i * 100) / count + "%" }}>
            <span>{rub(label)}</span>
          </div>
        ))}
        {offers.map((o) => (
          <div key={o.market} className={"series " + o.market}>
            <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">
              <path
                vectorEffect="non-scaling-stroke"
                stroke="currentColor"
                fill="none"
                strokeWidth="2.6"
                strokeLinecap="round"
                strokeLinejoin="round"
                d={o.values
                  .map((v, i) =>
                    v === null ? "" : (i === 0 || o.values[i - 1] === null ? "M" : "L") + x(i) + " " + y(v),
                  )
                  .join(" ")}
              />
            </svg>
            {o.values.map(
              (v, i) =>
                v !== null && (
                  <i
                    key={i}
                    className={cursor === i ? "active" : ""}
                    style={{ left: x(i) + "%", top: y(v) + "%" }}
                  />
                ),
            )}
          </div>
        ))}
        {Array.from({ length: 6 }, (_, j) => Math.round(j * (dates.length - 1) / 5)).map((i) => (
          <span className="day-tick" key={i} style={{ left: x(i) + "%" }}>
            {day(dates[i])}
          </span>
        ))}
        {cursor !== null && (
          <>
            <i className="crosshair" style={{ left: x(current) + "%" }} />
            <output style={current > 14 ? { left: 0 } : { right: 0 }}>
              <strong>{day(dates[current])}</strong>
              {offers.map((o) => (
                <span key={o.market}>
                  <Market market={o.market} />
                  {rub(o.values[current])}
                </span>
              ))}
            </output>
          </>
        )}
      </div>
    </div>
  );
}

function Results({ data, endpoint }: { data: Data; endpoint: string }) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const { dates, offers, difference, reason } = data;
  async function download() {
    setSaving(true);
    setError("");
    try {
      const file = await apiFetch<Blob>(endpoint + "&image=true", {}, true);
      const a = document.createElement("a");
      a.href = URL.createObjectURL(file);
      a.download = "PriceMatch-" + dates[(dates.length - 1)] + ".png";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 30000);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не удалось сохранить график.");
    } finally {
      setSaving(false);
    }
  }
  return (
    <>
      <div className="report-heading">
        <div>
          <div className="report-meta">
            {data.demo && <b>Учебные данные</b>}
            {day(dates[0])} — {day(dates[(dates.length - 1)])} · {dates.length} дней
          </div>
          <h1>Анализ цены</h1>
        </div>
        <button className="pm-btn" onClick={download} disabled={saving}>
          <Icon name="download" />
          {saving ? "Готовим отчёт…" : "Скачать график"}
        </button>
      </div>
      {error && (
        <div className="error-box" role="alert">
          {error}
        </div>
      )}
      <div className="offer-stats">
        {offers.map((o) => (
          <Card key={o.market} item={o} />
        ))}
      </div>
      {offers.length === 2 && (
        <div className="conclusion">
          <span>
            <Icon name="trend" size={22} />
          </span>
          <div>
            <strong>
              {difference === null
                ? data.matched
                  ? "Нет двух свежих цен"
                  : "Проверьте комплектацию"
                : difference === 0
                  ? "На обеих площадках одинаковая цена"
                  : "На " +
                    (difference < 0 ? "Ozon" : "Wildberries") +
                    " дешевле на " +
                    rub(Math.abs(difference))}
            </strong>
            <p>
              {difference === null && data.matched
                ? "Обновите предложения обеих площадок, чтобы сравнить стоимость."
                : reason}
            </p>
          </div>
        </div>
      )}
      <section className="buyer-panel plot-panel">
        <header>
          <h2>Динамика цен</h2>
          <div>
            {offers.map((o) => (
              <Market key={o.market} market={o.market} />
            ))}
          </div>
        </header>
        <MonthChart data={data} />
        <footer>
          {offers.map((o) => (
            <span key={o.market}>
              {names[o.market]} · {o.days} из {dates.length} дней ·{" "}
              {o.source === "changes" ? "записей изменений" : "проверок"} {o.checks}
            </span>
          ))}
        </footer>
      </section>
      <details className="buyer-panel data-notes">
        <summary>Цены по дням</summary>
        <table>
          <thead>
            <tr>
              <th>Дата, МСК</th>
              {offers.map((o) => (
                <th key={o.market}>{names[o.market]}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {dates
              .map((d, i) => (
                <tr key={d}>
                  <td>{day(d)}</td>
                  {offers.map((o) => (
                    <td key={o.market}>{rub(o.values[i])}</td>
                  ))}
                </tr>
              ))
              .reverse()}
          </tbody>
        </table>
      </details>
      <details className="buyer-panel data-notes">
        <summary>Как рассчитывается оценка</summary>
        <p>
          Период включает сегодня и {dates.length - 1} предыдущих календарных дней по Москве. Для графика и средней берём
          последнюю цену каждого дня с данными. Пропуски не заполняем. Минимум и максимум считаем по всем
          проверкам. Если у старой карточки нет снимков, используем историю изменений.
        </p>
        <p>
          Отклонение = (последняя цена − средняя) / средняя × 100%. Метка «Выгодная цена» означает, что цена
          ниже средней хотя бы на 5%. При росте на 5% и более ставим «Выше средней», в остальных случаях —
          «Обычная цена».
        </p>
        <p>
          Для оценки нужны наблюдения минимум за три разных дня и цена не старше 24 часов. Разницу между
          площадками показываем только для совпавших вариантов с двумя свежими ценами. Доставка и персональные
          скидки могут изменить итог.
        </p>
      </details>
    </>
  );
}

export default function Insights() {
  const { search, state } = useLocation();
  const query = new URLSearchParams(search);
  const args = new URLSearchParams();
  for (const k of ["offer", "other", "uncertain", "demo"]) if (query.has(k)) args.set(k, query.get(k)!);
  const [period, setPeriod] = useState(30);
  args.set("days", String(period));
  const endpoint = "/insights?" + args.toString();
  const [data, setData] = useState<Data>();
  const [error, fail] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    apiFetch<Data>(endpoint, { signal: controller.signal })
      .then((d) => {
        if (!controller.signal.aborted) setData(d);
      })
      .catch((e) => {
        if (!controller.signal.aborted) fail(e.message);
      });
    return () => controller.abort();
  }, [endpoint]);
  const back = state?.from === "/catalog" ? "/catalog" : state?.from === "/saved" ? "/saved" : "/";
  return (
    <div className="insights-page">
      <Link className="back" to={back}>
        <Icon name="back" />
        {back === "/catalog" ? "В каталог" : back === "/saved" ? "В мой список" : "К поиску"}
      </Link>
      <div className="period-picker" role="group" aria-label="Период анализа">
        {[30, 60].map(n => <button key={n} aria-pressed={period === n} onClick={() => {
          if (period !== n) { setData(undefined); fail(""); setPeriod(n); }
        }}>{n} дней</button>)}
      </div>
      {error ? (
        <div className="error-box" role="alert">
          {error}
        </div>
      ) : data ? (
        <Results data={data} endpoint={endpoint} />
      ) : (
        <p role="status">Анализируем цены…</p>
      )}
    </div>
  );
}
