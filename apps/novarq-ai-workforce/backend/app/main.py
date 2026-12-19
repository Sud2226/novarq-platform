import time
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core.config import settings
from app.core.db import engine
from app.api import auth, org, workforce, content, integrations, analytics, copilot

app = FastAPI(title="NOVARQ AI Workforce API", version="1.0.0",
              description="Automate Work. Empower People. Scale Businesses.")
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

_redis = None


def _rl_client():
    global _redis
    if _redis is None:
        import redis
        _redis = redis.Redis.from_url(settings.redis_url, socket_timeout=0.5)
    return _redis


@app.middleware("http")
async def security_and_rate_limit(request: Request, call_next):
    """Fixed-window rate limit per client IP (stricter on auth endpoints) + security headers."""
    path = request.url.path
    if path.startswith("/api/") and settings.rate_limit_per_minute > 0:
        ip = request.headers.get("x-real-ip") or (request.client.host if request.client else "unknown")
        is_auth = path.startswith("/api/v1/auth/login") or path.startswith("/api/v1/auth/register")
        limit = settings.auth_rate_limit_per_minute if is_auth else settings.rate_limit_per_minute
        key = f"rl:{'auth' if is_auth else 'api'}:{ip}:{int(time.time() // 60)}"
        try:
            r = _rl_client()
            n = r.incr(key)
            if n == 1:
                r.expire(key, 70)
            if n > limit:
                return JSONResponse({"detail": "Too many requests. Please slow down."}, status_code=429,
                                    headers={"Retry-After": "60"})
        except Exception:
            pass  # rate limiter unavailable: fail open, never block the API
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


for r in (auth.router, org.router, workforce.router, content.router, integrations.router, analytics.router,
          copilot.router):
    app.include_router(r, prefix="/api/v1")


@app.get("/api/health")
def health():
    status = {"api": "ok"}
    try:
        with engine.connect() as c:
            c.execute(text("select 1"))
        status["database"] = "ok"
    except Exception as e:  # noqa
        status["database"] = f"error: {e}"
    try:
        _rl_client().ping()
        status["redis"] = "ok"
    except Exception as e:  # noqa
        status["redis"] = f"error: {e}"
    import shutil
    status["tesseract"] = "ok" if shutil.which("tesseract") or settings.tesseract_cmd else "missing"
    status["execution_mode"] = "inline" if settings.execution_inline else "celery"
    return status


@app.on_event("startup")
def startup():
    from app.services.storage import ensure_bucket
    try:
        ensure_bucket()
    except Exception as e:  # noqa
        print("storage bucket check failed:", e)
