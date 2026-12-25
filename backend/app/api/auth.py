from ninja import Router, Status
from sqlalchemy import or_, update

from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models.user import User
from app.schemas.auth import (
    PasswordChange,
    TokenResponse,
    UserLogin,
    UserOut,
    UserRegister,
)
from app.web import ApiError

router = Router(tags=["auth"])


def get_current_user(token, db) -> User:
    if not token:
        raise ApiError(
            status_code=401,
            detail="Требуется авторизация",
        )

    try:
        payload = decode_access_token(token)
        user_id = int(payload.get("sub"))
    except Exception:
        raise ApiError(
            status_code=401,
            detail="Недействительный токен",
        )

    user = db.query(User).filter(User.id == user_id).first()
    if (
        user is None
        or not user.is_active
        or payload.get("ver", 0) != user.token_version
    ):
        raise ApiError(
            status_code=401,
            detail="Сессия завершена. Войдите заново.",
        )
    return user


def require_admin(user: User) -> User:
    if not user.is_admin:
        raise ApiError(403, "Требуются права администратора.")
    return user


@router.post("/register", auth=None, response={201: UserOut})
def register(request, payload: UserRegister):
    db = request.db
    if db.query(User).filter(User.username == payload.username).first():
        raise ApiError(status_code=409, detail="Пользователь уже существует")
    if db.query(User).filter(User.email == payload.email).first():
        raise ApiError(status_code=409, detail="Email уже используется")

    user = User(
        username=payload.username,
        email=payload.email,
        hashed_password=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return Status(201, user)


@router.post("/login", auth=None, response=TokenResponse)
def login(request, payload: UserLogin):
    db = request.db
    user = (
        db.query(User)
        .filter(
            or_(
                User.username == payload.username,
                User.email == payload.username,
            )
        )
        .first()
    )

    if not user or not verify_password(
        payload.password,
        user.hashed_password,
    ):
        raise ApiError(
            status_code=401,
            detail="Неверный логин, email или пароль",
        )

    if not user.is_active:
        raise ApiError(
            status_code=403,
            detail="Аккаунт заблокирован. " + (user.ban_reason or ""),
        )

    token = create_access_token({"sub": str(user.id), "ver": user.token_version})
    return TokenResponse(access_token=token)


@router.get("/me", response=UserOut)
def me(request):
    current_user = request.auth
    return current_user


@router.post("/change-password", response=TokenResponse)
def change_password(request, payload: PasswordChange):
    user = request.auth
    db = request.db
    current = payload.current_password.get_secret_value()
    new = payload.new_password.get_secret_value()
    if not verify_password(current, user.hashed_password):
        raise ApiError(400, "Текущий пароль указан неверно.")
    if new == current:
        raise ApiError(400, "Новый пароль должен отличаться от текущего.")
    if len(new) < 8 or not new.strip() or len(new.encode("utf-8")) > 72:
        raise ApiError(400, "Используйте от 8 символов и не более 72 байт в UTF-8.")

    # Reject stale requests if the account was blocked or another change won the race.
    uid, version = user.id, user.token_version
    result = db.execute(
        update(User)
        .where(User.id == uid, User.is_active.is_(True), User.token_version == version)
        .values(hashed_password=hash_password(new), token_version=version + 1)
    )
    if result.rowcount != 1:
        db.rollback()
        raise ApiError(409, "Аккаунт изменился. Войдите заново.")
    db.commit()
    return TokenResponse(
        access_token=create_access_token({"sub": str(uid), "ver": version + 1})
    )
