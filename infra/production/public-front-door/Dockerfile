# Dedicated public-only data service. Reuses the existing pinned static-server base.
FROM python:3.13-slim-bookworm@sha256:a5a7017efc5969e00ae2b91c8eb0631049a569652aa4ffc4501769049ae45c72
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY --chown=65532:65532 scripts/beta/public_site_server.py /app/public_site_server.py
COPY --chown=65532:65532 dist-public /site
USER 65532:65532
EXPOSE 8080
ENTRYPOINT ["python", "-I", "/app/public_site_server.py", "--directory", "/site"]
