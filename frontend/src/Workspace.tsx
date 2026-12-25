import {Link} from "react-router-dom";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { ApiError, apiFetch, detectMarketplace, importSnapshot, previewSnapshot } from "./api";
import type { Marketplace, SnapshotPreview, User } from "./api";

const rub = (value: string | number) => Number(value).toLocaleString("ru-RU", { style: "currency", currency: "RUB" });
const when = (date: string | null) => date ? new Date(date).toLocaleString("ru-RU", { dateStyle: "short", timeStyle: "short" }) : "Дата неизвестна";
const market = (m: Marketplace) => m === "ozon" ? "Ozon" : "Wildberries";
function message(e: unknown) {
  return e instanceof Error ? e.message : "Ошибка запроса";
}
function write(path: string, value: unknown, method = "POST") {
  return apiFetch(path, { method, body: JSON.stringify(value) });
}
type Entry = {
  id: number; offer_id: string | null; title: string; marketplace: Marketplace;
  price: string | null; initial_price: string; target_price: string | null; reached: boolean;
  url: string | null; observed_at: string | null;
};
type Account = User & { active: boolean; reason?: string };
type Summary = {
  users: Account[];
  products: { id: string; name: string; archived: boolean }[];
  events: { id: number; actor: string; action: string; subject: string; date: string; reason?: string }[];
  jobs: Record<string, number>;
};
const actions: Record<string,string> = {
  ban: "Блокировка", unban: "Разблокировка", archive: "Удаление", restore: "Восстановление", promote: "Назначение администратора",
};

export function SaveButton({ id }: { id: string }) {
  const [status, set] = useState("");
  const [busy, lock] = useState(false);
  async function save() {
    lock(true);
    try {
      await write("/saved", { offer_id: id });
      set("В списке");
    } catch (e) { set(e instanceof ApiError && e.status === 409 ? "В списке" : message(e)); }
    finally { lock(false); }
  }
  return <button type="button" className="pm-btn" disabled={busy || status === "В списке"} onClick={save}>
    {busy ? "Сохраняем…" : status || "+ В мой список"}</button>;
}

type Snapshot = { url: string; html: string; source: Marketplace; preview: SnapshotPreview };
export function ImportCard({ onOpen }: { onOpen: () => void }) {
  const [card, setCard] = useState<Snapshot | null>(null);
  const [msg, setMsg] = useState("");
  const [busy, lock] = useState(false);
  useEffect(() => {
    let seq = 0;
    async function read() {
      const key = "pricematch.browserSnapshot";
      const raw = sessionStorage.getItem(key);
      if (!raw) return;
      const n = ++seq;
      window.scrollTo(0, 0);
      setCard(null);
      setMsg("Проверяем карточку…");
      try {
        const { url, html } = JSON.parse(raw);
        const source = detectMarketplace(url);
        if (!source || typeof html !== "string") throw new Error("Не удалось прочитать карточку.");
        const preview = await previewSnapshot(source, url, html);
        if (n !== seq) return;
        setCard({ url, html, source, preview });
        setMsg("");
      } catch (err) {
        if (n === seq) setMsg(message(err) + " Можно ввести цену вручную в разделе «Мой список».");
      } finally {
        if (n === seq && sessionStorage.getItem(key) === raw) sessionStorage.removeItem(key);
      }
    }
    void read();
    window.addEventListener("pricematch:snapshot", read);
    return () => { seq++; window.removeEventListener("pricematch:snapshot", read); };
  }, []);
  async function save() {
    if (!card) return;
    lock(true);
    try {
      const result = await importSnapshot(card.source, card.url, card.html);
      try { await write("/saved", { offer_id: result.offer.id }); }
      catch (err) { if (!(err instanceof ApiError && err.status === 409)) throw err; }
      setCard(null);
      setMsg("");
      onOpen();
    } catch (err) { setMsg(message(err)); }
    finally { lock(false); }
  }
  if (!card && !msg) return null;
  return <section className="buyer-panel pm-box" aria-live="polite">
    {card && <><small>Из расширения · {market(card.source)} · № {card.preview.external_id}</small>
      <h3>{card.preview.name} · {rub(card.preview.price)}</h3>
      <p>После подтверждения цена обновится в каталоге, а предложение попадёт в ваш список.</p>
      <button className="pm-btn solid" disabled={busy} onClick={save}>Подтвердить и добавить</button>{" "}</>}
    {msg && <p>{msg}</p>}
    <button className="pm-btn" disabled={busy} onClick={() => {setMsg(""); setCard(null);}}>Закрыть</button>
  </section>;
}

