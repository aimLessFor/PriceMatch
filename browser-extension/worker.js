importScripts("card.js");

const origins = new Set(["http://127.0.0.1:5173", "http://localhost:5173", "http://127.0.0.1:5174", "http://localhost:5174"]);
const tasks = new Map();
function pageKey(value, kind) {
  try {
    const url = new URL(value);
    if (url.protocol !== "https:" || url.port || url.username || url.password) return null;
    const host = url.hostname.replace(/^www\./, "");
    if (!["ozon.ru", "wildberries.ru"].includes(host)) return null;
    if (kind === "search") {
      const key = host === "ozon.ru" && /^\/search\/?$/.test(url.pathname) ? "text" :
        host === "wildberries.ru" && url.pathname === "/catalog/0/search.aspx" ? "search" : null;
      const query = key && url.searchParams.getAll(key).length === 1 ? url.searchParams.get(key) : null;
      return query ? host + "/search/" + query : null;
    }
    const match = host === "ozon.ru" ? url.pathname.match(/^\/product\/(?:[^/]+-)?([0-9]+)\/?$/i) : url.pathname.match(/^\/catalog\/([0-9]+)(?:\/detail\.aspx)?\/?$/i);
    return match ? host + "/" + match[1] : null;
  } catch { return null; }
}

function describeNavigation(value, kind) {
  try {
    const url = new URL(value);
    if (!["ozon.ru", "www.ozon.ru", "wildberries.ru", "www.wildberries.ru"].includes(url.hostname)) return "другой домен";
    const path = url.pathname.split("/").filter(Boolean)[0] || "главная";
    return `${url.hostname}, раздел ${path.slice(0, 40)}${kind === "search" && pageKey(value, kind) ? ", другой запрос" : ""}`;
  } catch { return "адрес недоступен"; }
}

function matchesPage(value, original, kind) {
  if (pageKey(value, kind) === pageKey(original, kind)) return true;
  if (kind !== "search") return false;
  try {
    const url = new URL(value);
    const start = new URL(original);
    if (url.protocol !== "https:" || url.port || url.username || url.password ||
        !["ozon.ru", "www.ozon.ru"].includes(url.hostname) || !["ozon.ru", "www.ozon.ru"].includes(start.hostname)) return false;
    const query = start.searchParams.get("text");
    if (/^\/category\/[a-z0-9-]+-\d+\/[a-z0-9-]+-\d+\/?$/.test(url.pathname)) {
      return Boolean(query) && url.searchParams.getAll("text").length === 1 && url.searchParams.get("text") === query;
    }
    const category = url.pathname.match(/^\/category\/([^/]+)\/?$/);
    if (!query || !category) return false;
    if (url.searchParams.has("text")) return url.searchParams.getAll("text").length === 1 && url.searchParams.get("text") === query;
    const slug = query.toLowerCase().trim().replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-|-$/g, "");
    const actual = decodeURIComponent(category[1]).toLowerCase();
    return Boolean(slug) && (actual === slug || actual.startsWith(slug + "-") && /^\d+$/.test(actual.slice(slug.length + 1)));
  } catch { return false; }
}

function publicPageUrl(value) {
  const url = new URL(value);
  const query = new URLSearchParams();
  for (const key of ["text", "search"]) if (url.searchParams.has(key)) query.set(key, url.searchParams.get(key));
  return url.origin + url.pathname + (query.size ? "?" + query : "");
}

