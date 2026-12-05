import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.routes import (
    agent_activity,
    ask,
    auth,
    departments,
    documents,
    notifications,
    onboarding,
    org,
    people,
    projects,
    requests,
    review_issues,
    tickets,
    users,
)
from app.config import get_settings
from app.core.permissions import PermissionDenied
from app.core.rate_limit import limiter
from app.core.security_headers import SecurityHeadersMiddleware

settings = get_settings()
log = structlog.get_logger()

app = FastAPI(title="WorkLoom API", version="0.1.0")

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(SecurityHeadersMiddleware, settings=settings)


@app.exception_handler(PermissionDenied)
async def permission_denied_handler(request: Request, exc: PermissionDenied) -> JSONResponse:
    return JSONResponse(status_code=403, content={"detail": exc.message})


@app.get("/api/health")
async def health() -> dict:
    return {
        "status": "ok",
        "ai_provider": settings.default_ai_provider,
        "openai_configured": settings.openai_configured,
        "gemini_configured": settings.gemini_configured,
        "oidc_configured": settings.oidc_configured,
        "s3_configured": settings.s3_configured,
    }


app.include_router(auth.router)
app.include_router(departments.router)
app.include_router(users.router)
app.include_router(org.router)
app.include_router(documents.router)
app.include_router(ask.router)
app.include_router(requests.router)
app.include_router(tickets.router)
app.include_router(onboarding.router)
app.include_router(notifications.router)
app.include_router(projects.router)
app.include_router(people.router)
app.include_router(agent_activity.router)
app.include_router(review_issues.router)
