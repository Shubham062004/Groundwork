from __future__ import annotations

from fastapi import APIRouter

from app.api.routes.attempts import router as attempts_router
from app.api.routes.auth import router as auth_router
from app.api.routes.chat import router as chat_router
from app.api.routes.documents import router as documents_router
from app.api.routes.exams import router as exams_router
from app.api.routes.health import router as health_router
from app.api.routes.me import router as me_router
from app.api.routes.progress import router as progress_router
from app.api.routes.recommendations import router as recommendations_router
from app.api.routes.topics import router as topics_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health_router, tags=["system"])
api_router.include_router(auth_router)
api_router.include_router(me_router)
api_router.include_router(documents_router)
api_router.include_router(topics_router)
api_router.include_router(chat_router)
api_router.include_router(exams_router)
api_router.include_router(attempts_router)
api_router.include_router(progress_router)
api_router.include_router(recommendations_router)
