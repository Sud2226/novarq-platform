import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import get_settings
from .routers import activities, ai, auth, contacts, dashboard, leads, misc, opportunities, workspaces

logging.basicConfig(level=logging.INFO, format='{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}')
log = logging.getLogger("leadpilot")
settings = get_settings()

app = FastAPI(title="LeadPilot AI API", version="0.1.0", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Workspace-Id"],
)


@app.middleware("http")
async def guard(request: Request, call_next):
    rid = uuid.uuid4().hex[:12]
    cl = request.headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > settings.max_request_bytes:
        return JSONResponse({"detail": "Request too large"}, status_code=413)
    t0 = time.perf_counter()
    try:
        resp = await call_next(request)
    except Exception:
        log.exception("unhandled error rid=%s path=%s", rid, request.url.path)
        return JSONResponse({"detail": "Internal server error", "request_id": rid}, status_code=500)
    resp.headers["X-Request-Id"] = rid
    resp.headers["X-Content-Type-Options"] = "nosniff"
    log.info("rid=%s %s %s %s %.0fms", rid, request.method, request.url.path, resp.status_code, (time.perf_counter() - t0) * 1000)
    return resp


API = "/api/v1"
for r in (auth, workspaces, leads, contacts, opportunities, activities, dashboard, ai, misc):
    app.include_router(r.router, prefix=API)


@app.get("/api/health")
def health():
    return {"status": "ok", "ai_provider": settings.resolved_ai_provider}
