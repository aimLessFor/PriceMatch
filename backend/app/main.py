from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import admin, saved, auth, offers, products, scraping, search

app = FastAPI(
    title="PriceMatch API",
    description="API сервиса сравнения цен Ozon и Wildberries",
    version="0.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(admin.router, prefix="/api/v1")
app.include_router(saved.router, prefix="/api/v1")
app.include_router(products.router, prefix="/api/v1")
app.include_router(offers.router, prefix="/api/v1")
app.include_router(auth.router, prefix="/api/v1")
app.include_router(scraping.router, prefix="/api/v1")
app.include_router(search.router, prefix="/api/v1")

@app.get("/")
async def root():
    return {
        "message": "Welcome to PriceMatch API",
        "status": "running",
    }


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "PriceMatch API",
    }
