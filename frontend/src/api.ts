
const API_BASE = "http://127.0.0.1:8000/api/v1";

export function getToken(): string | null {
  return localStorage.getItem("access_token");
}

export function setToken(token: string): void {
  localStorage.setItem("access_token", token);
}

export function clearToken(): void {
  localStorage.removeItem("access_token");
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {}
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

    throw new Error(detail);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}

export interface User {
  id: number;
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
  price: number;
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
  offerId: string
): Promise<PriceHistory[]> {
  return apiFetch<PriceHistory[]>(`/offers/${offerId}/history`);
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
  return apiFetch<ScrapingResult>("/scraping/parse", {
    method: "POST",
    body: JSON.stringify({ marketplace, url }),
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