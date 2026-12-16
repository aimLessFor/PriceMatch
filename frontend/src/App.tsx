import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import Navbar from "./components/Navbar";
import Login from "./pages/Login";
import Register from "./pages/Register";
import { getToken } from "./api";
import "./App.css";

function HomePlaceholder() {
  const isAuthenticated = Boolean(getToken());

  return (
    <main className="home-page">
      <h1>PriceMatch — сравнение цен Ozon и Wildberries</h1>
      <p>
        Сервис для сопоставления одинаковых товаров на Ozon и WB, отслеживания
        истории цен и анализа выгоды.
      </p>

      {isAuthenticated ? (
        <div className="info-box">
          <h3>Вы авторизованы</h3>
          <p>Здесь будет список товаров, сравнение цен и история изменений.</p>
        </div>
      ) : (
        <div className="info-box">
          <p>
            Чтобы работать с товарами и сравнением цен,{" "}
            <a href="/login">войдите</a> или{" "}
            <a href="/register">зарегистрируйтесь</a>.
          </p>
        </div>
      )}
    </main>
  );
}

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  if (!getToken()) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
}

function App() {
  return (
    <BrowserRouter>
      <Navbar />
      <Routes>
        <Route
          path="/"
          element={
            <ProtectedRoute>
              <HomePlaceholder />
            </ProtectedRoute>
          }
        />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;