const button = document.getElementById("capture");
const status = document.getElementById("status");

function isProductUrl(value) {
  try {
    const url = new URL(value);
    if (url.protocol !== "https:" || url.username || url.password || (url.port && url.port !== "443")) return false;
    const host = url.hostname;
    if (host === "ozon.ru" || host.endsWith(".ozon.ru")) {
      return /^\/product\/(?:[^/]+-)?[0-9]+\/?$/i.test(url.pathname);
    }
    if (host === "wildberries.ru" || host.endsWith(".wildberries.ru")) {
      return /^\/catalog\/[0-9]+(?:\/detail[.]aspx)?\/?$/i.test(url.pathname);
    }
    return false;
  } catch {
    return false;
  }
}

button.addEventListener("click", async () => {
  button.disabled = true;
  status.textContent = "";

  try {
    const [active] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!active?.id || !isProductUrl(active.url)) {
      throw new Error("Откройте страницу конкретного товара Ozon или Wildberries.");
    }

    const [app] = await chrome.tabs.query({
      url: ["http://127.0.0.1:5173/*", "http://localhost:5173/*", "http://127.0.0.1:5174/*", "http://localhost:5174/*"],
    });
    if (!app?.id) {
      throw new Error("Сначала откройте PriceMatch в другой вкладке браузера.");
    }

    const [result] = await chrome.scripting.executeScript({
      target: { tabId: active.id },
      func: captureStructuredHtml,
    });
    const snapshot = result?.result;
    if (!snapshot || !isProductUrl(snapshot.url) || !snapshot.html) {
      throw new Error("Не найдены структурированные данные карточки.");
    }
    if (new TextEncoder().encode(snapshot.html).length > 5 * 1024 * 1024) {
      throw new Error("Слишком большой объём структурированных данных карточки.");
    }

    await chrome.scripting.executeScript({
      target: { tabId: app.id },
      args: [{ url: new URL(snapshot.url).origin + new URL(snapshot.url).pathname, html: snapshot.html }],
      func: (data) => {
        if (!["http://127.0.0.1:5173", "http://localhost:5173", "http://127.0.0.1:5174", "http://localhost:5174"].includes(location.origin)) {
          throw new Error("Вкладка PriceMatch изменилась.");
        }
        sessionStorage.setItem("pricematch.browserSnapshot", JSON.stringify(data));
        window.dispatchEvent(new Event("pricematch:snapshot"));
      },
    });
    await chrome.tabs.update(app.id, { active: true });
    await chrome.windows.update(app.windowId, { focused: true });
  } catch (error) {
    status.textContent = error instanceof Error ? error.message : "Не удалось передать карточку.";
  } finally {
    button.disabled = false;
  }
});

const diagnostics = document.getElementById("diagnostics");
const sample = document.getElementById("sample");
const copySample = document.getElementById("copy-sample");
diagnostics.addEventListener("click", async () => {
  diagnostics.disabled = true;
  status.textContent = "";
  try {
    const [active] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!active?.id || !/^https:\/\/(www\.)?(ozon\.ru|wildberries\.ru)\//i.test(active.url || "")) {
      throw new Error("Откройте поиск или карточку на маркетплейсе.");
    }
    const [result] = await chrome.scripting.executeScript({ target: { tabId: active.id }, func: captureLayoutSample });
    if (!result?.result) throw new Error("Не удалось прочитать разметку.");
    sample.value = result.result;
    sample.hidden = false;
    copySample.hidden = false;
    status.textContent = "Проверьте образец перед отправкой разработчику.";
  } catch (error) {
    status.textContent = error.message || "Не удалось получить образец.";
  } finally {
    diagnostics.disabled = false;
  }
});

copySample.addEventListener("click", async () => {
  sample.select();
  try {
    await navigator.clipboard.writeText(sample.value);
    status.textContent = "Образец скопирован.";
  } catch {
    status.textContent = "Нажмите Ctrl+C для копирования выделенного текста.";
  }
});
