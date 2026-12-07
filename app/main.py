from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.api.body_limit import UploadBodyLimitMiddleware
from app.api.router import api_router, validation_error
from app.api.routers.health import router as health_router
from app.core.config import get_settings
from app.lifespan import lifespan

app = FastAPI(
    lifespan=lifespan,
    exception_handlers={RequestValidationError: validation_error},
)

settings = get_settings()
app.state.settings = settings

app.include_router(api_router)
app.include_router(health_router)

app.add_middleware(UploadBodyLimitMiddleware)
app.add_middleware(GZipMiddleware, minimum_size=500)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"],
    allow_headers=["Content-Type"],
)