"""Выдать права уже зарегистрированному пользователю через локальную консоль."""
from sqlalchemy import select
from app.core.database import SessionLocal
from app.models import User, AdminLog


def main():
    email = input("Email зарегистрированного администратора: ").strip()
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email).with_for_update())
        if not user or not user.is_active:
            raise SystemExit("Активная учётная запись не найдена.")
        if user.is_admin:
            print("Права уже выданы.")
            return
        print(f"Пользователь #{user.id} — {user.username} ({user.email})")
        if input("Для подтверждения введите ID пользователя: ").strip() != str(user.id):
            raise SystemExit("Операция отменена.")
        user.is_admin = True
        user.token_version += 1
        db.add(AdminLog(actor_id=user.id, action="promote", subject=user.username, reason="Локальная консоль"))
        db.commit()
        print("Права выданы. Войдите в PriceMatch заново.")


if __name__ == "__main__":
    main()
