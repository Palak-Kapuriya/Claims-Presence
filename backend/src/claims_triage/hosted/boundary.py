"""Hosted origin/host boundary, applied outside the local CORS layer."""
from time import monotonic
from starlette.responses import JSONResponse
from starlette.middleware.cors import CORSMiddleware
from .config import config, enabled


class HostedBoundary:
    def __init__(self, app):
        self.app = app
        self.tokens = 60.0
        self.updated = monotonic()

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or not enabled():
            return await self.app(scope, receive, send)
        try:
            settings = config()
        except Exception:
            return await JSONResponse({'detail': 'hosted_configuration_invalid'}, status_code=503)(scope, receive, send)
        headers = {k.decode().lower(): v.decode() for k,v in scope['headers']}
        # Public health payloads contain no protected information; platform probes use internal hosts.
        if not scope['path'].startswith('/health') and headers.get('host') != settings.api.removeprefix('https://'):
            return await JSONResponse({'detail': 'host_not_allowed'}, status_code=400)(scope, receive, send)
        if headers.get('origin') not in {None, settings.origin}:
            return await JSONResponse({'detail': 'origin_not_allowed'}, status_code=403)(scope, receive, send)
        if scope['path'].startswith('/api/v1/') and scope['method'] != 'OPTIONS':
            now = monotonic()
            self.tokens = min(60.0, self.tokens + (now-self.updated)*2)
            self.updated = now
            if self.tokens < 1:
                return await JSONResponse({'detail': 'request_rate_limit'}, status_code=429)(scope, receive, send)
            self.tokens -= 1
        app = CORSMiddleware(self.app, allow_origins=[settings.origin],
            allow_methods=['GET','POST','PATCH'], allow_headers=['Authorization','Content-Type','If-Match'])
        await app(scope, receive, send)
