from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.settings import Settings

from .container import Services, build_services
from .routes import router

_PAGE_POLICY = (
    "default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; "
    "frame-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)

_NOT_FOUND_HTML = """<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>404 — Không tìm thấy trang | MoMo AgentShield</title>
  <style>
    body {
      margin: 0; font-family: system-ui, -apple-system, sans-serif;
      background: #faf5f8; color: #1f1621; display: grid;
      place-items: center; min-height: 100vh; padding: 1.5rem;
    }
    .box {
      max-width: 460px; width: 100%; background: #fff;
      border: 1px solid #f0d7e5; border-radius: 20px; padding: 2rem;
      text-align: center; box-shadow: 0 12px 32px rgba(174, 32, 112, 0.08);
    }
    .badge {
      display: inline-block; padding: 0.35rem 0.75rem; border-radius: 999px;
      background: #fce7f3; color: #ae2070; font-weight: 700; font-size: 0.85rem;
    }
    h1 { margin: 1rem 0 0.5rem; font-size: 1.5rem; }
    p { margin: 0 0 1.5rem; color: #5b4958; line-height: 1.55; }
    a {
      display: inline-block; padding: 0.75rem 1.35rem; border-radius: 12px;
      background: #ae2070; color: #fff; text-decoration: none; font-weight: 600;
    }
    a:hover { background: #8f185b; }
  </style>
</head>
<body>
  <main class="box">
    <span class="badge">Lỗi 404</span>
    <h1>Không tìm thấy trang bạn yêu cầu</h1>
    <p>Đường dẫn này không tồn tại trên hệ thống MoMo AgentShield hoặc đã được thay đổi.</p>
    <a href="/">Quay về trang chủ</a>
  </main>
</body>
</html>
"""


def create_app(services: Services | None = None, *, expose_docs: bool | None = None) -> FastAPI:
    boot_settings = Settings()
    show_docs = boot_settings.expose_api_docs if expose_docs is None else expose_docs

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        settings = Settings()
        ready = services
        if ready is None and settings.database_url is not None:
            ready = build_services(settings)
        app.state.services = ready
        if ready is not None:
            ready.db.open()
        try:
            yield
        finally:
            if ready is not None:
                ready.db.close()

    app = FastAPI(
        title="MoMo AgentShield",
        version="0.2.0",
        description=(
            "Ví thử nghiệm. AI soạn lệnh → AgentShield kiểm tra → người dùng duyệt. "
            "Không dùng tiền thật và không kết nối MoMo thật."
        ),
        servers=[{"url": "https://localhost:8443"}],
        docs_url="/docs" if show_docs else None,
        redoc_url="/redoc" if show_docs else None,
        openapi_url="/openapi.json" if show_docs else None,
        lifespan=lifespan,
    )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> Response:
        accept = request.headers.get("accept", "")
        if (
            exc.status_code == 404
            and not isinstance(exc.detail, dict)
            and "text/html" in accept
            and "application/json" not in accept
        ):
            return HTMLResponse(status_code=404, content=_NOT_FOUND_HTML)
        detail = exc.detail
        if not isinstance(detail, dict):
            detail = {"code": "HTTP_ERROR", "message_vi": str(detail)}
        return JSONResponse(status_code=exc.status_code, content=detail, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        # The default body echoes the input back; nobody needs that.
        fields = [".".join(str(part) for part in item["loc"][1:]) for item in exc.errors()]
        return JSONResponse(
            status_code=422,
            content={
                "code": "INVALID_REQUEST",
                "message_vi": "Dữ liệu gửi lên chưa hợp lệ"
                + (f": {fields[0]}." if fields else "."),
            },
        )

    @app.middleware("http")
    async def security_headers(request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        if request.url.path.startswith("/shops/"):
            response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        else:
            response.headers.setdefault("X-Frame-Options", "DENY")
            content_type = response.headers.get("content-type", "")
            if (
                request.url.path == "/"
                or request.url.path.endswith("index.html")
                or "text/html" in content_type
            ):
                response.headers.setdefault("Content-Security-Policy", _PAGE_POLICY)
                response.headers["Cache-Control"] = "no-cache"
        return response

    app.include_router(router)
    dist = boot_settings.frontend_dist
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
    return app


app = create_app()
