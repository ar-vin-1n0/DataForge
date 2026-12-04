from enum import StrEnum

from sqlalchemy import Enum


class OrganizationRole(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"


class WorkspaceRole(StrEnum):
    ADMIN = "admin"
    EDITOR = "editor"
    CONTRIBUTOR = "contributor"
    VIEWER = "viewer"


class InvitationStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REVOKED = "revoked"


def database_enum(enum_class: type[StrEnum], name: str) -> Enum:
    """Use the public lowercase values as PostgreSQL enum labels."""
    return Enum(enum_class, name=name, values_callable=lambda cls: [item.value for item in cls])
