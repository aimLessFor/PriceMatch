"""Start the Render container after upgrading the shared PostgreSQL schema."""

import os
from alembic import command
from alembic.config import Config

if __name__ == "__main__":
    key = os.environ.get("SECRET_KEY", "").strip()
    if len(key) < 32 or not os.getenv("DATABASE_URL"):
        raise RuntimeError("Set DATABASE_URL and a random SECRET_KEY (32+ characters)")
    config = Config()
    config.set_main_option("script_location", "alembic")
    command.upgrade(config, "head")
    os.execvp(
        "gunicorn",
        [
            "gunicorn",
            "app.wsgi:application",
            "--bind",
            "0.0.0.0:" + os.getenv("PORT", "10000"),
            "--workers",
            "1",
            "--threads",
            "4",
            "--timeout",
            "120",
            "--access-logfile",
            "-",
            "--access-logformat",
            "%(m)s %(U)s %(s)s",
        ],
    )
