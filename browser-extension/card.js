function captureStructuredHtml(kind = "product") {
  const products = [];
  const lists = [];
  const scalar = (value) => typeof value === "string" || typeof value === "number";
  function pick(value, keys) {
    return Object.fromEntries(keys.filter((key) => scalar(value?.[key])).map((key) => [key, value[key]]));
  }
  function productUrl(value) {
    if (typeof value !== "string" || !value) return undefined;
    try {
      const url = new URL(value, location.href);
      if (url.protocol !== "https:" || url.username || url.password || url.port) return undefined;
      if (!["ozon.ru", "www.ozon.ru", "wildberries.ru", "www.wildberries.ru"].includes(url.hostname)) return undefined;
      return url.origin + url.pathname;
    } catch { return undefined; }
  }
  function isType(value, type) {
    return value?.["@type"] === type || Array.isArray(value?.["@type"]) && value["@type"].includes(type);
  }
  function product(value, fallbackUrl) {
    if (!isType(value, "Product")) return null;
    const result = { "@type": "Product", ...pick(value, ["name", "sku", "model", "category", "gtin", "gtin8", "gtin12", "gtin13", "gtin14", "color", "size", "material"]) };
    result.url = productUrl(value.url || fallbackUrl);
    if (typeof value.brand === "string") result.brand = value.brand;
    else if (typeof value.brand?.name === "string") result.brand = { name: value.brand.name };
    const offer = (item) => pick(item, ["price", "lowPrice", "highPrice", "priceCurrency", "availability"]);
    result.offers = Array.isArray(value.offers) ? value.offers.map(offer) : offer(value.offers);
    return result;
  }
  function walk(value) {
    if (!value || typeof value !== "object") return;
    if (kind === "product" && isType(value, "Product")) products.push(product(value));
    if (kind === "search" && isType(value, "ItemList") && Array.isArray(value.itemListElement)) {
      for (const entry of value.itemListElement) {
        const item = product(entry?.item || entry, entry?.url);
        if (item?.url) lists.push(item);
      }
    }
    for (const child of Object.values(value)) walk(child);
  }
  for (const script of document.querySelectorAll('script[type="application/ld+json"]')) {
    try { walk(JSON.parse(script.textContent)); } catch { /* Invalid structured data. */ }
  }
  const priced = (item) => {
    const offers = Array.isArray(item.offers) ? item.offers : [item.offers];
    if (!item.name || offers.length !== 1) return false;
    const offer = offers[0];
    const price = offer.price ?? (offer.lowPrice === offer.highPrice ? offer.lowPrice : null);
    return price != null && String(price).trim() !== "" && !/outofstock|soldout|discontinued/i.test(offer.availability || "");
  };
  const node = document.createElement("script");
  node.type = "application/ld+json";
  node.textContent = JSON.stringify(kind === "search" ? { "@type": "ItemList", itemListElement: lists.slice(0, 100) } : products).replace(/</g, "\\u003c");
  let html = node.outerHTML;
  let visibleCards = 0;
  if (kind === "search") {
    const market = location.hostname.replace(/^www\./, "");
    const ozon = market === "ozon.ru";
    const roots = ozon ? ".tile-root, [data-widget=searchResultsV2] [data-index]"
      : '[class*="catalogCard--"], .product-card, [data-nm-id]';
    const title = ozon ? ".tsBody500Medium, .tsBody400Medium, [data-testid=productName]"
      : '[data-testid="productName"], .product-card__name';
    const price = ozon ? ".tsHeadline500Medium, .tsHeadline600Large, [data-testid=price]"
      : 'ins[data-testid="product-card-current-price"], ins.price__lower-price, .product-card__price ins';
    const seen = new Set();
    function uniqueText(root, selector) {
      return [...new Set([...root.querySelectorAll(selector)]
        .filter(el => el.getClientRects().length && getComputedStyle(el).visibility !== "hidden" &&
          !el.closest('s,del,strike,[aria-hidden="true"]'))
        .map(el => el.innerText.trim()).filter(Boolean))];
    }
    for (const root of document.querySelectorAll(roots)) {
      if (!root.getClientRects().length) continue;
      const links = new Map();
      for (const anchor of root.querySelectorAll("a[href]")) {
        const link = productUrl(anchor.href);
        if (!link) continue;
        const url = new URL(link);
        if (url.hostname.replace(/^www\./, "") !== market) continue;
        const match = ozon ? url.pathname.match(/^\/product\/(?:[^/]+-)?(\d+)\/?$/i)
          : url.pathname.match(/^\/catalog\/(\d+)\/detail\.aspx\/?$/i);
        if (match) links.set(match[1], link);
      }
      if (links.size !== 1) continue;
      const [[id, url]] = links;
      if (seen.has(id)) continue;
      const titles = uniqueText(root, title);
      const prices = uniqueText(root, price).filter(t => /^(?:\d{1,10}|\d{1,3}(?:[ \u00a0\u2009\u202f]\d{3}){1,3})(?:[.,]\d{1,2})?\s*(?:₽|руб\.?|RUB)$/iu.test(t));
      if (titles.length !== 1 || prices.length !== 1) continue;
      const brands = uniqueText(root, '[data-testid="productBrand"], .product-card__brand');
      const existing = lists.find(entry => entry.url === url);
      if (existing && JSON.stringify(existing.offers).match(/outofstock|soldout|discontinued/i)) continue;
      lists.unshift({ ...existing, "@type": "Product", url, name: titles[0],
        brand: brands.length === 1 ? brands[0] : existing?.brand,
        offers: { price: prices[0], priceCurrency: "RUB" } });
      seen.add(id);
      visibleCards++;
      if (visibleCards >= 20) break;
    }
    node.textContent = JSON.stringify({ "@type": "ItemList", itemListElement: lists.slice(0, 100) }).replace(/</g, "\\u003c");
    html = node.outerHTML;
  }
  // Только основной блок цены. Две разные цены (например, с картой и без)
  // нельзя выбирать по умолчанию. Не переносим в приложение весь HTML страницы.
  let visibleProduct = false;
  const priceMeta = 'meta[property="product:price:amount"], meta[itemprop="price"]';
  if (kind === "product" && !products.some(priced) && !document.querySelector(priceMeta)) {
    const visible = el => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden" &&
      !el.closest('s,del,strike,[aria-hidden="true"],[class*="old-price"],[class*="installment"],[data-widget*="Installment"]');
    const names = [...new Set([...document.querySelectorAll("h1")].filter(visible)
      .map(el => el.innerText.trim()).filter(Boolean))];
    const selector = location.hostname.endsWith("ozon.ru") ?
      '[data-widget="webPrice"] span, [data-widget="webPrice"] [itemprop="price"], [data-widget="webPrice"] ins' :
      '.price-block__final-price, .price-block__wallet-price, [data-testid="product-price"], [data-testid="price-block-price"], [data-testid="price-block-wallet-price"]';
    const prices = new Set([...document.querySelectorAll(selector)].filter(visible)
      .map(el => el.innerText.trim().replace(/\s+/gu, " "))
      .filter(t => /^(?:\d{1,10}|\d{1,3}(?: \d{3}){1,3})(?:[.,]\d{1,2})? ?(?:₽|руб\.?|RUB)$/iu.test(t)));
    if (names.length === 1 && prices.size === 1) {
      const offer = {price: [...prices][0], priceCurrency: "RUB"};
      const name = names[0];
      if (!products.length) {
        products.push({"@type":"Product", name, url:productUrl(location.href), offers:offer});
        visibleProduct = true;
      } else if (products.length === 1 && products[0].name === name &&
                 !Array.isArray(products[0].offers) && Object.keys(products[0].offers).length === 0) {
        products[0].offers = offer;
        visibleProduct = true;
      }
      if (visibleProduct) {
        node.textContent = JSON.stringify(products).replace(/</g, "\\u003c");
        html = node.outerHTML;
      }
    }
  }
  const selectors = ['meta[property="og:title"]', 'meta[name="title"]', 'meta[property="product:price:amount"]', 'meta[property="product:price:currency"]', 'meta[itemprop="price"]', 'meta[itemprop="priceCurrency"]', 'title'];
  if (kind === "product") {
    html += Array.from(document.querySelectorAll(selectors.join(","))).map((element) => {
      const clean = document.createElement(element.tagName);
      if (element.tagName === "TITLE") clean.textContent = element.textContent;
      else for (const key of ["property", "name", "itemprop", "content"]) if (element.hasAttribute(key)) clean.setAttribute(key, element.getAttribute(key));
      return clean.outerHTML;
    }).join("\n");
  }
  const hasPrice = kind === "search" ? visibleCards > 0 || lists.some(priced) : products.some(priced) || Boolean(document.querySelector('meta[property="product:price:amount"], meta[itemprop="price"]'));
  const cardLinks = new Map();
  if (kind === "search") {
    const market = location.hostname.replace(/^www\./, "");
    for (const anchor of document.querySelectorAll("a[href]")) {
      const link = productUrl(anchor.href);
      if (!link || !anchor.getClientRects().length) continue;
      const url = new URL(link);
      if (url.hostname.replace(/^www\./, "") !== market) continue;
      const match = market === "ozon.ru" ? url.pathname.match(/^\/product\/(?:[^/]+-)?([0-9]+)\/?$/i) :
        url.pathname.match(/^\/catalog\/([0-9]+)\/detail\.aspx\/?$/i);
      if (match && !cardLinks.has(match[1])) cardLinks.set(match[1], link);
      if (cardLinks.size >= 3) break;
    }
  }
  return {
    url: location.href, html, hasPrice,
    structuredBlocks: document.querySelectorAll('script[type="application/ld+json"]').length,
    listedProducts: lists.length,
    visibleCards,
    cardLinks: [...cardLinks.values()],
  };
}

