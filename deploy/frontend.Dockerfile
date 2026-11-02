# syntax=docker/dockerfile:1
FROM node:22.14.0-bookworm-slim@sha256:1c18d9ab3af4585870b92e4dbc5cac5a0dc77dd13df1a5905cea89fc720eb05b AS build
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN --mount=type=secret,id=proxy_ca,target=/run/secrets/proxy_ca \
    if [ -f /run/secrets/proxy_ca ]; then NODE_EXTRA_CA_CERTS=/run/secrets/proxy_ca npm ci; else npm ci; fi
COPY frontend/ ./
ENV VITE_LOCAL_AUTH_DEMO=true VITE_API_BASE=http://127.0.0.1:8000
RUN npm run build
FROM python:3.12.12-slim-bookworm@sha256:593bd06efe90efa80dc4eee3948be7c0fde4134606dd40d8dd8dbcade98e669c
WORKDIR /site
COPY --from=build /build/dist /site
COPY deploy/serve_frontend.py /serve_frontend.py
RUN chmod -R a=rX /site /serve_frontend.py
USER 10001:10001
STOPSIGNAL SIGTERM
CMD ["python", "/serve_frontend.py"]
