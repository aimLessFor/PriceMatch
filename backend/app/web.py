import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from ninja.security import HttpBearer
from app.core import database

pool = ThreadPoolExecutor(max_workers=2)


def submit(function, *args):
    pool.submit(asyncio.run, function(*args))


class ApiError(Exception):
    def __init__(self, status_code, detail):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class Bearer(HttpBearer):
    def authenticate(self, request, token):
        from app.api.auth import get_current_user

        return get_current_user(token, request.db)


class Admin(Bearer):
    def authenticate(self, request, token):
        from app.api.auth import require_admin

        return require_admin(super().authenticate(request, token))


admin_auth = Admin()


def session(get_response):
    def middleware(request):
        with contextmanager(database.get_db)() as db:
            request.db = db
            return get_response(request)

    return middleware
