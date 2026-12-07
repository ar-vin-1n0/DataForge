from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from scalar_fastapi import get_scalar_api_reference

from app.api.router import router
from app.api.routes.oauth import CLIENT_ID
from app.core.config import settings
from app.core.exceptions import install_handlers
from app.core.redis import connect_redis
from app.database.connection import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = connect_redis()
    try:
        yield
    finally:
        await app.state.redis.aclose()
        await engine.dispose()


app = FastAPI(title="DataForge", lifespan=lifespan)
install_handlers(app)
app.include_router(router)


@app.middleware("http")
async def no_store_auth(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/v1/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    if request.url.path == "/api/v1/oauth/token":
        return JSONResponse({"error": "invalid_request"}, status_code=400)
    if request.url.path.startswith("/api/v1/"):
        # Validation errors may contain the submitted password in their input.
        return JSONResponse(
            status_code=422,
            content={
                "detail": [
                    {"loc": error["loc"], "type": error["type"], "msg": error["msg"]}
                    for error in exc.errors()
                ]
            },
        )
    return await request_validation_exception_handler(request, exc)


@app.get("/scalar", include_in_schema=False, response_class=HTMLResponse)
async def scalar_docs(request: Request):
    return get_scalar_api_reference(
        title="DataForge API reference",
        openapi_url=f"{request.scope.get('root_path', '')}{app.openapi_url}",
        scalar_js_url="https://cdn.jsdelivr.net/npm/@scalar/api-reference@1.87.0",
        persist_auth=False,
        authentication={
            "preferredSecurityScheme": "DataForgeOAuth2",
            "securitySchemes": {
                "DataForgeOAuth2": {
                    "type": "oauth2",
                    "flows": {
                        "authorizationCode": {
                            "x-scalar-client-id": CLIENT_ID,
                            "x-usePkce": "SHA-256",
                            "x-scalar-redirect-uri": settings.oauth_redirect_uri,
                        }
                    },
                }
            },
        },
    )


@app.get("/pipeline-builder", include_in_schema=False)
async def pipeline_builder():
    return FileResponse(
        Path(__file__).parent / "static" / "pipeline-builder.html", media_type="text/html"
    )
