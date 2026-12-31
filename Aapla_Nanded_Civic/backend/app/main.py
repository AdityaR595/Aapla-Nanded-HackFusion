from app.routes.civic import router as civic_router
from contextlib import asynccontextmanager, suppress
import asyncio
import logging
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from app.services.store import limit, ready
from starlette.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from app.config import CORS_ORIGINS, DEV, PREVIEW, DEMO_DATA_DIR, KNOWLEDGE_DATA_DIR
from app.routes.ai import router as ai_router
from app.routes.gemini_live import router as gemini_live_router
from app.routes.auth import router as auth_router
from app.routes.grievances import router as grievances_router
from app.services.bootstrap import init_and_seed_db
from app.database import get_engine
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_and_seed_db()
    if KNOWLEDGE_DATA_DIR:
        from app.services.civic_data import load_snapshot, import_snapshot
        from app.database import get_session_factory
        snapshot = load_snapshot(KNOWLEDGE_DATA_DIR, approved=not DEV)
        with get_session_factory().begin() as db:
            import_snapshot(db, snapshot)
        from app.services.semantic_memory import sync_memory_index
        with get_session_factory().begin() as db:
            sync_memory_index(db)
    if PREVIEW:
        from app.routes.accounts import initialize
        with get_session_factory().begin() as db:
            initialize(db)
    async def tick():
        from app.services.sla_jobs import refresh_sla
        from app.services.action_engine import dispatch_pending
        while True:
            await asyncio.sleep(15)
            try:
                await run_in_threadpool(refresh_sla)
                await run_in_threadpool(dispatch_pending)
            except Exception:
                logging.getLogger(__name__).warning("Preview scheduler job failed")
    job = asyncio.create_task(tick()) if PREVIEW else None
    try:
        yield
    finally:
        if job:
            job.cancel()
            with suppress(asyncio.CancelledError):
                await job


app = FastAPI(
    title="Aapla Nanded — Nanded District Sovereign Civic Operations API",
    description="Intelligent Public Grievance Redressal System with Multi-Agent AI, RBAC Auth (Password, OTP and DigiLocker), and 3-Stage Proof Verification.",
    version="1.1.0",
    lifespan=lifespan,
    docs_url="/docs" if DEV else None,
    redoc_url=None,
    openapi_url="/openapi.json" if DEV else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"] + (["X-Aapla-Preview-Role"] if PREVIEW else []),
)

# Limit even chunked requests; validation errors never echo submitted credentials/content.
class BodyLimit:
    def __init__(self,app,max_bytes=6_000_000):
        self.app,self.max_bytes=app,max_bytes
    async def __call__(self,scope,receive,send):
        if scope["type"]!="http" or scope["method"] not in ("POST","PUT","PATCH"):
            return await self.app(scope,receive,send)
        buffer=bytearray()
        while True:
            m=await receive()
            if m["type"]=="http.disconnect":return
            buffer.extend(m.get("body",b""))
            if len(buffer)>self.max_bytes:
                return await JSONResponse({"detail":"Request too large."},413)(scope,receive,send)
            if not m.get("more_body",False):break
        used=False
        async def replay():
            nonlocal used
            if not used:
                used=True
                return {"type":"http.request","body":bytes(buffer),"more_body":False}
            return await receive()
        return await self.app(scope,replay,send)

app.add_middleware(BodyLimit)
@app.exception_handler(RequestValidationError)
async def validation_error(request,exc):
    return JSONResponse({"detail":"Invalid input. Check required fields and field formats."},422)

@app.middleware("http")
async def protect(request, call_next):
    try:
        if not (request.headers.get("content-length") or "0").isdigit():
            return JSONResponse({"detail":"Invalid content length."},400)
        if int(request.headers.get("content-length") or 0) > 6_000_000:
            return JSONResponse({"detail": "Request too large."}, 413)
        if request.url.path not in ("/health", "/ready"):
            await run_in_threadpool(limit, f"all:{request.client.host}", 300, 60)
    except HTTPException as exc:
        return JSONResponse({"detail": exc.detail}, exc.status_code, exc.headers)
    response = await call_next(request)
    response.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer", "Cache-Control": "no-store",
        "Strict-Transport-Security": "max-age=31536000"})
    if request.url.path.startswith("/api/v1/public/tiles/") and response.status_code==200:
        response.headers["Cache-Control"]="public, max-age=300"
    return response


if PREVIEW:
    from app.routes.accounts import router as accounts_router
    from app.routes.auth import list_users_directory, disable_staff, capabilities
    accounts_router.get("/directory")(list_users_directory)
    accounts_router.get("/capabilities")(capabilities)
    accounts_router.post("/staff/{staff_id}/disable")(disable_staff)
    app.include_router(accounts_router)
else:
    app.include_router(auth_router)
from app.routes.sms_hook import router as sms_hook_router
app.include_router(sms_hook_router)
from app.routes.extensions import router as extensions_router
app.include_router(extensions_router)
app.include_router(grievances_router)
from app.routes.actions import router as actions_router
app.include_router(actions_router)
app.include_router(ai_router)
app.include_router(gemini_live_router)
app.include_router(civic_router)
from app.routes.operations import router as ops_router
app.include_router(ops_router)
if DEV:
    from app.routes.policy import router as policy_router
    app.include_router(policy_router)
    from app.routes.civic_data import router as civic_data_router
    app.include_router(civic_data_router)
    from app.routes.workflows import router as workflow_router
    app.include_router(workflow_router)


@app.get("/")
def root():
    return {
        "message": "Welcome to Aapla Nanded — Nanded Intelligent Public Grievance Redressal API",
        "docs": "/docs" if DEV else None,
        "version": "1.1.0",
    }


@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "aapla-nanded-backend"}


@app.get("/ready")
def readiness_check():
    """Database readiness; does not expose credentials or driver error details."""
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse({"status": "unavailable", "database": "unavailable"}, status_code=503)
    try:
        shared = ready()
    except HTTPException:
        return JSONResponse({"status": "unavailable", "security_store": "unavailable"}, status_code=503)
    return {"status": "ready", "database": "connected", "security_store": shared}
