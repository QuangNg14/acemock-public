"""ASGI middleware that caps request body size before it is buffered."""

from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_MB = 1024 * 1024
MAX_BODY_BYTES = 1 * _MB
# Leaves room for multipart framing around the audio cap enforced in the voice route.
MAX_UPLOAD_BYTES = 11 * _MB


class BodyLimitMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        limit = MAX_UPLOAD_BYTES if scope["path"] == "/voice/stt" else MAX_BODY_BYTES
        received = 0

        # Counts actual bytes, because Content-Length is absent on chunked requests.
        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                raise HTTPException(status_code=413, detail="request body too large")
            return message

        await self.app(scope, limited_receive, send)
