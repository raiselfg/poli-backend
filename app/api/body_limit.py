import re
import tempfile

from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from app.api.files import (
    MAX_FILE_SIZE,
    MAX_REQUEST_FILE_SIZE,
    MAX_REQUEST_FILES,
    MAX_REQUEST_NOTE_FILES,
)

MULTIPART_OVERHEAD = 1024 * 1024
NOTE_UPLOAD_PATH = re.compile(r"/api/v1/admin/requests/[^/]+/notes/with-files")
UPLOAD_LIMITS = {
    "/api/v1/requests": MAX_REQUEST_FILES * MAX_REQUEST_FILE_SIZE + MULTIPART_OVERHEAD,
    "/api/v1/admin/media": MAX_FILE_SIZE + MULTIPART_OVERHEAD,
}


class _BodyTooLargeError(Exception):
    pass


def _content_length(headers: list[tuple[bytes, bytes]]) -> int | None:
    for name, value in headers:
        if name.lower() == b"content-length":
            try:
                return int(value)
            except ValueError:
                return None
    return None


class UploadBodyLimitMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return
        path = scope["path"].rstrip("/") or "/"
        limit = UPLOAD_LIMITS.get(path)
        if NOTE_UPLOAD_PATH.fullmatch(path):
            limit = MAX_REQUEST_NOTE_FILES * MAX_REQUEST_FILE_SIZE + MULTIPART_OVERHEAD
        if limit is None:
            await self.app(scope, receive, send)
            return

        content_length = _content_length(scope.get("headers", []))
        if content_length is not None:
            if content_length > limit:
                response = JSONResponse(status_code=413, content={"detail": "Request too large"})
                await response(scope, receive, send)
                return
            await self._stream_within_limit(scope, receive, send, limit)
            return

        with tempfile.SpooledTemporaryFile(max_size=1024 * 1024) as body:
            size = 0
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                chunk = message.get("body", b"")
                size += len(chunk)
                if size > limit:
                    response = JSONResponse(
                        status_code=413, content={"detail": "Request too large"}
                    )
                    await response(scope, receive, send)
                    return
                if size > 1024 * 1024:
                    await run_in_threadpool(body.write, chunk)
                else:
                    body.write(chunk)
                if not message.get("more_body", False):
                    break
            body.seek(0)

            async def replay():
                if size > 1024 * 1024:
                    chunk = await run_in_threadpool(body.read, 64 * 1024)
                else:
                    chunk = body.read(64 * 1024)
                return {"type": "http.request", "body": chunk, "more_body": bool(chunk)}

            await self.app(scope, replay, send)

    async def _stream_within_limit(self, scope, receive, send, limit: int) -> None:
        size = 0
        response_started = False

        async def limited_receive():
            nonlocal size
            message = await receive()
            if message["type"] == "http.request":
                size += len(message.get("body", b""))
                if size > limit:
                    raise _BodyTooLargeError
            return message

        async def tracked_send(message):
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracked_send)
        except _BodyTooLargeError:
            if not response_started:
                response = JSONResponse(status_code=413, content={"detail": "Request too large"})
                await response(scope, receive, send)
