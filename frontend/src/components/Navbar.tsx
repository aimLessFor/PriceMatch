import { Link, useNavigate } from "react-router-dom";
import { clearToken, getToken } from "../api";

export default function Navbar() {
  const navigate = useNavigate();
  const isAuthenticated = Boolean(getToken());

  const handleLogout = () => {
    clearToken();
    navigate("/login");
  };

  return (
    <header className="navbar">
      <Link to="/" className="brand">
        PriceMatch
      </Link>

      <nav className="nav-links">
        <Link to="/">Сравнение цен</Link>
        {isAuthenticated ? (
          <button className="nav-button" onClick={handleLogout}>
            Выйти
          </button>
        ) : (
          <>
            <Link to="/login">Вход</Link>
            <Link to="/register">Регистрация</Link>
          </>
        )}
      </nav>
    </header>
  );
}