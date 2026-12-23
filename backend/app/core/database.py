
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings

# Подключение к PostgreSQL
engine = create_engine(
    settings.DATABASE_URL,
    echo=False,
    pool_pre_ping=True,
)

# Фабрика сессий
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)

# Базовый класс моделей
class Base(DeclarativeBase):
    pass

# Зависимость для FastAPI
def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()