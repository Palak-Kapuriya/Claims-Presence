"""Bound simultaneous API work, body receipt, and overall request duration."""
import asyncio
from starlette.responses import JSONResponse


class AdmissionLimit:
    def __init__(self, app):
        self.app = app
        self.active = 0

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or not scope['path'].startswith('/api/v1/'):
            return await self.app(scope, receive, send)
        from claims_triage.deployment import settings
        config = settings()
        if self.active >= config.max_concurrency:
            return await JSONResponse({'detail': 'request_capacity_limit'}, status_code=503)(scope, receive, send)
        self.active += 1
        started = False
        async def track(message):
            nonlocal started
            if message['type'] == 'http.response.start': started = True
            await send(message)
        try:
            async with asyncio.timeout(config.request_timeout):
                await self.app(scope, receive, track)
        except TimeoutError:
            if not started:
                await JSONResponse({'detail': 'request_deadline_exceeded'}, status_code=504)(scope, receive, send)
        finally:
            self.active -= 1