// Diagnostic sample: only elements near product URLs, or explicit product headings and ruble prices.
function captureLayoutSample() {
  const market = location.hostname.replace(/^www\./, "");
  if (location.protocol !== "https:" || !["ozon.ru", "wildberries.ru"].includes(market)) {
    throw new Error("Откройте страницу Ozon или Wildberries.");
  }
  function card(value) {
    try {
      const url = new URL(value, location.href);
      if (url.protocol !== "https:" || url.port || url.username || url.password || url.hostname.replace(/^www\./, "") !== market) return null;
      const match = market === "ozon.ru" ? url.pathname.match(/^\/product\/(?:[^/]+-)?([0-9]+)\/?$/i) :
        url.pathname.match(/^\/catalog\/([0-9]+)\/detail\.aspx\/?$/i);
      return match ? { id: match[1], url: url.origin + url.pathname } : null;
    } catch { return null; }
  }
  const pricePattern = /\d[\d\s\u00a0\u202f,.]*\s*(?:₽|руб\.?|RUB)(?![\p{L}])/iu;
  const sampleDocument = document.implementation.createHTMLDocument("");
  function visible(element) {
    return element.getClientRects().length > 0 && getComputedStyle(element).visibility !== "hidden";
  }
  function describe(element) {
    const node = sampleDocument.createElement(element.tagName.toLowerCase());
    for (const name of ["class", "itemprop", "itemscope", "itemtype", "role", "data-testid", "data-widget"]) {
      if (element.hasAttribute(name)) node.setAttribute(name, element.getAttribute(name).slice(0, 250));
    }
    if (element.tagName === "A") {
      const link = card(element.href);
      if (link) node.setAttribute("href", link.url);
    }
    return node;
  }
  let remaining = 120;
  function copy(element) {
    if (remaining <= 0 || !visible(element) || /^(SCRIPT|STYLE|SVG|IMG|INPUT|SELECT|TEXTAREA|FORM|IFRAME|VIDEO|NOSCRIPT)$/.test(element.tagName)) return null;
    remaining--;
    const node = describe(element);
    for (const child of element.childNodes) {
      if (child.nodeType === Node.TEXT_NODE) {
        const value = child.textContent.trim();
        if (value) node.append(sampleDocument.createTextNode(value.slice(0, 180)));
      } else if (child.nodeType === Node.ELEMENT_NODE) {
        const nested = copy(child);
        if (nested) node.append(nested);
      }
    }
    return node;
  }
  const fragments = [];
  if (card(location.href)) {
    const heading = document.querySelector("h1");
    if (heading && visible(heading)) fragments.push(copy(heading)?.outerHTML);
    const seen = new Set();
    const main = heading?.closest("main,[role=main]") || heading?.parentElement?.parentElement;
    for (const node of main?.querySelectorAll("*") || []) {
      if (!visible(node) || node.children.length || !pricePattern.test(node.textContent) || node.textContent.length > 100) continue;
      const parent = node.parentElement;
      if (!parent || seen.has(parent) || parent.innerText.length > 400) continue;
      seen.add(parent);
      fragments.push(copy(parent)?.outerHTML);
      if (seen.size >= 5 || remaining <= 0) break;
    }
  } else {
    const seen = new Set();
    for (const anchor of document.querySelectorAll("a[href]")) {
      const item = card(anchor.href);
      if (!item || seen.has(item.id) || !visible(anchor)) continue;
      let candidate = anchor;
      for (let depth = 0, parent = anchor.parentElement; parent && depth < 6; depth++, parent = parent.parentElement) {
        if (parent.tagName === "BODY" || parent.innerText.length > 600) break;
        const ids = new Set(Array.from(parent.querySelectorAll("a[href]"), (link) => card(link.href)?.id).filter(Boolean));
        if (ids.size !== 1 || !ids.has(item.id)) break;
        candidate = parent;
        if (pricePattern.test(parent.innerText)) break;
      }
      fragments.push(copy(candidate)?.outerHTML);
      seen.add(item.id);
      if (seen.size >= 2 || remaining <= 0) break;
    }
  }
  const query = new URLSearchParams(location.search);
  const safeQuery = new URLSearchParams();
  for (const key of ["text", "search"]) if (query.has(key)) safeQuery.set(key, query.get(key));
  const page = location.origin + location.pathname + (safeQuery.size ? "?" + safeQuery : "");
  return `URL: ${page}\nJSON-LD: ${document.querySelectorAll('script[type="application/ld+json"]').length}\n${fragments.filter(Boolean).join("\n") || "Видимые товарные элементы не найдены"}`;
}
