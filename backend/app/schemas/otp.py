from uuid import UUID

from pydantic import BaseModel, Field, SecretStr


class ChallengeResponse(BaseModel):
    challenge_id: UUID
    expires_in: int
    message: str = "If eligible, you will receive a verification code."


class OTPConfirm(BaseModel):
    challenge_id: UUID
    otp: SecretStr = Field(min_length=6, max_length=10)
