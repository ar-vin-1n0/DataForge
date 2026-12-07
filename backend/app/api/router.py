from fastapi import APIRouter

from app.api.routes import (
    api_keys,
    audit,
    auth,
    connectors,
    datasets,
    exports,
    invitations,
    jobs,
    library,
    notifications,
    oauth,
    organizations,
    pipelines,
    publication,
    published_records,
    records,
    statistics,
    studio,
    system,
    transformations,
    uploads,
    users,
    validation,
    versions,
    workspaces,
)

api_v1 = APIRouter(prefix="/api/v1")
api_v1.include_router(publication.router)
api_v1.include_router(published_records.router)
api_v1.include_router(exports.router)
api_v1.include_router(api_keys.router)
api_v1.include_router(connectors.router)
api_v1.include_router(jobs.router)
api_v1.include_router(versions.router)
api_v1.include_router(validation.router)
api_v1.include_router(pipelines.router)
api_v1.include_router(audit.router)
api_v1.include_router(statistics.router)
api_v1.include_router(studio.router)
api_v1.include_router(library.router)
api_v1.include_router(notifications.router)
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
