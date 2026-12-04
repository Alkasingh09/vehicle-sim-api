"""
Consistent JSON error responses for every API error.

Every error, whether a validation failure, 404 or unexpected crash, comes back
in one envelope:

    {"error": {"status_code": 400, "code": "invalid", "message": "...", "details": {...}}}
"""
import logging

from django.db import DatabaseError
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


def _error_body(status_code: int, code: str, message: str, details=None) -> dict:
    body = {"status_code": status_code, "code": code, "message": message}
    if details is not None:
        body["details"] = details
    return {"error": body}


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    view = context.get("view")
    view_name = view.__class__.__name__ if view else "unknown"

    if response is not None:
        if isinstance(exc, ValidationError):
            response.data = _error_body(
                response.status_code, "validation_error", "Request validation failed.", response.data
            )
        else:
            detail = response.data.get("detail", "") if isinstance(response.data, dict) else response.data
            code = getattr(exc, "default_code", "error")
            response.data = _error_body(response.status_code, code, str(detail))
        logger.warning("%s -> %s %s", view_name, response.status_code, exc)
        return response

    # Errors DRF does not handle itself: log the traceback, hide internals from the client.
    if isinstance(exc, DatabaseError):
        logger.exception("Database error in %s", view_name)
        return Response(
            _error_body(503, "database_error", "The database is temporarily unavailable."),
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    logger.exception("Unhandled error in %s", view_name)
    return Response(
        _error_body(500, "server_error", "An unexpected error occurred."),
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
