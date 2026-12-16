"""Safe HTTP error mapping for analytics routes."""

from __future__ import annotations

from fastapi import HTTPException

from stylora_iq.analytics.errors import AnalyticsError, AnalyticsQueryFailed


def to_http_exception(exc: AnalyticsError) -> HTTPException:
    status_code = 503 if isinstance(exc, AnalyticsQueryFailed) else 422
    return HTTPException(
        status_code=status_code,
        detail={"error_code": exc.error_code},
    )
