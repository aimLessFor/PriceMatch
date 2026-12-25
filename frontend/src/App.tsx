import Insights from "./Insights";
import { Link } from "react-router-dom";
import { useMemo, useEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes, useNavigate, useLocation } from "react-router-dom";
import Login from "./pages/Login";
import Register from "./pages/Register";
import {
  apiFetch,
  type User,
  ApiError,
  clearToken,
  getToken,
  startSearch,
  getSearchJob,
  collectBrowserSearch,
  getPriceHistory,
  getPriceSnapshots,
  type Marketplace,
  type SearchJob,
  type SearchOffer,
  type PriceHistory,
  type PriceSnapshot,
} from "./api";
import { Shelves, Admin, ImportCard } from "./Workspace";
import "./App.css";
import "./workspace.css";
import "./redesign.css";
import { comparisons, type Comparison } from "./comparisons";
import { Mark, Icon } from "./Icons";
import Account, { ThemeButton } from "./Account";
import Aurora from "./Aurora";
import { summary, difference } from "./analytics";
import PriceTrend from "./PriceTrend";

const MARKETS = [
  { id: "ozon", name: "Ozon", letter: "O" },
  { id: "wildberries", name: "Wildberries", letter: "WB" },
] as const;

const money = new Intl.NumberFormat("ru-RU", {
  style: "currency",
  currency: "RUB",
  minimumFractionDigits: 0,
  maximumFractionDigits: 2,
});

const dateFormat = new Intl.DateTimeFormat("ru-RU", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

function formatPrice(value: string | number | null | undefined) {
  return value == null ? "—" : money.format(Number(value));
}

function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : dateFormat.format(date);
}

function marketplaceName(market: Marketplace) {
  return market === "ozon" ? "Ozon" : "Wildberries";
}

function isActive(job: SearchJob) {
  return job.status === "queued" || job.status === "running";
}

function waitForPoll(signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal.aborted) {
      reject(new DOMException("Aborted", "AbortError"));
      return;
    }
    const timer = window.setTimeout(() => {
      signal.removeEventListener("abort", cancel);
      resolve();
    }, 2000);
    function cancel() {
      window.clearTimeout(timer);
      reject(new DOMException("Aborted", "AbortError"));
    }
    signal.addEventListener("abort", cancel, { once: true });
  });
}

function validOfferLink(offer: SearchOffer) {
  try {
    const url = new URL(offer.url);
    const domain = offer.marketplace === "ozon" ? "ozon.ru" : "wildberries.ru";
    return (
      url.protocol === "https:" &&
      !url.username &&
      !url.password &&
      !url.port &&
      (url.hostname === domain || url.hostname.endsWith("." + domain))
    );
  } catch {
    return false;
  }
}

function OfferCell({
  offer,
  best,
  saved,
  onSave,
}: {
  offer?: SearchOffer;
  best: boolean;
  saved: boolean;
  onSave: (offer: SearchOffer) => Promise<void>;
}) {
  const [pending, setPending] = useState(false);
  if (!offer) return <div className="pm-offer absent">Нет предложения</div>;
  const real = offer.source === "browser" || offer.source === "live";
  const label = saved ? "Убрать из моего списка" : "Добавить в мой список";
  return (
    <div className={"pm-offer " + offer.marketplace}>
      <div className="pm-item">
        {real && validOfferLink(offer) ? (
          <a href={offer.url} target="_blank" rel="noopener noreferrer">
            {offer.title}
            {"\u00a0"}
            <Icon name="link" size={14} />
          </a>
        ) : (
          <span>{offer.title}</span>
        )}
        <div className="pm-price">
          <strong>{formatPrice(offer.price)}</strong>
          {best && (
            <span className="pm-low">
              <Icon name="check" size={12} /> Выгоднее
            </span>
          )}
        </div>
      </div>
      {real && (
        <button
          className="icon-btn save-icon"
          aria-label={label + " · " + marketplaceName(offer.marketplace) + " · " + offer.title}
          title={label}
          aria-pressed={saved}
          disabled={pending}
          onClick={async () => {
            setPending(true);
            try {
              await onSave(offer);
            } finally {
              setPending(false);
            }
          }}
        >
          <Icon name="bookmark" solid={saved} size={19} />
        </button>
      )}
    </div>
  );
}

