from django.http import FileResponse, JsonResponse
from django.conf import settings
from django.urls import path, re_path
from ninja import NinjaAPI
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from app.web import Bearer, admin_auth, ApiError
from app.api import admin, auth, insights, offers, products, saved, scraping, search

api = NinjaAPI(
    title="PriceMatch", version="1.0", auth=Bearer(), docs_url=None, openapi_url=None
)


@api.exception_handler(ApiError)
def handle(request, exc):
    return JsonResponse({"detail": exc.detail}, status=exc.status_code)


api.add_router("/admin", admin.router, auth=admin_auth)
api.add_router("/auth", auth.router)
api.add_router("/search", search.router)
api.add_router("/scraping", scraping.router)
api.add_router("/products", products.router)
api.add_router("/offers", offers.router)
api.add_router("", saved.router)
api.add_router("", insights.router)


def ready(request):
    try:
        request.db.execute(text("SELECT version_num FROM alembic_version")).one()
    except SQLAlchemyError:
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ok"})


def index(request):
    html = settings.WHITENOISE_ROOT / "index.html"
    if not html.exists():
        return JsonResponse({"detail": "Run npm run build in frontend"}, status=503)
    return FileResponse(
        html.open("rb"), content_type="text/html", headers={"Cache-Control": "no-cache"}
    )


urlpatterns = [
    path("api/v1/", api.urls),
    path("ready", ready),
    path("health", lambda request: JsonResponse({"status": "healthy"})),
    re_path(r"^(?!api/|assets/)[^.]*$", index),
]
