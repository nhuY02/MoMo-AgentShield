from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.settings import Settings

from .container import Services, build_services
from .routes import router

_PAGE_POLICY = (
    "default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; "
    "frame-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)


def create_app(services: Services | None = None) -> FastAPI:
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
        lifespan=lifespan,
    )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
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
        if request.url.path == "/" or request.url.path.endswith("index.html"):
            response.headers.setdefault("Content-Security-Policy", _PAGE_POLICY)
            response.headers["Cache-Control"] = "no-cache"
        return response

    app.include_router(router)
    dist = Settings().frontend_dist
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
    return app


app = create_app()
