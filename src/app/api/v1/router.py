from fastapi import APIRouter

from app.api.v1.endpoints import chat, chat_ws

api_router = APIRouter()
api_router.include_router(chat.router)
api_router.include_router(chat_ws.router)
