// Этот скрипт работает только во вкладке локального PriceMatch.
document.documentElement.dataset.priceMatchScraper = "ready";
window.addEventListener("pricematch:fetch", async (event) => {
  const { id, url, kind } = event.detail;
  let result;
  try {
    result = await chrome.runtime.sendMessage({ type: "scrape", id, url, kind });
  } catch {
    result = { error: "Обновите вкладку PriceMatch после перезапуска расширения." };
  }
  if (!result) result = { error: "Нет ответа от расширения. Обновите вкладку PriceMatch." };
  window.dispatchEvent(new CustomEvent("pricematch:result", { detail: { id, ...result } }));
});
window.addEventListener("pricematch:cancel", (event) => {
  chrome.runtime.sendMessage({ type: "cancel", id: event.detail.id }).catch(() => {});
});
