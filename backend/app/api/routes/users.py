from fastapi import APIRouter, BackgroundTasks, Response

from app.api.dependencies import DB, Cache, Current, Page
from app.api.routes.auth import clear_cookies
from app.core.redis import cache_revocations
from app.schemas.auth import UserResponse
from app.schemas.organization import OrganizationResponse
from app.schemas.user import AccountDeactivate, PasswordChange, UserUpdate
from app.schemas.workspace import WorkspaceResponse
from app.services import accounts, organizations, workspaces
from app.services.notifications import notification

router = APIRouter(prefix="/users/me", tags=["account"])


@router.get("", response_model=UserResponse)
async def profile(current: Current):
    return current.user


@router.post("/change-password", status_code=204)
async def change_password(
    data: PasswordChange,
    current: Current,
    db: DB,
    cache: Cache,
    response: Response,
    background: BackgroundTasks,
):
    ids = await accounts.change_password(db, current.user.id, data)
    await db.commit()
    await cache_revocations(cache, ids)
    clear_cookies(response)
    background.add_task(
        notification.alert,
        current.user.email,
        "DataForge password changed",
        "Your password was changed and all devices were signed out.",
    )


@router.post("/deactivate", status_code=204)
async def deactivate(
    data: AccountDeactivate, current: Current, db: DB, cache: Cache, response: Response
):
    await accounts.check_password(db, current.user.id, data.current_password)
    ids = await accounts.deactivate_account(db, current.user.id)
    await db.commit()
    await cache_revocations(cache, ids)
    clear_cookies(response)


@router.patch("", response_model=UserResponse)
async def update(data: UserUpdate, current: Current, db: DB):
    result = await accounts.update_profile(db, current.user.id, data.full_name)
    await db.commit()
    return result


@router.get("/organizations", response_model=list[OrganizationResponse])
async def list_organizations(current: Current, db: DB, page: Page):
    return await organizations.list_organizations(db, current.user.id, page.limit, page.offset)


@router.get("/workspaces", response_model=list[WorkspaceResponse])
async def list_workspaces(current: Current, db: DB, page: Page):
    return await workspaces.list_workspaces(db, current.user.id, page.limit, page.offset)
