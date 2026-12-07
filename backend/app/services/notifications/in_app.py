from app.models import Notification


def notify(db, workspace_id, recipients, kind, message, resource_id):
    db.add_all(
        Notification(
            workspace_id=workspace_id,
            user_id=uid,
            kind=kind,
            message=message,
            resource_id=resource_id,
        )
        for uid in set(recipients)
    )
