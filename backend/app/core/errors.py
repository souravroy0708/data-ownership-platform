"""Domain errors mapped to consistent JSON API responses."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class AppError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code:
            self.code = code


class NotFound(AppError):
    status_code = 404
    code = "not_found"


class Forbidden(AppError):
    status_code = 403
    code = "forbidden"


class Unauthorized(AppError):
    status_code = 401
    code = "unauthorized"


class Conflict(AppError):
    status_code = 409
    code = "conflict"


class ValidationFailed(AppError):
    status_code = 422
    code = "validation_failed"


# What each input is called on screen, so messages match the labels people see.
FIELD_LABELS = {
    "display_name": "Name",
    "organisation": "Organisation type",
    "email": "Email",
    "password": "Password",
    "label": "Name for this record",
    "title": "Title",
    "country": "Country",
    "min_price": "Minimum price",
    "target_price": "Opening price",
    "max_days": "Longest access",
    "allowed_purposes": "Allowed purposes",
    "currency": "Currency",
    "requested_days": "Days",
    "offered_price": "Your offer",
    "purpose": "Purpose",
    "purpose_note": "How you will use it",
    "scope": "What you need",
    "body": "Message",
    "q": "Search",
    "page": "Page",
    "page_size": "Results per page",
    "min_years": "Period",
    "price": "Price",
    "days": "Days of access",
    "message": "Message",
    "reason": "Reason",
}
# Path ids that don't parse answer exactly like ids that don't exist.
NOT_FOUND_IDS = {
    "request_id": "Request not found",
    "record_id": "Record not found",
    "file_id": "File not found",
    "grant_id": "Access not found",
    "summary_id": "Summary not found",
    "user_id": "User not found",
}


def _fmt(n: Any) -> str:
    if isinstance(n, float) and n.is_integer():
        n = int(n)
    return f"{n:,}" if isinstance(n, int | float) and abs(n) >= 10_000 else str(n)


def friendly(err: dict[str, Any]) -> str:
    loc = list(err.get("loc", ()))
    if loc and loc[0] in ("body", "query", "path", "header", "cookie"):
        loc = loc[1:]  # where the value came from, not its name
    loc = [p for p in loc if isinstance(p, str)]
    field = loc[-1] if loc else ""
    label = FIELD_LABELS.get(field, field.replace("_", " ").capitalize() or "This value")
    t, ctx = err.get("type", ""), err.get("ctx") or {}
    if t == "missing":
        return f"{label} is required."
    if field == "email" or "email" in t:
        return "Enter a valid email address."
    if t == "string_too_short":
        n = ctx.get("min_length", 1)
        return f"Enter {label.lower()}." if n <= 1 else f"{label} must be at least {n} characters."
    if t == "string_too_long":
        return f"{label} can be at most {_fmt(ctx.get('max_length'))} characters."
    if t in ("greater_than_equal", "greater_than"):
        lim = ctx.get("ge", ctx.get("gt"))
        return f"{label} can't be negative." if lim == 0 else f"{label} must be at least {_fmt(lim)}."
    if t in ("less_than_equal", "less_than"):
        return f"{label} can be at most {_fmt(ctx.get('le', ctx.get('lt')))}."
    if t in ("int_parsing", "float_parsing", "decimal_parsing", "int_from_float"):
        return f"{label} must be a number."
    if t in ("enum", "literal_error"):
        return f"Choose a valid {label.lower()}."
    if t.startswith("value_error") or t == "assertion_error":
        return str(err.get("msg", "")).removeprefix("Value error, ").removeprefix("Assertion failed, ")
    if t in ("too_short", "list_too_short"):
        return f"Choose at least one {label.lower().rstrip('s')}."
    return f"{label} isn't valid."


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        for e in errors:
            loc = e.get("loc", ())
            if len(loc) == 2 and loc[0] == "path" and loc[1] in NOT_FOUND_IDS:
                return JSONResponse(
                    status_code=404, content={"error": {"code": "not_found", "message": NOT_FOUND_IDS[loc[1]]}}
                )
        fields: dict[str, str] = {}
        messages: list[str] = []
        for e in errors:
            msg = friendly(e)
            key = next((p for p in reversed(e.get("loc", ())) if isinstance(p, str)), "")
            fields.setdefault(key, msg)
            if msg not in messages:
                messages.append(msg)
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "validation_failed", "message": " ".join(messages), "fields": fields}},
        )

    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )
