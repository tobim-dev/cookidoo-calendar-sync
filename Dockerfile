FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install .

# uid 99 / gid 100 entspricht nobody:users, dem Unraid-Standard für Container.
RUN mkdir -p /data && chown 99:100 /data
VOLUME /data
USER 99:100

HEALTHCHECK --interval=5m --timeout=15s --start-period=3m \
    CMD ["python", "-m", "cookidoo_calendar_sync.healthcheck"]

CMD ["python", "-m", "cookidoo_calendar_sync"]
