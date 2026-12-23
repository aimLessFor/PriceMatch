import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import type { User } from "./api";
import { Icon } from "./Icons";
import "./account.css";

type Theme = "light" | "dark";
const themeKey = "pricematch.theme";

function initialTheme(): Theme {
  try {
    const saved = localStorage.getItem(themeKey);
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    // Theme changes still work when storage is disabled.
  }
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function ThemeButton() {
  const [theme, setTheme] = useState(initialTheme);
  const dark = theme === "dark";
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem(themeKey, theme); } catch { /* Local preference is optional. */ }
  }, [theme]);

  const label = dark ? "Включить светлую тему" : "Включить тёмную тему";
  return <button type="button" className="theme-button icon-btn" aria-label={label} title={label}
    onClick={() => setTheme(dark ? "light" : "dark")}>
    <Icon name={dark ? "sun" : "moon"} size={20} />
  </button>;
}

export default function Account({ user, logout }: { user: User; logout: () => void }) {
  const initial = Array.from(user.username.trim())[0]?.toUpperCase();
  return (
    <section className="account-page" aria-labelledby="account-heading">
      <h1 id="account-heading">Профиль</h1>
      <div className="account-card">
        <div className="account-identity">
          <div className="account-initial" aria-hidden="true">{initial || <Icon name="person" size={32} />}</div>
          <div>
            <h2>{user.username}</h2>
            <p>{user.email}</p>
            {user.is_admin && <span className="account-role">Администратор</span>}
          </div>
        </div>
        <div className="account-links">
          <Link to="/saved">
            <span className="account-link-icon"><Icon name="bookmark" size={22} /></span>
            <span><strong>Мой список</strong><small>Сохранённые товары и целевые цены</small></span>
            <Icon name="next" />
          </Link>
          <Link to="/catalog">
            <span className="account-link-icon"><Icon name="grid" size={22} /></span>
            <span><strong>Каталог</strong><small>Последние найденные предложения</small></span>
            <Icon name="next" />
          </Link>
          {user.is_admin && <Link to="/admin">
            <span className="account-link-icon"><Icon name="admin" size={22} /></span>
            <span><strong>Администрирование</strong><small>Управление пользователями и товарами</small></span>
            <Icon name="next" />
          </Link>}
        </div>
        <button type="button" className="account-logout" onClick={logout}>
          <Icon name="out" size={20} /> Выйти из аккаунта
        </button>
      </div>
    </section>
  );
}
