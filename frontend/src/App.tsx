
import { useCallback, useEffect, useState } from "react";
import type { FormEvent, ReactNode } from "react";

import {
  BrowserRouter,
  Navigate,
  Route,
  Routes,
  useNavigate,
} from "react-router-dom";

import Login from "./pages/Login";
import Register from "./pages/Register";

import {
  clearToken,
  getToken,
  createProduct,
  findSimilarProducts,
  getPriceHistory,
  getProductComparison,
  getProducts,
  linkOfferToProduct,
  parseProductUrl,
  detectMarketplace,
  type PriceHistory,
  type Product,
  type ProductComparison,
  type ProductMatch,
} from "./api";

import "./App.css";

// --------------------------------------------------
// Вспомогательные функции
// --------------------------------------------------

function formatPrice(value: number | null | undefined): string {
  if (value == null) return "—";

  return new Intl.NumberFormat("ru-RU", {
    style: "currency",
    currency: "RUB",
    maximumFractionDigits: 2,
  }).format(value);
}

function marketplaceName(value: string): string {
  const normalized = value.toLowerCase();

  if (normalized === "ozon") return "Ozon";
  if (normalized === "wildberries" || normalized === "wb") {
    return "Wildberries";
  }

  return value;
}

function formatDate(value: string): string {
  return new Date(value).toLocaleString("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function getSavingsPercent(
  comparison: ProductComparison | null
): number | null {
  if (!comparison) return null;

  if (comparison.savings_percent != null) {
    return Number(comparison.savings_percent);
  }

  if (
    comparison.highest_price == null ||
    comparison.highest_price <= 0 ||
    comparison.price_difference == null
  ) {
    return null;
  }

  return (
    (comparison.price_difference / comparison.highest_price) * 100
  );
}

// --------------------------------------------------
// Главная страница
// --------------------------------------------------

function Dashboard() {
  const navigate = useNavigate();

  // Каталог
  const [products, setProducts] = useState<Product[]>([]);
  const [selectedProduct, setSelectedProduct] = useState<Product | null>(
    null
  );

  // Сравнение
  const [comparison, setComparison] =
    useState<ProductComparison | null>(null);

  // Поиск по названию
  const [search, setSearch] = useState("");
  const [matches, setMatches] = useState<ProductMatch[]>([]);

  // Поиск по ссылке
  const [productUrl, setProductUrl] = useState("");

  // Создание товара
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newName, setNewName] = useState("");
  const [newBrand, setNewBrand] = useState("");
  const [newModel, setNewModel] = useState("");
  const [newCategory, setNewCategory] = useState("");

  // История цен
  const [history, setHistory] = useState<
    Record<string, PriceHistory[]>
  >({});
  const [historyLoading, setHistoryLoading] = useState<string | null>(
    null
  );

  // Состояния интерфейса
  const [loading, setLoading] = useState(false);
  const [urlLoading, setUrlLoading] = useState(false);
  const [error, setError] = useState("");
  const [urlError, setUrlError] = useState("");
  const [notice, setNotice] = useState("");

  // --------------------------------------------------
  // Загрузка каталога
  // --------------------------------------------------

  const refreshProducts = useCallback(async () => {
    const data = await getProducts();

    setProducts(
      [...data].sort((a, b) =>
        a.name.localeCompare(b.name, "ru")
      )
    );

    return data;
  }, []);

  useEffect(() => {
    async function initialize() {
      setLoading(true);
      setError("");

      try {
        const data = await refreshProducts();

        if (data.length > 0) {
          await selectProduct(data[0]);
        }
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : "Не удалось загрузить каталог"
        );
      } finally {
        setLoading(false);
      }
    }

    void initialize();
  }, [refreshProducts]);

  // --------------------------------------------------
  // Выбор товара
  // --------------------------------------------------

  async function selectProduct(product: Product) {
    setSelectedProduct(product);
    setComparison(null);
    setError("");
    setUrlError("");
    setNotice("");

    try {
      const data = await getProductComparison(product.id);
      setComparison(data);
    } catch (err) {
      setComparison(null);

      setError(
        err instanceof Error
          ? err.message
          : "Не удалось загрузить сравнение"
      );
    }
  }

  // --------------------------------------------------
  // Поиск товара по названию
  // --------------------------------------------------

  async function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const query = search.trim();

    if (!query) return;

    setLoading(true);
    setError("");
    setNotice("");
    setMatches([]);

    try {
      const result = await findSimilarProducts({
        name: query,
        limit: 10,
      });

      setMatches(result.matches);

      if (result.matches.length === 0) {
        setNotice(
          "В сохранённом каталоге похожих товаров не найдено. Можно создать новую карточку товара."
        );
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Не удалось выполнить поиск"
      );
    } finally {
      setLoading(false);
    }
  }

  // --------------------------------------------------
  // Поиск товара по ссылке
  // --------------------------------------------------

  async function handleUrlSearch(
    event: FormEvent<HTMLFormElement>
  ) {
    event.preventDefault();

    const url = productUrl.trim();

    setUrlError("");
    setError("");
    setNotice("");

    const marketplace = detectMarketplace(url);

    if (!marketplace) {
      setUrlError(
        "Вставь корректную ссылку на товар с Ozon или Wildberries."
      );
      return;
    }

    setUrlLoading(true);

    try {
      const result = await parseProductUrl(marketplace, url);

      const updatedProducts = await refreshProducts();

      const savedProduct = updatedProducts.find(
        (product) => product.id === result.product.id
      );

      if (!savedProduct) {
        throw new Error(
          "Предложение обработано, но товар не найден в каталоге."
        );
      }

      setProductUrl("");
      setMatches([]);

      await selectProduct(savedProduct);

      setNotice(
        `Товар «${savedProduct.name}» добавлен. Площадка: ${marketplaceName(
          result.offer.marketplace
        )}. Цена: ${formatPrice(result.offer.price)}.`
      );
    } catch (err) {
      setUrlError(
        err instanceof Error
          ? err.message
          : "Не удалось обработать ссылку"
      );
    } finally {
      setUrlLoading(false);
    }
  }

  // --------------------------------------------------
  // Создание нового товара
  // --------------------------------------------------

  async function handleCreateProduct(
    event: FormEvent<HTMLFormElement>
  ) {
    event.preventDefault();

    if (!newName.trim()) return;

    setLoading(true);
    setError("");
    setNotice("");

    try {
      const product = await createProduct({
        name: newName.trim(),
        brand: newBrand.trim() || null,
        model: newModel.trim() || null,
        category: newCategory.trim() || null,
      });

      await refreshProducts();

      setNewName("");
      setNewBrand("");
      setNewModel("");
      setNewCategory("");

      setShowCreateForm(false);
      setMatches([]);

      await selectProduct(product);

      setNotice("Новая карточка товара успешно создана.");
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Не удалось создать товар"
      );
    } finally {
      setLoading(false);
    }
  }

  // --------------------------------------------------
  // Привязка предложения к другой карточке
  // --------------------------------------------------

  async function handleLinkOffer(
    offerId: string,
    target: Product
  ) {
    if (!selectedProduct) return;

    const confirmed = window.confirm(
      `Перенести предложение в карточку «${target.name}»?\n\n` +
        "Предложение перестанет отображаться в текущей карточке."
    );

    if (!confirmed) return;

    setLoading(true);
    setError("");
    setNotice("");

    try {
      await linkOfferToProduct(target.id, offerId);

      await refreshProducts();

      // Обновляем сравнение текущего товара.
      await selectProduct(selectedProduct);

      setNotice(
        `Предложение успешно перенесено в карточку «${target.name}».`
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Не удалось перенести предложение"
      );
    } finally {
      setLoading(false);
    }
  }

  // --------------------------------------------------
  // История цен
  // --------------------------------------------------

  async function toggleHistory(offerId: string) {
    if (history[offerId]) {
      setHistory((current) => {
        const updated = { ...current };
        delete updated[offerId];
        return updated;
      });

      return;
    }

    setHistoryLoading(offerId);
    setError("");

    try {
      const data = await getPriceHistory(offerId);

      setHistory((current) => ({
        ...current,
        [offerId]: data,
      }));
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Не удалось загрузить историю цен"
      );
    } finally {
      setHistoryLoading(null);
    }
  }

  // --------------------------------------------------
  // Выход из аккаунта
  // --------------------------------------------------

  function handleLogout() {
    clearToken();
    navigate("/login");
  }

  // --------------------------------------------------
  // Вычисляемые значения
  // --------------------------------------------------

  const cheapestId = comparison?.cheapest_offer?.id;
  const savingsPercent = getSavingsPercent(comparison);

  const availableOffers =
    comparison?.offers.filter((offer) => offer.is_available) ?? [];

  // --------------------------------------------------
  // Интерфейс
  // --------------------------------------------------

  return (
    <div className="app-shell">
      {/* Верхняя панель */}

      <header className="topbar">
        <a className="brand" href="/">
          <span className="brand-mark">P</span>
          <span>PriceMatch</span>
        </a>

        <div className="topbar-right">
          <span className="topbar-caption">
            Сравнение цен Ozon и Wildberries
          </span>

          <button
            className="logout-button"
            onClick={handleLogout}
          >
            Выйти
          </button>
        </div>
      </header>

      <main className="dashboard">
        {/* Приветственный блок */}

        <section className="welcome-section">
          <div>
            <div className="eyebrow">
              УМНОЕ СРАВНЕНИЕ ПОКУПОК
            </div>

            <h1>Найдите лучшую цену</h1>

            <p>
              Сравнивайте одинаковые товары на маркетплейсах,
              находите выгодные предложения и следите за изменением цен.
            </p>
          </div>

          <div className="marketplace-pills">
            <span className="marketplace-pill ozon-pill">
              Ozon
            </span>

            <span className="marketplace-pill wb-pill">
              Wildberries
            </span>
          </div>
        </section>

        {/* Уведомления */}

        {error && (
          <div className="alert alert-error">
            {error}
          </div>
        )}

        {notice && (
          <div className="alert alert-success">
            {notice}
          </div>
        )}

        {/* Главный поиск */}

        <section className="search-panel">
          <div className="section-heading">
            <div>
              <h2>Поиск товаров</h2>
              <p>
                Найдите товар по названию или добавьте ссылку на него.
              </p>
            </div>
          </div>

          {/* Поиск по названию */}

          <form
            className="search-form"
            onSubmit={handleSearch}
          >
            <div className="search-input-wrap">
              <span className="search-icon">⌕</span>

              <input
                value={search}
                onChange={(event) =>
                  setSearch(event.target.value)
                }
                placeholder="Например, Apple AirPods Pro 2"
              />
            </div>

            <button
              className="primary-button"
              type="submit"
              disabled={loading || !search.trim()}
            >
              {loading ? "Поиск..." : "Найти товар"}
            </button>
          </form>

          <div className="search-hint">
            Поиск по названию выполняется среди товаров,
            сохранённых в базе PriceMatch.
          </div>

          {/* Поиск по ссылке */}

          <div className="url-search-block">
            <div className="url-search-title">
              <strong>Или добавьте товар по ссылке</strong>

              <span>
                Поддерживаются Ozon и Wildberries
              </span>
            </div>

            <form
              className="search-form"
              onSubmit={handleUrlSearch}
            >
              <div className="search-input-wrap">
                <span className="search-icon">↗</span>

                <input
                  type="url"
                  value={productUrl}
                  onChange={(event) =>
                    setProductUrl(event.target.value)
                  }
                  placeholder="https://www.ozon.ru/product/... "
                  required
                />
              </div>

              <button
                className="primary-button"
                type="submit"
                disabled={urlLoading || !productUrl.trim()}
              >
                {urlLoading
                  ? "Обработка..."
                  : "Добавить по ссылке"}
              </button>
            </form>

            {urlError && (
              <div className="alert alert-error">
                {urlError}
              </div>
            )}
          </div>

          {/* Результаты поиска */}

          {matches.length > 0 && (
            <div className="matches-panel">
              <div className="section-heading">
                <div>
                  <h3>Похожие товары</h3>

                  <p>
                    Результаты алгоритма сопоставления RapidFuzz
                  </p>
                </div>

                <span className="count-badge">
                  {matches.length}
                </span>
              </div>

              {matches.map((match) => (
                <div
                  className="match-row"
                  key={match.product.id}
                >
                  <div className="match-info">
                    <strong>{match.product.name}</strong>

                    <span>
                      {[
                        match.product.brand,
                        match.product.model,
                        match.product.category,
                      ]
                        .filter(Boolean)
                        .join(" · ") ||
                        "Дополнительные данные не указаны"}
                    </span>
                  </div>

                  <div className="match-score">
                    <strong>
                      {match.score.toFixed(1)}%
                    </strong>

                    <span>совпадение</span>
                  </div>

                  <button
                    className="secondary-button"
                    onClick={() =>
                      selectProduct(match.product)
                    }
                  >
                    Открыть
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Основная область */}

        <div className="content-grid">
          {/* Каталог */}

          <aside className="catalog-panel">
            <div className="section-heading">
              <div>
                <h2>Каталог товаров</h2>
                <p>Сохранённые товары</p>
              </div>

              <span className="count-badge">
                {products.length}
              </span>
            </div>

            <button
              className="add-product-button"
              onClick={() =>
                setShowCreateForm((value) => !value)
              }
            >
              <span>＋</span>
              Добавить товар
            </button>

            {/* Форма создания товара */}

            {showCreateForm && (
              <form
                className="create-form"
                onSubmit={handleCreateProduct}
              >
                <label>
                  Название *

                  <input
                    value={newName}
                    onChange={(event) =>
                      setNewName(event.target.value)
                    }
                    required
                    maxLength={500}
                    placeholder="Название товара"
                  />
                </label>

                <label>
                  Бренд

                  <input
                    value={newBrand}
                    onChange={(event) =>
                      setNewBrand(event.target.value)
                    }
                    placeholder="Например, Apple"
                  />
                </label>

                <label>
                  Модель

                  <input
                    value={newModel}
                    onChange={(event) =>
                      setNewModel(event.target.value)
                    }
                    placeholder="Например, AirPods Pro 2"
                  />
                </label>

                <label>
                  Категория

                  <input
                    value={newCategory}
                    onChange={(event) =>
                      setNewCategory(event.target.value)
                    }
                    placeholder="Наушники"
                  />
                </label>

                <button
                  className="primary-button"
                  type="submit"
                  disabled={loading}
                >
                  Сохранить товар
                </button>
              </form>
            )}

            {/* Список товаров */}

            <div className="catalog-list">
              {products.map((product) => (
                <button
                  key={product.id}
                  className={`catalog-item ${
                    selectedProduct?.id === product.id
                      ? "active"
                      : ""
                  }`}
                  onClick={() => selectProduct(product)}
                >
                  <span className="catalog-product-icon">
                    ▦
                  </span>

                  <span className="catalog-product-text">
                    <strong>{product.name}</strong>

                    <small>
                      {product.brand ||
                        product.category ||
                        "Товар"}
                    </small>
                  </span>

                  <span className="catalog-chevron">
                    ›
                  </span>
                </button>
              ))}

              {products.length === 0 && !loading && (
                <div className="empty-state">
                  Пока нет товаров.
                  Добавьте первый товар в каталог.
                </div>
              )}
            </div>
          </aside>

          {/* Сравнение */}

          <section className="comparison-panel">
            {selectedProduct && comparison ? (
              <>
                {/* Заголовок товара */}

                <div className="comparison-header">
                  <div>
                    <div className="eyebrow">
                      СРАВНЕНИЕ ТОВАРА
                    </div>

                    <h2>{comparison.product.name}</h2>

                    <p>
                      {[
                        comparison.product.brand,
                        comparison.product.model,
                        comparison.product.category,
                      ]
                        .filter(Boolean)
                        .join(" · ") ||
                        "Характеристики не указаны"}
                    </p>
                  </div>

                  <span className="offers-count">
                    {comparison.offers.length}{" "}
                    {comparison.offers.length === 1
                      ? "предложение"
                      : "предложений"}
                  </span>
                </div>

                {/* Сводка цен */}

                <div className="stats-grid">
                  <div className="stat-card best-stat">
                    <span>Лучшая цена</span>

                    <strong>
                      {formatPrice(
                        comparison.cheapest_offer?.price
                      )}
                    </strong>

                    <small>
                      {comparison.cheapest_offer
                        ? marketplaceName(
                            comparison.cheapest_offer.marketplace
                          )
                        : "Нет предложений"}
                    </small>
                  </div>

                  <div className="stat-card">
                    <span>Максимальная цена</span>

                    <strong>
                      {formatPrice(comparison.highest_price)}
                    </strong>

                    <small>
                      Среди сохранённых предложений
                    </small>
                  </div>

                  <div className="stat-card">
                    <span>Разница в цене</span>

                    <strong>
                      {formatPrice(
                        comparison.price_difference
                      )}
                    </strong>

                    <small>
                      {savingsPercent != null
                        ? `Экономия ${savingsPercent.toFixed(1)}%`
                        : "Нет данных для сравнения"}
                    </small>
                  </div>
                </div>

                {/* Предложения */}

                <div className="offers-section">
                  <div className="section-heading">
                    <div>
                      <h3>Предложения маркетплейсов</h3>

                      <p>
                        Сохранённые в базе предложения
                      </p>
                    </div>
                  </div>

                  {comparison.offers.length > 0 ? (
                    <div className="offers-table-wrap">
                      <table className="offers-table">
                        <thead>
                          <tr>
                            <th>Маркетплейс</th>
                            <th>Цена</th>
                            <th>Наличие</th>
                            <th>Действия</th>
                          </tr>
                        </thead>

                        <tbody>
                          {comparison.offers.map((offer) => (
                            <tr key={offer.id}>
                              <td>
                                <span
                                  className={`marketplace-name ${
                                    offer.marketplace.toLowerCase() ===
                                    "ozon"
                                      ? "text-ozon"
                                      : "text-wb"
                                  }`}
                                >
                                  {marketplaceName(
                                    offer.marketplace
                                  )}
                                </span>
                              </td>

                              <td>
                                <strong
                                  className={
                                    offer.id === cheapestId
                                      ? "best-price"
                                      : ""
                                  }
                                >
                                  {formatPrice(offer.price)}
                                </strong>

                                {offer.id === cheapestId && (
                                  <span className="best-label">
                                    Лучшая цена
                                  </span>
                                )}
                              </td>

                              <td>
                                <span
                                  className={`availability ${
                                    offer.is_available
                                      ? "available"
                                      : "unavailable"
                                  }`}
                                >
                                  {offer.is_available
                                    ? "В наличии"
                                    : "Нет в наличии"}
                                </span>
                              </td>

                              <td>
                                <div className="table-actions">
                                  <a
                                    href={offer.product_url}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="text-link"
                                  >
                                    Открыть
                                  </a>

                                  <button
                                    className="history-button"
                                    onClick={() =>
                                      toggleHistory(offer.id)
                                    }
                                    disabled={
                                      historyLoading === offer.id
                                    }
                                  >
                                    {historyLoading === offer.id
                                      ? "Загрузка..."
                                      : history[offer.id]
                                        ? "Скрыть историю"
                                        : "История"}
                                  </button>
                                </div>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>

                      {/* История цен */}

                      {comparison.offers.map((offer) =>
                        history[offer.id] ? (
                          <div
                            className="history-panel"
                            key={offer.id}
                          >
                            <strong>
                              История цен —{" "}
                              {marketplaceName(offer.marketplace)}
                            </strong>

                            {history[offer.id].length > 0 ? (
                              <div className="history-list">
                                {history[offer.id].map((item) => (
                                  <div
                                    className="history-row"
                                    key={item.id}
                                  >
                                    <span>
                                      {formatDate(
                                        item.recorded_at
                                      )}
                                    </span>

                                    <strong>
                                      {formatPrice(item.price)}
                                    </strong>
                                  </div>
                                ))}
                              </div>
                            ) : (
                              <p>
                                История цен пока пуста.
                              </p>
                            )}
                          </div>
                        ) : null
                      )}
                    </div>
                  ) : (
                    <div className="empty-state large-empty">
                      <div className="empty-icon">◈</div>

                      <strong>
                        Предложений пока нет
                      </strong>

                      <p>
                        Добавьте ссылку на товар с Ozon
                        или Wildberries, чтобы сохранить
                        первое предложение.
                      </p>
                    </div>
                  )}
                </div>

                {/* Сопоставление товаров */}

                {matches.some(
                  (match) =>
                    match.product.id !== selectedProduct.id
                ) &&
                  comparison.offers.length > 0 && (
                    <div className="linking-section">
                      <h3>Сопоставление карточек</h3>

                      <p>
                        Если предложение относится к другой
                        карточке, его можно перенести.
                        Перед переносом проверьте, что это
                        действительно один и тот же товар.
                      </p>

                      {matches
                        .filter(
                          (match) =>
                            match.product.id !== selectedProduct.id
                        )
                        .map((match) => (
                          <div
                            className="match-row"
                            key={match.product.id}
                          >
                            <div className="match-info">
                              <strong>
                                {match.product.name}
                              </strong>

                              <span>
                                {match.score.toFixed(1)}%
                                совпадения
                              </span>
                            </div>

                            <div className="link-offer-actions">
                              {comparison.offers.map((offer) => (
                                <button
                                  key={offer.id}
                                  className="secondary-button"
                                  disabled={loading}
                                  onClick={() =>
                                    handleLinkOffer(
                                      offer.id,
                                      match.product
                                    )
                                  }
                                >
                                  Перенести{" "}
                                  {marketplaceName(
                                    offer.marketplace
                                  )}
                                </button>
                              ))}
                            </div>
                          </div>
                        ))}
                    </div>
                  )}

                {/* Информация о предложениях */}

                {comparison.offers.length > 0 && (
                  <div className="comparison-footnote">
                    <span>
                      Доступных предложений:{" "}
                      {availableOffers.length}
                    </span>

                    <span>
                      Всего сохранено:{" "}
                      {comparison.offers.length}
                    </span>
                  </div>
                )}
              </>
            ) : (
              <div className="empty-state large-empty">
                <div className="empty-icon">⌕</div>

                <strong>
                  {products.length
                    ? "Выберите товар для сравнения"
                    : "Ваш каталог пока пуст"}
                </strong>

                <p>
                  Выберите товар в каталоге или добавьте
                  новый по ссылке с маркетплейса.
                </p>
              </div>
            )}
          </section>
        </div>

        {/* Подвал */}

        <footer className="footer">
          <span>PriceMatch</span>

          <span>
            Сравнивайте разумно. Покупайте выгодно.
          </span>
        </footer>
      </main>
    </div>
  );
}

// --------------------------------------------------
// Защищённый маршрут
// --------------------------------------------------

function ProtectedRoute({
  children,
}: {
  children: ReactNode;
}) {
  if (!getToken()) {
    return <Navigate to="/login" replace />;
  }

  return <>{children}</>;
}

// --------------------------------------------------
// Приложение
// --------------------------------------------------

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route
          path="/login"
          element={<Login />}
        />

        <Route
          path="/register"
          element={<Register />}
        />

        <Route
          path="/"
          element={
            <ProtectedRoute>
              <Dashboard />
            </ProtectedRoute>
          }
        />

        <Route
          path="*"
          element={<Navigate to="/" replace />}
        />
      </Routes>
    </BrowserRouter>
  );
}
