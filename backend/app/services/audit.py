from app.models import AuditLog


def record(db, workspace_id, actor_id, action, resource_id):
    db.add(
        AuditLog(
            workspace_id=workspace_id, actor_id=actor_id, action=action, resource_id=resource_id
        )
    )
