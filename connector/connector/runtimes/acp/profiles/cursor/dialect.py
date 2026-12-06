"""Cursor's differences from standard ACP, as hooks around the shared engine."""

from __future__ import annotations

from acp import RequestError

from ...domain.definitions import AcpError
from ...domain.dialect import AcpDialect

#: Cursor answers every unauthenticated call with this JSON-RPC code.
AUTHENTICATION_REQUIRED = -32000


class CursorDialect(AcpDialect):
    """Only the sign-in failure needs rewording; the rest is standard ACP."""

    def classify_error(self, error, phase):
        if not isinstance(error, RequestError):
            return None
        # ``acp.RequestError`` keeps its text in ``args``; it has no ``message``.
        if error.code == AUTHENTICATION_REQUIRED and "authentication" in str(error).lower():
            return AcpError(
                "cursor_authentication_required",
                "Cursor 需要先登录：请在工作设备上运行 `agent login` 完成登录，再重试这个会话。",
            )
        return None
