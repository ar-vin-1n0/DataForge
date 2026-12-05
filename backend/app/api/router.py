from fastapi import APIRouter

from app.api.routes import auth, oauth, system, workspaces

api_v1 = APIRouter(prefix="/api/v1")
api_v1.include_router(auth.router)
api_v1.include_router(oauth.router)
api_v1.include_router(workspaces.router)

router = APIRouter()
router.include_router(system.router)
router.include_router(api_v1)
