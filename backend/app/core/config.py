from pathlib import Path
from secrets import token_urlsafe
from dotenv import load_dotenv

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


load_dotenv(PROJECT_ROOT / ".env", override=False)


class Settings(BaseSettings):
    DATABASE_URL: str
    SECRET_KEY: str = ""

    def model_post_init(self, __context):
        for prefix in ("postgres://", "postgresql://"):
            if self.DATABASE_URL.startswith(prefix):
                self.DATABASE_URL = "postgresql+psycopg://" + self.DATABASE_URL[len(prefix):]
        if not self.SECRET_KEY.strip() or self.SECRET_KEY == "dev-secret-key-change-me":
            # Локальная разработка без ключа: при перезапуске авторизация сбрасывается.
            self.SECRET_KEY = token_urlsafe(48)

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()