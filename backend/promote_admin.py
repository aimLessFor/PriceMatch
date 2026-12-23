"""Локальное управление администраторами. Запускать из каталога backend."""
import argparse
from getpass import getpass

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import AdminLog, User


def describe(user: User) -> str:
    role = "администратор" if user.is_admin else "пользователь"
    state = "" if user.is_active else " · заблокирован"
    return f"#{user.id}  {user.username}  <{user.email}>  {role}{state}"


def by_name(value: str):
    return or_(func.lower(User.email) == func.lower(value),
               func.lower(User.username) == func.lower(value))


def promote(db: Session, uid: int | None):
    if uid is not None:
        criterion = User.id == uid
    else:
        key = input("Логин или email существующего пользователя: ").strip()
        if not key:
            raise SystemExit("Пустой запрос. Для просмотра ID запустите python promote_admin.py --list")
        criterion = by_name(key)
    matches = db.scalars(select(User).where(criterion).limit(2)).all()
    if not matches:
        raise SystemExit("Аккаунта в этой базе нет. Проверьте python promote_admin.py --list "
                         "или создайте новый через python promote_admin.py --create")
    if len(matches) > 1:
        raise SystemExit("Несколько совпадений. Выберите ID через --list и повторите с --id НОМЕР.")
    user = matches[0]
    if not user.is_active:
        raise SystemExit("Аккаунт заблокирован. Сначала разблокируйте его в панели администратора.")
    print(describe(user))
    if user.is_admin:
        print("Права уже выданы. Для входа откройте /admin.")
        return
    if input("Подтвердите ID аккаунта, которому выдаёте права: ").strip() != str(user.id):
        raise SystemExit("ID не совпал. Ничего не изменено.")
    db.refresh(user, with_for_update=True)
    if not user.is_active or user.is_admin:
        raise SystemExit("Статус аккаунта изменился. Проверьте его повторно.")
    user.is_admin = True
    user.token_version += 1
    save(db, user)


def create(db: Session):
    name = input("Логин нового администратора: ").strip()
    if not 1 <= len(name) <= 50 or "@" in name or not name.isprintable():
        raise SystemExit("Нужен логин до 50 символов без @.")
    try:
        email = TypeAdapter(EmailStr).validate_python(input("Email: ").strip())
    except ValidationError:
        raise SystemExit("Некорректный email.") from None
    if len(email) > 120:
        raise SystemExit("Email длиннее 120 символов.")
    if db.scalar(select(User.id).where(or_(by_name(name), by_name(email)))) is not None:
        raise SystemExit("Логин или email уже используется. Для существующего аккаунта запустите без --create.")
    secret = getpass("Новый пароль (ввод скрыт): ")
    if len(secret) < 12 or len(secret.encode()) > 72 or not secret.strip():
        raise SystemExit("Используйте от 12 символов, максимум 72 байта UTF-8.")
    if getpass("Повторите пароль: ") != secret:
        raise SystemExit("Пароли не совпадают.")
    user = User(username=name, email=email, hashed_password=hash_password(secret),
                is_active=True, is_admin=True)
    db.add(user)
    db.flush()
    save(db, user)


def save(db: Session, user: User):
    db.add(AdminLog(actor_id=user.id, action="promote", subject=user.username, reason="Локальная консоль"))
    db.commit()
    print("Готово. Войдите заново и откройте раздел «Админка».")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--list", action="store_true", help="показать пользователей текущей базы")
    action.add_argument("--id", type=int, help="назначить администратора по ID")
    action.add_argument("--create", action="store_true", help="создать отдельного администратора")
    args = parser.parse_args()
    with SessionLocal() as db:
        try:
            if args.list:
                print("База данных:", db.get_bind().url.database)
                users = db.scalars(select(User).order_by(User.id)).all()
                for user in users:
                    print(describe(user))
                if not users:
                    print("В этой базе пока нет аккаунтов. Создать администратора: python promote_admin.py --create")
            elif args.create:
                create(db)
            else:
                promote(db, args.id)
        except IntegrityError:
            db.rollback()
            raise SystemExit("Не удалось сохранить аккаунт. Проверьте уникальность логина и почты.") from None


if __name__ == "__main__":
    main()
