from fastapi import APIRouter

from app.api.v1 import auth, notifications, projects, realtime, tasks, workspaces

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(workspaces.router)
api_router.include_router(projects.router)
api_router.include_router(tasks.router)
api_router.include_router(notifications.router)
api_router.include_router(realtime.router)
