import { Fragment, useEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes, useNavigate, useLocation } from "react-router-dom";
import Login from "./pages/Login";
import Register from "./pages/Register";
import {
  apiFetch, type User, ApiError, clearToken, getToken, startSearch, getSearchJob, collectBrowserSearch,
  getPriceHistory, getPriceSnapshots,
  type Marketplace, type SearchGroup, type SearchJob, type SearchOffer,
  type PriceHistory, type PriceSnapshot,
} from "./api";
import { Shelves, Admin, SaveButton, ImportCard } from "./Workspace";
import "./App.css";
import "./workspace.css";

const MARKETS = [
  { id: "ozon", name: "Ozon", letter: "O" },
  { id: "wildberries", name: "Wildberries", letter: "WB" },
] as const;

const money = new Intl.NumberFormat("ru-RU", {
  style: "currency", currency: "RUB", maximumFractionDigits: 2,
});
const percent = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 2 });
const dateFormat = new Intl.DateTimeFormat("ru-RU", {
  day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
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

function groupKey(group: SearchGroup) {
  return group.product_id + ":" + group.offers.map((offer) => offer.id).join(",");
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
    return url.protocol === "https:" && !url.username && !url.password &&
      !url.port && (url.hostname === domain || url.hostname.endsWith("." + domain));
  } catch {
    return false;
  }
}

function OfferPrice({ offer, demo, highlight = false }: {
  offer: SearchOffer | null; demo: boolean; highlight?: boolean;
}) {
  if (!offer) return <span className="buyer-muted">—</span>;
  const className = "buyer-price" + (highlight ? " buyer-price-best" : "");
  if (demo || offer.source === "demo" || !validOfferLink(offer)) {
    return <span className={className}>{formatPrice(offer.price)}</span>;
  }
  return (
    <a className={className + " buyer-price-link"} href={offer.url} target="_blank" rel="noopener noreferrer"
       aria-label={marketplaceName(offer.marketplace) + ", " + formatPrice(offer.price) + ", открыть карточку"}>
      {formatPrice(offer.price)} <span aria-hidden="true">↗</span>
    </a>
  );
}

function winningMarket(group: SearchGroup): Marketplace | "equal" | null {
  if (!group.ozon || !group.wildberries || group.difference_rub == null) return null;
  const ozon = Number(group.ozon.price);
  const wb = Number(group.wildberries.price);
  return ozon === wb ? "equal" : ozon < wb ? "ozon" : "wildberries";
}

const ATTRIBUTE_LABELS: Record<string, string> = {
  color: "Цвет", size: "Размер", material: "Материал", storage: "Память", ram: "ОЗУ",
  version: "Версия", pack: "Комплект",
};

function variantName(group: SearchGroup) {
  const offer = group.ozon || group.wildberries || group.offers[0];
  if (!offer) return "";
  const parts: string[] = [];
  if (offer.model) parts.push("Модель " + offer.model);
  for (const [key, value] of Object.entries(offer.attributes || {})) {
    if (value == null || value === "") continue;
    if (typeof value !== "string" && typeof value !== "number" && typeof value !== "boolean") continue;
    parts.push((ATTRIBUTE_LABELS[key] || key) + " " + String(value));
  }
  return parts.join(" · ");
}

function CheckTime({ group }: { group: SearchGroup }) {
  const dates = [group.ozon, group.wildberries].filter((offer): offer is SearchOffer => offer != null);
  if (!dates.length) return <span className="buyer-muted">—</span>;
  const values = dates.map((offer) => formatDate(offer.observed_at));
  if (new Set(values).size === 1) return <time dateTime={dates[0].observed_at}>{values[0]}</time>;
  return <div className="buyer-times">{dates.map((offer, index) => (
    <span key={offer.marketplace}>{marketplaceName(offer.marketplace)} <time dateTime={offer.observed_at}>{values[index]}</time></span>
  ))}</div>;
}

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
        <li key={record.id}><time dateTime={record.date}>{formatDate(record.date)}</time><strong>{formatPrice(record.price)}</strong></li>
      ))}
    </ul>
  );
}