export function Shelves({ catalog }: { catalog: boolean }) {
  const [items, setItems] = useState<Entry[]>([]);
  const [selected, select] = useState<number[]>([]);
  const [q, search] = useState("");
  const [error, fail] = useState("");
  const [busy, lock] = useState(false);
  const [version, reload] = useState(0);
  const [loading, load] = useState(true);
  useEffect(() => {
    const controller = new AbortController();
    const timer = setTimeout(() => {
      load(true);
      apiFetch<Entry[]>(catalog ? "/catalog?q=" + encodeURIComponent(q) : "/saved", { signal: controller.signal })
        .then(data => {setItems(data); fail("");})
        .catch(e => { if (!controller.signal.aborted) fail(message(e)); })
        .finally(() => { if (!controller.signal.aborted) load(false); });
    }, q ? 220 : 0);
    return () => {clearTimeout(timer); controller.abort();};
  }, [catalog, q, version]);

  async function change(task: Promise<unknown>, form?: HTMLFormElement) {
    lock(true);
    try { await task; form?.reset(); reload(n => n + 1); }
    catch (e) { fail(message(e)); }
    finally { lock(false); }
  }
  function manual(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(e.currentTarget));
    void change(write("/saved", data), e.currentTarget);
  }
  const picked = items.filter(i => selected.includes(i.id) && i.price !== null)
    .sort((a,b) => Number(a.price) - Number(b.price));
  const cheapest = picked[0], expensive = picked[picked.length - 1];
  const delta = picked.length > 1 ? Math.round(Number(expensive.price)*100) - Math.round(Number(cheapest.price)*100) : 0;
  return <>
    <div className="buyer-intro"><div><h1>{catalog ? "Каталог" : "Мой список"}</h1>
      <p>{catalog ? "До 60 последних доступных предложений. Перед покупкой проверьте цену на площадке." :
        "Отметьте варианты одной модели для сравнения. Проверьте комплектацию и дату цены."}</p></div></div>
    <section className="buyer-panel pm-box">
      {catalog ? <input className="pm-search" placeholder="Поиск по названию или артикулу" aria-label="Поиск в каталоге"
        value={q} maxLength={200} onChange={e => search(e.target.value)} /> :
        <><h3>Добавить свою цену</h3>
          <form onSubmit={manual} className="pm-flex">
            <input name="title" placeholder="Название и модель" aria-label="Название товара" maxLength={500} required />
            <select name="marketplace" aria-label="Площадка"><option value="ozon">Ozon</option><option value="wildberries">Wildberries</option></select>
            <input name="price" placeholder="Цена, ₽" aria-label="Цена" type="number" step=".01" min=".01" max="9999999999.99" required/>
            <button disabled={busy} className="pm-btn solid">Добавить</button>
          </form><p>Ручные цены видны только вам. Цены из каталога обновляются при повторном сборе.</p></>}
    </section>
    {picked.length >= 2 && <section className="buyer-panel pm-box pm-summary" aria-live="polite">
      <small>Выбрано предложений · {picked.length}</small>
      <h2>{delta ? market(cheapest.marketplace) + " · " + rub(cheapest.price!) : "Цены одинаковые"}</h2>
      <span>{cheapest.title} · Разница между максимальной и минимальной ценой {rub(delta/100)} ({(delta/Number(expensive.price!)).toLocaleString("ru-RU",{maximumFractionDigits:1})}%)</span>
      {picked.length===2&&picked[0].marketplace!==picked[1].marketplace&&picked[0].offer_id&&picked[1].offer_id&&
      <Link className="stat-link" state={{from:"/saved"}} to={"/compare?offer="+picked[0].offer_id+"&other="+picked[1].offer_id}>Сравнить за 30 дней</Link>}
      <button className="pm-btn" onClick={()=>select([])}>Сбросить выбор</button>
    </section>}
    <section className="buyer-panel pm-box">
      <div className="pm-flex"><h3>{catalog ? "Предложения" : "Сохранённые варианты"} · {items.length}</h3>
        <button className="pm-btn" onClick={()=>reload(v=>v+1)}>Обновить список</button></div>
      {error && <p role="alert">{error}</p>}
      {loading ? <p>Загружаем…</p> : items.length === 0 && <p>{catalog ? "Нет предложений. Попробуйте поиск на площадках." : "Сохраните предложение из поиска или добавьте цену вручную."}</p>}
      {items.map(i => <article key={catalog ? i.offer_id : i.id} className="pm-row">
        {!catalog && <input type="checkbox" aria-label={"Сравнить " + i.title} checked={selected.includes(i.id)}
          disabled={i.price == null} onChange={()=>select(ids=>ids.includes(i.id) ? ids.filter(n=>n!==i.id) : [...ids,i.id])} />}
        <div className="pm-main"><small>{market(i.marketplace)} · {i.offer_id ? "Каталог" : "Вручную"} · {when(i.observed_at)}</small>
          <strong>{i.url && i.url.startsWith("https://") && detectMarketplace(i.url) === i.marketplace ?
            <a href={i.url} target="_blank" rel="noopener noreferrer">{i.title} ↗</a> : i.title}</strong>
          {!catalog && i.offer_id && <small>При добавлении {rub(i.initial_price)} {i.reached && <b className="pm-good"> · Цель достигнута</b>}</small>}
          {i.offer_id&&<Link className="stat-link" state={{from:catalog?"/catalog":"/saved"}} to={"/compare?offer="+encodeURIComponent(i.offer_id)}>Анализ цены</Link>}
        </div>
        <strong>{i.price == null ? "Нет в наличии" : rub(i.price)}</strong>
        {catalog ? <SaveButton id={i.offer_id!}/> : <>
          {i.offer_id && <form className="pm-target" onSubmit={e=>{ e.preventDefault();
            const price = new FormData(e.currentTarget).get("goal");
            void change(write("/saved/"+i.id, { target_price: price || null }, "PATCH")); }}>
            <input name="goal" type="number" min=".01" max="9999999999.99" step=".01" placeholder="Цель, ₽"
              aria-label="Желаемая цена" defaultValue={i.target_price || ""}/>
            <button className="pm-btn" disabled={busy}>Сохранить цель</button>
          </form>}
          <button className="pm-btn danger" disabled={busy} onClick={()=>void change(apiFetch("/saved/"+i.id, {method:"DELETE"}))}>Убрать</button>
        </>}
      </article>)}
    </section>
  </>;
}

