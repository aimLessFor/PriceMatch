import { useState, type CSSProperties } from "react";
import { trend, type Point } from "./analytics";
const day = (stamp: number) =>
  new Date(stamp).toLocaleDateString("ru-RU", { day: "numeric", month: "short", year: "numeric" });
export default function PriceTrend({ records, money }: { records: Point[]; money: (n: number) => string }) {
  const [index, show] = useState<number | null>(null);
  const series = trend(records);
  if (!series) return null;
  const { points, min, max, change, first, last, line, positions } = series;
  const display = (ts: number) =>
    new Date(ts).toLocaleString("ru-RU", { dateStyle: "short", timeStyle: "medium" });
  const sameDay = day(first.ts) === day(last.ts);
  const stamp = (ts: number) => (sameDay ? new Date(ts).toLocaleTimeString("ru-RU") : day(ts));
  const i = index === null ? points.length - 1 : Math.min(index, points.length - 1);
  const selected = points[i],
    marker = positions[i];
  if (points.length === 1)
    return <p>Одна проверка · {money(last.price)}. График появится после следующей проверки.</p>;
  const inspect = (e: React.PointerEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = ((e.clientX - rect.left) * 400) / rect.width;
    show(
      positions.reduce((best, p, j) => (Math.abs(p.x - x) < Math.abs(positions[best].x - x) ? j : best), 0),
    );
  };
  return (
    <div className="trend">
      <div>
        <strong className={change < 0 ? "pm-good" : change > 0 ? "rise" : ""}>
          {change === 0 ? "Без изменений" : (change > 0 ? "+" : "−") + money(Math.abs(change))}
        </strong>{" "}
        с начала периода
      </div>
      <div
        className="trend-plot"
        role="slider"
        aria-label="Цена по датам"
        aria-valuemin={1}
        aria-valuemax={points.length}
        aria-valuenow={i + 1}
        aria-valuetext={display(selected.ts) + " · " + money(selected.price)}
        tabIndex={0}
        onPointerMove={inspect}
        onPointerDown={inspect}
        onPointerLeave={(e) => {
          if (e.pointerType === "mouse") show(null);
        }}
        onFocus={() => show((v) => v ?? points.length - 1)}
        onBlur={() => show(null)}
        onKeyDown={(e) => {
          const keys: Record<string, number> = {
            ArrowLeft: i - 1,
            ArrowDown: i - 1,
            ArrowRight: i + 1,
            ArrowUp: i + 1,
            Home: 0,
            End: points.length - 1,
          };
          if (e.key === "Escape") show(null);
          if (Object.hasOwn(keys, e.key)) {
            e.preventDefault();
            show(Math.max(0, Math.min(points.length - 1, keys[e.key])));
          }
        }}
      >
        <svg
          role="img"
          aria-label={"Динамика цены от " + money(first.price) + " до " + money(last.price)}
          viewBox="0 0 400 72"
          preserveAspectRatio="none"
        >
          <polygon points={"2,72 " + line + " 398,72"} fill="currentColor" opacity=".08" />
          <polyline
            vectorEffect="non-scaling-stroke"
            fill="none"
            stroke="currentColor"
            strokeLinejoin="round"
            strokeWidth="2.5"
            points={line}
          />
        </svg>
        {index !== null && (
          <>
            <i style={{ left: marker.x / 4 + "%", "--at": (marker.y * 100) / 72 + "%" } as CSSProperties} />
            <output style={marker.x > 200 ? { left: 0 } : { right: 0 }}>
              {display(selected.ts)}
              <b>{money(selected.price)}</b>
            </output>
          </>
        )}
      </div>
      <div className="axis">
        <span>{stamp(first.ts)}</span>
        <span>{stamp(last.ts)}</span>
      </div>
      <div className="axis">
        <span>
          Мин. <b>{money(min)}</b>
        </span>
        <span>
          Макс. <b>{money(max)}</b>
        </span>
      </div>
    </div>
  );
}