function HistoryPanel({ view }: { view: HistoryView }) {
  return (
    <div className="buyer-history-panel" aria-live="polite">
      <h3>История цен</h3>
      {view.loading ? <p className="buyer-muted">Загрузка истории…</p> : (
        <div className="buyer-history-grid">
          {view.entries.map(({ offer, snapshots, changes, error }) => (
            <section key={offer.id} className="buyer-history-source">
              <strong>{marketplaceName(offer.marketplace)}</strong>
              <span className="buyer-muted">Артикул {offer.external_id}</span>
              {error && <p className="buyer-muted">{error}</p>}
              {snapshots.length > 0 && (
                <>
                  <h4>Снимки проверок</h4>
                  <HistoryRows records={snapshots.map((item) => ({ id: item.id, date: item.observed_at, price: item.price }))} />
                </>
              )}
              {changes.length > 0 && (
                <details open={snapshots.length === 0}>
                  <summary>Изменения цены ({changes.length})</summary>
                  <HistoryRows records={changes.map((item) => ({ id: item.id, date: item.recorded_at, price: item.price }))} />
                </details>
              )}
              {!snapshots.length && !changes.length && !error && <p className="buyer-muted">История пока пуста.</p>}
            </section>
          ))}
        </div>
      )}
    </div>
  );
}

