from __future__ import annotations

from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg.errors import InsufficientPrivilege, IntegrityError as PsycopgIntegrityError
from sqlalchemy.exc import IntegrityError, ProgrammingError


class AppError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: list[Any] | dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details if details is not None else []
        self.headers = headers or {}


class UnauthorizedError(AppError):
    def __init__(self, message: str = "Authentication required", code: str = "UNAUTHORIZED") -> None:
        super().__init__(code=code, message=message, status_code=status.HTTP_401_UNAUTHORIZED)


class ForbiddenError(AppError):
    def __init__(self, message: str = "Access denied", code: str = "FORBIDDEN") -> None:
        super().__init__(code=code, message=message, status_code=status.HTTP_403_FORBIDDEN)


class NotFoundError(AppError):
    def __init__(self, message: str = "Resource not found", code: str = "NOT_FOUND") -> None:
        super().__init__(code=code, message=message, status_code=status.HTTP_404_NOT_FOUND)


class ConflictError(AppError):
    def __init__(self, message: str = "Resource conflict", code: str = "CONFLICT") -> None:
        super().__init__(code=code, message=message, status_code=status.HTTP_409_CONFLICT)


class ValidationAppError(AppError):
    def __init__(
        self,
        message: str = "Validation error",
        details: list[Any] | None = None,
        code: str = "VALIDATION_ERROR",
    ) -> None:
        super().__init__(
            code=code,
            message=message,
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            details=details or [],
        )


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", None) or str(uuid4())


def error_response(
    request: Request,
    code: str,
    message: str,
    status_code: int,
    details: Any = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details if details is not None else [],
            },
            "request_id": _request_id(request),
        },
        headers=headers,
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return error_response(
            request=request,
            code=exc.code,
            message=exc.message,
            status_code=exc.status_code,
            details=exc.details,
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        sanitized_errors = []
        for err in exc.errors():
            sanitized_errors.append(
                {
                    "loc": list(err.get("loc", ())),
                    "msg": str(err.get("msg", "")),
                    "type": str(err.get("type", "")),
                }
            )
        return error_response(
            request=request,
            code="VALIDATION_ERROR",
            message="Request validation failed",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            details=sanitized_errors,
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
        code = "HTTP_ERROR"
        if exc.status_code == 401:
            code = "UNAUTHORIZED"
        elif exc.status_code == 403:
            code = "FORBIDDEN"
        elif exc.status_code == 404:
            code = "NOT_FOUND"
        elif exc.status_code == 409:
            code = "CONFLICT"
        elif exc.status_code == 422:
            code = "VALIDATION_ERROR"
        elif exc.status_code == 429:
            code = "RATE_LIMITED"
        detail = exc.detail if isinstance(exc.detail, str) else "Request failed"
        return error_response(
            request=request,
            code=code,
            message=detail,
            status_code=exc.status_code,
            details=[] if isinstance(exc.detail, str) else exc.detail,
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(IntegrityError)
    async def handle_integrity_error(request: Request, exc: IntegrityError) -> JSONResponse:
        orig = exc.orig
        msg = "Database constraint violation"
        if isinstance(orig, PsycopgIntegrityError) or orig is not None:
            raw = str(orig)
            if "unique" in raw.lower() or "duplicate" in raw.lower():
                return error_response(
                    request=request,
                    code="DUPLICATE_RECORD",
                    message="A record with these unique fields already exists",
                    status_code=status.HTTP_409_CONFLICT,
                )
            if "foreign key" in raw.lower():
                return error_response(
                    request=request,
                    code="REFERENCE_ERROR",
                    message="Referenced record does not exist or cannot be removed while referenced",
                    status_code=status.HTTP_409_CONFLICT,
                )
            if "check constraint" in raw.lower():
                return error_response(
                    request=request,
                    code="CONSTRAINT_VIOLATION",
                    message="Input violates database validation constraint",
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
        return error_response(
            request=request,
            code="INTEGRITY_ERROR",
            message=msg,
            status_code=status.HTTP_409_CONFLICT,
        )

    @app.exception_handler(ProgrammingError)
    async def handle_programming_error(request: Request, exc: ProgrammingError) -> JSONResponse:
        orig = exc.orig
        if isinstance(orig, InsufficientPrivilege) or "42501" in str(orig):
            return error_response(
                request=request,
                code="RLS_FORBIDDEN",
                message="Operation denied by database security policy",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return error_response(
            request=request,
            code="DATABASE_ERROR",
            message="Database query error",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
