from fastapi import FastAPI, Request, Depends, HTTPException, Response
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.templating import Jinja2Templates
from pathlib import Path
from contextlib import asynccontextmanager

from dca_service.config import settings
from dca_service.static_files import RevalidatedStaticFiles, asset_url
from dca_service.database import create_db_and_tables, get_session
from dca_service.api import (
    routes,
    strategy_api,
    dca_api,
    binance_api,
    email_settings_api,
    wallet_api,
    stats_api,
    auth_api,
    admin_api,
    external_buys_api,
    etp_holdings_api,
    read_token_api,
)
from starlette.middleware.sessions import SessionMiddleware
from dca_service.scheduler import scheduler
from sqlmodel import Session, select
from dca_service.models import DCAStrategy
from dca_service.database import engine
from sqlalchemy.orm import object_session
from dca_service.models import User, WatchHolding
from dca_service.auth.dependencies import get_current_user, get_current_admin_user

from dca_service.core.logging import logger
from fastapi.responses import JSONResponse, RedirectResponse
import time

QUIET_SUCCESS_REQUEST_PATHS = {"/api/stats/realtime-price"}
SLOW_REQUEST_LOG_THRESHOLD_MS = 1000.0


def _should_log_request(path: str, status_code: int, duration_ms: float) -> bool:
    is_quiet_success_path = path in QUIET_SUCCESS_REQUEST_PATHS
    is_success = 200 <= status_code < 400
    is_fast = duration_ms < SLOW_REQUEST_LOG_THRESHOLD_MS
    return not (is_quiet_success_path and is_success and is_fast)


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    logger.info("Starting DCA Scheduler...")
    scheduler.start()
    logger.info("DCA Scheduler startup complete")
    yield
    logger.info("Stopping DCA Scheduler...")
    scheduler.stop()
    logger.info("DCA Scheduler shutdown complete")

# API docs are served below behind a login instead of publicly
app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=None,
    docs_url=None,
    redoc_url=None,
    lifespan=lifespan
)
OPENAPI_URL = f"{settings.API_V1_STR}/openapi.json"


def build_template_context(**extra):
    context = {
        "project_name": settings.PROJECT_NAME,
        "app_version": settings.APP_VERSION,
        "app_commit_sha": settings.APP_COMMIT_SHA,
        "local_timezone": settings.LOCAL_TIMEZONE,
    }
    user = extra.get("user")
    if isinstance(user, User) and (db := object_session(user)) is not None:
        context["has_watch"] = db.scalar(select(WatchHolding.user_id).where(WatchHolding.user_id == user.id)) is not None
    context.update(extra)
    return context

# Exception handler for 401 Unauthorized - redirect to login
@app.exception_handler(401)
async def unauthorized_exception_handler(request: Request, exc: HTTPException):
    """Redirect browsers to the login page; programs that sent a token get a plain 401"""
    if "authorization" in request.headers:
        return JSONResponse(
            {"detail": exc.detail},
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )
    return RedirectResponse(url="/api/auth/login", status_code=303)

@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    duration = (time.time() - start_time) * 1000
    if _should_log_request(request.url.path, response.status_code, duration):
        message = f"{request.method} {request.url.path} -> {response.status_code} ({duration:.2f} ms)"
        if response.status_code >= 500 or duration >= SLOW_REQUEST_LOG_THRESHOLD_MS:
            logger.warning(message)
        else:
            logger.info(message)
    return response

@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    # The public /analysis site may be embedded elsewhere; the private app may not.
    if not request.url.path.startswith("/analysis"):
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    # Browsers ignore HSTS over plain HTTP, so only send it where HTTPS is in use
    if settings.SESSION_COOKIE_HTTPS_ONLY:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return response

# Add session middleware for authentication
# CRITICAL: SESSION_SECRET must be set in environment variables
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.SESSION_SECRET,
    session_cookie=settings.SESSION_COOKIE_NAME,
    max_age=settings.SESSION_MAX_AGE,
    same_site=settings.SESSION_COOKIE_SAMESITE,
    https_only=settings.SESSION_COOKIE_HTTPS_ONLY,
)

# Setup templates
BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
templates.env.globals["asset_url"] = asset_url

# Mount static folder for favicon and other static assets
STATIC_DIR = BASE_DIR / "static"
if STATIC_DIR.exists():
    app.mount("/static", RevalidatedStaticFiles(directory=str(STATIC_DIR)), name="static")

# Mount docs folder for analysis charts and data
# This serves the btc_metrics.csv analysis HTML files
DOCS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "docs"
if DOCS_DIR.exists():
    app.mount("/analysis", RevalidatedStaticFiles(directory=str(DOCS_DIR), html=True), name="analysis")

