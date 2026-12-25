"""Calendar-day price analysis. All aggregation inputs are integer kopecks."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from threading import Lock

import numpy as np
import pandas as pd

MSK = timezone(timedelta(hours=3))
PLOT_LOCK = Lock()


def window(now, days=30):
    today = now.astimezone(MSK).replace(hour=0, minute=0, second=0, microsecond=0)
    return today - timedelta(days=days - 1)


def money(kopecks):
    return float((Decimal(int(kopecks)) / 100).quantize(Decimal("0.01")))


def calculate(samples, now, available=True, days=30):
    """Use last observation per Moscow day. Never fill gaps or average search counts."""
    first = window(now, days)
    dates = pd.date_range(first, periods=days, freq="D")
    data = [
        (stamp, int(Decimal(str(value)) * 100)) for stamp, value in samples if value > 0
    ]
    frame = pd.DataFrame(data, columns=["time", "cents"])
    frame["time"] = pd.to_datetime(frame.time, utc=True).dt.tz_convert(MSK)
    frame = frame.loc[(frame.time >= first) & (frame.time <= now)].sort_values(
        "time", kind="stable"
    )
    series = frame.groupby(frame.time.dt.normalize()).cents.last().reindex(dates)
    result = dict(
        days=int(series.count()),
        checks=len(frame),
        current=None,
        average=None,
        minimum=None,
        maximum=None,
        deviation=None,
        verdict="few" if available else "unavailable",
        observed=None,
        values=[None if pd.isna(n) else money(n) for n in series],
    )
    if frame.empty:
        return result
    cents = series.dropna().to_numpy(dtype=np.int64)
    total = int(np.sum(cents))
    average = (Decimal(total) / len(cents)).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    result.update(
        average=money(average),
        minimum=money(frame.cents.min()),
        maximum=money(frame.cents.max()),
        observed=frame.time.iloc[-1].isoformat(),
    )
    if not available:
        return result
    last = int(cents[-1])
    result["current"] = money(last)
    if len(cents) > 1:
        change = Decimal(100 * (last * len(cents) - total)) / total
        result["deviation"] = float(
            change.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        )
    if (now - frame.time.iloc[-1]).total_seconds() > 86400:
        result["verdict"] = "stale"
    elif len(cents) >= 3:
        result["verdict"] = (
            "good" if change <= -5 else "high" if change >= 5 else "normal"
        )
    return result


def pack(entries, now, match, reason, demo=False, days=30):
    first = window(now, days)
    dates = [(first + timedelta(days=i)).date().isoformat() for i in range(days)]
    entries.sort(key=lambda i: i["market"])
    delta = None
    if (
        match
        and len(entries) == 2
        and all(item["current"] and item["verdict"] != "stale" for item in entries)
    ):
        delta = round(entries[0]["current"] - entries[1]["current"], 2)
    return dict(
        dates=dates,
        offers=entries,
        matched=match,
        reason=reason,
        demo=demo,
        difference=delta,
    )


def example(now, days=30):
    # Isolated fixture for a classroom demonstration. No reads/writes of catalog data.
    oz = [
        130110,
        126500,
        126500,
        124900,
        126000,
        134990,
        125000,
        122900,
        122000,
        123900,
        121000,
        121900,
        119900,
        120500,
        118500,
        119900,
        121500,
        119500,
        118500,
        117500,
        116500,
        118900,
        116900,
        115500,
        112900,
        106900,
        113500,
        114000,
        111900,
        108500,
    ]
    wb = [
        124900,
        124900,
        123990,
        123990,
        121500,
        122000,
        120000,
        119990,
        119990,
        124500,
        122000,
        119800,
        119800,
        118500,
        117000,
        115990,
        116900,
        116900,
        118990,
        119990,
        116500,
        115800,
        113500,
        115500,
        114000,
        112500,
        111900,
        111900,
        112300,
        111490,
    ]
    entries = []
    for market, prices in [("ozon", oz), ("wildberries", wb)]:
        points = [
            (now - timedelta(days=29 - i), price) for i, price in enumerate(prices)
        ]
        entries.append(
            dict(
                market=market,
                title="Apple iPhone 17 Pro 256 ГБ Deep Blue",
                url=None,
                sku=None,
                source="example",
                **calculate(points, now, days=days),
            )
        )
    return pack(
        entries,
        now,
        True,
        "Один вариант товара на двух площадках.",
        demo=True,
        days=days,
    )


def report(payload):
    """Agg and a process-local lock avoid GUI requirements and concurrent plot mutations."""
    from io import BytesIO

    with PLOT_LOCK:
        import seaborn as sns
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure
        from matplotlib.ticker import FuncFormatter
        from textwrap import shorten

        fig = Figure(figsize=(11, 6.6), dpi=145, facecolor="#f5f7fb")
        canvas = FigureCanvasAgg(fig)
        ink = "#16233f"

        def rub(value):
            if value is None:
                return "—"
            return (
                f"{value:,.2f}".replace(",", " ").replace(".", ",").removesuffix(",00")
                + " ₽"
            )

        def stamp(date):
            return ".".join(date.split("-")[::-1])

        def label(x, y, s, size=10, color=ink, weight="normal"):
            fig.text(
                x, y, s, fontsize=size, color=color, weight=weight, parse_math=False
            )

        dates = payload["dates"]
        label(
            0.055,
            0.923,
            f"PriceMatch    /    Анализ цены за {len(dates)} дней",
            17,
            weight="bold",
        )
        label(
            0.055,
            0.873,
            stamp(dates[0])
            + " — "
            + stamp(dates[-1])
            + "   ·   МСК"
            + ("   ·   Учебные данные" if payload["demo"] else ""),
            color="#536789",
        )
        ax = fig.add_axes([0.138, 0.395, 0.8, 0.42])
        ax.yaxis.set_major_formatter(FuncFormatter(lambda n, _: rub(n)))
        ax.grid(axis="y", color="#e1e6f0")
        ax.tick_params(length=0, pad=9, colors="#536789", labelsize=9)
        ticks = np.linspace(0, len(dates) - 1, 7).round().astype(int)
        ax.set_xticks(ticks, [stamp(dates[i])[:5] for i in ticks])
        ax.set_xlim(-0.6, len(dates) - 0.4)
        for x, title in zip(
            [0.055, 0.245, 0.405, 0.565, 0.72, 0.865],
            ["Площадка", "Последняя", "Средняя", "Минимум", "Максимум", "Дней"],
        ):
            label(x, 0.287, title, color="#536789")
        for idx, item in enumerate(payload["offers"]):
            ozon = item["market"] == "ozon"
            color = "#1363df" if ozon else "#ab30bd"
            name = "Ozon" if ozon else "Wildberries"
            # Separate segments prevent Seaborn from drawing through absent days.
            values = np.asarray(item["values"], dtype=float)
            valid = np.flatnonzero(np.isfinite(values))
            for segment in np.split(valid, np.where(np.diff(valid) > 1)[0] + 1):
                if len(segment):
                    sns.lineplot(
                        x=segment,
                        y=values[segment],
                        ax=ax,
                        color=color,
                        marker="o",
                        markersize=5,
                        linewidth=2,
                        estimator=None,
                        errorbar=None,
                    )
            y = 0.233 - idx * 0.102
            label(0.055, y, name, 11, color, "bold")
            for x, k in zip(
                [0.245, 0.405, 0.565, 0.72],
                ["current", "average", "minimum", "maximum"],
            ):
                label(x, y, rub(item[k]))
            label(0.865, y, str(item["days"]) + f" / {len(dates)}")
            info = {
                "few": "Мало данных",
                "good": "Выгодная цена",
                "high": "Выше средней",
                "normal": "Обычная цена",
                "stale": "Обновите цену",
                "unavailable": "Нет в наличии",
            }
            change = item["deviation"]
            suffix = (
                ""
                if change is None
                else f"   ·   {change:+.1f}% от средней".replace(".", ",")
            )
            label(
                0.055,
                y - 0.037,
                shorten(item["title"], width=50, placeholder="…"),
                9,
                "#536789",
            )
            label(0.56, y - 0.037, info[item["verdict"]] + suffix, 9, color)
        if not any(o["days"] for o in payload["offers"]):
            ax.set_yticks([])
            ax.text(
                0.5, 0.5, "Нет проверок за период", ha="center", transform=ax.transAxes
            )
        sns.despine(ax=ax, left=True, bottom=True)
        label(
            0.055,
            0.03,
            "Средняя по последним ценам дня. Минимум и максимум по всем проверкам."
            if payload["matched"] or len(payload["offers"]) == 1
            else "Совпадение не подтверждено. Сравните комплектации.",
            9,
            "#536789",
        )
        out = BytesIO()
        canvas.print_png(out)
        return out.getvalue()