async function scrapePage(url, kind, task, timeout = 20000) {
  const expected = pageKey(url, kind);
  if (!expected) throw new Error("Недопустимый адрес страницы Ozon или Wildberries.");
  const tab = await chrome.tabs.create({ url: "about:blank", active: false });
  task.tabId = tab.id;
  const wb = expected.startsWith("wildberries.ru/");
  let waitingForWB = false;
  let shown = false;
  let rejection = null;
  let diagnostics = "";
  function inspect(details) {
    if (details.tabId !== tab.id || details.type !== "main_frame") return;
    // A WB verification page is not a product. Wait for a successful
    // main-frame response for the same search or product, without retrying.
    if (wb && matchesPage(details.url, url, kind)) {
      if (details.statusCode === 498) {
        waitingForWB = true;
        return;
      }
      if (details.statusCode >= 200 && details.statusCode < 300) waitingForWB = false;
    }
    if (details.statusCode >= 400) rejection = `Площадка отклонила загрузку (HTTP ${details.statusCode}).`;
    if (details.redirectUrl && !matchesPage(details.redirectUrl, url, kind)) rejection = `Площадка перенаправила на другую страницу (${describeNavigation(details.redirectUrl, kind)}).`;
  }
  const filter = { urls: ["https://*.ozon.ru/*", "https://*.wildberries.ru/*"], types: ["main_frame"], tabId: tab.id };
  chrome.webRequest.onHeadersReceived.addListener(inspect, filter);
  chrome.webRequest.onBeforeRedirect.addListener(inspect, filter);
  try {
    if (task.cancelled) throw new Error("Поиск отменён.");
    await chrome.tabs.update(tab.id, { url });
    const started = Date.now();
    // Leave time for the site's 25 s product / 50 s search cancellation.
    const deadline = wb ? Math.min(task.wbDeadline, started + (timeout === 8000 ? timeout : 42000)) : started + timeout;
    while (Date.now() < deadline) {
      await new Promise((resolve) => setTimeout(resolve, 500));
      if (task.cancelled) throw new Error("Поиск отменён.");
      if (rejection) throw new Error(rejection);
      const current = await chrome.tabs.get(tab.id).catch(error => {
        if (waitingForWB) throw new Error("Вкладка проверки Wildberries закрыта. Повторите поиск.");
        throw error;
      });
      if (waitingForWB) {
        if (current.url && current.url !== "about:blank" && current.status === "complete" &&
            !matchesPage(current.url, url, kind)) throw new Error("Адрес вкладки Wildberries изменился.");
        if (!shown && Date.now() - started >= 1500) {
          shown = true;
          await chrome.tabs.update(tab.id, { active: true });
        }
        continue;
      }
      if (current.status !== "complete") continue;
      if (current.url === "about:blank") continue;
      if (!current.url || !matchesPage(current.url, url, kind)) throw new Error(`Браузер перешёл на другую страницу (${describeNavigation(current.url, kind)}).`);
      const [capture] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: captureStructuredHtml, args: [kind] });
      const data = capture?.result;
      if (rejection) throw new Error(rejection);
      if (waitingForWB) continue;
      if (!data || !matchesPage(data.url, url, kind)) throw new Error(`Браузер перешёл на другую страницу (${describeNavigation(data?.url, kind)}).`);
      diagnostics = ` JSON-LD: ${data.structuredBlocks}; товары ItemList: ${data.listedProducts}; видимые карточки: ${data.visibleCards}.`;
      if (new TextEncoder().encode(data.html).length > 500000) throw new Error("Слишком большой объём товарных данных.");
      if (kind === "search" && !data.hasPrice && data.cardLinks.length && Date.now() - started >= 4000) {
        return { url: publicPageUrl(data.url), html: data.html, cardLinks: data.cardLinks };
      }
      if (!data.hasPrice) continue;
      // Возвращаем только проверенный исходный адрес и отобранные товарные поля.
      return { url: publicPageUrl(data.url), html: data.html };
    }
    if (waitingForWB) throw new Error("Wildberries не подтвердил загрузку (HTTP 498). Откройте WB в этом профиле Chrome, завершите проверку, если она появится, и повторите поиск.");
    throw new Error("Не найдены структурированные товарные данные с ценами." + diagnostics);
  } finally {
    chrome.webRequest.onHeadersReceived.removeListener(inspect);
    chrome.webRequest.onBeforeRedirect.removeListener(inspect);
    await chrome.tabs.remove(tab.id).catch(() => {});
  }
}

async function scrapeCollection(url, kind, task) {
  if (pageKey(url, kind)?.startsWith("wildberries.ru/")) {
    task.wbDeadline = Date.now() + (kind === "search" ? 47000 : 23000);
  }
  const page = await scrapePage(url, kind, task);
  if (!page.cardLinks?.length) return page;
  const cards = [];
  const failures = [];
  for (const link of page.cardLinks) {
    if (task.cancelled) throw new Error("Поиск отменён.");
    try {
      if (task.wbDeadline && Date.now() + 1200 >= task.wbDeadline) break;
      cards.push(await scrapePage(link, "product", task, 8000));
    } catch (error) {
      failures.push(error.message);
      if (/HTTP (401|403|429|498)/.test(error.message)) break;
    }
  }
  return { url: page.url, html: page.html, cards, error: cards.length ? undefined :
    `В выдаче найдены товарные ссылки, но цены карточек не получены. ${failures[0] || ""}` };
}

chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (!origins.has(sender.origin) || typeof message.id !== "string") return false;
  const key = `${sender.tab?.id}:${message.id}`;
  if (message.type === "cancel") {
    const task = tasks.get(key);
    if (task) {
      task.cancelled = true;
      if (task.tabId) chrome.tabs.remove(task.tabId).catch(() => {});
    }
    return false;
  }
  if (message.type !== "scrape" || tasks.has(key)) return false;
  const task = { cancelled: false };
  tasks.set(key, task);
  scrapeCollection(message.url, message.kind === "search" ? "search" : "product", task)
    .then(reply, (error) => reply({ url: message.url, error: error.message }))
    .finally(() => tasks.delete(key));
  return true;
});
