FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY pyproject.toml uv.lock ./
COPY backend ./backend
COPY mockshops ./mockshops
COPY fixtures ./fixtures
COPY infra/start.sh ./start.sh
COPY --from=web /web/dist ./frontend/dist
RUN python -m pip install --no-cache-dir uv \
    && uv sync --frozen --no-dev \
    && sed -i 's/\r$//' start.sh && chmod 755 start.sh \
    && useradd --create-home --uid 10001 gateway
USER gateway
ENV PATH="/srv/.venv/bin:$PATH" PYTHONPATH="/srv:/srv/backend"
CMD ["./start.sh"]
