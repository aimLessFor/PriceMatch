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
    const offer = (item) => pick(item, ["price", "priceCurrency", "availability"]);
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
  const priced = (item) => Array.isArray(item.offers) ? item.offers.some((offer) => offer.price != null) : item.offers.price != null;
  const node = document.createElement("script");
  node.type = "application/ld+json";
  node.textContent = JSON.stringify(kind === "search" ? { "@type": "ItemList", itemListElement: lists.slice(0, 100) } : products).replace(/</g, "\\u003c");
  let html = node.outerHTML;
  let visibleCards = 0;
  if (kind === "search") {
    const market = location.hostname.replace(/^www\./, "");
    const ozon = market === "ozon.ru";
    const rootSelector = ozon ? ".tile-root" : '[class^="catalogCard--"], [class*=" catalogCard--"]';
    const linkSelector = ozon ? "a.tile-clickable-element[href]" : 'a[data-testid="product-card-link"][href]';
    const titleSelector = ozon ? ".tsBody500Medium" : '[data-testid="productName"]';
    const priceSelector = ozon ? ".tsHeadline500Medium" : 'ins[data-testid="product-card-current-price"]';
    const sampleDocument = document.implementation.createHTMLDocument("");
    const visible = (element) => element.getClientRects().length > 0 && getComputedStyle(element).visibility !== "hidden";
    function clean(element) {
      const copy = sampleDocument.createElement(element.tagName.toLowerCase());
      for (const attr of ["class", "data-testid"]) if (element.hasAttribute(attr)) copy.setAttribute(attr, element.getAttribute(attr));
      return copy;
    }
    for (const root of document.querySelectorAll(rootSelector)) {
      if (!visible(root)) continue;
      const fragment = clean(root);
      let titleCount = 0;
      for (const link of root.querySelectorAll(linkSelector)) {
        const url = productUrl(link.href);
        if (!url || new URL(url).hostname.replace(/^www\./, "") !== market) continue;
        const anchor = clean(link);
        anchor.setAttribute("href", url);
        if (ozon) for (const title of link.querySelectorAll(titleSelector)) {
          if (!visible(title) || !title.innerText.trim()) continue;
          const value = clean(title);
          value.textContent = title.innerText.trim();
          anchor.append(value);
          titleCount++;
        }
        fragment.append(anchor);
      }
      if (!ozon) for (const title of root.querySelectorAll(titleSelector + ',[data-testid="productBrand"]')) {
        if (!visible(title) || !title.innerText.trim()) continue;
        const value = clean(title);
        value.textContent = title.innerText.trim();
        fragment.append(value);
        if (title.matches(titleSelector)) titleCount++;
      }
      const prices = [...root.querySelectorAll(priceSelector)].filter(visible);
      for (const price of prices) {
        const value = clean(price);
        value.textContent = price.innerText.trim();
        fragment.append(value);
      }
      if (titleCount && prices.length && fragment.querySelector("a[href]")) {
        html += fragment.outerHTML;
        visibleCards++;
      }
      if (visibleCards >= 20) break;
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
