FROM node:24-bookworm-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN if [ -f package-lock.json ]; then npm ci --include=dev; else npm install --include=dev; fi
COPY frontend/src/ ./src/
COPY deploy/index.html deploy/tsconfig.json ./
ENV VITE_API_BASE_URL=/api/v1
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MPLBACKEND=Agg MPLCONFIGDIR=/tmp/pm-mpl
WORKDIR /service/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home appuser
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
ARG WITH_CHROMIUM=1
RUN if [ "$WITH_CHROMIUM" = "1" ]; then python -m playwright install --with-deps --only-shell chromium && chmod -R a+rX /ms-playwright; fi
COPY backend/app/ ./app/
COPY backend/alembic/ ./alembic/
COPY backend/cloud.py backend/promote_admin.py ./
COPY --from=ui /ui/dist/ /service/frontend/dist/
USER appuser
EXPOSE 10000
CMD ["python", "cloud.py"]
