
const API_BASE = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000/api/v1").replace(/\/$/, "");
const TOKEN_KEY = API_BASE === "http://127.0.0.1:8000/api/v1"
  ? "access_token" : "access_token:" + API_BASE;

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY);
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  binary = false
): Promise<T> {
  const token = getToken();

  const headers: Record<string, string> = {
    ...(options.body ? { "Content-Type": "application/json" } : {}),
    ...(options.headers as Record<string, string> | undefined),
  };

  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let detail = `Ошибка ${response.status}`;

    try {
      const data = await response.json();
      if (typeof data.detail === "string") {
        detail = data.detail;
      } else if (data.detail?.message) {
        detail = data.detail.message;
      }
    } catch {
      // Ответ сервера не содержит JSON.
    }

    if (response.status === 401 && token && getToken() === token && !path.startsWith("/auth/login")) {
      clearToken();
      window.dispatchEvent(new Event("pricematch:logout"));
    }
    throw new ApiError(detail, response.status);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (binary ? response.blob() : response.json()) as Promise<T>;
}

export interface User {
  created_at?: string | null;
  id: number;
  is_admin: boolean;
  username: string;
  email: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

export interface Product {
  id: string;
  name: string;
  brand: string | null;
  model: string | null;
  category: string | null;
}

export interface Offer {
  id: string;
  product_id: string;
  marketplace: string;
  external_id: string;
  price: number;
  currency: string;
  product_url: string;
  is_available: boolean;
}

export interface ProductComparison {
  product: Product;
  offers: Offer[];
  cheapest_offer: Offer | null;
  highest_price: number | null;
  price_difference: number | null;
  savings_percent: number | null;
}

export interface ProductMatch {
  product: Product;
  score: number;
}

export interface ProductMatchingResponse {
  matches: ProductMatch[];
  total: number;
}

export interface PriceHistory {
  id: string;
  offer_id: string;
  price: number | string;
  recorded_at: string;
}

export interface ProductCreate {
  name: string;
  brand?: string | null;
  model?: string | null;
  category?: string | null;
}

export async function getProducts(): Promise<Product[]> {
  return apiFetch<Product[]>("/products/");
}

export async function createProduct(
  data: ProductCreate
): Promise<Product> {
  return apiFetch<Product>("/products/", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export async function findSimilarProducts(
  data: {
    name: string;
    brand?: string;
    model?: string;
    category?: string;
    limit?: number;
  }
): Promise<ProductMatchingResponse> {
  return apiFetch<ProductMatchingResponse>("/products/matching", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export async function getProductComparison(
  productId: string
): Promise<ProductComparison> {
  return apiFetch<ProductComparison>(
    `/products/${productId}/comparison`
  );
}

export async function linkOfferToProduct(
  productId: string,
  offerId: string
): Promise<void> {
  await apiFetch(
    `/products/${productId}/offers/${offerId}/link`,
    { method: "POST" }
  );
}

export async function getPriceHistory(
  offerId: string,
  signal?: AbortSignal
): Promise<PriceHistory[]> {
  return apiFetch<PriceHistory[]>(`/offers/${offerId}/history`, { signal });
}

export interface PriceSnapshot {
  id: string;
  run_id: string;
  offer_id: string;
  price: string;
  currency: string;
  observed_at: string;
}

export function getPriceSnapshots(offerId: string, signal?: AbortSignal): Promise<PriceSnapshot[]> {
  return apiFetch<PriceSnapshot[]>(`/offers/${offerId}/snapshots`, { signal });
}

export type Marketplace = "ozon" | "wildberries";
export type SearchJobStatus = "queued" | "running" | "partial" | "done" | "failed";
export type MatchStatus = "exact" | "fuzzy" | "uncertain" | "unmatched";
export type DataMode = "live" | "demo" | "snapshot" | "browser";

export interface SearchRequest {
  browser_ready?: boolean;
  refresh?: boolean;
  text_or_url: string;
  min_price?: string;
  max_price?: string;
  limit?: number;
}

export interface SearchOffer {
  id: string;
  marketplace: Marketplace;
  external_id: string;
  title: string;
  brand?: string | null;
  model?: string | null;
  category?: string | null;
  attributes?: Record<string, unknown> | null;
  url: string;
  price: string;
  currency: string;
  observed_at: string;
  source: DataMode;
}

export interface SearchGroup {
  product_id: string;
  title: string;
  status: MatchStatus;
  match_method: "gtin" | "rapidfuzz" | "title" | "none";
  score: number;
  reason: string;
  offers: SearchOffer[];
  ozon: SearchOffer | null;
  wildberries: SearchOffer | null;
  difference_rub: string | null;
  savings_percent: string | null;
}

export interface SearchJob {
  job_id: string;
  status: SearchJobStatus;
  cached: boolean;
  request: SearchRequest & { mode: DataMode };
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  deadline_at: string;
  errors: Record<string, string | null>;
  result: {
    kind: "text" | "url";
    query: string;
    message: string | null;
    groups: SearchGroup[];
    excluded: SearchGroup[];
    sources: Record<Marketplace, { count: number; error: string | null }>;
  } | null;
}

export function startSearch(payload: SearchRequest, signal?: AbortSignal): Promise<SearchJob> {
  return apiFetch<SearchJob>("/search", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}

export function getSearchJob(jobId: string, signal?: AbortSignal): Promise<SearchJob> {
  return apiFetch<SearchJob>(`/search/${encodeURIComponent(jobId)}`, { signal });
}

interface BrowserPage {
  url: string;
  html?: string;
  error?: string;
  cards?: Array<{ url: string; html?: string; error?: string }>;
}

function captureBrowserPage(url: string, kind: "product" | "search", signal?: AbortSignal): Promise<BrowserPage> {
  if (document.documentElement.dataset.priceMatchScraper !== "ready") {
    return Promise.resolve({ url, error: "Установите расширение PriceMatch и обновите вкладку." });
  }
  return new Promise((resolve, reject) => {
    const id = crypto.randomUUID();
    function cleanup() {
      clearTimeout(timer);
      window.removeEventListener("pricematch:result", receive);
      signal?.removeEventListener("abort", cancel);
    }
    function cancel() {
      cleanup();
      window.dispatchEvent(new CustomEvent("pricematch:cancel", { detail: { id } }));
      reject(new DOMException("Поиск отменён", "AbortError"));
    }
    function receive(event: Event) {
      const result = (event as CustomEvent).detail;
      if (result?.id !== id) return;
      cleanup();
      resolve({ url: typeof result.url === "string" ? result.url : url, html: result.html, error: result.error, cards: result.cards });
    }
    const timer = window.setTimeout(() => {
      cleanup();
      window.dispatchEvent(new CustomEvent("pricematch:cancel", { detail: { id } }));
      resolve({ url, error: "Истекло время ожидания расширения PriceMatch." });
    }, kind === "search" ? 50000 : 25000);
    window.addEventListener("pricematch:result", receive);
    signal?.addEventListener("abort", cancel, { once: true });
    if (signal?.aborted) cancel();
    else window.dispatchEvent(new CustomEvent("pricematch:fetch", { detail: { id, url, kind } }));
  });
}

function searchPageUrl(market: Marketplace, query: string): string {
  return market === "ozon"
    ? "https://www.ozon.ru/search/?" + new URLSearchParams({ text: query })
    : "https://www.wildberries.ru/catalog/0/search.aspx?" + new URLSearchParams({ search: query });
}

export async function collectBrowserSearch(job: SearchJob, signal?: AbortSignal): Promise<SearchJob> {
  const path = `/search/${encodeURIComponent(job.job_id)}`;
  const input = job.request.text_or_url;
  const pages: { product?: BrowserPage; ozon?: BrowserPage; wildberries?: BrowserPage } = {};
  const market = detectMarketplace(input);
  if (market) {
    pages.product = await captureBrowserPage(input, "product", signal);
    if (!pages.product.error) {
      const preview = await apiFetch<{ query: string | null; error: string | null }>(`${path}/browser-preview`, {
        method: "POST", body: JSON.stringify(pages.product), signal,
      });
      if (preview.query) {
        const other = market === "ozon" ? "wildberries" : "ozon";
        pages[other] = await captureBrowserPage(searchPageUrl(other, preview.query), "search", signal);
      } else if (preview.error) {
        pages.product.error = preview.error;
      }
    }
  } else {
    [pages.ozon, pages.wildberries] = await Promise.all([
      captureBrowserPage(searchPageUrl("ozon", input), "search", signal),
      captureBrowserPage(searchPageUrl("wildberries", input), "search", signal),
    ]);
  }
  return apiFetch<SearchJob>(`${path}/browser`, { method: "POST", body: JSON.stringify(pages), signal });
}

export interface ScrapingResult {
  message: string;
  product: {
    id: string;
    name: string;
    brand: string | null;
    category: string | null;
  };
  offer: {
    id: string;
    marketplace: string;
    external_id: string;
    price: number;
    currency: string;
    product_url: string;
    is_available: boolean;
  };
}

export async function parseProductUrl(
  marketplace: "ozon" | "wildberries",
  url: string
): Promise<ScrapingResult> {
  if (document.documentElement.dataset.priceMatchScraper === "ready") {
    const html = await fetchBrowserCard(url);
    return importSnapshot(marketplace, url, html);
  }
  return apiFetch<ScrapingResult>("/scraping/parse", {
    method: "POST",
    body: JSON.stringify({ marketplace, url }),
  });
}

function fetchBrowserCard(url: string): Promise<string> {
  const id = crypto.randomUUID();
  return new Promise((resolve, reject) => {
    function receive(event: Event) {
      const result = (event as CustomEvent).detail;
      if (result?.id !== id) return;
      clearTimeout(timer);
      window.removeEventListener("pricematch:result", receive);
      if (result.html) resolve(result.html);
      else reject(new Error(result.error || "Не удалось получить карточку товара."));
    }
    const timer = window.setTimeout(() => {
      window.removeEventListener("pricematch:result", receive);
      reject(new Error("Истекло время ожидания ответа расширения PriceMatch."));
    }, 25000);
    window.addEventListener("pricematch:result", receive);
    window.dispatchEvent(new CustomEvent("pricematch:fetch", { detail: { id, url } }));
  });
}

export interface SnapshotPreview {
  name: string;
  marketplace: string;
  external_id: string;
  price: string;
  currency: string;
}

export function previewSnapshot(
  marketplace: "ozon" | "wildberries", url: string, html: string
): Promise<SnapshotPreview> {
  return apiFetch<SnapshotPreview>("/scraping/import", {
    method: "POST",
    body: JSON.stringify({ marketplace, url, html }),
  });
}

export function importSnapshot(
  marketplace: "ozon" | "wildberries", url: string, html: string
): Promise<ScrapingResult> {
  return apiFetch<ScrapingResult>("/scraping/import", {
    method: "POST",
    body: JSON.stringify({ marketplace, url, html, save: true }),
  });
}

export function detectMarketplace(
  url: string
): "ozon" | "wildberries" | null {
  try {
    const hostname = new URL(url).hostname.toLowerCase();

    if (hostname === "ozon.ru" || hostname.endsWith(".ozon.ru")) {
      return "ozon";
    }

    if (
      hostname === "wildberries.ru" ||
      hostname.endsWith(".wildberries.ru") ||
      hostname === "wb.ru" ||
      hostname.endsWith(".wb.ru")
    ) {
      return "wildberries";
    }

    return null;
  } catch {
    return null;
  }
}
