"""Middleware negotiating response language from Accept-Language."""

from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.i18n.translator import translator


class LanguageMiddleware(BaseHTTPMiddleware):
    """Resolves request.state.language and sets the Content-Language header."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        header = request.headers.get("Accept-Language")
        language = translator.negotiate_language(header)
        request.state.language = language
        response = await call_next(request)
        response.headers["Content-Language"] = language
        return response
