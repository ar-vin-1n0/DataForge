import logging

from app.core.config import settings
from app.core.exceptions import DeliveryUnavailable
from app.services.notifications import email

logger = logging.getLogger(__name__)


async def verification(to, purpose, code, scalar=False):
    action = {
        "signup": "verify your email",
        "login": "sign in",
        "password_reset": "reset your password",
    }[purpose]
    instructions = (
        " In Scalar, enter your email again and use this code in the email code field."
        if scalar
        else ""
    )
    await email.send(
        to,
        f"DataForge code to {action}",
        f"Your code to {action} is {code}. It expires in {settings.otp_expiry_seconds} seconds.{instructions}",
    )


async def invitation(to, target, token):
    await email.send(
        to,
        "DataForge invitation",
        f"You have been invited to a DataForge {target}. Sign in to DataForge with this email and enter the invitation token under Team, or choose Join with an invitation during setup:\n\n{token}",
    )


async def alert(to, subject, body):
    # The account change has already committed. Delivery failure must not undo it.
    try:
        await email.send(to, subject, body)
    except DeliveryUnavailable:
        logger.warning("Could not deliver account notification")
