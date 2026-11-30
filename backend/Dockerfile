FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY pyproject.toml uv.lock ./
COPY backend ./backend
RUN python -m pip install --no-cache-dir uv \
    && uv sync --frozen --no-dev \
    && useradd --create-home --uid 10001 gateway
USER gateway
ENV PATH="/srv/.venv/bin:$PATH"
CMD ["uvicorn", "app.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