function Summary({ row }: { row: Comparison }) {
  const { ozon: l, wildberries: r } = row;
  if (!l || !r) return <span className="type-label">Одна цена</span>;
  if (row.kind !== "confirmed")
    return (
      <span className={"type-label " + row.kind}>
        {row.kind === "variant"
          ? "Разные варианты"
          : row.kind === "similar"
            ? "Похожее название"
            : "Разные товары"}
      </span>
    );
  const diff = difference(row);
  if (!diff) return <span className="type-label">Нет сравнения</span>;
  return diff.amount === 0 ? (
    <span className="type-label">Цены равны</span>
  ) : (
    <div className="pm-diff">
      <b>{formatPrice(diff.amount)}</b>
      <span>{diff.percent.toLocaleString("ru-RU", { maximumFractionDigits: 1 })}% разницы</span>
    </div>
  );
}

const attributeLabels: Record<string, string> = {
  color: "Цвет",
  size: "Размер",
  material: "Материал",
  storage: "Память",
  ram: "ОЗУ",
  version: "Версия",
  pack: "Комплект",
};
interface HistoryEntry {
  offer: SearchOffer;
  snapshots: PriceSnapshot[];
  changes: PriceHistory[];
  error: string | null;
}

interface HistoryView {
  key: string;
  loading: boolean;
  entries: HistoryEntry[];
}

function HistoryRows({ records }: { records: { id: string; date: string; price: string | number }[] }) {
  return (
    <ul className="buyer-history-list">
      {records.map((record) => (
        <li key={record.id}>
          <time dateTime={record.date}>{formatDate(record.date)}</time>
          <strong>{formatPrice(record.price)}</strong>
        </li>
      ))}
    </ul>
  );
}

function HistoryPanel({ view }: { view: HistoryView }) {
  return (
    <div className="buyer-history-panel" aria-live="polite">
      <h3>История цен</h3>
      {view.loading ? (
        <p className="buyer-muted">Загрузка истории…</p>
      ) : (
        <div className="buyer-history-grid">
          {view.entries.map(({ offer, snapshots, changes, error }) => (
            <section key={offer.id} className="buyer-history-source">
              <strong>{marketplaceName(offer.marketplace)}</strong>
              <span className="buyer-muted">
                Артикул {offer.external_id} · {formatDate(offer.observed_at)}
              </span>
              <PriceTrend
                money={formatPrice}
                records={
                  snapshots.length
                    ? snapshots.map((i) => ({ id: i.id, price: i.price, date: i.observed_at }))
                    : changes.map((i) => ({ id: i.id, price: i.price, date: i.recorded_at }))
                }
              />
              {offer.model && <p>Модель {offer.model}</p>}
              {Object.entries(offer.attributes || {}).map(([key, value]) =>
                typeof value === "number" || typeof value === "string" ? (
                  <span key={key} className="buyer-muted">
                    {attributeLabels[key] || key} · {value}
                  </span>
                ) : null,
              )}
              {error && <p className="buyer-muted">{error}</p>}
              {snapshots.length > 0 && (
                <>
                  <details>
                    <summary>Снимки проверок ({snapshots.length})</summary>
                    <HistoryRows
                      records={snapshots.map((item) => ({
                        id: item.id,
                        date: item.observed_at,
                        price: item.price,
                      }))}
                    />
                  </details>
                </>
              )}
              {changes.length > 0 && (
                <details open={snapshots.length === 0}>
                  <summary>Изменения цены ({changes.length})</summary>
                  <HistoryRows
                    records={changes.map((item) => ({
                      id: item.id,
                      date: item.recorded_at,
                      price: item.price,
                    }))}
                  />
                </details>
              )}
              {!snapshots.length && !changes.length && !error && (
                <p className="buyer-muted">История пока пуста.</p>
              )}
            </section>
          ))}
        </div>
      )}
    </div>
  );
}

