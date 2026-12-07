from sqlmodel import select

from app.models import Notification, NotificationPreference


async def notify(db, workspace_id, recipients, kind, message, resource_id):
    muted = set(
        await db.scalars(
            select(NotificationPreference.user_id).where(
                NotificationPreference.user_id.in_(recipients),
                NotificationPreference.category == kind.partition(".")[0],
            )
        )
    )
    db.add_all(
        Notification(
            workspace_id=workspace_id,
            user_id=uid,
            kind=kind,
            message=message,
            resource_id=resource_id,
        )
        for uid in set(recipients) - muted
    )