function Dashboard() {
  const navigate = useNavigate();
  const path = useLocation().pathname;
  useEffect(() => { window.scrollTo(0, 0); }, [path]);
  const [user, setUser] = useState<User>();
  const [refresh, setRefresh] = useState(false);
  const [revision, bump] = useState(0);
  const [extension, setExtension] = useState(false);
  useEffect(() => {
    const observe = () => setExtension(document.documentElement.dataset.priceMatchScraper === "ready");
    const watcher = new MutationObserver(observe);
    watcher.observe(document.documentElement, { attributes:true, attributeFilter:["data-price-match-scraper"] });
    observe();
    const exit = () => navigate("/login", {replace:true});
    window.addEventListener("pricematch:logout", exit);
    const controller = new AbortController();
    apiFetch<User>("/auth/me", {signal: controller.signal}).then(setUser).catch((e) => {
      if (!controller.signal.aborted) setError(e.message);
    });
    return () => {
      watcher.disconnect();
      window.removeEventListener("pricematch:logout", exit);
      controller.abort();
    };
  },[navigate]);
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

  useEffect(() => () => {
    searchController.current?.abort();
    historyController.current?.abort();
  }, []);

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

    setJob(null);
    setHistory(null);
    setBusy(true);
    setError("");
    try {
      let next = await startSearch({
        text_or_url: text,
        browser_ready: document.documentElement.dataset.priceMatchScraper === "ready",
        refresh,
        ...(minPrice ? { min_price: minPrice } : {}),
        ...(maxPrice ? { max_price: maxPrice } : {}),
      }, controller.signal);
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

  async function toggleHistory(group: SearchGroup) {
    const key = groupKey(group);
    historyController.current?.abort();
    if (history?.key === key) {
      setHistory(null);
      return;
    }
    const controller = new AbortController();
    historyController.current = controller;
    setHistory({ key, loading: true, entries: [] });
    const entries = await Promise.all(group.offers.map(async (offer): Promise<HistoryEntry> => {
      const [snapshots, changes] = await Promise.allSettled([
        getPriceSnapshots(offer.id, controller.signal),
        getPriceHistory(offer.id, controller.signal),
      ]);
      return {
        offer,
        snapshots: snapshots.status === "fulfilled" ? snapshots.value : [],
        changes: changes.status === "fulfilled" ? changes.value : [],
        error: snapshots.status === "rejected" && changes.status === "rejected"
          ? "История недоступна."
          : snapshots.status === "rejected" ? "Снимки проверок недоступны." : changes.status === "rejected"
            ? "История изменений недоступна." : null,
      };
    }));
    if (historyController.current === controller && !controller.signal.aborted) {
      setHistory({ key, entries, loading: false });
    }
  }

  const groups = job?.result?.groups || [];
  const paired = groups.filter((group) => group.ozon && group.wildberries &&
    (group.status === "exact" || group.status === "fuzzy"));
  const remaining = groups.filter((group) => !paired.includes(group));
  const demo = job?.request.mode === "demo";
  const snapshot = job?.request.mode === "snapshot";
  const excludedCount = job?.result?.excluded.reduce((count, group) => count + group.offers.length, 0) || 0;
  const active = busy && (!job || isActive(job));

  function historyButton(group: SearchGroup) {
    const open = history?.key === groupKey(group);
    return <button type="button" className="buyer-history-button" aria-expanded={open}
                   onClick={() => void toggleHistory(group)}>{open ? "Скрыть" : "История"}</button>;
  }

  function saves(group: SearchGroup, market: Marketplace) {
    const item = group[market];
    return item && !demo && !snapshot ? <div className="pm-save"><SaveButton key={item.id} id={item.id}/></div> : null;
  }

  return (
    <div className="app-shell buyer-shell">
      <header className="topbar">
        <div className="brand"><span className="brand-mark">P</span>PriceMatch</div>
        <div className="topbar-right">
          <span className="topbar-caption">{user?.username}</span>
          <button type="button" className="logout-button" onClick={logout}>Выйти</button>
        </div>
      </header>

      <main className="buyer-dashboard">
        <nav className="pm-nav" aria-label="Основное меню">
          {Object.entries({"/":"Поиск","/catalog":"Каталог","/saved":"Мой список",...(user?.is_admin ? {"/admin":"Админка"} : {})})
            .map(([url,label])=><button type="button" className={"pm-btn "+(path===url ? "solid" : "")}
              key={url} onClick={()=>navigate(url)}>{label}</button>)}
        </nav>
        <ImportCard onOpen={()=>{bump(v=>v+1); navigate("/saved");}}/>
        {path === "/admin" ? (user?.is_admin ? <Admin/> : <p>{user?"Доступ только для администратора.":error||"Проверяем права…"}</p>) :
         path === "/catalog" || path === "/saved" ? <Shelves key={path+revision} catalog={path==="/catalog"}/> : <>
        <section className="buyer-intro">
          <div>
            <h1>Найдите лучшую цену</h1>
            <p>Сравните одинаковые товары на Ozon и Wildberries.</p>
          </div>
          <div className="marketplace-pills">
            <span className="marketplace-pill ozon-pill">Ozon</span>
            <span className="marketplace-pill wb-pill">Wildberries</span>
          </div>
        </section>

        <section className="buyer-panel buyer-search-panel" aria-label="Поиск товаров">
          <form onSubmit={handleSearch}>
            <label htmlFor="buyer-query" className="buyer-label">Название товара или ссылка Ozon / WB</label>
            <div className="buyer-search-row">
              <input id="buyer-query" type="text" value={query} onChange={(e) => setQuery(e.target.value)}
                     placeholder="Например, робот-пылесос" maxLength={1000} required />
              <button type="submit" className="primary-button buyer-submit" disabled={!query.trim()}>Сравнить</button>
            </div>
            <div className="buyer-filters">
              <div className="buyer-range">
                <label>Цена от, ₽<input type="number" min="0" max="9999999999.99" step="0.01"
                                      placeholder="0" value={minPrice} onChange={(e) => setMinPrice(e.target.value)} /></label>
                <label>До, ₽<input type="number" min="0" max="9999999999.99" step="0.01"
                                  placeholder="Без ограничения" value={maxPrice} onChange={(e) => setMaxPrice(e.target.value)} /></label>
              </div>
              <label className="buyer-switch-label">
                <input type="checkbox" checked={onlyBoth} onChange={(e) => setOnlyBoth(e.target.checked)} />
                <span>Только с двумя ценами</span>
              </label>
            </div>
          </form>
          <div className="pm-info">
            <span className={extension?"pm-good":""}>{extension?"Расширение подключено":"Расширение не обнаружено. После установки обновите вкладку."}</span>
            <label><input type="checkbox" checked={refresh} onChange={e=>setRefresh(e.target.checked)}/> Запросить новые цены без кэша</label>
          </div>
          {job && !active && (job.status === "failed" || job.status === "partial") &&
            <p className="pm-help">Не удалось получить все цены. Можно открыть карточку на площадке и нажать «Собрать карточку» в расширении
              или <button type="button" className="pm-btn" onClick={()=>navigate("/saved")}>ввести цену вручную</button></p>}
          {error && <div className="buyer-alert" role="alert">{error}</div>}
        </section>

        {(busy || job) && (
          <section className="buyer-panel buyer-progress" aria-live="polite">
            <div className="buyer-progress-header">
              <h2>{active ? "Идёт поиск" : job?.status === "partial" ? "Часть данных получена" :
                job?.status === "failed" ? "Поиск не выполнен" : job && isActive(job) ? "Опрос остановлен" : "Поиск завершён"}</h2>
              <div className="buyer-mode-labels">
                {job?.request.mode === "live" && <span className="buyer-demo">Сбор на сервере</span>}
                {demo && <span className="buyer-demo">Учебные данные</span>}
                {snapshot && <span className="buyer-demo">Сохранённые HTML-снимки</span>}
                {job?.request.mode === "browser" && <span className="buyer-demo">Сбор через браузер</span>}
                {job?.cached && <span className="buyer-muted">Из кэша</span>}
              </div>
            </div>
            <div className="buyer-source-grid">
              {MARKETS.map((market) => {
                const source = job?.result?.sources?.[market.id];
                const failure = source?.error || job?.errors?.[market.id];
                const label = failure ? "Недоступен" : source ? "Получено " + source.count :
                  job?.status === "failed" ? "Недоступен" : active
                    ? (job?.status === "queued" || !job ? "В очереди" : "Сбор данных…")
                    : "Нет результата";
                return (
                  <div className="buyer-source" key={market.id}>
                    <span className={"buyer-market-icon " + market.id}>{market.letter}</span>
                    <div className="buyer-source-content">
                      <strong>{market.name}</strong>
                      <span className={failure || job?.status === "failed" ? "buyer-error-text" : "buyer-muted"}>{label}</span>
                      {failure && <small className="buyer-error-text">{failure}</small>}
                    </div>
                    {active && <span className="buyer-spinner" aria-hidden="true" />}
                  </div>
                );
              })}
            </div>
            {job?.errors?.job && <p className="buyer-error-text" role="alert">{job.errors.job}</p>}
          </section>
        )}

        {job?.result && (
          <>
            {paired.length > 0 && (
              <section className="buyer-panel buyer-results">
                <div className="buyer-section-heading">
                  <h2>Сравнение цен</h2><span className="buyer-count">{paired.length}</span>
                </div>
                <div className="buyer-table-wrap">
                  <table className="buyer-table">
                    <thead>
                      <tr><th>Товар и вариант</th><th>Ozon</th><th>Wildberries</th>
                          <th>Экономия</th><th>Выгоднее</th><th>{snapshot ? "Дата снимка" : "Проверено"}</th><th>История</th></tr>
                    </thead>
                    <tbody>
                      {paired.map((group) => {
                        const key = groupKey(group), winner = winningMarket(group), open = history?.key === key;
                        return (
                          <Fragment key={key}>
                            <tr className="buyer-result-row">
                              <td className="buyer-product-cell">
                                <strong>{group.title}</strong>
                                {variantName(group) && <span className="buyer-variant">{variantName(group)}</span>}
                                <span className="buyer-match">{group.match_method === "gtin" ? "Совпадение GTIN" : group.match_method === "title" ? group.reason : "Совпадение " + percent.format(group.score) + "%"}</span>
                              </td>
                              <td><span className="buyer-mobile-label">Ozon</span><OfferPrice offer={group.ozon} demo={demo} highlight={winner === "ozon"} />{saves(group,"ozon")}</td>
                              <td><span className="buyer-mobile-label">Wildberries</span><OfferPrice offer={group.wildberries} demo={demo} highlight={winner === "wildberries"} />{saves(group,"wildberries")}</td>
                              <td><span className="buyer-mobile-label">Экономия</span>
                                <strong className="buyer-saving">{formatPrice(group.difference_rub)}</strong>
                                <span className="buyer-variant">{group.savings_percent == null ? "—" : percent.format(Number(group.savings_percent)) + "%"}</span>
                              </td>
                              <td><span className="buyer-mobile-label">Выгоднее</span>
                                <span className={"buyer-winner " + (winner === "ozon" || winner === "wildberries" ? winner : "")}>
                                  {winner === "equal" ? "Равные цены" : winner ? marketplaceName(winner) : "—"}
                                </span>
                              </td>
                              <td className="buyer-date"><span className="buyer-mobile-label">{snapshot ? "Дата снимка" : "Проверено"}</span><CheckTime group={group} /></td>
                              <td className="buyer-history-cell">{historyButton(group)}</td>
                            </tr>
                            {open && history && <tr className="buyer-history-row"><td colSpan={7}><HistoryPanel view={history} /></td></tr>}
                          </Fragment>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </section>
            )}

            {!onlyBoth && remaining.length > 0 && (
              <section className="buyer-panel buyer-remaining">
                <div className="buyer-section-heading"><h2>Одиночные и спорные позиции</h2><span className="buyer-count">{remaining.length}</span></div>
                <div className="buyer-remaining-list">
                  {remaining.map((group) => (
                    <article key={groupKey(group)} className="buyer-single">
                      <div className="buyer-single-row">
                        <div className="buyer-product-cell">
                          <strong>{group.title}</strong>
                          {variantName(group) && <span className="buyer-variant">{variantName(group)}</span>}
                          <span className="buyer-muted">{group.status === "uncertain" ? "Спорное совпадение" : "Одна площадка"}</span>
                          <small>{group.reason}</small>
                        </div>
                        <div className="buyer-single-prices">
                          <div><span className="buyer-mobile-label buyer-always-label">Ozon</span><OfferPrice offer={group.ozon} demo={demo} />{saves(group,"ozon")}</div>
                          <div><span className="buyer-mobile-label buyer-always-label">Wildberries</span><OfferPrice offer={group.wildberries} demo={demo} />{saves(group,"wildberries")}</div>
                        </div>
                        <div className="buyer-single-meta"><CheckTime group={group} />{historyButton(group)}</div>
                      </div>
                      {history?.key === groupKey(group) && <HistoryPanel view={history} />}
                    </article>
                  ))}
                </div>
              </section>
            )}

            {paired.length === 0 && (onlyBoth || remaining.length === 0) && (
              <section className="buyer-panel buyer-empty">
                <h2>{onlyBoth ? "Нет товаров с двумя ценами" : "Совпадений не найдено"}</h2>
                <p>{onlyBoth ? "Отключите фильтр, чтобы увидеть одиночные позиции."
                  : job.result.message || "Попробуйте уточнить название или диапазон цен."}</p>
              </section>
            )}
            {excludedCount > 0 && <p className="buyer-excluded">Исключено по запросу и диапазону цен: {excludedCount}</p>}
          </>
        )}

        {!job && !busy && !error && (
          <section className="buyer-panel buyer-empty">
            <h2>Сравнение предложений</h2>
            <p>Результаты появятся после поиска.</p>
          </section>
        )}
        </>}
      </main>
    </div>
  );
}

function ProtectedRoute({ children }: { children: ReactNode }) {
  if (!getToken()) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="*" element={<ProtectedRoute><Dashboard /></ProtectedRoute>} />
      </Routes>
    </BrowserRouter>
  );
}
