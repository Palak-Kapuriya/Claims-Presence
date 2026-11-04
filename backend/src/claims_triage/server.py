"""Cloud Run PORT binding without shell interpolation or forwarded-peer trust."""
import os
import uvicorn


def server_options():
    hosted = os.getenv('CLAIMS_DEPLOYMENT_PROFILE') == 'hosted-preview'
    port = os.getenv('PORT', '8000') if hosted else '8000'
    if not port.isascii() or not port.isdecimal() or not 1 <= int(port) <= 65535:
        raise ValueError('invalid_container_port')
    return {'host': '0.0.0.0' if hosted else '127.0.0.1', 'port': int(port),
            'workers': 1, 'proxy_headers': False, 'access_log': False,
            'limit_concurrency': 12, 'timeout_keep_alive': 5,
            'timeout_graceful_shutdown': 8 if hosted else 120}


if __name__ == '__main__':
    uvicorn.run('claims_triage.main:app', **server_options())