function Dashboard() {
  const navigate = useNavigate();
  const { pathname: path, search } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [path]);
  const [sorting, setSorting] = useState("default");
  const [limit, setLimit] = useState(4);
  const [filters, setFilters] = useState(false);
  const [saved, setSaved] = useState<Record<string, number>>({});
  const [saveError, setSaveError] = useState("");
  useEffect(() => {
    if (path !== "/") return;
    const controller = new AbortController();
    apiFetch<{ id: number; offer_id: string | null }[]>("/saved", { signal: controller.signal })
      .then((items) =>
        setSaved(Object.fromEntries(items.filter((i) => i.offer_id).map((i) => [i.offer_id, i.id]))),
      )
      .catch(() => {
        if (!controller.signal.aborted) setSaveError("Не удалось загрузить ваш список.");
      });
    return () => controller.abort();
  }, [path]);
  async function bookmark(offer: SearchOffer) {
    setSaveError("");
    try {
      const current = saved[offer.id];
      if (current) {
        await apiFetch("/saved/" + current, { method: "DELETE" });
        setSaved((prev) => {
          const next = { ...prev };
          delete next[offer.id];
          return next;
        });
      } else {
        const added = await apiFetch<{ id: number }>("/saved", {
          method: "POST",
          body: JSON.stringify({ offer_id: offer.id }),
        });
        setSaved((prev) => ({ ...prev, [offer.id]: added.id }));
      }
    } catch (e) {
      setSaveError(e instanceof Error ? e.message : "Не удалось изменить список.");
    }
  }
  const [user, setUser] = useState<User>();
  const [refresh, setRefresh] = useState(false);
  const [revision, bump] = useState(0);
  const [extension, setExtension] = useState(false);
  useEffect(() => {
    const syncSession = (e: StorageEvent) => {
      if (e.key === null || e.key === "access_token" || e.key?.startsWith("access_token:"))
        window.location.reload();
    };
    window.addEventListener("storage", syncSession);
    const observe = () => setExtension(document.documentElement.dataset.priceMatchScraper === "ready");
    const watcher = new MutationObserver(observe);
    watcher.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-price-match-scraper"],
    });
    observe();
    const exit = () => navigate("/login", { replace: true });
    window.addEventListener("pricematch:logout", exit);
    const controller = new AbortController();
    apiFetch<User>("/auth/me", { signal: controller.signal })
      .then(setUser)
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => {
      watcher.disconnect();
      window.removeEventListener("storage", syncSession);
      window.removeEventListener("pricematch:logout", exit);
      controller.abort();
    };
  }, [navigate]);
  const [query, setQuery] = useState("");
  const [minPrice, setMinPrice] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [onlyBoth, setOnlyBoth] = useState(false);
  const [job, setJob] = useState<SearchJob | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [history, setHistory] = useState<HistoryView | null>(null);
  const searchController = useRef<AbortController | null>(null);
  const historyController = useRef<AbortController | null>(null);

  useEffect(
    () => () => {
      searchController.current?.abort();
      historyController.current?.abort();
    },
    [],
  );

  function logout() {
    searchController.current?.abort();
    historyController.current?.abort();
    sessionStorage.removeItem("pricematch.browserSnapshot");
    clearToken();
    navigate("/login", { replace: true });
  }

  async function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = query.trim();
    if (!text) {
      setError("Введите название товара или ссылку.");
      return;
    }
    if (minPrice && maxPrice && Number(minPrice) > Number(maxPrice)) {
      setError("Минимальная цена должна быть не больше максимальной.");
      return;
    }
    searchController.current?.abort();
    historyController.current?.abort();
    const controller = new AbortController();
    searchController.current = controller;
    const current = () => searchController.current === controller && !controller.signal.aborted;

    setLimit(4);
    setFilters(false);
    setSaveError("");
    setJob(null);
    setHistory(null);
    setBusy(true);
    setError("");
    try {
      let next = await startSearch(
        {
          text_or_url: text,
          browser_ready: document.documentElement.dataset.priceMatchScraper === "ready",
          refresh,
          ...(minPrice ? { min_price: minPrice } : {}),
          ...(maxPrice ? { max_price: maxPrice } : {}),
        },
        controller.signal,
      );
      if (!current()) return;
      setJob(next);
      if (next.request.mode === "browser" && next.status === "queued") {
        next = await collectBrowserSearch(next, controller.signal);
        if (!current()) return;
        setJob(next);
      }
      while (current() && isActive(next)) {
        await waitForPoll(controller.signal);
        try {
          const updated = await getSearchJob(next.job_id, controller.signal);
          if (!current()) return;
          next = updated;
          setJob(next);
          setError("");
        } catch (err) {
          if (!current()) return;
          if (err instanceof ApiError && (err.status === 401 || err.status === 404)) throw err;
          if (Date.now() > Date.parse(next.deadline_at) + 5000) throw err;
          setError("Не удалось обновить статус. Повторяем запрос…");
        }
      }
    } catch (err) {
      if (!current()) return;
      if (err instanceof ApiError && err.status === 401) {
        logout();
        return;
      }
      setError(err instanceof Error ? err.message : "Не удалось выполнить поиск.");
    } finally {
      if (current()) setBusy(false);
    }
  }

  async function toggleHistory(row: Comparison) {
    const key = row.key;
    const offers = [row.ozon, row.wildberries].filter((o): o is SearchOffer => !!o);
    historyController.current?.abort();
    if (history?.key === key) {
      setHistory(null);
      return;
    }
    const controller = new AbortController();
    historyController.current = controller;
    setHistory({ key, loading: true, entries: [] });
    const entries = await Promise.all(
      offers.map(async (offer): Promise<HistoryEntry> => {
        const [snapshots, changes] = await Promise.allSettled([
          getPriceSnapshots(offer.id, controller.signal),
          getPriceHistory(offer.id, controller.signal),
        ]);
        return {
          offer,
          snapshots: snapshots.status === "fulfilled" ? snapshots.value : [],
          changes: changes.status === "fulfilled" ? changes.value : [],
          error:
            snapshots.status === "rejected" && changes.status === "rejected"
              ? "История недоступна."
              : snapshots.status === "rejected"
                ? "Снимки проверок недоступны."
                : changes.status === "rejected"
                  ? "История изменений недоступна."
                  : null,
        };
      }),
    );
    if (historyController.current === controller && !controller.signal.aborted) {
      setHistory({ key, entries, loading: false });
    }
  }

  const allRows = useMemo(() => comparisons(job?.result?.groups ?? []), [job?.result]);
  const filtered = onlyBoth ? allRows.filter((row) => row.kind !== "single") : allRows;
  const stats = summary(filtered);
  const rows =
    sorting === "saving"
      ? [...filtered].sort((a, b) => (difference(b)?.amount ?? -1) - (difference(a)?.amount ?? -1))
      : filtered;
  const amount = Math.min(rows.length, limit);
  const remaining = rows.length - amount;
  const active = busy && (!job || isActive(job));
  const mode = job?.request.mode;
  const onSearch =
    path !== "/compare" &&
    path !== "/account" &&
    path !== "/admin" &&
    path !== "/catalog" &&
    path !== "/saved";
  const hasFilters = onlyBoth || refresh || !!(minPrice || maxPrice);
  const sources = job?.result?.sources;
  const nav = [
    { url: "/", label: "Поиск", icon: "search" },
    { url: "/catalog", label: "Каталог", icon: "grid" },
  ] as const;
  const errors = Array.from(
    new Set(
      MARKETS.map((m) => {
        const failure = sources?.[m.id]?.error || job?.errors?.[m.id];
        return failure ? m.name + " — " + failure : "";
      }).filter(Boolean),
    ),
  );
  const when = job?.finished_at ? formatDate(job.finished_at) : "";
  const welcome = onSearch && !job && !busy;
  return (
    <div className={"pm-app" + (welcome ? " landing" : "")}>
      {welcome && <Aurora />}
      <header className="pm-header">
        <div className="pm-wrap pm-bar">
          <a
            className="pm-wordmark"
            href="/"
            aria-label="PriceMatch — на главную"
            onClick={(e) => {
              e.preventDefault();
              if (onSearch) {
                searchController.current?.abort();
                historyController.current?.abort();
                setHistory(null);
                setJob(null);
                setBusy(false);
                setError("");
                setQuery("");
                setRefresh(false);
                setMinPrice("");
                setMaxPrice("");
                setOnlyBoth(false);
                setSorting("default");
                setFilters(false);
                window.scrollTo(0, 0);
              }
              navigate("/");
            }}
          >
            <Mark />
            PriceMatch
          </a>
          <nav aria-label="Основное меню">
            {nav.map((item) => (
              <button
                aria-label={item.label}
                key={item.url}
                aria-current={path === item.url ? "page" : undefined}
                onClick={() => navigate(item.url)}
              >
                <Icon name={item.icon} size={17} />
                <span>{item.label}</span>
              </button>
            ))}
          </nav>
          <div className="pm-account">
            <ThemeButton />
            <button
              className="pm-avatar"
              aria-label="Профиль"
              title={user?.username || "Профиль"}
              aria-current={path === "/account" ? "page" : undefined}
              onClick={() => navigate("/account")}
            >
              {user?.username.trim() ? (
                Array.from(user.username.trim())[0].toUpperCase()
              ) : (
                <Icon name="person" />
              )}
            </button>
          </div>
        </div>
      </header>
      <main className="pm-wrap pm-body">
        <ImportCard
          onOpen={() => {
            bump((v) => v + 1);
            navigate("/saved");
          }}
        />
        {(path === "/saved" || path === "/admin") && (
          <button className="back" onClick={() => navigate("/account")}>
            <Icon name="back" />К профилю
          </button>
        )}
        {path === "/compare" ? (
          <Insights key={search} />
        ) : path === "/account" ? (
          user ? (
            <Account user={user} logout={logout} />
          ) : (
            <p>{error || "Загружаем профиль…"}</p>
          )
        ) : path === "/admin" ? (
          user?.is_admin ? (
            <Admin />
          ) : (
            <p>{user ? "Доступ только для администратора." : error || "Проверяем права…"}</p>
          )
        ) : !onSearch ? (
          <Shelves key={path + revision} catalog={path === "/catalog"} />
        ) : (
          <>
            <section className={"pm-hero" + (!job && !busy ? " welcome" : "")}>
              {welcome && (
                <div className="pm-heading">
                  <h1>
                    Один поиск. <span>Две цены.</span>
                  </h1>
                  <p>Сравните предложения Ozon и Wildberries и выберите, где выгоднее.</p>
                </div>
              )}
              <form onSubmit={handleSearch}>
                <div className="pm-query">
                  <label className="pm-field">
                    <Icon name="search" size={22} />
                    <input
                      id="buyer-query"
                      type="search"
                      aria-label="Название товара или ссылка"
                      placeholder="Название товара или ссылка"
                      maxLength={1000}
                      value={query}
                      onChange={(e) => setQuery(e.target.value)}
                      required
                    />
                  </label>
                  <button
                    type="button"
                    aria-label="Фильтры"
                    title="Фильтры"
                    className={"pm-filter" + (hasFilters ? " has" : "")}
                    aria-expanded={filters}
                    onClick={() => setFilters(!filters)}
                  >
                    <Icon name="filters" />
                    <span>Фильтры</span>
                  </button>
                  <button type="submit" className="pm-submit" disabled={!query.trim() || busy}>
                    {busy ? "Ищем…" : "Сравнить"} <Icon name="arrow" size={18} />
                  </button>
                </div>
                {filters && (
                  <div className="pm-options">
                    <label>
                      От, ₽
                      <input
                        type="number"
                        min="0"
                        max="9999999999.99"
                        step=".01"
                        placeholder="0"
                        value={minPrice}
                        onChange={(e) => setMinPrice(e.target.value)}
                      />
                    </label>
                    <label>
                      До, ₽
                      <input
                        type="number"
                        min="0"
                        max="9999999999.99"
                        step=".01"
                        placeholder="Любая"
                        value={maxPrice}
                        onChange={(e) => setMaxPrice(e.target.value)}
                      />
                    </label>
                    <label>
                      <input
                        type="checkbox"
                        checked={onlyBoth}
                        onChange={(e) => {
                          setOnlyBoth(e.target.checked);
                          setLimit(4);
                        }}
                      />
                      Только с двумя ценами
                    </label>
                    <label>
                      <input
                        type="checkbox"
                        checked={refresh}
                        onChange={(e) => setRefresh(e.target.checked)}
                      />
                      Обновить цены
                    </label>
                    {hasFilters && (
                      <button
                        type="button"
                        onClick={() => {
                          setOnlyBoth(false);
                          setMinPrice("");
                          setMaxPrice("");
                          setRefresh(false);
                          setLimit(4);
                        }}
                      >
                        Сбросить
                      </button>
                    )}
                  </div>
                )}
              </form>
              {!busy && !job && (
                <div className="pm-examples">
                  {["iPhone 17 Pro", "Logitech G502", "Яндекс Станция"].map((t) => (
                    <button
                      key={t}
                      onClick={() => {
                        setQuery(t);
                        document.getElementById("buyer-query")?.focus();
                      }}
                    >
                      {t}
                    </button>
                  ))}
                </div>
              )}
              {welcome && (
                <Link className="demo-link" to="/compare?demo=true">
                  <Icon name="trend" size={16} />
                  Пример анализа за 30 дней
                  <Icon name="next" size={14} />
                </Link>
              )}
            </section>
            {(error || saveError || job?.errors?.job || errors.length > 0) && (
              <div role="alert" className="pm-warning">
                {[error, saveError, job?.errors?.job, ...errors].filter(Boolean).map((text, i) => (
                  <div key={i}>{text}</div>
                ))}
                {errors.length > 0 && (
                  <span>
                    Можно открыть карточку и нажать «Собрать карточку» в расширении или{" "}
                    <button onClick={() => navigate("/saved")}>ввести цену вручную</button>.
                  </span>
                )}
              </div>
            )}
            {active && (
              <div role="status" className="pm-wait">
                <div className="buyer-spinner" />
                Ищем предложения на Ozon и Wildberries…
              </div>
            )}
            {!active && job?.result && (
              <>
                <div className="pm-heading-row">
                  <h2>
                    Результаты <span>{rows.length}</span>
                  </h2>
                  <div className="pm-meta">
                    {mode === "demo"
                      ? "Учебные данные"
                      : mode === "snapshot"
                        ? "HTML-снимки"
                        : job.cached
                          ? "Из кэша"
                          : mode === "browser"
                            ? "Через расширение"
                            : "Через сервер"}
                    {when && " · " + when}
                  </div>
                </div>
                {rows.length > 0 ? (
                  <>
                    <div className="analysis-bar">
                      {stats.total > 0 ? (
                        <div className="insights">
                          <Icon name="trend" size={19} />
                          <strong>Совпадений · {stats.total}</strong>
                          <span>
                            Дешевле на Ozon · <b>{stats.ozon}</b>
                          </span>
                          <span>
                            Дешевле на WB · <b>{stats.wildberries}</b>
                          </span>
                          {!!stats.equal && <span>Равные цены · {stats.equal}</span>}
                          {stats.max > 0 && (
                            <span>
                              Выгода до <b>{formatPrice(stats.max)}</b>
                            </span>
                          )}
                        </div>
                      ) : (
                        <span>
                          Нет надёжных пар для расчёта выгоды. Сверьте характеристики перед покупкой.
                        </span>
                      )}
                      {stats.total > 0 && (
                        <select
                          value={sorting}
                          aria-label="Сортировка"
                          onChange={(e) => {
                            setSorting(e.target.value);
                            setLimit(4);
                            setHistory(null);
                          }}
                        >
                          <option value="default">По соответствию</option>
                          <option value="saving">По экономии</option>
                        </select>
                      )}
                    </div>
                    <div className="pm-grid">
                      <div className="pm-table-head">
                        {MARKETS.map((m) => (
                          <div key={m.id}>
                            <span className={"pm-emblem " + m.id}>{m.letter}</span>
                            {m.name}
                            <small>{sources?.[m.id]?.count ?? 0}</small>
                          </div>
                        ))}
                        <div>Разница в цене</div>
                      </div>
                      {rows.slice(0, amount).map((row) => {
                        const open = history?.key === row.key;
                        const winner = difference(row)?.winner;
                        const title = open ? "Скрыть подробности" : "История цен и подробности";
                        return (
                          <article className="pm-comparison" key={row.key}>
                            <div className="pm-pair">
                              {MARKETS.map((m) => {
                                const offer = row[m.id];
                                return (
                                  <OfferCell
                                    key={m.id}
                                    offer={offer}
                                    saved={!!(offer && saved[offer.id])}
                                    onSave={bookmark}
                                    best={winner === m.id}
                                  />
                                );
                              })}
                              <div className="pm-verdict">
                                <div className="row-analysis">
                                  <Summary row={row} />
                                  <Link
                                    to={
                                      "/compare?offer=" +
                                      encodeURIComponent((row.ozon ?? row.wildberries)!.id) +
                                      (row.ozon && row.wildberries
                                        ? "&other=" + encodeURIComponent(row.wildberries.id)
                                        : "") +
                                      (row.kind !== "confirmed" ? "&uncertain=true" : "")
                                    }
                                  >
                                    <Icon name="trend" size={15} />
                                    Анализ цены
                                  </Link>
                                </div>
                                <button
                                  className="icon-btn history-btn"
                                  onClick={() => void toggleHistory(row)}
                                  title={title}
                                  aria-expanded={open}
                                  aria-label={title}
                                >
                                  <Icon name={open ? "up" : "down"} size={18} />
                                </button>
                              </div>
                            </div>
                            {open && history && (
                              <div className="pm-expanded">
                                <div>{row.reason}</div>
                                <HistoryPanel view={history} />
                              </div>
                            )}
                          </article>
                        );
                      })}
                    </div>
                    <div className="pm-bottom" aria-live="polite">
                      <span>
                        Показано {amount} из {rows.length}
                      </span>
                      {remaining > 0 && (
                        <button className="pm-more" onClick={() => setLimit((n) => n + 4)}>
                          Показать ещё {Math.min(4, remaining)} <Icon name="down" />
                        </button>
                      )}
                    </div>
                  </>
                ) : (
                  <div className="pm-wait">
                    {onlyBoth && allRows.length
                      ? "Нет позиций с двумя ценами. Отключите фильтр, чтобы увидеть остальные товары."
                      : job.result.message || "Предложений нет. Уточните запрос или измените диапазон цен."}
                  </div>
                )}
              </>
            )}
            <footer className="pm-foot">
              <span className={extension ? "ready" : ""}>
                {extension ? "Расширение подключено" : "Расширение не обнаружено"}
              </span>
              <span>Цены могут зависеть от региона и способа оплаты.</span>
            </footer>
          </>
        )}
      </main>
    </div>
  );
}

function ProtectedRoute({ children }: { children: ReactNode }) {
  if (!getToken()) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

function AuthPage({ children }: { children: ReactNode }) {
  return (
    <div className="auth-shell">
      <Aurora />
      <div className="pm-wrap pm-bar">
        <span className="pm-wordmark">
          <Mark />
          PriceMatch
        </span>
        <ThemeButton />
      </div>
      {children}
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route
          path="/login"
          element={
            <AuthPage>
              <Login />
            </AuthPage>
          }
        />
        <Route
          path="/register"
          element={
            <AuthPage>
              <Register />
            </AuthPage>
          }
        />
        <Route
          path="*"
          element={
            <ProtectedRoute>
              <Dashboard />
            </ProtectedRoute>
          }
        />
      </Routes>
    </BrowserRouter>
  );
}
