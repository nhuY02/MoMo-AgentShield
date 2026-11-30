from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from .routes import router


def create_app() -> FastAPI:
    app = FastAPI(
        title="MoMo AgentShield",
        version="0.1.0",
        description=(
            "Ví giả lập. AI soạn lệnh → AgentShield kiểm tra → người dùng duyệt. "
            "Giai đoạn 0: hợp đồng API; các nghiệp vụ chưa tích hợp trả 503."
        ),
        servers=[{"url": "https://localhost:8443"}],
    )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        detail = exc.detail
        if not isinstance(detail, dict):
            detail = {"code": "HTTP_ERROR", "message_vi": str(detail)}
        return JSONResponse(status_code=exc.status_code, content=detail, headers=exc.headers)

    app.include_router(router)
    return app


app = create_app()