# Include API routers
app.include_router(routes.router, prefix=settings.API_V1_STR)
app.include_router(strategy_api.router, prefix=settings.API_V1_STR)
app.include_router(dca_api.router, prefix=settings.API_V1_STR)
app.include_router(binance_api.router, prefix=settings.API_V1_STR)
app.include_router(wallet_api.router, prefix=settings.API_V1_STR)
app.include_router(email_settings_api.router, prefix=settings.API_V1_STR)
app.include_router(read_token_api.router, prefix=settings.API_V1_STR)
app.include_router(stats_api.router, prefix=settings.API_V1_STR)
app.include_router(auth_api.router, prefix=settings.API_V1_STR)
app.include_router(admin_api.router, prefix=settings.API_V1_STR)
app.include_router(external_buys_api.router, prefix=settings.API_V1_STR)
app.include_router(etp_holdings_api.router, prefix=settings.API_V1_STR)

# SSE endpoint for real-time updates
from dca_service.sse import sse_manager

@app.get("/api/events")
async def events(request: Request, db: Session = Depends(get_session)):
    """Server-Sent Events endpoint for real-time updates."""
    try:
        get_current_user(request, db)
    except HTTPException as exc:
        if exc.status_code == 401:
            return Response(status_code=204)
        raise

    return await sse_manager.connect(request)


@app.get(OPENAPI_URL, include_in_schema=False)
def get_openapi_schema(user: User = Depends(get_current_user)):
    return app.openapi()


@app.get("/docs", include_in_schema=False)
def get_swagger_docs(user: User = Depends(get_current_user)):
    return get_swagger_ui_html(openapi_url=OPENAPI_URL, title=f"{settings.PROJECT_NAME} - Swagger UI")


@app.get("/redoc", include_in_schema=False)
def get_redoc_docs(user: User = Depends(get_current_user)):
    return get_redoc_html(openapi_url=OPENAPI_URL, title=f"{settings.PROJECT_NAME} - ReDoc")


@app.get("/api/version")
def get_app_version():
    return {
        "project": settings.PROJECT_NAME,
        "version": settings.APP_VERSION,
        "commit": settings.APP_COMMIT_SHA,
    }


@app.get("/healthz")
def healthz():
    return {
        "status": "ok",
        "project": settings.PROJECT_NAME,
        "version": settings.APP_VERSION,
    }

async def run_dca_cycle():
    """
    Placeholder for the main DCA execution logic.
    """
    with Session(engine) as session:
        strategy = session.exec(select(DCAStrategy)).first()
        if not strategy or not strategy.is_active:
            logger.info("DCA cycle skipped: Strategy inactive or not found")
            return
        
        logger.info("DCA cycle executed (placeholder)")

@app.get("/")
def read_root(request: Request, user: User = Depends(get_current_user)):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context=build_template_context(
            user=user,
            price_data=admin_api.build_price_data_diagnostics() if user.is_admin else None,
        ),
    )

@app.get("/strategy")
def read_strategy_page(request: Request, user: User = Depends(get_current_user)):
    return templates.TemplateResponse(
        request=request,
        name="strategy.html",
        context=build_template_context(user=user),
    )

@app.get("/settings/binance")
def read_binance_settings_page(request: Request, user: User = Depends(get_current_user)):
    return templates.TemplateResponse(
        request=request,
        name="binance_settings.html",
        context=build_template_context(user=user),
    )

@app.get("/settings/api-token")
def read_api_token_page(request: Request, user: User = Depends(get_current_user)):
    return templates.TemplateResponse(
        request=request,
        name="api_token.html",
        context=build_template_context(user=user),
    )

@app.get("/watch-only")
def watch_only(request: Request, user: User = Depends(get_current_user)):
    return templates.TemplateResponse(request=request, name="watch_only.html", context={},
                                      headers={"Cache-Control": "private, no-store"})


@app.get("/stats")
def read_stats_page(request: Request, user: User = Depends(get_current_user)):
    return templates.TemplateResponse(
        request=request,
        name="stats.html",
        context=build_template_context(user=user),
    )

@app.get("/admin/data-sources")
def read_admin_data_sources_page(
    request: Request,
    user: User = Depends(get_current_admin_user),
):
    return templates.TemplateResponse(
        request=request,
        name="admin_data_sources.html",
        context=build_template_context(user=user),
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("dca_service.main:app", host="0.0.0.0", port=8000, reload=True, access_log=False)