export function Admin() {
  const [data, set] = useState<Summary>();
  const [q, search] = useState("");
  const [error, fail] = useState("");
  const [version, reload] = useState(0);
  const [busy, lock] = useState(false);
  useEffect(()=>{
    const controller = new AbortController();
    const timer = setTimeout(()=>{
      apiFetch<Summary>("/admin?q="+encodeURIComponent(q),{signal:controller.signal})
        .then(d=>{set(d);fail("");}).catch(e=>{if(!controller.signal.aborted) fail(message(e));});
    }, q ? 250 : 0);
    return ()=>{clearTimeout(timer);controller.abort();};
  },[q,version]);
  async function update(path:string, payload:unknown) {
    lock(true);
    try { await write("/admin/"+path, payload, "PATCH"); reload(v=>v+1); }
    catch (e) { fail(message(e)); }
    finally { lock(false); }
  }
  function access(u:Account) {
    const reason = u.active ? window.prompt("Причина блокировки для "+u.username+" (до 300 символов)") : "";
    if (reason == null || (u.active && !reason.trim())) return;
    void update("users/"+u.id,{ active:!u.active,reason });
  }
  return <>
    <div className="buyer-intro"><div><h1>Управление сервисом</h1><p>Состояние поисковых заданий за всё время</p></div></div>
    {error && <div role="alert" className="buyer-alert">{error}</div>}
    {data && <div className="pm-metrics">{Object.entries({done:"Успешно", partial:"Частично", failed:"Ошибки", running:"В работе", queued:"В очереди"})
      .map(([k,label])=><div key={k} className="buyer-panel pm-box"><small>{label}</small><h2>{data.jobs[k] || 0}</h2></div>)}</div>}
    <div className="buyer-panel pm-box">
      <div className="pm-flex"><input placeholder="Логин, почта или товар" aria-label="Фильтр" maxLength={150} value={q} onChange={e=>search(e.target.value)}/>
      <button className="pm-btn" onClick={()=>reload(v=>v+1)}>Обновить</button></div>
      <p>Показано до 100 совпадений в каждом разделе.</p>
    </div>
    {data && <>
      <section className="buyer-panel pm-box"><h3>Пользователи · {data.users.length}</h3>
        {data.users.map(u=><div key={u.id} className="pm-row">
          <div className="pm-main"><strong>{u.username}</strong><small>{u.email} {u.reason && " · "+u.reason}</small></div>
          <small>{u.is_admin ? "Администратор" : u.active ? "Активен" : "Заблокирован"}</small>
          {!u.is_admin && <button className={"pm-btn "+(u.active?"danger":"")} disabled={busy} onClick={()=>access(u)}>{u.active?"Заблокировать":"Разблокировать"}</button>}
        </div>)}
      </section>
      <section className="buyer-panel pm-box"><h3>Товары · {data.products.length}</h3>
        {data.products.map(p=><div key={p.id} className="pm-row">
          <div className="pm-main"><strong>{p.name}</strong><small>{p.archived?"В архиве":"В каталоге"} · {p.id}</small></div>
          <button className={"pm-btn "+(p.archived?"":"danger")} disabled={busy}
            onClick={()=>{if (p.archived || confirm("Убрать «"+p.name+"» из каталога и личных списков? История сохранится.")) void update("products/"+p.id,{archived:!p.archived});}}>
            {p.archived?"Восстановить":"Удалить из каталога"}</button>
        </div>)}
      </section>
      <section className="buyer-panel pm-box"><h3>Последние действия</h3>
        {data.events.map(l=><div className="pm-row" key={l.id}><div className="pm-main"><small>{when(l.date)} · {l.actor}</small>
          <strong>{actions[l.action] || l.action} · {l.subject}</strong>{l.reason && <small>{l.reason}</small>}</div></div>)}
      </section>
    </>}
  </>;
}
