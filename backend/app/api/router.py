from fastapi import APIRouter

from app.api.routes import (
    auth,
    connectors,
    datasets,
    invitations,
    jobs,
    oauth,
    organizations,
    records,
    system,
    transformations,
    uploads,
    users,
    validation,
    versions,
    workspaces,
)

api_v1 = APIRouter(prefix="/api/v1")
api_v1.include_router(connectors.router)
api_v1.include_router(jobs.router)
api_v1.include_router(versions.router)
api_v1.include_router(validation.router)
api_v1.include_router(transformations.router)
api_v1.include_router(uploads.router)
api_v1.include_router(datasets.router)
api_v1.include_router(records.router)
api_v1.include_router(auth.router)
api_v1.include_router(oauth.router)
api_v1.include_router(organizations.router)
api_v1.include_router(workspaces.router)
api_v1.include_router(invitations.router)
api_v1.include_router(users.router)

router = APIRouter()
router.include_router(system.router)
router.include_router(api_v1)
