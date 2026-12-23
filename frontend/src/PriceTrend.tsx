import { useState } from "react";
import type { CSSProperties, KeyboardEvent, PointerEvent } from "react";

interface HistoryRecord { id: string; date: string; price: string | number }
interface Props {
  records: HistoryRecord[];
  money: (price: string | number) => string;
}

const shortDate = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short" });
const fullDate = new Intl.DateTimeFormat("ru-RU", { dateStyle: "short", timeStyle: "short" });

export default function PriceTrend({ records, money }: Props) {
  const [selected, setSelected] = useState<number | null>(null);
  const values = records.map(record => ({ ...record, value: Number(record.price), time: Date.parse(record.date) }))
    .filter(record => Number.isFinite(record.value) && record.value > 0 && Number.isFinite(record.time))
    .sort((a, b) => a.time - b.time);
  if (!values.length) return null;
  const first = values[0];
  const last = values[values.length - 1];
  if (values.length === 1) return <div className="trend"><strong>{money(first.value)}</strong>
    <div className="buyer-muted">{fullDate.format(first.time)} · 1 проверка</div></div>;

  const width = 300;
  const height = 88;
  const floor = Math.min(...values.map(record => record.value));
  const ceiling = Math.max(...values.map(record => record.value));
  const range = ceiling - floor;
  const duration = last.time - first.time;
  const points = values.map((record, index) => ({
    x: 5 + (width - 10) * (duration ? (record.time - first.time) / duration : index / (values.length - 1)),
    y: range ? 8 + (height - 16) * (ceiling - record.value) / range : height / 2,
  }));
  const change = Math.round((last.value - first.value) * 100) / 100;
  const current = Math.min(selected ?? values.length - 1, values.length - 1);
  const point = points[current];
  const value = values[current];

  function choose(event: PointerEvent<HTMLDivElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    const x = (event.clientX - rect.left) * width / Math.max(rect.width, 1);
    let nearest = 0;
    for (let i = 1; i < points.length; i++) {
      if (Math.abs(points[i].x - x) <= Math.abs(points[nearest].x - x)) nearest = i;
    }
    setSelected(nearest);
  }

  function move(event: KeyboardEvent<HTMLDivElement>) {
    let next = current;
    if (event.key === "ArrowLeft" || event.key === "ArrowDown") next--;
    else if (event.key === "ArrowRight" || event.key === "ArrowUp") next++;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = values.length - 1;
    else return;
    event.preventDefault();
    setSelected(Math.max(0, Math.min(values.length - 1, next)));
  }

  return (
    <div className="trend">
      <div className="axis"><strong>{money(last.value)}</strong>
        <span className={change > 0 ? "rise" : change < 0 ? "pm-good" : "buyer-muted"}>
          {change ? `${change > 0 ? "+" : "−"}${money(Math.abs(change))}` : "Цена без изменений"}
        </span>
      </div>
      <div className="trend-plot" tabIndex={0} role="slider" aria-label="История цены, выбор проверки"
        aria-valuemin={1} aria-valuemax={values.length} aria-valuenow={current + 1}
        aria-valuetext={`${fullDate.format(value.time)} · ${money(value.value)}`}
        onPointerMove={choose} onPointerDown={choose} onPointerLeave={() => setSelected(null)}
        onFocus={() => setSelected(values.length - 1)} onBlur={() => setSelected(null)} onKeyDown={move}>
        <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" aria-hidden="true">
          <path d={`M0 ${height / 2}H${width}`} stroke="var(--line)" strokeDasharray="4 5" />
          <polyline points={points.map(p => `${p.x},${p.y}`).join(" ")} fill="none"
            stroke="currentColor" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
        </svg>
        {selected !== null && <>
          <i style={{ left: `${point.x / width * 100}%`, "--at": `${point.y / height * 100}%` } as CSSProperties} />
          <output style={{ left: `${Math.min(76, Math.max(24, point.x / width * 100))}%`, transform: "translateX(-50%)" }}>
            <b>{money(value.value)}</b>{fullDate.format(value.time)}
          </output>
        </>}
      </div>
      <div className="axis buyer-muted"><time dateTime={first.date}>{shortDate.format(first.time)}</time>
        <time dateTime={last.date}>{shortDate.format(last.time)}</time></div>
    </div>
  );
}
