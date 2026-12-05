from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy.exc import IntegrityError


class Conflict(ValueError):
    """The operation conflicts with the current state of the resource."""


class InvalidChallenge(Exception):
    pass


class DeliveryUnavailable(Exception):
    pass


def install_handlers(app: FastAPI):
    async def forbidden(request: Request, exc: PermissionError):
        return JSONResponse({"detail": "Permission required"}, status_code=403)

    async def conflict(request: Request, exc: Conflict):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    async def constraint(request: Request, exc: IntegrityError):
        if getattr(exc.orig, "sqlstate", None) != "23505":
            raise exc
        return JSONResponse(
            {"detail": "A record with that identifier already exists"}, status_code=409
        )

    async def invalid(request: Request, exc: InvalidChallenge):
        return JSONResponse({"detail": "Invalid or expired challenge"}, status_code=401)

    async def unavailable(request: Request, exc: Exception):
        return JSONResponse({"detail": "Service temporarily unavailable"}, status_code=503)

    app.add_exception_handler(PermissionError, forbidden)
    app.add_exception_handler(Conflict, conflict)
    app.add_exception_handler(IntegrityError, constraint)
    app.add_exception_handler(InvalidChallenge, invalid)
    app.add_exception_handler(RedisError, unavailable)
    app.add_exception_handler(DeliveryUnavailable, unavailable)
